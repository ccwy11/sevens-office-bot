"""One notification per incident and a matching recovery after a verified run."""

from office import DATA
from operations.jobs import TEST, lock


def send(text):
    if not TEST:
        from sales.bot.notify import telegram

        return telegram(text)
    import requests
    from intake.config import BOT_CONFIG
    from operations.assistant import ADMIN

    if not ADMIN.is_file() or [b["brand"] for b in BOT_CONFIG] != ["unassigned"]:
        return False
    try:
        response = requests.post(
            "https://api.telegram.org/bot" + BOT_CONFIG[0]["token"] + "/sendMessage",
            data={
                "chat_id": ADMIN.read_text().strip(),
                "text": "SEVENS • TEST\n" + text,
            },
            timeout=20,
            allow_redirects=False,
        )
        return response.status_code == 200 and response.json().get("ok") is True
    except (requests.RequestException, ValueError):
        return False


def incident(job, period, problem=None):
    folder = DATA / "alerts" / ("test" if TEST else "production")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{job}-{period}.txt"
    with lock("alert-" + job):
        previous = path.read_text(encoding="utf8") if path.exists() else ""
        if previous == (problem or ""):
            return
        message = (
            "⚠️ " + job + " · " + period + "\n" + problem
            if problem
            else "✅ " + job + " recovered · " + period
        )
        if not send(message):
            raise RuntimeError("Telegram delivery failed")
        path.write_text(problem or "", encoding="utf8")


def check_gmail(day, reports, final):
    missing = sorted({"sevens", "kuro_kare"} - reports.keys())
    review = sorted(k for k, v in reports.items() if v["status"] != "ok")
    if missing and not final and not review:
        return
    issues = []
    if missing:
        issues.append("Missing " + ", ".join(missing))
    if review:
        issues.append("Review " + ", ".join(review))
    incident(
        "Gmail",
        day,
        "\n".join(issues + ["Check Eats365 email and /retry gmail."])
        if issues
        else None,
    )


def intake_notice(brand, problem=None):
    """A failed notification must never turn a saved invoice into a failed upload."""
    try:
        incident("Intake-" + brand, "service", problem)
    except Exception as exc:
        print("Intake alert failed", type(exc).__name__)


def receipt_notice(brand, result, price_alerts):
    iid, status = result
    intake_notice(brand)
    if status != "approved" or price_alerts:
        try:
            if not send(
                f"Invoice #{iid} · {brand} · {status}\n"
                + (
                    "Check price alerts and review in P&L."
                    if price_alerts
                    else "Check the original in P&L."
                )
            ):
                print("Invoice notification undelivered", iid)
        except Exception as exc:
            print("Invoice notification failed", iid, type(exc).__name__)
