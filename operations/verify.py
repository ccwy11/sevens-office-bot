"""Report changes without printing production source code, bot tokens or chat IDs."""

import ast
import json
from operations.setup_office import ROOT, ENGINE, DATA


def compare():
    for f in ("bot", "extraction", "scanner", "database"):

        def defs(p):
            tree = ast.parse(p.read_text(encoding="utf-8-sig"))
            return {n.name: ast.dump(n) for n in tree.body if hasattr(n, "name")}

        a, b = (defs(p / (f + ".py")) for p in [ENGINE, ROOT / "intake"])
        print(
            f,
            "changed",
            sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
            "legacy only",
            sorted(a.keys() - b.keys()),
        )


def verify():
    print("Paired:", (DATA / "private/admin.txt").is_file())
    reports = list((DATA / "sales/gmail_attachments").rglob("*.json"))
    print(
        "Stored reports:",
        len(reports),
        "dish rows:",
        sum(len(json.loads(p.read_bytes())["dishes"]) for p in reports),
    )
    print(
        "Legacy receipt filename coverage:",
        sum(
            (DATA / "receipts/legacy" / p.name).exists()
            for p in (ENGINE / "receipts").glob("*.jpg")
        ),
    )


if __name__ == "__main__":
    compare()
    verify()
