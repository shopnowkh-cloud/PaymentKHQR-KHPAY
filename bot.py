import os
import io
import logging
import asyncio
import requests
import qrcode
from datetime import datetime, timezone
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, Message
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    filters,
    ContextTypes,
)
from telegram.error import BadRequest

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
KHPAY_API_KEY = os.environ.get("KHPAY_API_KEY", "")
BASE_URL = "https://khpay.site/api/v1"

WAITING_AMOUNT = 1

HEADERS = {
    "Authorization": f"Bearer {KHPAY_API_KEY}",
    "Content-Type": "application/json",
}

POLL_FAST_INTERVAL = 3
POLL_FAST_DURATION = 30
POLL_SLOW_INTERVAL = 5
POLL_MAX_SECONDS = 360


def create_bakong_qr(amount: float) -> dict:
    url = f"{BASE_URL}/bakong/generate"
    payload = {
        "amount": float(amount),
        "currency": "USD",
        "note": "Telegram Bot Deposit",
        "type": "individual",
        "static": False,
    }
    try:
        response = requests.post(url, json=payload, headers=HEADERS, timeout=30)
        return response.json()
    except Exception as e:
        return {"success": False, "error": str(e)}


def check_bakong_status(txn_id: str) -> dict:
    url = f"{BASE_URL}/bakong/check"
    payload = {"transaction_id": txn_id}
    try:
        response = requests.post(url, json=payload, headers=HEADERS, timeout=30)
        return response.json()
    except Exception as e:
        return {"success": False, "error": str(e)}


def generate_qr_image(data: str) -> io.BytesIO:
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    bio = io.BytesIO()
    img.save(bio, format="PNG")
    bio.seek(0)
    return bio


def is_paid(status: dict) -> bool:
    if status.get("paid") is True:
        return True
    s = str(status.get("status", "")).lower()
    if s in ("paid", "success", "completed", "approved"):
        return True
    data = status.get("data", {})
    if isinstance(data, dict):
        if data.get("paid") is True:
            return True
        ds = str(data.get("status", "")).lower()
        if ds in ("paid", "success", "completed", "approved"):
            return True
    return False


def is_terminal_failure(status: dict) -> str | None:
    s = str(status.get("status", "")).lower()
    if s in ("expired", "failed", "cancelled"):
        return s
    data = status.get("data", {})
    if isinstance(data, dict):
        ds = str(data.get("status", "")).lower()
        if ds in ("expired", "failed", "cancelled"):
            return ds
    return None


def format_countdown(elapsed: int, max_sec: int) -> str:
    remaining = max(0, max_sec - elapsed)
    mins = remaining // 60
    secs = remaining % 60
    return f"{mins}:{secs:02d}"


