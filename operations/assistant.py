"""Private, allow-listed Telegram assistant for the isolated Windows rehearsal."""

import asyncio
import logging
import shutil
import sys
from collections import Counter
from decimal import Decimal
from datetime import date, timedelta
from telegram import InlineKeyboardButton as Button, InlineKeyboardMarkup as Keys
from telegram.ext import Application, MessageHandler, CallbackQueryHandler, filters
from office import DATA, EATS, ROOT
from operations import receipts
from operations.eats import daily
from operations.jobs import RECEIPTS, TEST, lock
from sales.bot import ledger

HELP = """SEVENS • TEST • No P&L writes
Send an invoice photo or PDF. Use /menu for shortcuts.
/today /yesterday /sales YYYY-MM-DD
/latest · latest Eats365 dishes
/dishes YYYY-MM-DD /missing /review
/invoice ID /price NAME /supplier NAME
/edit ID total|vendor|date|invoice_no VALUE
/status /retry gmail|sales|scan /monthly"""
ADMIN = DATA / "private" / "admin.txt"


def menu():
    return Keys(
        [
            [
                Button("Today", callback_data="today"),
                Button("Yesterday", callback_data="yesterday"),
            ],
            [
                Button("Latest dishes", callback_data="latest"),
                Button("Review invoices", callback_data="review"),
            ],
            [
                Button("System status", callback_data="status"),
                Button("Check Gmail", callback_data="retry gmail"),
            ],
        ]
    )


def latest_dishes():
    for offset in range(32):
        day = (date.today() - timedelta(days=offset)).isoformat()
        if daily(EATS, day):
            return summary(day, True)
    return "No Eats365 reports in the last 32 days."


def summary(day, dishes=False):
    reports = daily(EATS, day)
    lines = [day + " • HKD"]
    for brand in ("sevens", "kuro_kare"):
        r = reports.get(brand)
        if not r:
            lines.append(brand + " · awaiting Eats365")
            continue
        lines.append(
            f"{brand} · {r['total']:,.2f} · {r['transactions']} transactions · {r['status']}"
        )
        if dishes:
            totals = Counter()
            amounts = Counter()
            for item in r["dishes"]:
                totals[item["name"]] += item["qty"]
                amounts[item["name"]] += Decimal(str(item["amount"]))
            lines.extend(
                f"{n:g} × {v} · {amounts[v]:,.2f}" for v, n in totals.most_common(10)
            )
    if not dishes:
        rows = {(r["portal"], r["brand"]): r for r in ledger.load() if r["date"] == day}
        lines.append("Delivery estimates")
        for p in ("keeta", "foodpanda"):
            for b in ("Meat Devil", "When Egg Meets Patty"):
                r = rows.get((p, b), {})
                lines.append(
                    f"{p} · {b} · {r.get('sales') if r.get('sales') not in (None, '') else '—'} · {r.get('status', 'missing')}"
                )
        reviewed = list(receipts.records(RECEIPTS))
        lines.append(
            f"Receipt review · {sum(bool(row['issues']) for row in reviewed)} open"
        )
        alerts = [
            a
            for row in reviewed
            if row["updated"][:10] == day
            for a in row.get("alerts", [])
        ]
        lines.extend(alerts[:5])
    return "\n".join(lines)


def card(r):
    status = " · ".join(r["issues"]) or "Validated locally"
    return (
        f"{r['id']} · {r['supplier']} · {r['date']}\n{r['invoice_no']} · {r['total']} {r['currency']} · {len(r['items'] or [])} items\n{status}"
        + "".join("\n" + x for x in r["alerts"])
    )


async def show(msg, r):
    key = r["id"]
    buttons = [
        Button("Original", callback_data="view " + key),
        Button("Items", callback_data="items " + key),
        Button("Correct", callback_data="help " + key),
    ]
    if r["issues"]:
        buttons.append(Button("Retry OCR", callback_data="retry " + key))
    await msg.reply_text(card(r)[:3900], reply_markup=Keys([buttons]))


def authorized(u):
    return bool(
        u.effective_chat
        and u.effective_chat.type == "private"
        and u.effective_user
        and ADMIN.exists()
        and str(u.effective_user.id) == ADMIN.read_text().strip()
    )


async def run_job(msg, job):
    log = DATA / "logs" / f"{job}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("ab") as f:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, str(ROOT / "office.py"), job, cwd=ROOT, stdout=f, stderr=f
        )
        code = await proc.wait()
    await msg.reply_text(
        f"{job}: "
        + ("needs attention" if code else "finished. Check /status or /today")
    )


