import os
import re
import time
import random
import sqlite3
import logging
from datetime import datetime, timezone

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

# -------------------- تنظیمات --------------------
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID_RAW = os.getenv("ADMIN_ID", "").strip()
ADMIN_ID = int(ADMIN_ID_RAW) if ADMIN_ID_RAW.isdigit() else None
DB_PATH = os.getenv("DB_PATH", "zenix.db")

START_BONUS = 100
REFERRAL_BONUS = 50
DAILY_BONUS = 25
TEA_BONUS = 5

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


# -------------------- دیتابیس --------------------
def db():
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                points INTEGER NOT NULL DEFAULT 0,
                joined_at INTEGER NOT NULL,
                last_daily INTEGER NOT NULL DEFAULT 0,
                last_tea INTEGER NOT NULL DEFAULT 0,
                referred_by INTEGER
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                amount INTEGER NOT NULL,
                reason TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )
        """)


def user_row(user_id):
    with db() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE user_id=?", (user_id,)
        ).fetchone()


def add_points(user_id, amount, reason):
    with db() as conn:
        conn.execute(
            "UPDATE users SET points = points + ? WHERE user_id=?",
            (amount, user_id),
        )
        conn.execute(
            "INSERT INTO transactions(user_id, amount, reason, created_at) VALUES(?,?,?,?)",
            (user_id, amount, reason, int(time.time())),
        )


def register_user(tg_user, referrer_id=None):
    now = int(time.time())
    existing = user_row(tg_user.id)
    if existing:
        with db() as conn:
            conn.execute(
                "UPDATE users SET username=?, first_name=? WHERE user_id=?",
                (tg_user.username or "", tg_user.first_name or "", tg_user.id),
            )
        return False, False

    valid_referrer = None
    if referrer_id and referrer_id != tg_user.id and user_row(referrer_id):
        valid_referrer = referrer_id

    with db() as conn:
        conn.execute(
            """INSERT INTO users
            (user_id, username, first_name, points, joined_at, referred_by)
            VALUES(?,?,?,?,?,?)""",
            (
                tg_user.id,
                tg_user.username or "",
                tg_user.first_name or "",
                START_BONUS,
                now,
                valid_referrer,
            ),
        )
        conn.execute(
            "INSERT INTO transactions(user_id, amount, reason, created_at) VALUES(?,?,?,?)",
            (tg_user.id, START_BONUS, "هدیه عضویت", now),
        )

    referral_paid = False
    if valid_referrer:
        add_points(valid_referrer, REFERRAL_BONUS, "دعوت دوست")
        referral_paid = True
    return True, referral_paid


def main_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🚀 بازی موشک", callback_data="rocket"),
         InlineKeyboardButton("🎰 کازینو", callback_data="casino")],
        [InlineKeyboardButton("🪙 کیف پول", callback_data="wallet"),
         InlineKeyboardButton("🎁 جایزه روزانه", callback_data="daily")],
        [InlineKeyboardButton("👥 دعوت دوستان", callback_data="invite"),
         InlineKeyboardButton("🏆 رتبه‌بندی", callback_data="leaderboard")],
        [InlineKeyboardButton("☕ چایخانه", callback_data="tea")],
        [InlineKeyboardButton("ℹ️ راهنما", callback_data="help")],
    ])


def back_menu():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازگشت به منو", callback_data="menu")]])


def format_points(value):
    return f"{value:,}"


# -------------------- فرمان‌ها --------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    referrer_id = None
    if context.args:
        match = re.fullmatch(r"ref_(\d+)", context.args[0])
        if match:
            referrer_id = int(match.group(1))

    created, referral_paid = register_user(user, referrer_id)
    if created:
        welcome = f"🎉 خوش اومدی!\n🎁 {format_points(START_BONUS)} امتیاز هدیه عضویت گرفتی."
        if referral_paid:
            welcome += "\n👥 دوستت هم بابت دعوتت امتیاز گرفت."
    else:
        welcome = f"خوش برگشتی {user.first_name or ''} 💜"

    await update.message.reply_text(
        f"🐉 **به ZENIX خوش اومدی!**\n\n{welcome}\n\nاز منوی زیر استفاده کن:",
        reply_markup=main_menu(),
        parse_mode=ParseMode.MARKDOWN,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "راهنمای ZENIX\n\n"
        "• هر کاربر پس از ورود، امتیاز هدیه می‌گیرد.\n"
        "• با دعوت دوستان امتیاز می‌گیری.\n"
        "• جایزه روزانه هر ۲۴ ساعت قابل دریافت است.\n"
        "• بازی‌ها با امتیاز مجازی انجام می‌شوند و پول واقعی نیستند.\n"
        "• برای دیدن منو /start را بزن.",
        reply_markup=main_menu(),
    )


async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID is None or update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ این بخش مخصوص مدیر ربات است.")
        return
    await update.message.reply_text(
        "🛠 پنل مدیریت\n"
        "آمار: /stats\n"
        "افزودن امتیاز: /addpoints USER_ID AMOUNT\n"
        "کسر امتیاز: /removepoints USER_ID AMOUNT\n"
        "ارسال پیام همگانی: /broadcast متن پیام"
    )


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID is None or update.effective_user.id != ADMIN_ID:
        return
    with db() as conn:
        users = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
        points = conn.execute("SELECT COALESCE(SUM(points),0) AS n FROM users").fetchone()["n"]
    await update.message.reply_text(
        f"📊 آمار ZENIX\n👥 کاربران: {users:,}\n🪙 مجموع امتیازها: {points:,}"
    )


async def change_points_command(update: Update, context: ContextTypes.DEFAULT_TYPE, sign=1):
    if ADMIN_ID is None or update.effective_user.id != ADMIN_ID:
        return
    if len(context.args) != 2 or not context.args[0].isdigit() or not context.args[1].isdigit():
        await update.message.reply_text("فرمت درست: /addpoints USER_ID AMOUNT")
        return
    target_id, amount = int(context.args[0]), int(context.args[1])
    if amount <= 0 or user_row(target_id) is None:
        await update.message.reply_text("کاربر پیدا نشد یا مقدار نامعتبر است.")
        return
    add_points(target_id, sign * amount, "تغییر توسط مدیر")
    await update.message.reply_text("✅ موجودی کاربر تغییر کرد.")


async def addpoints_command(update, context):
    await change_points_command(update, context, 1)


async def removepoints_command(update, context):
    await change_points_command(update, context, -1)


async def broadcast_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID is None or update.effective_user.id != ADMIN_ID:
        return
    message = " ".join(context.args).strip()
    if not message:
        await update.message.reply_text("فرمت: /broadcast متن پیام")
        return
    with db() as conn:
        ids = [r["user_id"] for r in conn.execute("SELECT user_id FROM users").fetchall()]
    sent = 0
    for uid in ids:
        try:
            await context.bot.send_message(chat_id=uid, text=message)
            sent += 1
        except Exception:
            logger.warning("Broadcast failed for user %s", uid)
    await update.message.reply_text(f"📨 پیام برای {sent} کاربر ارسال شد.")


# -------------------- دکمه‌ها --------------------
async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    row = user_row(uid)
    if row is None:
        register_user(query.from_user)
        row = user_row(uid)

    action = query.data

    if action == "menu":
        await query.edit_message_text("🐉 منوی اصلی ZENIX:", reply_markup=main_menu())
        return

    if action == "wallet":
        row = user_row(uid)
        await query.edit_message_text(
            f"🪙 **کیف پول شما**\n\nموجودی: **{format_points(row['points'])}** امتیاز",
            reply_markup=back_menu(),
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    if action == "daily":
        now = int(time.time())
        row = user_row(uid)
        remaining = 86400 - (now - row["last_daily"])
        if remaining > 0:
            hours, rem = divmod(remaining, 3600)
            minutes = rem // 60
            await query.edit_message_text(
                f"⏳ جایزه امروز رو گرفتی!\n{hours} ساعت و {minutes} دقیقه دیگه برگرد.",
                reply_markup=back_menu(),
            )
        else:
            with db() as conn:
                conn.execute("UPDATE users SET last_daily=? WHERE user_id=?", (now, uid))
            add_points(uid, DAILY_BONUS, "جایزه روزانه")
            await query.edit_message_text(
                f"🎁 تبریک! {DAILY_BONUS} امتیاز گرفتی.\n"
                f"موجودی جدید: {format_points(user_row(uid)['points'])}",
                reply_markup=back_menu(),
            )
        return

    if action == "invite":
        me = await context.bot.get_me()
        link = f"https://t.me/{me.username}?start=ref_{uid}"
        await query.edit_message_text(
            f"👥 **دعوت دوستان**\n\n"
            f"این لینک رو برای دوستت بفرست:\n{link}\n\n"
            f"با ورود دوست جدید از طریق لینک تو، {REFERRAL_BONUS} امتیاز می‌گیری.",
            reply_markup=back_menu(),
            parse_mode=ParseMode.MARKDOWN,
            disable_web_page_preview=True,
        )
        return

    if action == "leaderboard":
        with db() as conn:
            leaders = conn.execute(
                "SELECT first_name, username, points FROM users ORDER BY points DESC LIMIT 10"
            ).fetchall()
        lines = ["🏆 **۱۰ نفر برتر ZENIX**\n"]
        for i, r in enumerate(leaders, 1):
            name = ("@" + r["username"]) if r["username"] else (r["first_name"] or "کاربر")
            lines.append(f"{i}. {name} — {format_points(r['points'])} امتیاز")
        await query.edit_message_text("\n".join(lines), reply_markup=back_menu(), parse_mode=ParseMode.MARKDOWN)
        return

    if action == "rocket":
        row = user_row(uid)
        if row["points"] < 10:
            await query.edit_message_text("برای بازی حداقل ۱۰ امتیاز لازم داری.", reply_markup=back_menu())
            return
        await query.edit_message_text(
            "🚀 **بازی موشک**\n\nورودی بازی ۱۰ امتیاز است. ضریب جایزه شانسی است.\n"
            "اگر موشک موفق شود، امتیاز بیشتری می‌گیری؛ اگر سقوط کند، ورودی از دست می‌رود.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🚀 شروع با ۱۰ امتیاز", callback_data="play_rocket")],
                [InlineKeyboardButton("🔙 بازگشت", callback_data="menu")],
            ]),
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    if action == "play_rocket":
        row = user_row(uid)
        if row["points"] < 10:
            await query.edit_message_text("امتیاز کافی نداری.", reply_markup=back_menu())
            return
        add_points(uid, -10, "ورودی بازی موشک")
        if random.random() < 0.62:
            prize = random.choice([15, 18, 20, 25, 30])
            add_points(uid, prize, "برد بازی موشک")
            result = f"🚀 موشک موفق شد!\n🎉 {prize} امتیاز جایزه گرفتی."
        else:
            result = "💥 موشک سقوط کرد! این بار ورودی بازی رو از دست دادی."
        await query.edit_message_text(
            f"{result}\n🪙 موجودی: {format_points(user_row(uid)['points'])}",
            reply_markup=back_menu(),
        )
        return

    if action == "casino":
        await query.edit_message_text(
            "🎰 **کازینو ZENIX**\n\nهزینه هر دور ۱۰ امتیاز است.\nسه نماد یکسان = جایزه بزرگ!",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🎰 بازی با ۱۰ امتیاز", callback_data="play_casino")],
                [InlineKeyboardButton("🔙 بازگشت", callback_data="menu")],
            ]),
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    if action == "play_casino":
        row = user_row(uid)
        if row["points"] < 10:
            await query.edit_message_text("امتیاز کافی نداری.", reply_markup=back_menu())
            return
        add_points(uid, -10, "ورودی کازینو")
        symbols = ["🍒", "🍋", "🔔", "⭐", "💎"]
        spin = [random.choice(symbols) for _ in range(3)]
        if spin[0] == spin[1] == spin[2]:
            prize = 100
        elif len(set(spin)) == 2:
            prize = 20
        else:
            prize = 0
        if prize:
            add_points(uid, prize, "جایزه کازینو")
            result = f"🎉 برنده شدی! {prize} امتیاز گرفتی."
        else:
            result = "این دور برنده نشدی؛ دوباره تلاش کن."
        await query.edit_message_text(
            f"🎰 {' | '.join(spin)}\n\n{result}\n🪙 موجودی: {format_points(user_row(uid)['points'])}",
            reply_markup=back_menu(),
        )
        return

    if action == "tea":
        now = int(time.time())
        row = user_row(uid)
        remaining = 21600 - (now - row["last_tea"])
        if remaining > 0:
            hours, rem = divmod(remaining, 3600)
            minutes = rem // 60
            await query.edit_message_text(
                f"☕ خوش اومدی به چایخونه!\nچای بعدی رو {hours} ساعت و {minutes} دقیقه دیگه می‌تونی بگیری.",
                reply_markup=back_menu(),
            )
        else:
            with db() as conn:
                conn.execute("UPDATE users SET last_tea=? WHERE user_id=?", (now, uid))
            add_points(uid, TEA_BONUS, "چایخانه")
            await query.edit_message_text(
                f"☕ چای تازه آماده‌ست!\n{TEA_BONUS} امتیاز چایخونه گرفتی.\n"
                f"موجودی: {format_points(user_row(uid)['points'])}",
                reply_markup=back_menu(),
            )
        return

    if action == "help":
        await query.edit_message_text(
            "ℹ️ راهنمای ZENIX\n\n"
            f"🎁 جایزه روزانه: {DAILY_BONUS} امتیاز هر ۲۴ ساعت\n"
            f"👥 دعوت دوست: {REFERRAL_BONUS} امتیاز برای دعوت‌کننده\n"
            f"☕ چایخانه: {TEA_BONUS} امتیاز هر ۶ ساعت\n"
            "🎮 بازی‌ها با امتیاز مجازی هستند و ارزش پولی ندارند.",
            reply_markup=back_menu(),
        )
        return


def main():
    if not BOT_TOKEN:
        raise RuntimeError("متغیر BOT_TOKEN در Environment تنظیم نشده است.")
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("admin", admin_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("addpoints", addpoints_command))
    app.add_handler(CommandHandler("removepoints", removepoints_command))
    app.add_handler(CommandHandler("broadcast", broadcast_command))
    app.add_handler(CallbackQueryHandler(buttons))
    logger.info("ZENIX BOT is running")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
