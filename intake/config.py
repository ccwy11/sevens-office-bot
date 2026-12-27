"""Receipt intake settings. Secrets come from the ONE .env at the top of sevens-office-bot."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent      # sevens-office-bot/
load_dotenv(ROOT / ".env", interpolate=False)

# Limited Neon login (office_intake): can add/edit receipts, cannot change tables.
DATABASE_URL = os.getenv("INTAKE_DATABASE_URL", "")   # never falls back to an owner login
MOONSHOT_KEY = os.getenv("MOONSHOT_KEY", "")
MOONSHOT_BASE = os.getenv("MOONSHOT_BASE", "https://api.moonshot.cn/v1")
MOONSHOT_MODEL = os.getenv("MOONSHOT_MODEL", "moonshot-v1-8k")


def parse_bot_config():
    raw = os.getenv("BOT_CONFIG", "")
    bots = []
    for entry in raw.split(";"):
        entry = entry.strip()
        if not entry:
            continue
        parts = entry.split("|")
        if len(parts) >= 3:
            bots.append({
                "token": parts[0].strip(),
                "brand": parts[1].strip(),
                "name": parts[2].strip()
            })
    return bots

PRODUCTION_BRANDS = ("sevens", "kuro_kare", "meat_devil_klb")
BOT_CONFIG = parse_bot_config()
