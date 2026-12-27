"""Read-only Gmail collection and private summary. Late reports retry separately."""

import argparse
import time
from datetime import date, datetime, timedelta
from operations.alerts import send, incident, check_gmail

from office import EATS, gmail
from operations.eats import daily
from operations.jobs import lock, execute


def notify(day):
    from operations.assistant import summary

    if not send(summary(day)):
        raise RuntimeError("Summary delivery failed")


def run_portal(job):
    # Only retry the initial memory check. Never repeat a partial export.
    from sales.bot.resources import check_memory

    for attempt in range(3):
        try:
            check_memory()
            break
        except MemoryError:
            if attempt == 2:
                raise
            print("Memory low. Waiting 60 seconds before checking again.", flush=True)
            time.sleep(60)
    execute(job)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode", choices=["gmail", "summary", "late", "sales", "settlement"]
    )
    mode = parser.parse_args().mode
    print(datetime.now().isoformat(), mode, flush=True)
    day = date.today().isoformat()
    if mode == "summary":
        notify(day)
        return
    if mode == "settlement" and not 5 <= date.today().day <= 10:
        return
    job = {"sales": "Delivery", "settlement": "Statements"}.get(mode, "Gmail")
    period = (
        (date.today().replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
        if mode == "settlement"
        else day
    )
    try:
        if mode in ("sales", "settlement"):
            run_portal("monthly" if mode == "settlement" else "sales")
        else:
            with lock("gmail"):
                before = daily(EATS, day)
                if mode == "late" and all(
                    before.get(k, {}).get("status") == "ok"
                    for k in ("sevens", "kuro_kare")
                ):
                    after = before
                else:
                    gmail()
                    after = daily(EATS, day)
    except Exception as exc:
        action = {
            "Delivery": "Check portal sign-in, verification and posting logs.",
            "Statements": "Check platform logins and settlement workbook.",
            "Gmail": "Check Gmail sign-in and the import log.",
        }[job]
        if isinstance(exc, MemoryError):
            action = "Low memory. Close unused apps before retrying."
        incident(job, period, type(exc).__name__ + " · " + action)
        raise
    if job == "Gmail":
        check_gmail(day, after, mode == "late")
        if mode == "late" and before.keys() != after.keys():
            notify(day)
    else:
        incident(job, period)


if __name__ == "__main__":
    main()
