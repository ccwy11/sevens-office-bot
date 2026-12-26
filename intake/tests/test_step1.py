"""Offline checks for Step 1 rules (no Neon, no Telegram, no Moonshot).

    python tests/test_step1.py
"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from extraction import fix_receipt_date, finalize_extraction, validate_totals  # noqa: E402
from database import _norm_invoice_no  # noqa: E402

up = datetime(2026, 11, 13, 6, 0)

# year misreads are corrected using the upload date
assert fix_receipt_date("2016-11-09", up) == ("2026-11-09", "[date year corrected 2016-11-09 -> 2026-11-09]")
assert fix_receipt_date("2025-11-12", up)[0] == "2026-11-12"
assert fix_receipt_date("2020-11-13", up)[0] == "2026-11-13"
# correct dates are untouched, no note
assert fix_receipt_date("2026-11-10", up) == ("2026-11-10", "")
# a December receipt sent in January goes to the previous year
assert fix_receipt_date("2025-12-30", datetime(2026, 1, 3))[0] == "2025-12-30"
assert fix_receipt_date("2020-12-30", datetime(2026, 1, 3))[0] == "2025-12-30"
# genuinely old receipts are kept but flagged
d, note = fix_receipt_date("2026-09-21", datetime(2026, 12, 1))
assert d == "2026-09-21" and "outside" in note
# junk / missing dates
assert fix_receipt_date(None, up) == (None, "")
assert fix_receipt_date("next tuesday", up)[0] is None

# finalize: flags a far-off date and downgrades confidence
out = finalize_extraction({"date": "2026-01-01", "confidence": "high", "notes": "", "items": []}, up)
assert out["confidence"] == "medium" and "outside" in out["notes"]

# validate_totals copes with string / null numbers instead of crashing
out = validate_totals({"total": "1,092.00", "items": [{"qty": "30", "unit_price": None, "amount": "1092"}]})
assert out["total"] == 1092.0 and out["items"][0]["unit_price"] is None

# invoice numbers compare without spaces / case
assert _norm_invoice_no(" f837 980 ") == "F837980"
assert _norm_invoice_no(None) == ""

print("Step 1 checks: ALL PASS")
