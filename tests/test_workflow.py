"""No remote services or office data needed."""

import os
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch, MagicMock, AsyncMock

from operations import jobs, receipts, assistant


def read_sample(*args, **kwargs):
    return dict(
        date=date.today().isoformat(),
        invoice_no="D-18",
        vendor="Oriental Partners Limited",
        total="120.12",
        currency="HKD",
        category="Food Ingredients",
        confidence="high",
        items=[
            dict(
                item_name="免治牛肉5LB",
                qty=2,
                unit_price=60.06,
                amount=120.12,
                pack="5LB",
                unit="bag",
            )
        ],
    )


class Workflow(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.admin = self.root / "admin.txt"
        self.admin.write_text("57")

    def test_scanner_replay(self):
        p = self.root / "scanner_inbox/sevens/test.jpg"
        p.parent.mkdir(parents=True)
        p.write_bytes(b"\xff\xd8image")
        os.utime(p, (time.time() - 30,) * 2)
        with (
            patch.object(jobs, "RECEIPTS", self.root),
            patch("intake.extraction.extract_invoice", side_effect=read_sample) as ocr,
        ):
            jobs.scan()
            jobs.scan()
            ocr.assert_called_once()
        (row,) = list(receipts.records(self.root))
        self.assertFalse(row["issues"])
        self.assertEqual(row["items"][0]["product"], "800069000144 免治牛肉 5LB")
        self.assertEqual(
            (self.root / "originals" / row["file"]).read_bytes(), p.read_bytes()
        )

    async def test_private_chat(self):
        u = MagicMock()
        u.effective_chat.type = "private"
        u.effective_user.id = 57
        u.callback_query = None
        msg = u.effective_message
        msg.reply_text = AsyncMock()
        msg.document = None
        image = MagicMock(file_size=15)
        image.get_file = AsyncMock(
            return_value=MagicMock(
                download_as_bytearray=AsyncMock(return_value=b"\xff\xd8test")
            )
        )
        msg.photo = [image]
        with (
            patch.object(assistant, "ADMIN", self.admin),
            patch.object(assistant, "RECEIPTS", self.root),
            patch("intake.extraction.extract_invoice", side_effect=read_sample),
        ):
            await assistant.handle(u, None)
            (row,) = list(receipts.records(self.root))
            self.assertIn("Validated", msg.reply_text.await_args.args[0])
            msg.photo = []
            msg.text = "/edit " + row["id"] + " total 222"
            await assistant.handle(u, None)
            self.assertIn("difference", msg.reply_text.await_args.args[0])
            u.effective_user.id = 77
            u.message.text = msg.text
            msg.reply_text.reset_mock()
            await assistant.handle(u, None)
            msg.reply_text.assert_not_awaited()
            u.effective_user.id = 57
            u.effective_chat.type = "group"
            await assistant.handle(u, None)
            msg.reply_text.assert_not_awaited()

    def test_no_repeated_submission_by_different_owner(self):
        with patch("intake.extraction.extract_invoice", side_effect=read_sample):
            receipts.receive(self.root, b"test", 57, "sevens")
            with self.assertRaises(PermissionError):
                receipts.receive(self.root, b"test", 33, "sevens")
