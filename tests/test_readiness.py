from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import MagicMock, patch
from operations import alerts, jobs
from sales.bot import resources


class Readiness(TestCase):
    def test_memory_blocks_launch(self):
        with (
            patch.object(resources, "available_mb", return_value=600),
            self.assertRaises(MemoryError),
        ):
            resources.check_memory()
        with patch.object(resources, "available_mb", return_value=3300):
            resources.check_memory()

    def test_cleanup_even_when_close_fails(self):
        pw, ctx = MagicMock(), MagicMock()
        ctx.close.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            resources.close_browser(pw, ctx)
        pw.stop.assert_called_once()

    def test_alert_and_recovery(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(jobs, "DATA", Path(tmp)),
            patch.object(alerts, "DATA", Path(tmp)),
            patch.object(alerts, "send") as send,
        ):
            day = "2026-12-27"
            alerts.check_gmail(day, {}, False)
            send.assert_not_called()
            send.return_value = False
            with self.assertRaises(RuntimeError):
                alerts.check_gmail(day, {}, True)
            send.return_value = True
            for _ in range(2):
                alerts.check_gmail(day, {}, True)
            self.assertEqual(send.call_count, 2)
            for _ in range(2):
                alerts.check_gmail(
                    day,
                    {brand: {"status": "ok"} for brand in ["sevens", "kuro_kare"]},
                    True,
                )
            self.assertEqual(send.call_count, 3)
            self.assertIn("recovered", send.call_args.args[0])

    def test_receipt_alert(self):
        with (
            patch.object(alerts, "intake_notice"),
            patch.object(alerts, "send") as send,
        ):
            alerts.receipt_notice("sevens", (12, "approved"), [])
            send.assert_not_called()
            alerts.receipt_notice("sevens", (13, "duplicate"), [])
            self.assertIn("#13", send.call_args.args[0])

    def test_memory_retries_are_bounded(self):
        from operations import nightly

        with (
            patch.object(resources, "check_memory", side_effect=MemoryError),
            patch.object(nightly.time, "sleep") as sleep,
            patch.object(nightly, "execute") as execute,
        ):
            with self.assertRaises(MemoryError):
                nightly.run_portal("monthly")
            self.assertEqual(sleep.call_count, 2)
            execute.assert_not_called()

    def test_partial_export_not_repeated(self):
        from operations import nightly

        with (
            patch.object(resources, "check_memory"),
            patch.object(nightly, "execute", side_effect=MemoryError) as execute,
        ):
            with self.assertRaises(MemoryError):
                nightly.run_portal("monthly")
            execute.assert_called_once()
