"""Settings: secrets from .env, fixed brand map in code.

!!! METRIC NOTE (agreed 2026-12-11) !!!
Keeta "Est. earnings" is treated as equal to Foodpanda "Revenue".
Both are DAILY ESTIMATES, not reconciled payouts. Every CSV row and every
Neon raw_json written by v3 carries METRIC_NOTE.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent.parent          # sevens-office-bot/sales/
ROOT = BASE.parent                                     # sevens-office-bot/
load_dotenv(ROOT / ".env", interpolate=False)   # the ONE .env for every office job

METRIC_NOTE = "Keeta Est. earnings = Panda Revenue (daily estimate)"
SOURCE_TAG = "sales-bot-v3"


def env(key, default=""):
    return (os.environ.get(key) or default).strip()


# Limited Neon login (office_sales): can write sales rows, cannot change tables.
def db_url():
    return env("SALES_DATABASE_URL")   # never falls back to an owner login


DATA = Path(env("OFFICE_DATA")) / "sales" / env("OFFICE_MODE","test") if env("OFFICE_DATA") else BASE / "data"
LEDGER = DATA / "daily_sales.csv"
SHOTS = DATA / "screenshots"
FEEDS = DATA / "feeds"
LOGS = BASE / "logs"
for _d in (DATA, SHOTS, FEEDS, LOGS):
    _d.mkdir(parents=True, exist_ok=True)

# Browser logins. Default: the v2 folder's profiles (shared on purpose — see
# COEXIST_WITH_V2.md). Falls back to ./profiles if PROFILES_DIR is empty.
PROFILES_DIR = Path(env("PROFILES_DIR") or (BASE / "profiles"))

CLOSE_AFTER = env("CLOSE_AFTER", "21:00")   # a CLOSED Keeta store counts as final after this
STOP_AT = env("STOP_AT", "23:30")           # stop re-reading Keeta at this time
EVERY_MIN = int(env("EVERY_MIN", "10"))     # minutes between Keeta re-reads

# ---- Fixed brand map (brands.id in Neon). Never fuzzy-matched. ----
KEETA_ACCOUNTS = [
    {"brand": "Meat Devil", "brand_id": 223,
     "profile": "keeta_meat_devil", "env": "KEETA_MEAT_DEVIL"},
    {"brand": "When Egg Meets Patty", "brand_id": 230,
     "profile": "keeta_when_egg_meets_patty", "env": "KEETA_WEMP"},
]
PANDA_PROFILE = "foodpanda"
PANDA_OUTLETS = [
    {"brand": "Meat Devil", "brand_id": 223,
     "outlet": "Meat Devil (Central)", "store_id": "FP_HK;i22q"},
    {"brand": "When Egg Meets Patty", "brand_id": 230,
     "outlet": "Pork Patty & Egg (Central)", "store_id": "FP_HK;dwx8"},
]
