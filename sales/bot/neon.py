"""Neon writer: public.daily_sales (+ ingestion_log). Only these two tables.

Upsert key = uq_daily_sales_period_v2 (brand_id, portal, report_start,
report_end, granularity) — the period, not the file hash.
file_hash is a fixed id per day ('v3:keeta:223:2026-12-12'), so it can never
clash with rows written by other importers.
An existing 'ok' row is never downgraded to 'pending'.
"""

import json

import psycopg2

from . import config
from .ledger import PUSH_STATUS

UPSERT = """
INSERT INTO daily_sales (brand_id, portal, report_start, report_end, granularity,
                         total_net_sales, total_transactions, source_file,
                         file_hash, raw_json, status)
VALUES (%(brand_id)s, %(portal)s, %(d)s, %(d)s, 'daily',
        %(sales)s, %(orders)s, %(source_file)s, %(file_hash)s, %(raw_json)s, %(status)s)
ON CONFLICT (brand_id, portal, report_start, report_end, granularity) DO UPDATE SET
    total_net_sales    = EXCLUDED.total_net_sales,
    total_transactions = EXCLUDED.total_transactions,
    source_file        = EXCLUDED.source_file,
    file_hash          = EXCLUDED.file_hash,
    raw_json           = EXCLUDED.raw_json,
    status             = EXCLUDED.status
WHERE daily_sales.status IS DISTINCT FROM 'ok' OR EXCLUDED.status = 'ok'
RETURNING id, (xmax = 0) AS inserted
"""


def connect():
    url = config.db_url()
    if not url:
        raise RuntimeError("SALES_DATABASE_URL is empty in .env")
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    if config.env("OFFICE_MODE") != "production":
        raise RuntimeError("Sales database writes disabled outside production")
    conn = psycopg2.connect(url, connect_timeout=20)
    if conn.info.user != "office_sales":
        conn.close()
        raise RuntimeError("Expected limited office_sales login")
    return conn


def _params(r):
    portal = r["portal"]
    return {
        "brand_id": int(r["brand_id"]),
        "portal": portal,
        "d": r["date"],
        "sales": r["sales"],
        "orders": int(r["orders"]) if r["orders"] else None,
        "source_file": f"{config.SOURCE_TAG}/{r['screenshot'] or 'manual'}",
        "file_hash": f"v3:{portal}:{r['brand_id']}:{r['date']}",
        "status": PUSH_STATUS[r["status"]],
        "raw_json": json.dumps(
            {
                "source": config.SOURCE_TAG,
                "metric": "keeta_est_earnings"
                if portal == "keeta"
                else "panda_revenue",
                "metric_note": config.METRIC_NOTE,
                "ledger_status": r["status"],
                "outlet": r["outlet"],
                "read_at": r["read_at"],
                "screenshot": r["screenshot"],
                "note": r["note"],
                "currency": r["currency"] or "HKD",
            },
            ensure_ascii=False,
        ),
    }


def push(rows):
    """Push ledger rows in ONE transaction per row. Returns list of
    (row, result) where result is 'inserted' | 'updated' | 'kept_ok' | 'error: ...'."""
    out = []
    conn = connect()
    try:
        for r in rows:
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(UPSERT, _params(r))
                        got = cur.fetchone()
                        res = (
                            ("inserted" if got[1] else "updated") if got else "kept_ok"
                        )
                        cur.execute(
                            "INSERT INTO ingestion_log (source, status, detail) VALUES (%s,%s,%s)",
                            (
                                config.SOURCE_TAG,
                                "ok",
                                f"{res} {r['portal']} brand={r['brand_id']} {r['date']} "
                                f"sales={r['sales']} ledger={r['status']}"
                                + (f" id={got[0]}" if got else ""),
                            ),
                        )
                out.append((r, res))
            except Exception as e:
                out.append((r, f"error: {type(e).__name__}: {str(e)[:150]}"))
                try:
                    with conn:
                        with conn.cursor() as cur:
                            cur.execute(
                                "INSERT INTO ingestion_log (source, status, detail) VALUES (%s,%s,%s)",
                                (
                                    config.SOURCE_TAG,
                                    "error",
                                    f"{r['portal']} brand={r['brand_id']} {r['date']}: {e}",
                                ),
                            )
                except Exception:
                    pass
    finally:
        conn.close()
    return out


def check():
    """Read-only health check. Returns list of (ok, message)."""
    res = []
    conn = connect()
    try:
        with conn.cursor() as cur:
            res.append((True, "connected to Neon"))
            ids = [a["brand_id"] for a in config.KEETA_ACCOUNTS]
            cur.execute("SELECT id, code, name FROM brands WHERE id = ANY(%s)", (ids,))
            found = {row[0]: row for row in cur.fetchall()}
            for i in ids:
                res.append((i in found, f"brand {i}: {found.get(i, 'MISSING')}"))
            cur.execute(
                "SELECT indexdef FROM pg_indexes WHERE indexname = 'uq_daily_sales_period_v2'"
            )
            row = cur.fetchone()
            res.append(
                (
                    bool(row) and "UNIQUE" in row[0].upper(),
                    "unique key uq_daily_sales_period_v2 "
                    + ("present" if row else "MISSING"),
                )
            )
            cur.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'ingestion_log'"
            )
            cols = {c[0] for c in cur.fetchall()}
            res.append(
                (
                    {"source", "status", "detail"} <= cols,
                    f"ingestion_log columns: {sorted(cols) or 'TABLE MISSING'}",
                )
            )
            cur.execute(
                "SELECT count(*) FROM daily_sales WHERE raw_json->>'source' = %s",
                (config.SOURCE_TAG,),
            )
            res.append((True, f"rows already written by v3: {cur.fetchone()[0]}"))
    finally:
        conn.close()
    return res
