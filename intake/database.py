import os
import json
import psycopg2
from psycopg2.extras import RealDictCursor, Json
from contextlib import contextmanager, nullcontext

if __package__:
    from .config import DATABASE_URL
else:
    from config import DATABASE_URL

# This bot never creates or changes tables: that is done only by sevens-pnl
# (migrations/ + tools/migrate.py). Its Neon login is not allowed to anyway.


@contextmanager
def get_conn():
    if not DATABASE_URL or os.getenv("OFFICE_MODE") != "production":
        raise RuntimeError("Production intake is disabled")
    conn = psycopg2.connect(DATABASE_URL, connect_timeout=15)
    if conn.info.user != "office_intake":
        conn.close()
        raise RuntimeError("Expected limited office_intake login")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def log_ingestion(source: str, status: str, detail: str = ""):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ingestion_log (source, status, detail) VALUES (%s, %s, %s)",
                (source, status, detail),
            )


def check_db():
    """Start-up check: can we reach Neon with this login? Raises if not."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM brands")
            return cur.fetchone()[0]


def list_brands():
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT code, name FROM brands ORDER BY id")
            return cur.fetchall()


def _norm_invoice_no(no) -> str:
    return "".join(str(no or "").split()).upper()


def find_duplicate(cur, invoice_no, total, exclude_id=None):
    """Return the id of an existing live invoice with the same invoice no + total
    (any brand — the same receipt is sometimes sent to two bots), else None."""
    no = _norm_invoice_no(invoice_no)
    if not no or total is None:
        return None
    cur.execute(
        """
        SELECT id FROM invoices
        WHERE UPPER(REGEXP_REPLACE(COALESCE(invoice_no, ''), '\\s', '', 'g')) = %s
          AND total = %s
          AND status NOT IN ('rejected', 'duplicate')
          AND (%s IS NULL OR id <> %s)
        ORDER BY id LIMIT 1
    """,
        (no, total, exclude_id, exclude_id),
    )
    row = cur.fetchone()
    return row[0] if row else None


def save_invoice(data: dict, connection=None) -> int:
    """Insert an invoice + items. If it duplicates a live invoice, it is still
    saved (nothing is lost) but with status 'duplicate', and data['duplicate_of']
    is set so the caller can tell the user."""
    with nullcontext(connection) if connection is not None else get_conn() as conn:
        with conn.cursor() as cur:
            dup_of = find_duplicate(cur, data.get("invoice_no"), data.get("total"))
            if dup_of:
                data["duplicate_of"] = dup_of
                data["status"] = "duplicate"
                data["notes"] = (
                    f"[duplicate of #{dup_of}] {data.get('notes') or ''}".strip()
                )
            cur.execute(
                """
                INSERT INTO invoices (
                    brand_id, input_channel, date, invoice_no, vendor, total,
                    tax, currency, category, sub_category, confidence,
                    prompt_version, raw_json, drive_file_id, source_file, notes, status
                ) VALUES (
                    COALESCE(
                        (SELECT id FROM brands WHERE code = %s),
                        (SELECT id FROM brands WHERE code = 'unassigned')
                    ),
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                ) RETURNING id
            """,
                (
                    data.get("brand", "unassigned"),
                    data.get("input_channel", ""),
                    data.get("date"),
                    data.get("invoice_no"),
                    data.get("vendor"),
                    data.get("total"),
                    data.get("tax"),
                    data.get("currency", "HKD"),
                    data.get("category"),
                    data.get("sub_category"),
                    data.get("confidence"),
                    data.get("prompt_version", "v1"),
                    Json(data.get("raw_json")) if data.get("raw_json") else None,
                    data.get("drive_file_id"),
                    data.get("source_file"),
                    data.get("notes", ""),
                    data.get("status", "pending"),
                ),
            )
            invoice_id = cur.fetchone()[0]
            for item in data.get("items", []):
                cur.execute(
                    """
                    INSERT INTO invoice_items (
                        invoice_id, item_name, qty, unit_price, amount, sub_category
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                """,
                    (
                        invoice_id,
                        item.get("item_name"),
                        item.get("qty"),
                        item.get("unit_price"),
                        item.get("amount"),
                        item.get("sub_category"),
                    ),
                )
            return invoice_id


def get_invoice(invoice_id: int):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT i.*, b.code AS brand_code, b.name AS brand_name
                FROM invoices i
                JOIN brands b ON b.id = i.brand_id
                WHERE i.id = %s
            """,
                (invoice_id,),
            )
            return cur.fetchone()


def update_invoice_status(invoice_id: int, status: str):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE invoices SET status = %s, updated_at = NOW() WHERE id = %s
            """,
                (status, invoice_id),
            )


def list_invoices(
    brand: str = None, status: str = None, statuses: list = None, limit: int = 100
):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            where = []
            params = []
            if brand:
                where.append("b.code = %s")
                params.append(brand)
            if statuses:
                where.append("i.status = ANY(%s)")
                params.append(statuses)
            elif status:
                where.append("i.status = %s")
                params.append(status)
            sql = """
                SELECT i.*, b.code as brand_code, b.name as brand_name
                FROM invoices i
                JOIN brands b ON i.brand_id = b.id
            """
            if where:
                sql += " WHERE " + " AND ".join(where)
            sql += " ORDER BY i.created_at DESC LIMIT %s"
            params.append(limit)
            cur.execute(sql, params)
            return cur.fetchall()


def update_invoice_fields(invoice_id: int, fields: dict):
    """Edit invoice fields. fields = {'vendor': 'New Name', 'total': 123.45, ...}"""
    allowed = {
        "date",
        "vendor",
        "total",
        "tax",
        "currency",
        "category",
        "sub_category",
        "notes",
        "status",
        "invoice_no",
        "confidence",
    }
    to_update = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not to_update:
        return
    with get_conn() as conn:
        with conn.cursor() as cur:
            set_clause = ", ".join(f"{k} = %s" for k in to_update)
            values = list(to_update.values()) + [invoice_id]
            cur.execute(
                f"UPDATE invoices SET {set_clause}, updated_at = NOW() WHERE id = %s",
                values,
            )


def enqueue_job(job_type: str, payload: dict) -> int:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO jobs (job_type, payload) VALUES (%s, %s) RETURNING id
            """,
                (job_type, json.dumps(payload)),
            )
            return cur.fetchone()[0]


