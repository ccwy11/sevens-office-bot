"""21:00 job: Foodpanda + Keeta TODAY -> data/daily_sales.csv -> Neon -> Telegram.

    python run_night.py               # the scheduled run
    python run_night.py --no-push     # test: CSV only, nothing to Neon
    python run_night.py --headed      # show Keeta's browser too (Foodpanda is always visible)
    python run_night.py --once        # test: one Keeta read now, no waiting for close
    python run_night.py --only keeta  # or --only panda

!!! Keeta "Est. earnings" is treated as = Foodpanda "Revenue" (daily estimate). !!!
"""
import argparse
import traceback
from datetime import datetime

from bot import config, keeta, ledger, neon, notify, panda
from bot.common import log, prune_feeds

ICON = {"ok": "✅", "manual": "✍️", "partial": "⚠️", "needs_check": "⚠️",
        "failed": "❌", "login_needed": "🔒"}


def push_pending():
    rows = [r for r in ledger.load() if ledger.needs_push(r)]
    bad = [r for r in rows if ledger.bad_date(r)]
    rows = [r for r in rows if not ledger.bad_date(r)]
    if config.env("OFFICE_MODE") == "production":
        first = config.env("LIVE_FROM")
        if not first:
            raise RuntimeError("Missing launch date")
        rows = [r for r in rows if first <= r["date"] <= datetime.now().date().isoformat()
                and r["status"] in ledger.GOOD and r["sales"] not in ("", None)]
    if not rows:
        return [], bad
    results = neon.push(rows)
    ledger.mark_pushed({ledger.key(r) for r, res in results if not res.startswith("error")})
    return results, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-push", action="store_true")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--only", choices=["keeta", "panda"])
    ap.add_argument("--force", action="store_true", help="allow a run between 00:00 and 06:00")
    args = ap.parse_args()

    print("\n  NOTE: Keeta 'Est. earnings' is treated as = Foodpanda 'Revenue' (daily estimate).\n")
    if datetime.now().hour < 6 and not args.force:
        log("It is after midnight: both portals already show the NEW day (0 sales). "
            "Not running. Use --force to override.")
        return
    prune_feeds()
    kept = []

    def on_result(row):
        k, why = ledger.upsert(row)
        log(f"ledger {row['portal']} {row['brand']}: {row['status']} {row['sales'] or '-'} ({why})")
        kept.append(k)

    if args.only in (None, "panda"):
        panda.collect(headed=args.headed, on_result=on_result)
    if args.only in (None, "keeta"):
        keeta.collect(headed=args.headed, once=args.once, on_result=on_result)

    push_lines = []
    if args.no_push or config.env("OFFICE_MODE") == "test":
        push_lines.append("Neon: skipped (--no-push)")
    else:
        try:
            results, bad = push_pending()
            n_ok = sum(1 for _, r in results if not r.startswith("error"))
            push_lines.append(f"Neon: {n_ok}/{len(results)} pushed" if results
                              else "Neon: nothing new to push")
            for r, res in results:
                if res.startswith("error") or res == "kept_ok":
                    push_lines.append(f"  {r['date']} {r['portal']} {r['brand']}: {res}")
            for r in bad:
                push_lines.append(f"  NOT pushed, date not YYYY-MM-DD: '{r['date']}' {r['portal']} {r['brand']}")
        except Exception as e:
            push_lines.append(f"Neon: PUSH FAILED — {type(e).__name__}: {str(e)[:200]}")

    lines = [f"Sales {datetime.now():%Y-%m-%d} (read {datetime.now():%H:%M})"]
    for r in kept:
        sales = f"{float(r['sales']):,.2f}" if r["sales"] else "-"
        orders = f" ({r['orders']} orders)" if r["orders"] else ""
        portal = "Panda" if r["portal"] == "foodpanda" else "Keeta"
        lines.append(f"{ICON.get(r['status'], '?')} {portal} · {r['brand']}: {sales}{orders}"
                     + ("" if r["status"] in ("ok", "manual") else f" [{r['status']}]"))
    lines += push_lines
    problems = [r for r in kept if r["status"] not in ("ok", "manual")]
    if problems:
        lines.append("")
        lines.append("To fix: put the number in data\\daily_sales.csv (status=manual) then push.bat,")
        lines.append("or: python push.py --set DATE PORTAL \"BRAND\" AMOUNT")
        for r in problems:
            lines.append(f"• {r['portal']} {r['brand']}: {r['note'][-160:]}")
    lines.append("Metric: Keeta Est. earnings = Panda Revenue (estimate)")
    text = "\n".join(lines)
    print("\n" + text)
    photos = [config.SHOTS / r["screenshot"] for r in problems if r["screenshot"]]
    notify.telegram(text, photos=photos[:4])


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        tb = traceback.format_exc()
        log(tb)
        notify.telegram(f"❌ Sales bot v3 CRASHED: {type(e).__name__}: {str(e)[:300]}\n"
                        f"See logs\\night.log on the PC.")
        raise
