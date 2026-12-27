"""Insert verified daily Eats365 summaries. Preserve legacy rows and flag any differences."""

from decimal import Decimal
from psycopg2.extras import Json


def post(cur, report):
    r = report
    if (
        not r["daily"]
        or r["start"] != r["end"]
        or r["brand"] not in ("sevens", "kuro_kare")
        or r["status"] != "ok"
        or abs(Decimal(str(r["difference"]))) > Decimal("0.01")
    ):
        return "review"
    cur.execute("SELECT id FROM brands WHERE code=%s", (r["brand"],))
    (brand,) = cur.fetchone()
    cur.execute(
        "SELECT pg_advisory_xact_lock(hashtext(%s))",
        ("eats365:" + r["brand"] + r["start"],),
    )
    cur.execute(
        """SELECT total_net_sales,file_hash FROM daily_sales
        WHERE brand_id=%s AND COALESCE(portal,'eats365')='eats365'
          AND granularity='daily' AND report_start=%s AND report_end=%s""",
        (brand, r["start"], r["end"]),
    )
    existing = cur.fetchall()
    if existing:
        if len(existing) == 1 and existing[0][0] == Decimal(str(r["total"])):
            return (
                "unchanged"
                if existing[0][1] == r["sha256"]
                else "existing period, compare source"
            )
        return "review"
    cur.execute(
        """INSERT INTO daily_sales
        (brand_id,portal,report_start,report_end,granularity,total_net_sales,total_transactions,
         return_transactions,dinein_customers,source_file,file_hash,raw_json,status)
        VALUES (%s,'eats365',%s,%s,'daily',%s,%s,%s,%s,%s,%s,%s,'ok')
        ON CONFLICT DO NOTHING RETURNING id""",
        (
            brand,
            r["start"],
            r["end"],
            r["total"],
            r["transactions"],
            r["balance"].get("Return Transaction"),
            r["balance"].get("No. of Customers (Dine-in)"),
            r["source"],
            r["sha256"],
            Json(r),
        ),
    )
    return "inserted" if cur.fetchone() else "review"


def sync(root):
    from sales.bot.neon import connect
    from operations.eats import daily
    from datetime import date, timedelta

    import os

    first = date.fromisoformat(os.environ["LIVE_FROM"])
    conn = connect()
    try:
        for n in range(5):
            day = str(date.today() - timedelta(days=n))
            if date.fromisoformat(day) < first:
                break
            for r in daily(root, day).values():
                if r.get("start") != day or r.get("end") != day:
                    raise ValueError("Unexpected Eats365 period")
                with conn, conn.cursor() as cur:
                    result = post(cur, r)
                print(day, r["brand"], result)
    finally:
        conn.close()
