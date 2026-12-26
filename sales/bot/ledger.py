"""data/daily_sales.csv — one row per (date, portal, brand_id). The local
source of truth; Neon is fed from it.

Rules (each one prevents a mistake v2 made):
  * Upsert, never append twice for the same key.
  * A `manual` row (your fix) is never overwritten by the bot.
  * A good row (ok/manual) is never downgraded by a later failed re-run.
  * Dates must be YYYY-MM-DD. Excel may silently change them to 11/12/2026;
    such rows are reported and NOT pushed (day/month would be a guess).
"""
import csv
import os
import re
import time
from datetime import datetime

from . import config
from .common import log

COLS = ["date", "portal", "brand", "brand_id", "outlet", "sales", "orders",
        "currency", "status", "read_at", "screenshot", "note",
        "pushed_at", "pushed_sig"]

# status -> Neon status (None = not pushed)
PUSH_STATUS = {"ok": "ok", "manual": "ok", "partial": "pending", "needs_check": "pending"}
GOOD = ("ok", "manual")
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def key(r):
    return (r.get("date", ""), r.get("portal", ""), str(r.get("brand_id", "")))


def load():
    if not config.LEDGER.exists():
        return []
    with open(config.LEDGER, newline="", encoding="utf-8-sig") as fh:
        return [{c: (r.get(c) or "").strip() for c in COLS} for r in csv.DictReader(fh)]


def save(rows):
    """Atomic write; waits up to 2 min if the file is open in Excel."""
    rows = sorted(rows, key=lambda r: (r["date"], r["portal"], r["brand_id"]))
    tmp = config.LEDGER.with_suffix(".csv.tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    for _ in range(24):
        try:
            os.replace(tmp, config.LEDGER)
            return True
        except PermissionError:
            time.sleep(5)
    # still locked: keep the new data next to it, never lose it
    keep = config.DATA / f"daily_sales_UNSAVED_{datetime.now():%Y%m%d_%H%M%S}.csv"
    os.replace(tmp, keep)
    log(f"LEDGER LOCKED (Excel open?) — new data saved to {keep.name}")
    return False


def upsert(new):
    """Merge one bot result into the ledger. Returns (row_kept, reason)."""
    new = {c: str(new.get(c, "") if new.get(c) is not None else "") for c in COLS}
    rows = load()
    for i, old in enumerate(rows):
        if key(old) != key(new):
            continue
        if old["status"] == "manual":
            return old, "kept your manual row"
        if old["status"] in GOOD and new["status"] not in GOOD:
            return old, f"kept earlier {old['status']} row (new read was {new['status']})"
        new["pushed_at"], new["pushed_sig"] = old["pushed_at"], old["pushed_sig"]
        rows[i] = new
        save(rows)
        return new, "updated"
    rows.append(new)
    save(rows)
    return new, "added"


def sig(r):
    return f"{r['status']}|{r['sales']}|{r['orders']}"


def needs_push(r):
    return (r["status"] in PUSH_STATUS and r["sales"] != ""
            and r["pushed_sig"] != sig(r))


def bad_date(r):
    return not ISO.match(r["date"])


def mark_pushed(done_keys):
    rows = load()
    now = f"{datetime.now():%Y-%m-%d %H:%M}"
    for r in rows:
        if key(r) in done_keys:
            r["pushed_at"], r["pushed_sig"] = now, sig(r)
    save(rows)
