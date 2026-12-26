"""Read-only Gmail collection and private summary. Late reports retry separately."""

import argparse
from datetime import date, datetime

from office import EATS, gmail
from operations.eats import daily
from operations.jobs import TEST, lock, execute


def notify(day):
    import requests

    from intake.config import BOT_CONFIG
    from operations.assistant import ADMIN, summary

    if not TEST:
        from sales.bot.notify import telegram

        if not telegram(summary(day)):
            raise RuntimeError("Production notification not sent")
        return
    if (
        not ADMIN.is_file()
        or not TEST
        or len(BOT_CONFIG) != 1
        or BOT_CONFIG[0]["brand"] != "unassigned"
    ):
        print("Summary skipped: private test chat not paired")
        return
    try:
        response = requests.post(
            "https://api.telegram.org/bot" + BOT_CONFIG[0]["token"] + "/sendMessage",
            data=dict(
                chat_id=ADMIN.read_text().strip(), text="SEVENS • TEST\n" + summary(day)
            ),
            timeout=25,
        )
    except requests.RequestException:
        raise RuntimeError("Telegram notification unavailable") from None
    if not response.ok:
        raise RuntimeError("Telegram rejected summary")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode", choices=["gmail", "summary", "late", "sales", "settlement"]
    )
    mode = parser.parse_args().mode
    print(datetime.now().isoformat(), mode, flush=True)
    day = date.today().isoformat()
    if mode == "sales":
        execute("sales")
        return
    if mode == "settlement":
        if 5 <= date.today().day <= 10:
            from sales.bot.notify import telegram

            try:
                execute("monthly")
            except Exception:
                if not TEST:
                    telegram(
                        "Settlement incomplete. Check the latest workbook and portal logins."
                    )
                raise
        return
    if mode == "summary":
        notify(day)
        return
    with lock("gmail"):
        before = daily(EATS, day)
        if mode == "late" and len(before) == 2:
            print("Both reports present")
            return
        gmail()
        after = daily(EATS, day)
        print("Awaiting", sorted({"sevens", "kuro_kare"} - after.keys()))
        if mode == "late" and before.keys() != after.keys():
            notify(day)


if __name__ == "__main__":
    main()