async def safe_edit(msg: Message, text: str) -> None:
    try:
        await msg.edit_text(text, parse_mode="HTML")
    except BadRequest:
        pass


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [
        [InlineKeyboardButton("💳 បង់ប្រាក់ (Pay)", callback_data="pay")],
        [InlineKeyboardButton("ℹ️ ជំនួយ (Help)", callback_data="help")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "👋 សូមស្វាគមន៍មកកាន់ <b>Bakong Payment Bot</b>!\n\n"
        "🏦 Bot នេះអនុញ្ញាតឱ្យអ្នកធ្វើការបង់ប្រាក់តាម <b>KHQR Bakong</b>.\n\n"
        "ចុចប៊ូតុង <b>💳 បង់ប្រាក់</b> ដើម្បីចាប់ផ្តើម:",
        parse_mode="HTML",
        reply_markup=reply_markup,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "📖 <b>របៀបប្រើប្រាស់ Bot</b>\n\n"
        "1️⃣ ផ្ញើ /pay ឬចុច 💳 បង់ប្រាក់\n"
        "2️⃣ វាយបញ្ចូលចំនួនទឹកប្រាក់ (USD)\n"
        "3️⃣ Scan QR Code ដោយ Bakong app\n"
        "4️⃣ Bot នឹងជូនដំណឹងភ្លាមៗនៅពេលបង់ប្រាក់ជោគជ័យ\n\n"
        "<b>Commands:</b>\n"
        "/start - ចាប់ផ្តើមឡើងវិញ\n"
        "/pay - បង្កើត QR Code ថ្មី\n"
        "/help - បង្ហាញជំនួយ\n"
        "/cancel - បោះបង់ប្រតិបត្តិការ",
        parse_mode="HTML",
    )


async def pay_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    msg = update.callback_query.message if update.callback_query else update.message
    if update.callback_query:
        await update.callback_query.answer()
    await msg.reply_text(
        "💵 <b>វាយបញ្ចូលចំនួនទឹកប្រាក់</b> ដែលអ្នកចង់បង់ (USD):\n\n"
        "ឧទាហរណ៍: <code>1.50</code> ឬ <code>10</code>\n\n"
        "ឬផ្ញើ /cancel ដើម្បីបោះបង់",
        parse_mode="HTML",
    )
    return WAITING_AMOUNT


async def receive_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    try:
        amount = float(text)
        if amount <= 0:
            raise ValueError("Amount must be positive")
        if amount > 10000:
            await update.message.reply_text(
                "❌ ចំនួនទឹកប្រាក់ច្រើនពេក! សូមបញ្ចូលតិចជាង $10,000"
            )
            return WAITING_AMOUNT
    except ValueError:
        await update.message.reply_text(
            "❌ <b>ចំនួនទឹកប្រាក់មិនត្រឹមត្រូវ!</b>\n\n"
            "សូមបញ្ចូលលេខ ឧទាហរណ៍: <code>1.50</code> ឬ <code>10</code>",
            parse_mode="HTML",
        )
        return WAITING_AMOUNT

    processing_msg = await update.message.reply_text(
        "⏳ <b>កំពុងបង្កើត QR Code...</b> សូមមេត្តារង់ចាំ",
        parse_mode="HTML",
    )

    loop = asyncio.get_event_loop()
    res = await loop.run_in_executor(None, create_bakong_qr, amount)

    if not res.get("success"):
        error_msg = res.get("error") or res.get("message") or "Unknown error"
        await processing_msg.edit_text(
            f"❌ <b>មានបញ្ហា!</b>\n\n<code>{error_msg}</code>\n\n"
            "សូមព្យាយាមម្តងទៀត ឬទាក់ទង admin.",
            parse_mode="HTML",
        )
        return ConversationHandler.END

    data = res.get("data", {})
    txn_id = data.get("transaction_id", "")
    payment_url = data.get("payment_url", "")
    qr_string = data.get("qr", "")

    await processing_msg.delete()

    qr_bio = await loop.run_in_executor(None, generate_qr_image, qr_string)

    keyboard = [[InlineKeyboardButton("🔗 បើកតំណបង់ប្រាក់", url=payment_url)]] if payment_url else []
    reply_markup = InlineKeyboardMarkup(keyboard) if keyboard else None

    caption = (
        f"📲 <b>QR Code សម្រាប់បង់ប្រាក់</b>\n\n"
        f"💰 <b>ចំនួន:</b> <code>${amount:.2f} USD</code>\n"
        f"🆔 <b>Transaction ID:</b> <code>{txn_id}</code>\n\n"
        f"📌 <b>ការណែនាំ:</b>\n"
        f"1. បើក Bakong app\n"
        f"2. Scan QR Code ខាងលើ\n"
        f"3. បញ្ជាក់ការបង់ប្រាក់\n\n"
        f"⏰ Bot នឹងជូនដំណឹងភ្លាមៗនៅពេលទទួលបាន"
    )

    await update.message.reply_photo(
        photo=qr_bio,
        caption=caption,
        parse_mode="HTML",
        reply_markup=reply_markup,
    )

    status_msg = await update.message.reply_text(
        f"🔍 <b>កំពុង check ការបង់ប្រាក់...</b>\n"
        f"⏱ នៅសល់: <code>{format_countdown(0, POLL_MAX_SECONDS)}</code>",
        parse_mode="HTML",
    )

    context.application.create_task(
        poll_payment(context, update.message.chat_id, txn_id, amount, status_msg),
        update=update,
    )

    return ConversationHandler.END


async def poll_payment(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    txn_id: str,
    amount: float,
    status_msg: Message,
) -> None:
    loop = asyncio.get_event_loop()
    start_time = asyncio.get_event_loop().time()
    last_edit_time = 0.0
    attempt = 0

    logger.info(f"Starting poll for txn={txn_id} amount={amount}")

    while True:
        elapsed = int(asyncio.get_event_loop().time() - start_time)

        if elapsed >= POLL_MAX_SECONDS:
            break

        interval = POLL_FAST_INTERVAL if elapsed < POLL_FAST_DURATION else POLL_SLOW_INTERVAL
        await asyncio.sleep(interval)
        elapsed = int(asyncio.get_event_loop().time() - start_time)
        attempt += 1

        try:
            status = await loop.run_in_executor(None, check_bakong_status, txn_id)
            logger.info(f"Poll attempt={attempt} txn={txn_id} response={status}")

            if is_paid(status):
                await safe_edit(
                    status_msg,
                    f"✅ <b>ទទួលបានការបង់ប្រាក់ហើយ!</b>\n\n"
                    f"💰 <b>ចំនួន:</b> <code>${amount:.2f} USD</code>\n"
                    f"🆔 <b>Transaction:</b> <code>{txn_id}</code>",
                )
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=(
                        f"✅ <b>បង់ប្រាក់ជោគជ័យ!</b>\n\n"
                        f"💰 <b>ចំនួន:</b> <code>${amount:.2f} USD</code>\n"
                        f"🆔 <b>Transaction:</b> <code>{txn_id}</code>\n\n"
                        f"🙏 សូមអរគុណសម្រាប់ការបង់ប្រាក់!"
                    ),
                    parse_mode="HTML",
                )
                return

            failure = is_terminal_failure(status)
            if failure:
                await safe_edit(
                    status_msg,
                    f"❌ <b>ការបង់ប្រាក់ {failure}</b>\n"
                    f"🆔 <code>{txn_id}</code>",
                )
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=(
                        f"❌ <b>ការបង់ប្រាក់ {failure}</b>\n\n"
                        f"🆔 <b>Transaction:</b> <code>{txn_id}</code>\n\n"
                        f"ចុច /pay ដើម្បីព្យាយាមម្តងទៀត"
                    ),
                    parse_mode="HTML",
                )
                return

            now = asyncio.get_event_loop().time()
            if now - last_edit_time >= 10:
                countdown = format_countdown(elapsed, POLL_MAX_SECONDS)
                await safe_edit(
                    status_msg,
                    f"🔍 <b>កំពុង check ការបង់ប្រាក់...</b>\n"
                    f"⏱ នៅសល់: <code>{countdown}</code>\n"
                    f"🔄 ពិនិត្យរួច: {attempt} ដង",
                )
                last_edit_time = now

        except Exception as e:
            logger.error(f"Poll error txn={txn_id} attempt={attempt}: {e}")

    await safe_edit(
        status_msg,
        f"⏰ <b>QR Code ផុតកំណត់ហើយ</b>\n🆔 <code>{txn_id}</code>",
    )
    await context.bot.send_message(
        chat_id=chat_id,
        text=(
            f"⏰ <b>QR Code ផុតកំណត់ហើយ</b>\n\n"
            f"🆔 <b>Transaction:</b> <code>{txn_id}</code>\n\n"
            f"ចុច /pay ដើម្បីបង្កើត QR Code ថ្មី"
        ),
        parse_mode="HTML",
    )


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text(
        "🚫 <b>បោះបង់ប្រតិបត្តិការ</b>\n\nចុច /pay ដើម្បីចាប់ផ្តើមម្តងទៀត",
        parse_mode="HTML",
    )
    return ConversationHandler.END


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "pay":
        await query.message.reply_text(
            "💵 <b>វាយបញ្ចូលចំនួនទឹកប្រាក់</b> ដែលអ្នកចង់បង់ (USD):\n\n"
            "ឧទាហរណ៍: <code>1.50</code> ឬ <code>10</code>\n\n"
            "ឬផ្ញើ /cancel ដើម្បីបោះបង់",
            parse_mode="HTML",
        )
        context.user_data["awaiting_amount"] = True
        return WAITING_AMOUNT
    elif query.data == "help":
        await query.message.reply_text(
            "📖 <b>របៀបប្រើប្រាស់ Bot</b>\n\n"
            "1️⃣ ផ្ញើ /pay ឬចុច 💳 បង់ប្រាក់\n"
            "2️⃣ វាយបញ្ចូលចំនួនទឹកប្រាក់ (USD)\n"
            "3️⃣ Scan QR Code ដោយ Bakong app\n"
            "4️⃣ Bot នឹងជូនដំណឹងភ្លាមៗ\n\n"
            "<b>Commands:</b>\n"
            "/start - ចាប់ផ្តើមឡើងវិញ\n"
            "/pay - បង្កើត QR Code ថ្មី\n"
            "/help - បង្ហាញជំនួយ\n"
            "/cancel - បោះបង់ប្រតិបត្តិការ",
            parse_mode="HTML",
        )
    return ConversationHandler.END


async def unknown_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [
        [InlineKeyboardButton("💳 បង់ប្រាក់ (Pay)", callback_data="pay")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "❓ សូមប្រើ /pay ដើម្បីបង្កើត QR Code ឬចុចប៊ូតុងខាងក្រោម:",
        reply_markup=reply_markup,
    )


def main() -> None:
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set")
    if not KHPAY_API_KEY:
        raise RuntimeError("KHPAY_API_KEY is not set")

    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler("pay", pay_command),
            CallbackQueryHandler(button_handler, pattern="^pay$"),
        ],
        states={
            WAITING_AMOUNT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_amount)
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        per_chat=True,
        per_message=False,
    )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(conv_handler)
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, unknown_message)
    )

    logger.info("Bot is starting...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
