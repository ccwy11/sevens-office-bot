"""Windows-console one-time pairing. Only the challenge hash is stored."""

from hashlib import sha256
import secrets
import time
from operations.assistant import ADMIN


def issue():
    if ADMIN.exists():
        print("Already paired.")
        return
    code = secrets.token_urlsafe(18)
    ADMIN.parent.mkdir(parents=True, exist_ok=True)
    ADMIN.with_suffix(".challenge").write_text(sha256(code.encode()).hexdigest())
    print("Open @Invoiceapp_tbot privately and send this within 15 minutes:")
    print("/start " + code)


def accept(user, code):
    challenge = ADMIN.with_suffix(".challenge")
    if (
        ADMIN.exists()
        or not challenge.exists()
        or not 0 <= time.time() - challenge.stat().st_mtime < 900
    ):
        return False
    if not secrets.compare_digest(
        challenge.read_text(), sha256(code.encode()).hexdigest()
    ):
        return False
    with ADMIN.open("x") as f:
        f.write(str(user))
    return True


if __name__ == "__main__":
    issue()
