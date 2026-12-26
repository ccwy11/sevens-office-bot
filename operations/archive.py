"""Immutable, content-addressed receipt inventory. No delete or move operations."""

import hashlib
import json
from collections import Counter
from pathlib import Path
from datetime import datetime


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def preserve(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as f:
            f.write(data)
    except FileExistsError:
        pass
    if digest(path) != hashlib.sha256(data).hexdigest():
        raise ValueError(f"File conflict at {path}")


def archive(source, destination):
    source, destination = source.resolve(), destination.resolve()
    if destination.is_relative_to(source) or not source.is_dir():
        raise ValueError("Expected separate, existing source directory")
    rows, names = [], {}
    for folder in ("receipts", "storage", "scanner_inbox", "debug_receipts"):
        for p in sorted((source / folder).rglob("*")):
            if (
                not p.is_file()
                or p.is_symlink()
                or not p.resolve().is_relative_to(source)
            ):
                continue
            data = p.read_bytes()
            key = hashlib.sha256(data).hexdigest()
            ext = next(
                (
                    e
                    for sig, e in [
                        (b"%PDF-", ".pdf"),
                        (b"\xff\xd8", ".jpg"),
                        (b"\x89PNG", ".png"),
                        (b"RIFF", ".webp"),
                    ]
                    if data.startswith(sig)
                ),
                ".bin",
            )
            target = destination / "objects" / key[:2] / (key + ext)
            preserve(target, data)
            if digest(p) != key:
                raise RuntimeError(f"Source changed during copy: {p.name}")
            names.setdefault(p.name.casefold(), set()).add(key)
            rows.append(
                dict(
                    source=p.relative_to(source).as_posix(),
                    sha256=key,
                    object=target.relative_to(destination).as_posix(),
                    size=len(data),
                )
            )
    report = dict(
        files=len(rows),
        unique=len({r["sha256"] for r in rows}),
        conflicts=sum(len(x) > 1 for x in names.values()),
        types=dict(Counter(Path(r["object"]).suffix for r in rows)),
    )
    if not rows:
        raise ValueError("No source files")
    manifest = destination / (
        "manifest-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".json"
    )
    preserve(manifest, json.dumps(dict(report=report, files=rows), indent=2).encode())
    print(report)
    return report


if __name__ == "__main__":
    import sys

    archive(Path(sys.argv[1]), Path(sys.argv[2]))


def publish(manifest, root, dashboard):
    """Restore exact source names, only for unambiguous photos. Leave archive immutable."""
    rows = json.loads(manifest.read_bytes())
    if rows["report"]["conflicts"]:
        raise ValueError("Resolve conflicting names first")
    for row in rows["files"]:
        name = Path(row["source"]).name
        if Path(name).suffix.lower() not in (".png", ".jpg", ".jpeg", ".pdf"):
            continue
        data = (manifest.parent / row["object"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise ValueError("Archive checksum mismatch")
        preserve(root / "legacy" / name, data)
    (root / "originals").mkdir(parents=True, exist_ok=True)
    paths = [root / "legacy", root / "originals"]
    preserve(
        dashboard / "receipt_roots.txt",
        "".join(str(p.resolve()) + "\n" for p in paths).encode(),
    )
    print("Verified historical filenames:", len(list(paths[0].iterdir())))


def connect_dashboard():
    from operations.setup_office import DATA, BASE

    publish(
        max((DATA / "migration/office_original").glob("manifest*.json")),
        DATA / "receipts",
        BASE / "2.sevens_26v2/sevens_pnl/data",
    )
