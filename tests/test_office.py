from datetime import date, timedelta
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from operations import archive, eats, receipts
from sales.bot import ledger
from invoices import monthly
from operations import assistant, pair

SAMPLES = Path(__file__).resolve().parents[1] / "old_reference"


def invoice(key="a", price=10, unit="kg", pack="5kg", days=0):
    return dict(
        id=key,
        invoice_no=key,
        owner=57,
        brand="sevens",
        date=str(date.today() - timedelta(days=days)),
        version=1,
        vendor="Supplier A",
        supplier="Supplier A",
        confidence="high",
        total=price * 2,
        currency="HKD",
        issues=[],
        items=[
            dict(
                item_name="Rice",
                product="RICE",
                unit=unit,
                pack=pack,
                qty=2,
                unit_price=price,
                amount=price * 2,
            )
        ],
    )


class Office(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_pair(self):
        from hashlib import sha256

        a = self.root / "admin.txt"
        a.with_suffix(".challenge").write_text(sha256(b"valid").hexdigest())
        with patch.object(pair, "ADMIN", a):
            self.assertFalse(pair.accept(123, ""))
            self.assertTrue(pair.accept(123, "valid"))
            self.assertFalse(pair.accept(321, "valid"))
            self.assertEqual(a.read_text(), "123")

    def test_no_unsafe_pairing(self):
        self.assertFalse(
            assistant.authorized(type("Update", (), {"effective_chat": None})())
        )

    def test_no_duplicate_or_unauthorized_edit(self):
        r = receipts.commit(self.root, invoice())
        with self.assertRaises(PermissionError):
            receipts.correct(self.root, r, 11, "total", "30")
        self.assertTrue(receipts.correct(self.root, r, 57, "total", "30")["issues"])
        self.assertEqual(len(list(self.root.rglob("*.json"))), 2)
        other = invoice("b")
        other["invoice_no"] = " A "
        self.assertIn(
            "possible duplicate invoice", receipts.commit(self.root, other)["issues"]
        )

    def test_missing_prefix_review_only(self):
        receipts.commit(self.root, dict(invoice(), invoice_no="S12345678"))
        other = dict(invoice("b"), invoice_no="12345678")
        saved = receipts.commit(self.root, other)
        self.assertIn(
            "possible duplicate invoice · check number prefix", saved["issues"]
        )
        self.assertEqual(saved["invoice_no"], "12345678")
        different = dict(invoice("c"), invoice_no="X12345678", total=99)
        self.assertFalse(
            any("prefix" in i for i in receipts.commit(self.root, different)["issues"])
        )

    def test_price(self):
        old = [invoice(str(i), v, days=i) for i, v in enumerate([10, 11, 10, 10], 1)]
        self.assertTrue(list(receipts.alerts(invoice(price=14), old)))
        self.assertFalse(list(receipts.alerts(invoice(price=14, unit="bag"), old)))
        self.assertFalse(list(receipts.alerts(invoice(price=14, pack="10kg"), old)))
        self.assertFalse(list(receipts.alerts(invoice(price=10.2), old)))

    def test_archive(self):
        source = self.root / "old"
        out = self.root / "new"
        for name in ("storage/a.jpg", "receipts/a.jpg", "debug_receipts/b.bin"):
            archive.preserve(source / name, b"\xff\xd8sample")
        self.assertEqual(archive.archive(source, out)["unique"], 1)
        archive.publish(
            next(out.glob("manifest*.json")),
            self.root / "images",
            self.root / "dashboard",
        )
        self.assertEqual(
            (self.root / "images/legacy/a.jpg").read_bytes(), b"\xff\xd8sample"
        )
        with self.assertRaises(ValueError):
            archive.preserve(source / "receipts/a.jpg", b"changed")

    def test_ledger(self):
        with patch.object(ledger.config, "LEDGER", self.root / "ledger.csv"):
            row = dict(
                date="2026-10-02", portal="keeta", brand_id=223, sales=400, status="ok"
            )
            ledger.upsert(row)
            self.assertEqual(
                ledger.upsert(dict(row, status="failed", sales=""))[0]["sales"], "400"
            )
            ledger.upsert(dict(row, status="manual", sales=123))
            self.assertEqual(ledger.upsert(row)[0]["sales"], "123")
            self.assertEqual(len(ledger.load()), 1)

    @unittest.skipUnless(
        any(SAMPLES.glob("*/sales_backfill")), "private historical files"
    )
    def test_eats(self):
        files = list(SAMPLES.glob("*/sales_backfill/*.xls"))
        self.assertEqual(len(files), 2)
        for f in files:
            r = eats.ingest(self.root, f.name, f.read_bytes())
            self.assertEqual(r["status"], "ok")
            self.assertTrue(r["bundles"])
            self.assertEqual(r["difference"], 0)
            self.assertEqual(len(r["dishes"]), 30 if r["daily"] else 2695)
            eats.ingest(self.root, f.name, f.read_bytes())
            self.assertEqual(bool(eats.daily(self.root, r["start"])), r["daily"])
        self.assertEqual(len(list(self.root.rglob("*.json"))), 2)

    @unittest.skipUnless((SAMPLES / "keeta_test").is_dir(), "private historical files")
    def test_monthly(self):
        sample = SAMPLES / "keeta_test"
        for p in sample.glob("foodpanda_invoices/*/*"):
            shutil.copyfile(p, self.root / ("panda_" + p.name))
        for i, p in enumerate(sorted((sample / "keeta_downloads").glob("*.xlsx"))):
            if i in (0, 2):
                shutil.copyfile(p, self.root / f"keeta_meat_devil_excel{i}.xlsx")
        self.assertIsNotNone(
            monthly.pdf_payout(sample / "keeta_downloads/invoice-2026-10.pdf", "keeta")
        )
        self.assertFalse(monthly.reconcile(self.root, "2026-10"))
        self.assertEqual(
            sum(ok is True and "Excel payout" in m for ok, m in monthly.checks), 2
        )
        self.assertTrue((self.root / "result_2026-10.xlsx").exists())
