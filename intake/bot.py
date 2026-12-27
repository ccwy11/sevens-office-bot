"""Production-only receipt bots. A sender may edit only their own submission."""

import asyncio
import os
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CallbackQueryHandler, MessageHandler, filters

from config import BOT_CONFIG, PRODUCTION_BRANDS
from database import persist_review
from operations.alerts import intake_notice, receipt_notice
from operations.jobs import RECEIPTS, lock
from operations.receipts import receive, correct, records

OCR = asyncio.Semaphore(1)


def permitted(actor, brand):
    members = os.environ.get("STAFF_" + brand.upper(), "").split(",")
    return str(actor) in {s.strip() for s in members if s.strip()}


def submit(raw, actor, brand, retry=False):
    try:
        with lock("receipt-write"):
            r = receive(RECEIPTS, raw, actor, brand, retry)
            result = persist_review(r)
    except PermissionError:
        raise
    except Exception:
        intake_notice(
            brand, "Receipt save unconfirmed. Check intake logs before resending."
        )
        raise
    receipt_notice(brand, result, r.get("alerts"))
    return r, result


def edit(actor, brand, key, field, value):
    with lock("receipt-write"):
        row = next(
            (
                r
                for r in records(RECEIPTS)
                if r["id"] == key and r["owner"] == actor and r["brand"] == brand
            ),
            None,
        )
        if row is None:
            raise PermissionError()
        updated = correct(RECEIPTS, row, actor, field, value)
        return updated, persist_review(updated)


async def handle(update, context):
    msg = update.effective_message
    if not msg or update.effective_chat.type != "private":
        return
    actor = update.effective_user.id
    brand = context.application.bot_data["brand"]
    if msg.text == "/whoami":
        await msg.reply_text(f"Your Telegram user ID is {actor}")
        return
    if not permitted(actor, brand):
        return
    try:
        if update.callback_query:
            await update.callback_query.answer()
            key = update.callback_query.data.split(":", 1)[1]
            return await msg.reply_text(
                f"/edit {key} total 120.00\nOther fields: date, vendor, invoice_no"
            )
        if (msg.text or "").startswith("/edit "):
            _, key, field, value = msg.text.split(maxsplit=3)
            r, result = await asyncio.to_thread(edit, actor, brand, key, field, value)
        elif msg.document or msg.photo:
            media = msg.photo[-1] if msg.photo else msg.document
            if media.file_size and media.file_size > 16_000_000:
                return await msg.reply_text("Please send a file smaller than 16 MB.")
            raw = bytes(await (await media.get_file()).download_as_bytearray())
            if not raw.startswith((b"%PDF-", b"\xff\xd8", b"\x89PNG")):
                return await msg.reply_text("Please send a JPEG, PNG or PDF.")
            await msg.reply_text("Checking receipt…")
            async with OCR:
                r, result = await asyncio.to_thread(submit, raw, actor, brand)
        else:
            return await msg.reply_text("Send a receipt as a photo, JPEG, PNG or PDF.")
        iid, status = result
        text = (
            f"#{iid} · {status}\n{r['supplier']} · {r['date']} · {r['invoice_no']}\n{r['currency']} {r['total']}\n"
            + " · ".join(r["issues"])
        )
        await msg.reply_text(
            text[:3800],
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("Correct", callback_data="edit:" + r["id"])]]
            ),
        )
    except (ValueError, StopIteration, PermissionError):
        await msg.reply_text(
            "Check the receipt ID, owner and value. Previously submitted images cannot be reassigned."
        )
    except Exception as e:
        print("Receipt processing:", type(e).__name__)
        await msg.reply_text(
            "Could not confirm the save. Please contact the office before retrying."
        )


async def run_bots():
    apps = []
    for bot in BOT_CONFIG:
        brand = bot["brand"]
        if brand not in PRODUCTION_BRANDS:
            continue
        if not os.getenv("STAFF_" + brand.upper()):
            raise RuntimeError("No authorised staff configured for " + brand)
        app = Application.builder().token(bot["token"]).build()
        app.bot_data["brand"] = brand
        app.add_handler(MessageHandler(filters.ALL, handle))
        app.add_handler(CallbackQueryHandler(handle, pattern="^edit:[a-f0-9]{16}$"))
        apps.append(app)
    if not apps:
        raise RuntimeError("No production Telegram bots configured")
    try:
        for app in apps:
            await app.initialize()
            await app.start()
            await app.updater.start_polling(
                allowed_updates=["message", "callback_query"]
            )
        print("Production polling active:", len(apps), "brand bots", flush=True)
        from pathlib import Path

        while not (Path(__file__).resolve().parent / "STOP").exists():
            await asyncio.sleep(2)
    finally:
        for app in apps:
            if app.updater.running:
                await app.updater.stop()
            if app.running:
                await app.stop()
            await app.shutdown()
