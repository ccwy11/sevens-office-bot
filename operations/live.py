"""Private office launcher. No credentials in scheduled task arguments or logs."""
import argparse
import os
from datetime import date, datetime
from pathlib import Path
import subprocess
import sys

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
JOBS = ("intake", "sales", "gmail", "summary", "late", "settlement")


def settings(job, private):
    values = dotenv_values(private / "office-settings.env", interpolate=False)
    urls = dotenv_values(private.parent / "sevens-office-prod.env", interpolate=False)
    if values.get("OFFICE_MODE") != "production" or not values.get("LIVE_FROM"):
        raise RuntimeError("Missing production settings")
    if date.today() < date.fromisoformat(values["LIVE_FROM"]):
        raise RuntimeError("Before launch date")
    env = {**os.environ, **values, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
    for channel in ("INTAKE", "SALES"):
        key = channel + "_DATABASE_URL"
        env.pop(key, None)
        if job == "check" or (job == "intake") == (channel == "INTAKE"):
            env[key] = urls[key]
    if job != "check":
        for key in list(env):
            if job == "intake" and key.startswith(("GMAIL_", "KEETA_", "PANDA_")):
                del env[key]
            if job != "intake" and key.startswith(("BOT_CONFIG", "STAFF_", "MOONSHOT_")):
                del env[key]
    return env


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("job", choices=JOBS + ("check",))
    job = parser.parse_args().job
    env = settings(job, ROOT)
    if job == "check":
        return subprocess.call([sys.executable, "-m", "operations.preflight", "--production"],
                               cwd=ROOT, env=env)
    args = ["intake/run.py"] if job == "intake" else ["-m", "operations.nightly", job]
    logs = ROOT / "live-logs"
    logs.mkdir(exist_ok=True)
    with (logs / (job + ".log")).open("a", encoding="utf8") as out:
        print(datetime.now().isoformat(), "start", job, file=out, flush=True)
        rc = subprocess.call([sys.executable, *args], cwd=ROOT, env=env,
                             stdout=out, stderr=subprocess.STDOUT)
        print(datetime.now().isoformat(), "exit", rc, file=out)
        return rc


if __name__ == "__main__":
    sys.exit(main())
