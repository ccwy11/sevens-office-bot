"""Verify the curated source file set at each end of an SSH deployment."""

from pathlib import Path
import json
import sys
from zipfile import ZipFile, ZIP_DEFLATED

from hashlib import sha256


def digest(path):
    """Git may check out the same source with Windows line endings."""
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "release.json"
INCLUDE = (
    "*.md",
    "office.py",
    "requirements.txt",
    "operations/*.py",
    "invoices/*.py",
    "invoices/README.md",
    "intake/*.py",
    "intake/tests/test_step1.py",
    "sales/bot/*.py",
    "sales/run_night.*",
    "sales/check.*",
    "sales/push.*",
    "tests/*.py",
    "windows/*.bat",
    "windows/*.ps1",
)


def files():
    return sorted(
        {
            p
            for pattern in INCLUDE
            for p in ROOT.glob(pattern)
            if p.is_file()
            and p.suffix in {".py", ".bat", ".md", ".ps1", ".txt"}
            and not p.is_symlink()
        }
    )


def build():
    mapping = {p.relative_to(ROOT).as_posix(): digest(p) for p in files()}
    MANIFEST.write_text(
        json.dumps(mapping, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print("Source files", len(mapping))


def verify(backup=None):
    mapping = json.loads(MANIFEST.read_bytes())
    paths = {p.relative_to(ROOT).as_posix(): p for p in files()}
    for name, expected in mapping.items():
        if name not in paths or digest(paths[name]) != expected:
            raise ValueError("Unexpected or missing source: " + name)
    if backup is not None:
        with ZipFile(backup, "x", compression=ZIP_DEFLATED) as z:
            for name in mapping:
                z.write(paths[name], name)
            z.write(MANIFEST, "release.json")
        with ZipFile(backup) as z:
            if z.testzip() is not None:
                raise ValueError("Corrupt backup")
    print("Verified", len(mapping), "files", digest(MANIFEST)[:16])


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        build()
    elif sys.argv[1:2] == ["backup"]:
        verify(Path(sys.argv[2]))
    else:
        verify()
