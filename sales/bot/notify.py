"""Telegram alerts. Never raises — a broken alert must not break a run."""
from pathlib import Path

from . import config
from .common import log


def _creds():
    return config.env("TELEGRAM_BOT_TOKEN"), config.env("TELEGRAM_CHAT_ID")


def telegram(text, photos=()):
    token, chat = _creds()
    if not token or not chat:
        log(f"(Telegram not configured) {text}")
        return False
    import requests
    base = f"https://api.telegram.org/bot{token}"
    ok = False
    try:
        r = requests.post(base + "/sendMessage", data={"chat_id": chat, "text": text[:4000]},
                          timeout=30)
        ok = r.ok
        if not r.ok:
            log(f"Telegram error {r.status_code}: {r.text[:200]}")
        for p in photos:
            p = Path(p)
            if p.exists():
                with open(p, "rb") as f:
                    requests.post(base + "/sendPhoto",
                                  data={"chat_id": chat, "caption": p.name[:200]},
                                  files={"photo": f}, timeout=60)
    except Exception as e:
        log(f"Telegram failed: {type(e).__name__}")
    return ok
