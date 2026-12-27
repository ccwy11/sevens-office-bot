"""Office bot command line. Run from project root."""

import os
from pathlib import Path
from datetime import date, timedelta
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env", interpolate=False)
DATA = Path(os.getenv("OFFICE_DATA", ROOT / "runtime"))
EATS = DATA / "sales" / "gmail_attachments"


def gmail():
    from operations.eats import fetch

    fetch(EATS, os.environ["GMAIL_ADDRESS"], os.environ["GMAIL_APP_PASSWORD"])
    if os.getenv("OFFICE_MODE") == "production" and os.getenv("EATS_PUSH") == "1":
        from operations.posting import sync

        sync(EATS)


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "job", choices=["gmail", "report", "assistant", "monthly", "sales", "scan"]
    )
    args = parser.parse_args()
    if args.job == "gmail":
        from operations.jobs import lock

        with lock("gmail"):
            gmail()
            from operations.alerts import check_gmail
            from operations.eats import daily

            day = date.today().isoformat()
            check_gmail(day, daily(EATS, day), False)
    elif args.job == "report":
        from operations.eats import daily

        for n in range(5):
            day = str(date.today() - timedelta(days=n))
            print(day, {b: r["status"] for b, r in daily(EATS, day).items()})
    elif args.job == "assistant":
        from operations.assistant import run

        run()
    else:
        from operations.jobs import execute

        execute(args.job)


if __name__ == "__main__":
    main()
