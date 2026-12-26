"""Intake health check — writes nothing.   python intake/check.py"""
import os
import sys
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

res = [((config.ROOT / ".env").exists(), f".env at {config.ROOT / '.env'}"),
       (bool(os.getenv("INTAKE_DATABASE_URL")), "INTAKE_DATABASE_URL set"),
       (bool(config.MOONSHOT_KEY), "MOONSHOT_KEY set"),
       (bool(config.BOT_CONFIG), f"BOT_CONFIG: {[b['name'] for b in config.BOT_CONFIG]}")]
try:
    if not config.DATABASE_URL:
        raise RuntimeError("INTAKE_DATABASE_URL is empty in .env")
    from database import get_conn
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT current_user")
        who = cur.fetchone()[0]
        res.append((who == "office_intake", f"Neon login = {who} (should be office_intake)"))
        cur.execute("SELECT count(*) FROM invoices")
        res.append((True, f"can read invoices ({cur.fetchone()[0]} rows)"))
        cur.execute("SELECT has_table_privilege('daily_sales', 'INSERT')")
        res.append((not cur.fetchone()[0], "cannot write daily_sales (limited login works)"))
except Exception as e:
    res.append((False, f"Neon: {type(e).__name__}: {str(e)[:200]}"))
res.append((Path("receipts").exists(), "receipts\\ folder present (copied from the old PC folder)"))

for ok, msg in res:
    print(f"  {'PASS' if ok else 'FAIL'}  {msg}")
bad = sum(1 for ok, _ in res if not ok)
print("\nALL GOOD" if not bad else f"\n{bad} problem(s)")