async def handle(u, c):
    if u.message and u.effective_chat.type == "private" and u.message.text == "/whoami":
        await u.message.reply_text(f"Your Telegram user ID is {u.effective_user.id}")
        return
    if not authorized(u):
        if (
            u.message
            and u.effective_chat.type == "private"
            and (u.message.text or "").startswith("/start")
        ):
            from operations.pair import accept

            if not accept(u.effective_user.id, u.message.text.partition(" ")[2]):
                await u.message.reply_text(
                    "Private test bot. Open windows/pair.bat on the office PC for the pairing code."
                )
                return
        else:
            return
    msg = u.effective_message
    actor = u.effective_user.id
    if u.callback_query:
        await u.callback_query.answer()
    try:
        if msg.photo or msg.document:
            media = msg.photo[-1] if msg.photo else msg.document
            if media.file_size and media.file_size > 16000000:
                return await msg.reply_text("File exceeds 16 MB")
            raw = bytes(await (await media.get_file()).download_as_bytearray())
            if not raw.startswith((b"%PDF-", b"\xff\xd8", b"\x89PNG")):
                return await msg.reply_text("Send a JPEG, PNG or PDF.")
            await msg.reply_text(
                "Checking test invoice… OCR can take several minutes. No need to resend."
            )
            r = await asyncio.to_thread(
                receipts.receive, RECEIPTS, raw, actor, "unassigned"
            )
            return await show(msg, r)
        text = u.callback_query.data if u.callback_query else msg.text or ""
        cmd, *args = text.lstrip("/").split()
        rows = sorted(
            receipts.records(RECEIPTS), key=lambda r: r["updated"], reverse=True
        )
        answer = HELP
        if cmd in ("start", "menu", "help") and not args:
            return await msg.reply_text(HELP, reply_markup=menu())
        if cmd == "latest":
            answer = latest_dishes()
        elif cmd in ("today", "yesterday", "sales", "missing", "dishes"):
            day = (
                date.fromisoformat(args[0])
                if args
                else date.today() - timedelta(days=int(cmd == "yesterday"))
            )
            answer = summary(day.isoformat(), cmd == "dishes")
        elif cmd == "status":
            answer = f"TEST · {shutil.disk_usage(DATA).free / 2**30:.1f} GB free · {len(rows)} test invoices · {sum(bool(r['issues']) for r in rows)} open"
            for p in sorted((DATA / "logs").glob("*.log")):
                from datetime import datetime

                answer += f"\n{p.stem} · last log {datetime.fromtimestamp(p.stat().st_mtime):%m-%d %H:%M}"
        elif cmd == "review":
            pending = [r for r in rows if r["issues"]]
            if pending:
                offset = max(0, int(args[0])) if args else 0
                page = pending[offset : offset + 6]
                buttons = [
                    [
                        Button(
                            f"{str(r['supplier'] or 'Unknown')[:26]} · {r['total']} · {r['date']}",
                            callback_data="invoice " + r["id"],
                        )
                    ]
                    for r in page
                ]
                if offset + 6 < len(pending):
                    buttons.append(
                        [Button("Next", callback_data=f"review {offset + 6}")]
                    )
                buttons.append([Button("Menu", callback_data="menu")])
                return await msg.reply_text(
                    f"{len(pending)} test invoices to review",
                    reply_markup=Keys(buttons),
                )
            answer = "No open test invoices"
        elif cmd in ("supplier", "price") and args:
            q = " ".join(args).casefold()
            if cmd == "supplier":
                answer = "\n".join(
                    card(r) for r in rows if q in str(r["supplier"]).casefold()
                )
            else:
                answer = "\n".join(
                    f"{r['date']} {r['supplier']} {i['product']} {i.get('unit_price')}/{i.get('unit')} {i.get('pack') or ''}"
                    for r in rows
                    if not r["issues"]
                    for i in r["items"]
                    if q in i["product"].casefold()
                )
            answer = answer or "No matches"
        elif (
            cmd in ("invoice", "edit", "view", "help", "retry", "items")
            and args
            and len(args[0]) == 16
        ):
            r = next(r for r in rows if r["id"] == args[0])
            if cmd == "items":
                lines = []
                for i in r.get("items") or []:
                    details = [
                        str(i.get("item_name") or "?"),
                        f"{i.get('qty')} {i.get('unit') or ''} × {i.get('unit_price')} · {i.get('amount')}",
                    ]
                    for key, label in [
                        ("pack_count", "Packs"),
                        ("pack", "Pack size"),
                        ("discount", "Discount"),
                        ("discount_percent", "Discount %"),
                    ]:
                        if i.get(key) is not None:
                            details.append(f"{label} {i[key]}")
                    lines.append(" · ".join(details))
                return await msg.reply_text(
                    ("\n".join(lines) or "No items recognised.")[:3900],
                    reply_markup=Keys(
                        [[Button("Back", callback_data="invoice " + r["id"])]]
                    ),
                )
            if cmd == "view":
                return await msg.reply_document(RECEIPTS / "originals" / r["file"])
            if cmd == "help":
                return await msg.reply_text(
                    f"/edit {r['id']} total 123.45\nOther fields: date, vendor, invoice_no"
                )
            if cmd == "retry":
                raw = (RECEIPTS / "originals" / r["file"]).read_bytes()
                r = await asyncio.to_thread(
                    receipts.receive, RECEIPTS, raw, r["owner"], r["brand"], True
                )
            if cmd == "edit":
                r = receipts.correct(RECEIPTS, r, actor, args[1], " ".join(args[2:]))
            return await show(msg, r)
        elif cmd == "monthly" or (
            cmd == "retry" and args and args[0] in ("gmail", "sales", "scan")
        ):
            job = "monthly" if cmd == "monthly" else args[0]
            c.application.create_task(run_job(msg, job))
            answer = "Started " + job
        await msg.reply_text(answer[:3950], reply_markup=menu())
    except Exception as exc:
        logging.warning("Assistant operation failed: %s", type(exc).__name__)
        await msg.reply_text(
            "Could not complete that action. Check the ID and fields or use /start."
        )


def run():
    from intake.config import BOT_CONFIG

    if not TEST or len(BOT_CONFIG) != 1 or BOT_CONFIG[0]["brand"] != "unassigned":
        raise RuntimeError("Requires the isolated test token")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    with lock("assistant"):
        app = Application.builder().token(BOT_CONFIG[0]["token"]).build()
        app.add_handler(CallbackQueryHandler(handle))
        app.add_handler(MessageHandler(filters.ALL, handle))
        app.run_polling(allowed_updates=["message", "callback_query"])
