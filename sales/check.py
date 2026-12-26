"""Health check — writes NOTHING to Neon or the CSV.

    python check.py           # .env, profiles, CSV, Neon, Telegram test, logins
    python check.py --login   # same, and log in to any expired portal
                              # (auto first; asks you if that fails)
    python check.py --no-browser   # skip the portal login checks
"""
import argparse
import os

from bot import config, keeta, neon, notify, panda

REQUIRED = ["SALES_DATABASE_URL", "PROFILES_DIR", "KEETA_MEAT_DEVIL_USER", "KEETA_MEAT_DEVIL_PASS",
            "KEETA_WEMP_USER", "KEETA_WEMP_PASS", "PANDA_USER", "PANDA_PASS",
            "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", action="store_true")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    res = []

    res.append(((config.ROOT / ".env").exists(), f".env file at {config.ROOT / '.env'}"))
    for k in REQUIRED:
        res.append((bool(config.env(k)), f".env {k} {'set' if config.env(k) else 'EMPTY'}"))

    profiles = [a_["profile"] for a_ in config.KEETA_ACCOUNTS] + [config.PANDA_PROFILE]
    for p in profiles:
        path = config.PROFILES_DIR / p
        res.append((path.exists(), f"browser profile {path}"))

    try:
        t = config.LEDGER.with_suffix(".check")
        t.write_text("ok")
        os.remove(t)
        res.append((True, f"data folder writable ({config.DATA})"))
    except Exception as e:
        res.append((False, f"data folder NOT writable: {e}"))

    try:
        res += neon.check()
    except Exception as e:
        res.append((False, f"Neon: {type(e).__name__}: {str(e)[:200]}"))

    res.append((notify.telegram("✅ sales-bot-v3 check.py: Telegram works."),
                "Telegram test message sent (check your phone)"))

    if not a.no_browser:
        res += keeta.login_status(headed=True, try_login=a.login)
        res += panda.login_status(headed=True, try_login=a.login)

    print()
    for ok, msg in res:
        print(f"  {'PASS' if ok else 'FAIL'}  {msg}")
    bad = sum(1 for ok, _ in res if not ok)
    print(f"\n{'ALL GOOD' if not bad else f'{bad} problem(s) — fix these before going live'}")


if __name__ == "__main__":
    main()
