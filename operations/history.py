"""Replay historical structured readings locally. Never calls a network service."""

import csv
import json
from collections import Counter
from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from operations.aliases import supplier, item_key
from operations.receipts import receive, records, validate
from office import ROOT


def replay():
    data = ROOT.parent / "sevens-pnl/data"
    source = json.loads((data / "nov_audit.json").read_bytes())
    photos = Path((data / "receipt_roots.txt").read_text().strip())
    checked = {
        int(row["Receipt"]): row
        for row in csv.DictReader(
            (data / "migration/November-checked.csv")
            .read_text(encoding="utf-8-sig")
            .splitlines()
        )
    }
    counts = Counter()
    vendors = set()
    products = set()
    issues = Counter()
    changed = []
    with TemporaryDirectory() as temp:
        root = Path(temp)
        for r in source:
            raw = (photos / r["source_file"]).read_bytes()
            counts["images"] += 1
            original = {
                k: r[k] for k in ("vendor", "total", "invoice_no", "date", "confidence")
            }
            original.update(currency="HKD", items=r["lines"])
            vendor = supplier(r["vendor"])
            vendors.add(vendor)
            for line in r["lines"]:
                products.add((vendor, item_key(vendor, line["item_name"])))
                counts["items"] += 1
            flags = validate(original, as_of=date.fromisoformat(r["date"]))
            issues.update(flags)
            counts["source requiring review"] += bool(flags)
            if r["id"] not in checked:
                continue
            target = checked[r["id"]]
            assert sha256(raw).hexdigest() == target["Photo SHA256"]
            counts["verified photos"] += 1
            counts["total matches"] += float(target["HKD"]) == r["total"]
            counts["date matches"] += target["Date"] == r["date"]
            counts["supplier matches"] += supplier(target["Supplier"]) == vendor
            if target["Changes vs source"]:
                counts["operator changes"] += 1
                if not flags:
                    changed.append(r["id"])
            if r["id"] in (40, 188, 98, 327, 88):
                with patch(
                    "intake.extraction.extract_invoice", return_value=original
                ) as mock:
                    first = receive(root, raw, 0, r["brand"])
                    assert first == receive(root, raw, 0, r["brand"])
                    mock.assert_called_once()
                    counts["identical replay"] += 1
                    variant = receive(root, raw + b"variant", 0, r["brand"])
                    assert "possible duplicate invoice" in variant["issues"]
                    counts["altered byte replay"] += 1
        print("records in scratch folder", len(list(records(root))))
    print(dict(counts), len(vendors), "suppliers", len(products), "products")
    print("flags", dict(issues), "changed but not flagged", changed)
    return counts


if __name__ == "__main__":
    replay()
