"""Receipt evidence and immutable review revisions. No database dependency."""

from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
import json
import re
from statistics import median
from operations.archive import preserve
from operations.aliases import supplier, item_key


def records(root):
    for folder in (root / "reviews").glob("*"):
        files = list(folder.glob("*.json"))
        if files:
            yield json.loads(max(files).read_bytes())


def validate(r, as_of=None):
    issues = [
        "missing " + k
        for k in ("vendor", "total", "date", "invoice_no")
        if not r.get(k)
    ]
    if (
        r.get("date")
        and abs(((as_of or date.today()) - date.fromisoformat(r["date"])).days) > 60
    ):
        issues.append("date outside 60 days")
    if r.get("confidence") != "high" or r.get("currency") != "HKD":
        issues.append("verify reading or currency")
    if not r.get("items") or any(
        i.get("amount") is None or not i.get("item_name") for i in r["items"]
    ):
        issues.append("incomplete items")
    elif r.get("total") is not None:
        diff = sum(Decimal(str(i["amount"])) for i in r["items"]) - Decimal(
            str(r["total"])
        )
        if abs(diff) > Decimal("0.01"):
            issues.append(f"item difference {diff:.2f}")
    if r.get("total") is not None and r["total"] <= 0:
        issues.append("credit or invalid amount")
    for item in r.get("items") or []:
        if all(item.get(k) is not None for k in ("qty", "unit_price", "amount")):
            qty, price, amount = (
                Decimal(str(item[k])) for k in ("qty", "unit_price", "amount")
            )
            discount = abs(Decimal(str(item.get("discount") or 0)))
            percent = Decimal(str(item.get("discount_percent") or 0))
            if percent and not 0 < percent <= 100:
                issues.append("invalid discount percentage")
                break
            if percent:
                calculated = abs(qty * price * percent / 100)
                if discount and abs(discount - calculated) > Decimal("0.01"):
                    issues.append("discount amount and percentage disagree")
                    break
                discount = discount or calculated
            if abs(qty * price - discount - amount) > Decimal("0.01"):
                issues.append("check quantity, unit and discount")
                break
    return issues


def comparable(r, i):
    return (
        r["supplier"],
        i.get("product"),
        i.get("unit"),
        i.get("pack"),
        r.get("currency"),
    )


def alerts(r, history):
    for i in r["items"]:
        price = i.get("unit_price")
        if (
            not price
            or price <= 0
            or not i.get("unit")
            or i.get("discount")
            or i.get("discount_percent")
        ):
            continue
        prior = [
            v["unit_price"]
            for old in sorted(history, key=lambda x: x.get("date") or "", reverse=True)
            if not old["issues"] and old["date"] < r["date"]
            for v in old["items"]
            if comparable(old, v) == comparable(r, i)
            and v.get("unit_price")
            and v["unit_price"] > 0
            and not v.get("discount")
            and not v.get("discount_percent")
        ][:12]
        if len(prior) < 3:
            continue
        base = median(prior)
        spread = median(abs(p - base) for p in prior)
        delta = price - base
        impact = delta * (i.get("qty") or 0)
        if delta > max(3 * spread, base * 0.08) or impact >= 300:
            yield f"{i['product']} {base:.2f} → {price:.2f}/{i['unit']} ({delta / base:+.1%}), order impact HKD {impact:+.2f}"


def commit(root, r):
    history = [old for old in records(root) if old["id"] != r["id"]]
    r["issues"] = validate(r)
    r["supplier"] = supplier(r.get("vendor"))

    def number(row):
        return "".join(str(row.get("invoice_no") or "").upper().split())

    current = number(r)
    for old in history:
        previous = number(old)
        if not current or not previous or old["supplier"] != r["supplier"]:
            continue
        if current == previous:
            r["issues"].append("possible duplicate invoice")
            break
        # Missing alphabetic prefix is a review hint only. Never merge records.
        short, long = sorted((current, previous), key=len)
        if (
            short.isdigit()
            and len(short) >= 5
            and re.fullmatch("[A-Z]+" + short, long)
            and all(
                r.get(k) and r[k] == old.get(k)
                for k in ("supplier", "date", "total", "currency")
            )
        ):
            r["issues"].append("possible duplicate invoice · check number prefix")
            break
    for i in r.get("items") or []:
        i["product"] = item_key(r["supplier"], i.get("item_name") or "")
    r["alerts"] = list(alerts(r, history)) if not r["issues"] else []
    r["updated"] = datetime.now().isoformat()
    preserve(
        root / "reviews" / r["id"] / f"{r['version']:08}.json",
        json.dumps(r, ensure_ascii=False, allow_nan=False).encode(),
    )
    return r


def receive(root, raw, owner, brand, retry=False):
    from intake.extraction import extract_invoice, finalize_extraction

    digest = sha256(raw).hexdigest()
    key = digest[:16]
    ext = (
        ".pdf"
        if raw.startswith(b"%PDF-")
        else ".png"
        if raw.startswith(b"\x89PNG")
        else ".jpg"
    )
    path = root / "originals" / (digest + ext)
    preserve(path, raw)
    old = next((r for r in records(root) if r["id"] == key), None)
    if old:
        if owner != old["owner"] or brand != old["brand"]:
            raise PermissionError("Already received")
        if not retry:
            return old
        if not old["issues"]:
            raise ValueError("Already validated")
    d = finalize_extraction(extract_invoice(raw, brand), datetime.now())
    fields = (
        "date",
        "invoice_no",
        "vendor",
        "total",
        "tax",
        "currency",
        "category",
        "sub_category",
        "confidence",
        "notes",
        "items",
        "_raw_response",
    )
    r = {k: d.get(k) for k in fields}
    r.update(
        id=key,
        owner=owner,
        brand=brand,
        file=path.name,
        version=old["version"] + 1 if old else 1,
    )
    return commit(root, r)


def correct(root, r, actor, field, value):
    if actor != r["owner"]:
        raise PermissionError()
    if (
        field not in ("vendor", "invoice_no", "date", "total")
        or not 0 < len(value.strip()) <= 100
    ):
        raise ValueError()
    if field == "total":
        n = Decimal(value.replace(",", ""))
        if not n.is_finite() or not 0 < n < 100000000 or n.as_tuple().exponent < -2:
            raise ValueError()
        value = float(n)
    elif field == "date":
        value = date.fromisoformat(value).isoformat()
    return commit(
        root, dict(r, **{field: value}, version=r["version"] + 1, edited=field)
    )
