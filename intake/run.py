"""Receipt intake — everything that must stay ON all day on the office PC:
Telegram receipt bots + scanner folder watcher + dashboard jobs.

    python run.py          (normally via windows\\start_intake.bat)

No dashboard here any more: it runs on the Mac (sevens-pnl).
"""

import asyncio
import os
import sys
import threading
from pathlib import Path

sys.path.insert(1, str(Path(__file__).resolve().parents[1]))
os.chdir(Path(__file__).resolve().parent)

import config  # noqa: E402,F401  (loads the .env before anything else)
from database import check_db  # noqa: E402


def start_scanner():
    try:
        from scanner import run_scanner_watcher

        run_scanner_watcher()
    except Exception as e:
        print(f"[Scanner] Could not start: {e}")


def start_jobs():
    from jobs import run_jobs_forever

    run_jobs_forever()


async def main():
    try:
        n = check_db()
        print(f"Neon OK ({n} brands).")
    except Exception as e:
        print(f"Cannot reach Neon with INTAKE_DATABASE_URL: {e}")
        sys.exit(1)

    threading.Thread(target=start_scanner, daemon=True).start()
    threading.Thread(target=start_jobs, daemon=True).start()

    from bot import run_bots

    await run_bots()


if __name__ == "__main__":
    if os.getenv("OFFICE_MODE") != "production" or not config.DATABASE_URL:
        raise SystemExit(
            "Production intake disabled. Use office.py assistant for testing."
        )
    from operations.jobs import lock

    with lock("production-intake"):
        asyncio.run(main())
