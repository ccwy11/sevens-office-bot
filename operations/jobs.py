"""One lock per shared resource, with automatic release on process exit."""

import os
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from office import DATA, ROOT

TEST = os.environ.get("OFFICE_MODE", "test") == "test"
RECEIPTS = DATA / ("test_receipts" if TEST else "receipts")


@contextmanager
def lock(name):
    folder = DATA / "locks"
    folder.mkdir(exist_ok=True, parents=True)
    with (folder / (name + ".lock")).open("a+b") as f:
        f.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def scan():
    from operations.receipts import receive

    count = 0
    for brand in ("sevens", "kuro_kare", "unassigned"):
        folder = RECEIPTS / "scanner_inbox" / brand
        folder.mkdir(parents=True, exist_ok=True)
        for p in folder.iterdir():
            if p.is_symlink() or p.suffix.lower() not in (
                ".pdf",
                ".png",
                ".jpg",
                ".jpeg",
            ):
                continue
            before = p.stat()
            if time.time() - before.st_mtime < 10:
                continue
            raw = p.read_bytes()
            if p.stat().st_mtime_ns != before.st_mtime_ns:
                continue
            try:
                receive(RECEIPTS, raw, 0, brand)
                count += 1
            except PermissionError:
                print("Previously recorded by another source")
    print("Scanner files checked:", count)


def execute(job):
    with lock("portal" if job in ("sales", "monthly") else job):
        if job in ("sales", "monthly"):
            from sales.bot.resources import check_memory

            check_memory()
        if job == "scan":
            scan()
        elif job == "sales":
            cmd = [sys.executable, str(ROOT / "sales/run_night.py")]
            if TEST:
                cmd.extend(["--once", "--no-push"])
            subprocess.run(cmd, check=True, timeout=900 if TEST else 10800)
            from sales.bot.ledger import load, needs_push

            rows = [r for r in load() if r["date"] == date.today().isoformat()]
            if not TEST and any(needs_push(r) for r in rows):
                raise RuntimeError("Sales posting incomplete")
            if len(rows) != 4 or any(r["status"] not in ("ok", "manual") for r in rows):
                raise RuntimeError("Some portal readings are missing or unconfirmed")
        elif job == "monthly":
            from invoices.monthly import reconcile

            last = date.today().replace(day=1) - timedelta(days=1)
            month = last.strftime("%Y-%m")
            out = (
                DATA
                / ("test_statements" if TEST else "statements")
                / last.strftime("%Y/%m")
                / "platforms"
            )
            if (out / "complete.txt").exists():
                print("Month already reconciled", month)
                return
            run = out / datetime.now().strftime("%Y%m%d-%H%M%S")
            if not reconcile(run, month, True):
                raise RuntimeError("Statements incomplete, review checks")
            (out / "complete.txt").write_text(run.name)
        else:
            raise ValueError("Unknown job")
