"""One-time local import on Windows. Never copies owner DB credentials."""

import json
from pathlib import Path
import shutil
from dotenv import dotenv_values
import yaml

BASE = Path("C:/CODE")
ROOT = Path(__file__).resolve().parents[1]
DATA = BASE / "1.sevens_data"
ENGINE = BASE / "sevens_engine-main/sevens_engine-main"
PORTAL = BASE / "portal-sales-bot/v2portal-sales-bot"


def setup():
    intake = dotenv_values(ENGINE / ".env", interpolate=False)
    gmail = dotenv_values(
        BASE / "sales-importer (1)/sales-importer/.env", interpolate=False
    )
    cfg = yaml.safe_load((PORTAL / "config.yaml").read_text(encoding="utf-8-sig"))
    bots = [x for x in intake["BOT_CONFIG"].split(";") if "|unassigned|" in x]
    if len(bots) != 1:
        raise ValueError("Expected exactly one test bot")
    env = {k: intake[k] for k in ("MOONSHOT_KEY", "MOONSHOT_BASE", "MOONSHOT_MODEL")}
    for k in ("GMAIL_ADDRESS", "GMAIL_APP_PASSWORD"):
        env[k] = gmail[k]
    env.update(
        BOT_CONFIG=bots[0],
        OFFICE_DATA=str(DATA),
        OFFICE_MODE="test",
        PROFILES_DIR=str(DATA / "profiles"),
        CLOSE_AFTER="21:00",
        PANDA_USER=cfg["foodpanda"]["username"],
        PANDA_PASS=cfg["foodpanda"]["password"],
    )
    for acc in cfg["keeta_accounts"]:
        key = {"Meat Devil": "KEETA_MEAT_DEVIL", "When Egg Meets Patty": "KEETA_WEMP"}[
            acc["name"]
        ]
        env[key + "_USER"], env[key + "_PASS"] = acc["username"], acc["password"]
    if not all(env.values()):
        raise ValueError("Missing setting")
    with (ROOT / ".env").open("x", encoding="utf8") as f:
        for k, v in env.items():
            print(k + "=" + json.dumps(str(v), ensure_ascii=False), file=f)
    print("Isolated test configuration ready. No database URLs.")


def profiles():
    for name in ("foodpanda", "keeta_meat_devil", "keeta_when_egg_meets_patty"):
        dest = DATA / "profiles" / name
        if dest.exists():
            raise FileExistsError(name)
        shutil.copytree(
            PORTAL / "profiles" / name,
            dest,
            ignore=shutil.ignore_patterns(
                "Singleton*", "LOCK", "Cache", "Code Cache", "GPUCache", "Crashpad"
            ),
        )
        print("Independent profile:", name)


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["profiles"]:
        profiles()
    else:
        setup()
