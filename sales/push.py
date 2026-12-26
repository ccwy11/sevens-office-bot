"""Push your morning fixes to Neon.

Route A — edit the CSV:
    open data\\daily_sales.csv, type the number in `sales`, set `status` to
    `manual`, save (keep the date as YYYY-MM-DD!), then:
        python push.py            (or double-click push.bat)

Route B — one command, no Excel (safer):
    python push.py --set 2026-12-12 keeta "Meat Devil" 4321.50 --orders 42
    python push.py --set 2026-12-12 panda "When Egg Meets Patty" 1845

    python push.py --dry      # show what would be pushed, push nothing
"""
import argparse
import re
from datetime import datetime

from bot import config, ledger, neon


def brand_by_name(portal, name):
    pool = config.KEETA_ACCOUNTS if portal == "keeta" else config.PANDA_OUTLETS
    n = name.strip().lower()
    for b in pool:
        if n in (b["brand"].lower(), b.get("outlet", "").lower(), str(b["brand_id"])):
            return b
    names = ", ".join(f"\"{b['brand']}\"" for b in pool)
    raise SystemExit(f"Unknown brand '{name}' for {portal}. Use one of: {names} (or the brand id)")


def set_manual(d, portal, brand, amount, orders):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
        raise SystemExit("DATE must be YYYY-MM-DD, e.g. 2026-12-12")
    portal = {"panda": "foodpanda"}.get(portal.lower(), portal.lower())
    if portal not in ("keeta", "foodpanda"):
        raise SystemExit("PORTAL must be keeta or panda")
    b = brand_by_name(portal, brand)
    row = {"date": d, "portal": portal, "brand": b["brand"], "brand_id": b["brand_id"],
           "outlet": b.get("outlet", b["brand"]), "sales": f"{float(amount):.2f}",
           "orders": str(orders) if orders is not None else "", "currency": "HKD",
           "status": "manual", "read_at": f"{datetime.now():%Y-%m-%d %H:%M}",
           "screenshot": "", "note": f"metric={config.METRIC_NOTE}; entered by hand"}
    rows = ledger.load()
    rows = [r for r in rows if ledger.key(r) != ledger.key({**row, "brand_id": str(b["brand_id"])})]
    rows.append({c: str(row.get(c, "")) for c in ledger.COLS})
    ledger.save(rows)
    print(f"CSV: {d} {portal} {b['brand']} = {amount} (manual)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", nargs=4, metavar=("DATE", "PORTAL", "BRAND", "AMOUNT"))
    ap.add_argument("--orders", type=int)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    if a.set:
        set_manual(*a.set, a.orders)

    rows = [r for r in ledger.load() if ledger.needs_push(r)]
    bad = [r for r in rows if ledger.bad_date(r)]
    rows = [r for r in rows if not ledger.bad_date(r)]
    for r in bad:
        print(f"SKIPPED (date '{r['date']}' is not YYYY-MM-DD — Excel changed it?): "
              f"{r['portal']} {r['brand']} {r['sales']}. Fix the date in the CSV.")
    if not rows:
        print("Nothing to push.")
        return
    for r in rows:
        print(f"{'would push' if a.dry else 'pushing'}: {r['date']} {r['portal']} {r['brand']} "
              f"{r['sales']} [{r['status']} -> {ledger.PUSH_STATUS[r['status']]}]")
    if a.dry:
        return
    results = neon.push(rows)
    ledger.mark_pushed({ledger.key(r) for r, res in results if not res.startswith("error")})
    for r, res in results:
        print(f"  {r['date']} {r['portal']} {r['brand']}: {res}")


if __name__ == "__main__":
    main()
