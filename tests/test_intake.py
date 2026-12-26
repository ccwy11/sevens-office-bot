"""Exercise transaction boundaries with fake cursors, without a database connection."""

from contextlib import nullcontext
import os
from unittest import TestCase
from unittest.mock import patch, MagicMock
from intake import database as db
from intake.extraction import validate_totals


class Intake(TestCase):
    def setUp(self):
        self.r = dict(
            brand="sevens",
            file="sample.jpg",
            owner=2,
            version=1,
            invoice_no="A",
            total=5,
            issues=[],
            items=[dict(item_name="Rice", amount=5)],
            vendor="ABC",
            date="2026-12-25",
        )
        self.conn = MagicMock()
        self.cur = self.conn.cursor.return_value.__enter__.return_value
        self.cur.fetchall.return_value = []

    def test_guard(self):
        with (
            patch.dict(os.environ, OFFICE_MODE="test"),
            patch.object(db, "DATABASE_URL", "postgres://ignored"),
            patch.object(db.psycopg2, "connect") as conn,
        ):
            with self.assertRaises(RuntimeError), db.get_conn():
                pass
            conn.assert_not_called()

    def test_approve_and_replay(self):
        with patch.object(db, "get_conn", return_value=nullcontext(self.conn)):
            self.cur.fetchone.side_effect = [(111,), None, (444,)]
            self.assertEqual(db.persist_review(self.r), (444, "approved"))
            for call in self.cur.execute.call_args_list:
                sql, params = call.args
                self.assertEqual(sql.count("%s"), len(params))
            self.cur.reset_mock()
            meta = dict(source="office-v4", sender=2, version=1, parsed=self.r)
            self.cur.fetchall.return_value = [
                (444, "approved", meta, "sevens", None, None)
            ]
            self.assertEqual(db.persist_review(self.r), (444, "approved"))
            self.assertNotIn("INSERT", str(self.cur.execute.call_args_list))
            with self.assertRaises(PermissionError):
                db.persist_review(dict(self.r, owner=7))

    def test_hold_duplicate(self):
        self.cur.fetchone.side_effect = [(111,), (333,), (444,)]
        with patch.object(db, "get_conn", return_value=nullcontext(self.conn)):
            self.assertEqual(db.persist_review(self.r), (444, "duplicate"))

    def test_invalid_numbers(self):
        self.assertIsNone(validate_totals({"total": "NaN"})["total"])