def mark_if_duplicate(invoice_id: int):
    """After an invoice's fields change (retry / edit), re-check it against
    others. Marks it 'duplicate' and returns the original's id, else None."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT invoice_no, total FROM invoices WHERE id = %s", (invoice_id,)
            )
            row = cur.fetchone()
            if not row:
                return None
            dup_of = find_duplicate(cur, row[0], row[1], exclude_id=invoice_id)
            if dup_of and dup_of < invoice_id:  # the earlier one is the original
                cur.execute(
                    """
                    UPDATE invoices SET status = 'duplicate', updated_at = NOW(),
                           notes = '[duplicate of #' || %s || '] ' || COALESCE(notes, '')
                    WHERE id = %s
                """,
                    (dup_of, invoice_id),
                )
                return dup_of
            return None


# ---- jobs asked for by the dashboard (sevens-pnl) ----


def claim_job(job_type: str):
    """Take the oldest pending job of this type (marks it running). Returns dict or None."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                UPDATE jobs SET status = 'running'
                WHERE id = (SELECT id FROM jobs WHERE job_type = %s AND status = 'pending'
                            ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED)
                RETURNING id, payload
            """,
                (job_type,),
            )
            return cur.fetchone()


def finish_job(job_id: int, result: dict = None, error: str = None):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE jobs SET status = %s, result = %s, error = %s, completed_at = NOW()
                WHERE id = %s
            """,
                (
                    "failed" if error else "done",
                    Json(result) if result is not None else None,
                    error,
                    job_id,
                ),
            )


def persist_review(r):
    """Idempotent per original. Never overwrite external reviews or historical invoices."""
    status = "needs_review" if r["issues"] or r["brand"] == "unassigned" else "approved"
    meta = {
        "source": "office-v4",
        "sender": r["owner"],
        "version": r["version"],
        "parsed": r,
    }
    notes = " · ".join(
        r["issues"] + [r.get("notes") or ""] + r.get("alerts", [])
    ).strip(" ·")
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (r["file"],))
        cur.execute(
            """SELECT i.id,i.status,i.raw_json,b.code,i.updated_at,i.created_at
                         FROM invoices i JOIN brands b ON b.id=i.brand_id
                        WHERE source_file=%s FOR UPDATE OF i""",
            (r["file"],),
        )
        matches = cur.fetchall()
        if not matches:
            cur.execute("SELECT id FROM brands WHERE code=%s", (r["brand"],))
            if cur.fetchone() is None:
                raise ValueError("Unknown brand")
            payload = dict(
                r,
                source_file=r["file"],
                raw_json=meta,
                notes=notes,
                status=status,
                prompt_version="office-v4",
                input_channel="scanner_batch"
                if r["owner"] == 0
                else r["brand"] + "_bot",
                items=r.get("items") or [],
            )
            iid = save_invoice(payload, connection=conn)
            return iid, "duplicate" if payload.get("duplicate_of") else status
        iid, previous, old, brand, updated, created = matches[0]
        if (
            len(matches) != 1
            or not isinstance(old, dict)
            or old.get("source") != "office-v4"
            or brand != r["brand"]
            or old.get("sender") != r["owner"]
        ):
            raise PermissionError()
        if old["version"] == r["version"]:
            return iid, previous
        if (
            previous not in ("approved", "needs_review")
            or old["version"] != r["version"] - 1
            or not r.get("edited")
            or old["parsed"]["items"] != r["items"]
        ):
            raise PermissionError()
        for field in ("date", "vendor", "invoice_no", "total"):
            value = r.get(field)
            if field != r["edited"] and value != old["parsed"].get(field):
                raise PermissionError()
        if find_duplicate(cur, r.get("invoice_no"), r.get("total"), iid):
            status = "duplicate"
        cur.execute(
            """UPDATE invoices SET date=%s,vendor=%s,invoice_no=%s,total=%s,notes=%s,
                       status=%s,raw_json=%s,updated_at=NOW()
                       WHERE id=%s AND vendor IS NOT DISTINCT FROM %s
                       AND date IS NOT DISTINCT FROM %s::date AND total IS NOT DISTINCT FROM %s
                       AND invoice_no IS NOT DISTINCT FROM %s""",
            (
                r["date"],
                r["vendor"],
                r["invoice_no"],
                r["total"],
                notes,
                status,
                Json(meta),
                iid,
                old["parsed"]["vendor"],
                old["parsed"]["date"],
                old["parsed"]["total"],
                old["parsed"]["invoice_no"],
            ),
        )
        if cur.rowcount != 1:
            raise PermissionError()
        return iid, status
