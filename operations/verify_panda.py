from sales.bot import config, panda, ledger
from sales.bot.common import open_browser, risk_screen


def main():
    pw, ctx = open_browser(config.PANDA_PROFILE, True)
    try:
        page = ctx.new_page()
        page.goto(panda.URL, wait_until="domcontentloaded")
        input("Complete verification and close any popups, then press Enter here. ")
        if risk_screen(page) or panda.on_login(page):
            raise SystemExit("Verification required. Please run again.")
        for outlet in config.PANDA_OUTLETS:
            if not panda.select_store(page, outlet["outlet"]):
                print("Could not confirm", outlet["brand"])
                continue
            amount, orders, stable = panda.read_today(page)
            if stable and panda._selected_is(page, outlet["outlet"]):
                from datetime import datetime

                now = datetime.now()
                ledger.upsert(
                    dict(
                        date=str(now.date()),
                        portal="foodpanda",
                        **outlet,
                        sales=amount,
                        orders=orders,
                        status="ok",
                        currency="HKD",
                        read_at=now.isoformat(),
                        note=config.METRIC_NOTE + "; confirmed Today and outlet",
                    )
                )
                print(outlet["brand"], amount, orders)
            else:
                print("Unverified reading", outlet["brand"])
    finally:
        ctx.close()
        pw.stop()


if __name__ == "__main__":
    from operations.jobs import lock

    with lock("portal"):
        main()
