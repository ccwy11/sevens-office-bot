"""Production scanner. Wait for stable files, retain source, resume after restart."""

import time
import os
from pathlib import Path
from bot import submit
from operations.archive import digest, preserve
from operations.jobs import RECEIPTS

SCANNER_FOLDER = Path(
    os.environ.get("SCANNER_FOLDER") or RECEIPTS.parent / "scanner_inbox"
)


def process_file(filepath, brand):
    p = Path(filepath)
    stat = p.stat()
    if (
        p.is_symlink()
        or p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".pdf")
        or time.time() - stat.st_mtime < 10
    ):
        return
    key = digest(p)
    marker = SCANNER_FOLDER / "indexed" / brand / key
    if marker.exists():
        return
    raw = p.read_bytes()
    if p.stat().st_mtime_ns != stat.st_mtime_ns or not raw.startswith(
        (b"%PDF-", b"\xff\xd8", b"\x89PNG")
    ):
        return
    _, (iid, status) = submit(raw, 0, brand)
    preserve(marker, f"{iid} {status}".encode())


def run_scanner_watcher():
    while True:
        for brand in ("sevens", "kuro_kare", "unassigned"):
            folder = SCANNER_FOLDER / brand
            folder.mkdir(exist_ok=True, parents=True)
            for p in folder.iterdir():
                try:
                    if p.is_file():
                        process_file(p, brand)
                except Exception as exc:
                    print("Scanner needs attention:", brand, type(exc).__name__)
        time.sleep(30)
