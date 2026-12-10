import os
import logging

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

BOT_TOKEN = os.getenv("9201418325:AAE6sQZARt7EMZpwaUjN_u2V0cwsqu6CjTo")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")
PORT = int(os.getenv("PORT", "10000"))
BASE_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
WEBHOOK_PATH = "telegram"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    keyboard = [
        [
            InlineKeyboardButton("🚀 بازی موشک", callback_data="rocket"),
            InlineKeyboardButton("🎰 کازینو", callback_data="casino"),
        ],
        [
            InlineKeyboardButton("🪙 کیف پول", callback_data="wallet"),
            InlineKeyboardButton("🎁 جایزه روزانه", callback_data="daily"),
        ],
        [
            InlineKeyboardButton("👥 دعوت دوستان", callback_data="invite"),
            InlineKeyboardButton("🏆 رتبه‌بندی", callback_data="rank"),
        ],
        [InlineKeyboardButton("☕ چایخانه", callback_data="tea")],
    ]

    await update.effective_message.reply_text(
        f"🐉 سلام {user.first_name}!\n\n"
        "به ZENIX خوش اومدی!\n"
        "🔥 دنیای بازی و امتیاز منتظرته.",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    messages = {
        "rocket": "🚀 بازی موشک ZENIX به‌زودی فعال می‌شود!",
        "casino": "🎰 به کازینوی ZENIX خوش آمدی!",
        "wallet": "🪙 موجودی شما: 0 ZENIX POINT",
        "daily": "🎁 جایزه روزانه به‌زودی فعال می‌شود!",
        "invite": "👥 دعوت دوستان به‌زودی فعال می‌شود!",
        "rank": "🏆 جدول رتبه‌بندی کاربران به‌زودی فعال می‌شود!",
        "tea": "☕ به چایخانه ZENIX خوش آمدی!",
    }

    await query.edit_message_text(
        messages.get(query.data, "به ZENIX خوش آمدی!")
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.exception("Telegram error:", exc_info=context.error)


def main():
    if not BOT_TOKEN:
        raise RuntimeError("متغیر BOT_TOKEN در تنظیمات هاست وارد نشده است.")
    if not WEBHOOK_SECRET:
        raise RuntimeError("متغیر WEBHOOK_SECRET در تنظیمات هاست وارد نشده است.")
    if not BASE_URL:
        raise RuntimeError("آدرس RENDER_EXTERNAL_URL در دسترس نیست.")

    application = (
        Application.builder()
        .token(BOT_TOKEN)
        .connect_timeout(30)
        .read_timeout(30)
        .write_timeout(30)
        .pool_timeout(30)
        .build()
    )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(buttons))
    application.add_error_handler(error_handler)

    logger.info("Starting ZENIX webhook server...")

    application.run_webhook(
        listen="0.0.0.0",
        port=PORT,
        url_path=WEBHOOK_PATH,
        webhook_url=f"{BASE_URL}/{WEBHOOK_PATH}",
        secret_token=WEBHOOK_SECRET,
        drop_pending_updates=True,
    )


if __name__ == "__main__":
    main()
