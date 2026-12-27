from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from datetime import date
from operations.live import settings


class Live(TestCase):
    def test_channels(self):
        for job in ("intake", "sales", "gmail", "check"):
            with patch("operations.live.dotenv_values", side_effect=[
                dict(OFFICE_MODE="production", LIVE_FROM="2026-01-01", BOT_CONFIG="a", GMAIL_APP_PASSWORD="b"),
                dict(INTAKE_DATABASE_URL="a", SALES_DATABASE_URL="b")
            ]):
                env = settings(job, Path("."))
            self.assertEqual("INTAKE_DATABASE_URL" in env, job in ("check", "intake"))
            self.assertEqual("SALES_DATABASE_URL" in env, job != "intake")
            self.assertEqual("GMAIL_APP_PASSWORD" in env, job != "intake")
            self.assertEqual("BOT_CONFIG" in env, job in ("intake", "check"))

    def test_no_backfill(self):
        from operations.posting import sync
        with patch.dict("os.environ", LIVE_FROM=date.today().isoformat()), \
                patch("sales.bot.neon.connect"), patch("operations.eats.daily", return_value={}) as daily:
            sync(Path("."))
            daily.assert_called_once_with(Path("."), date.today().isoformat())

    def test_klb_requires_separate_staff_permission(self):
        from operations import preflight
        bots = [dict(brand=b, token=str(i)) for i, b in enumerate(
            ("sevens", "kuro_kare", "meat_devil_klb"))]
        with patch.object(preflight, "BOT_CONFIG", bots), patch.dict(
            "os.environ", STAFF_MEAT_DEVIL_KLB="", STAFF_SEVENS="123", STAFF_KURO_KARE="123"
        ):
            result = dict(preflight.checks(True))
            self.assertTrue(result["configured production bots"])
            self.assertFalse(result["MEAT_DEVIL_KLB staff allow-list"])
            with patch.dict("os.environ", STAFF_MEAT_DEVIL_KLB="123"):
                self.assertTrue(dict(preflight.checks(True))["MEAT_DEVIL_KLB staff allow-list"])
            bots[-1]["token"] = bots[0]["token"]
            self.assertFalse(dict(preflight.checks(True))["configured production bots"])
