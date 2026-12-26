import os
import unittest
from decimal import Decimal
from unittest.mock import MagicMock, patch
from operations.posting import post
from sales.bot import keeta, neon
from sales.bot.common import risk_screen


class Delivery(unittest.TestCase):
    def setUp(self):
        self.report = dict(
            daily=True,
            start="2026-12-21",
            end="2026-12-21",
            brand="sevens",
            status="ok",
            difference=0,
            total=180,
            sha256="a",
            transactions=10,
            balance={},
            source="report.xls",
        )
        self.cur = MagicMock()
        self.cur.fetchone.side_effect = [(10,), (222,)]
        self.cur.fetchall.return_value = []

    def test_legacy_period(self):
        self.cur.fetchall.return_value = [(Decimal("180.00"), "another export")]
        self.assertEqual(post(self.cur, self.report), "existing period, compare source")
        self.assertFalse(
            any("INSERT" in str(c) for c in self.cur.execute.call_args_list)
        )

    def test_conflicting_amount(self):
        self.cur.fetchall.return_value = [(Decimal("185.00"), "different")]
        self.assertEqual(post(self.cur, self.report), "review")

    def test_valid_post(self):
        self.assertEqual(post(self.cur, self.report), "inserted")
        self.assertIn("ON CONFLICT DO NOTHING", self.cur.execute.call_args.args[0])

    def test_hold_ranges_and_bad_arithmetic(self):
        for change in [
            dict(daily=False),
            dict(difference=0.03),
            dict(status="revision review"),
        ]:
            self.assertEqual(post(self.cur, dict(self.report, **change)), "review")
        self.cur.execute.assert_not_called()

    def test_database_guard(self):
        with (
            patch.dict(
                os.environ,
                {"OFFICE_MODE": "test", "SALES_DATABASE_URL": "postgresql://invalid"},
            ),
            patch("psycopg2.connect") as db,
        ):
            with self.assertRaises(RuntimeError):
                neon.connect()
            db.assert_not_called()

    def test_dynamic_closure(self):
        page = MagicMock()
        page.get_by_text.side_effect = lambda pattern: MagicMock(
            count=lambda: int(bool(pattern.search("Close until further notice")))
        )
        self.assertEqual(keeta.store_status(page), "closed")

    def test_human_check(self):
        page = MagicMock()
        frame = MagicMock()
        page.frames = [frame]
        frame.locator.return_value.inner_text.return_value = "Before we continue"
        with patch("sales.bot.common.body_text", return_value="Dashboard"):
            self.assertEqual(risk_screen(page), "verification prompt")
