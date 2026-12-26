from unittest import TestCase
from unittest.mock import patch
from operations import assistant, receipts
from datetime import date


class Shortcuts(TestCase):
    def test_menu_readings(self):
        commands = {
            button.callback_data
            for row in assistant.menu().inline_keyboard
            for button in row
        }
        self.assertTrue(
            {"review", "status", "latest", "today", "yesterday"} <= commands
        )
        self.assertNotIn("monthly", commands)

    def test_latest_skips_missing_dates(self):
        with (
            patch.object(assistant, "daily", side_effect=[{}, {}, {"sevens": {}}]),
            patch.object(assistant, "summary", return_value="ok") as summary,
        ):
            self.assertEqual(assistant.latest_dishes(), "ok")
            day = summary.call_args.args[0]
            self.assertEqual((date.today() - date.fromisoformat(day)).days, 2)

    def test_percentage_discount(self):
        i = dict(
            item_name="sample", qty=30, unit_price=52, discount_percent=30, amount=1092
        )
        r = dict(
            vendor="Sample",
            invoice_no="S",
            date=date.today().isoformat(),
            total=1092,
            confidence="high",
            currency="HKD",
            items=[i],
        )
        self.assertFalse(receipts.validate(r))
        i["discount"] = 468
        self.assertFalse(receipts.validate(r))
        i["discount"] = 30
        self.assertTrue(receipts.validate(r))

    def test_zero_sales_is_distinct_from_missing(self):
        day = "2026-12-25"
        row = dict(date=day, portal="keeta", brand="Meat Devil", sales=0, status="ok")
        with (
            patch.object(assistant, "daily", return_value={}),
            patch.object(assistant.ledger, "load", return_value=[row]),
            patch.object(receipts, "records", return_value=[]),
        ):
            output = assistant.summary(day)
        self.assertIn("keeta · Meat Devil · 0 · ok", output)
        self.assertIn("foodpanda · Meat Devil · — · missing", output)

    def test_billed_weight_is_not_pack_count(self):
        from intake.extraction import validate_totals

        line = dict(
            item_name="sample",
            qty="2.345",
            pack_count="2",
            unit_price="20",
            amount="46.90",
        )
        r = validate_totals(
            dict(
                vendor="Sample",
                invoice_no="S",
                date=date.today().isoformat(),
                total=46.90,
                confidence="high",
                currency="HKD",
                items=[line],
            )
        )
        self.assertEqual((line["qty"], line["pack_count"]), (2.345, 2))
        self.assertFalse(receipts.validate(r))
        line["qty"] = line["pack_count"]
        self.assertIn("check quantity, unit and discount", receipts.validate(r))
