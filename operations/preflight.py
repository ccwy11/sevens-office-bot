"""Configuration and cutover checks. Never print tokens or full connection strings."""

import os
import sys
from urllib.parse import urlsplit
from office import DATA, ROOT
from intake.config import BOT_CONFIG, PRODUCTION_BRANDS
from sales.bot import config, ledger


def checks(production=False):
    brands = [b["brand"] for b in BOT_CONFIG]
    yield (
        "mode matches requested deployment",
        os.getenv("OFFICE_MODE") == ("production" if production else "test"),
    )
    yield (
        "external data folder",
        DATA.is_absolute() and DATA.exists() and not DATA.is_relative_to(ROOT),
    )
    yield (
        "OCR key and model",
        bool(os.getenv("MOONSHOT_KEY") and os.getenv("MOONSHOT_MODEL")),
    )
    yield (
        "Gmail settings",
        bool(os.getenv("GMAIL_ADDRESS") and os.getenv("GMAIL_APP_PASSWORD")),
    )
    yield (
        "separate portal profiles",
        all(
            (config.PROFILES_DIR / p).is_dir()
            for p in [config.PANDA_PROFILE]
            + [a["profile"] for a in config.KEETA_ACCOUNTS]
        )
        and config.PROFILES_DIR.is_relative_to(DATA),
    )
    if not production:
        yield "spare bot only", brands == ["unassigned"]
        yield (
            "database URLs absent",
            not any(
                os.getenv(k) for k in ("INTAKE_DATABASE_URL", "SALES_DATABASE_URL")
            ),
        )
        yield "personal Telegram paired", (DATA / "private/admin.txt").is_file()
        return
    yield (
        "configured production bots",
        sorted(brands) == sorted(PRODUCTION_BRANDS)
        and len({b["token"] for b in BOT_CONFIG if b["token"]}) == len(PRODUCTION_BRANDS),
    )
    for key, role in [
        ("INTAKE_DATABASE_URL", "office_intake"),
        ("SALES_DATABASE_URL", "office_sales"),
    ]:
        yield role + " login configured", urlsplit(os.getenv(key, "")).username == role
    for code in PRODUCTION_BRANDS:
        brand = code.upper()
        yield (
            brand + " staff allow-list",
            all(
                v.strip().isdigit() for v in os.getenv("STAFF_" + brand, "").split(",")
            ),
        )
    yield "Eats365 posting", os.getenv("EATS_PUSH") == "1"
    yield (
        "Telegram notifications",
        bool(os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID")),
    )


def main():
    production = "--production" in sys.argv
    results = list(checks(production))
    for label, ok in results:
        print("PASS" if ok else "WAIT", label)
    for r in ledger.load()[-4:]:
        print(r["date"], r["portal"], r["brand"], r["status"])
    if any(not ok for label, ok in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
