"""Read-only IMAP pull. Archive each report revision and verify dish totals."""

import hashlib
import imaplib
import json
import re
from datetime import date, timedelta
from decimal import Decimal
from email import message_from_bytes, policy

import xlrd
from operations.archive import preserve

PATTERN = re.compile(
    r"sales_by_vendor_report-(SEVENS|黑釜|KURO KARE)-(\d{12})-(\d{12})-(\d{14})\.xls",
    re.I,
)


def parse(name, raw):
    brand, first, last, generated = PATTERN.fullmatch(name).groups()
    brand = "sevens" if brand.upper() == "SEVENS" else "kuro_kare"
    start, end = [date.fromisoformat(v[:8]).isoformat() for v in (first, last)]
    book = xlrd.open_workbook(file_contents=raw)

    def rows(sheet):
        table = book.sheet_by_name(sheet)
        for i in range(table.nrows):
            yield [
                str(v).strip() if isinstance(v, str) else v for v in table.row_values(i)
            ]

    balance = list(rows("Balance Sheet"))
    if balance[0][0].split(":")[-1].strip().lower().replace(" ", "_") != brand:
        raise ValueError("Report brand conflict")
    values = {r[1]: r[-1] for r in reversed(balance) if isinstance(r[-1], float)}
    total = values["Total Net Sales"]
    dishes, bundles, tenders = [], [], []
    for sheet, target in [
        ("Net Sales (By Category)", dishes),
        ("Net Sales (By Bundle)", bundles),
    ]:
        category = None
        for r in rows(sheet):
            if not r[1] or r[1] == "Name":
                continue
            if r[-1] == "":
                category = r[1]
            elif category and category != "Summary":
                item = dict(
                    category=category, raw=r[1], name=r[1].splitlines()[0].strip()
                )
                if target is dishes:
                    item.update(qty=r[3], amount=r[5])
                else:
                    item.update(qty=r[4])
                target.append(item)
    for r in rows("Sales by Tender"):
        if "Tips" in str(r[0]):
            break
        if r[1] and isinstance(r[-1], float):
            tenders.append(
                dict(
                    name=r[1],
                    qty=r[3],
                    amount=r[-1],
                    detail=r[1] in ("WEB", "POS", "Total", "Credit Total"),
                )
            )
    gap = sum((Decimal(str(d["amount"])) for d in dishes), Decimal(0)) - Decimal(
        str(total)
    )
    ok = abs(gap) <= Decimal("0.01") and values.get("Total Tendered") == total
    return dict(
        brand=brand,
        start=start,
        end=end,
        generated=generated,
        daily=start == end,
        source=name,
        sha256=hashlib.sha256(raw).hexdigest(),
        total=total,
        transactions=values.get("Total Transactions"),
        balance=values,
        dishes=dishes,
        bundles=bundles,
        tenders=tenders,
        difference=float(gap),
        status="ok" if ok else "review",
    )


def ingest(root, name, raw):
    report = parse(name, raw)
    base = root / report["start"][:7] / report["brand"]
    stem = name[:-4] + "-" + report["sha256"][:16]
    preserve(base / (stem + ".xls"), raw)
    preserve(base / (stem + ".json"), json.dumps(report, ensure_ascii=False).encode())
    return report


def daily(root, day):
    result = {}
    for p in sorted((root / day[:7]).glob("*/*.json")):
        r = json.loads(p.read_bytes())
        if r["daily"] and r["start"] == day:
            prev = result.get(r["brand"])
            if (
                prev
                and prev["sha256"] != r["sha256"]
                and (
                    prev["total"] != r["total"]
                    or prev["dishes"] != r["dishes"]
                    or prev["status"] != "ok"
                )
            ):
                r["status"] = "revision review"
            result[r["brand"]] = r
    return result


def fetch(root, user, password, days=4):
    since = (date.today() - timedelta(days=days)).strftime("%d-%b-%Y")
    count = errors = 0
    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=45) as mail:
        mail.login(user, password.replace(" ", ""))
        if mail.select("INBOX", readonly=True)[0] != "OK":
            raise RuntimeError("Inbox unavailable")
        status, data = mail.search(None, f"(SINCE {since})")
        if status != "OK":
            raise RuntimeError("Inbox search failed")
        for mid in data[0].split():
            status, body = mail.fetch(mid, "(BODYSTRUCTURE)")
            if status != "OK":
                errors += 1
                continue
            structure = repr(body).lower()
            if not any(
                tag in structure
                for tag in ("sales_by_vendor_report", ".xls", "excel", "attachment")
            ):
                continue
            status, body = mail.fetch(mid, "(BODY.PEEK[])")
            if status != "OK":
                errors += 1
                continue
            msg = message_from_bytes(body[0][1], policy=policy.default)
            for part in msg.walk():
                name = part.get_filename() or ""
                if PATTERN.fullmatch(name):
                    try:
                        r = ingest(root, name, part.get_payload(decode=True))
                        print(
                            r["brand"],
                            r["start"],
                            r["end"],
                            len(r["dishes"]),
                            r["status"],
                        )
                        count += 1
                    except Exception as exc:
                        print("Report needs inspection:", type(exc).__name__)
                        errors += 1
    print("Reports:", count, "errors:", errors)
    if errors:
        raise RuntimeError("Incomplete Gmail import")
    return count
