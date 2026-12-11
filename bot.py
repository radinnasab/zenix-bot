import os
import re
import time
import math
import asyncio
import random
import psycopg
from psycopg.rows import dict_row
import logging

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ForceReply
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
    ApplicationHandlerStop,
)

# -------------------- تنظیمات --------------------
# نکته: توکن را داخل این فایل یا در چت عمومی ننویس.
# در بخش Environment Variables هاست، متغیر BOT_TOKEN را با توکن جدید BotFather پر کن.
# متغیر ADMIN_ID را با آیدی عددی خودت که از دستور /myid می‌گیری پر کن.
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID_RAW = os.getenv("ADMIN_ID", "").strip()
ADMIN_ID = int(ADMIN_ID_RAW) if ADMIN_ID_RAW.isdigit() else None
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

START_BONUS = 100
REFERRAL_BONUS = 500_000_000
DAILY_BONUS = 1_000_000
TEA_BONUS = 5
ZENIX_CHAT_BONUS = 1_000_000
ZENIX_CHAT_COOLDOWN = 5 * 60
ADMIN_QUICK_AMOUNTS = (10_000_000, 50_000_000, 100_000_000)

CURRENCY = "زنیکس پوینت"

# املاک تهران به‌همراه املاک قدیمی کرمان؛ همه قیمت‌ها زنیکس پوینت هستند.
PROPERTIES = {
    "gisha": {"city": "تهران", "name": "گیشا | ویلای ۱", "price": 400_000_000_000, "kind": "🏡 ویلای مستقل لوکس"},
    "gisha_2": {"city": "تهران", "name": "گیشا | ویلای ۲", "price": 400_000_000_000, "kind": "🏡 ویلای مستقل لوکس"},
    "gisha_3": {"city": "تهران", "name": "گیشا | ویلای ۳", "price": 410_000_000_000, "kind": "🏡 ویلای مستقل لوکس"},
    "gisha_4": {"city": "تهران", "name": "💎 گیشا | ویلای دوبلکس VIP", "price": 800_000_000_000, "kind": "🏰 دوبلکس فوق‌لوکس با امکانات ویژه"},
    "gisha_5": {"city": "تهران", "name": "گیشا | ویلای ۵", "price": 350_000_000_000, "kind": "🏡 ویلای مستقل لوکس"},
    "gisha_6": {"city": "تهران", "name": "گیشا | ویلای ۶", "price": 350_000_000_000, "kind": "🏡 ویلای مستقل لوکس"},
    "sattarkhan": {"city": "تهران", "name": "ستارخان", "price": 40_000_000_000, "kind": "🏢 آپارتمان"},
    "niavaran": {"city": "تهران", "name": "نیاوران", "price": 90_000_000_000, "kind": "🏡 پنت‌هاوس"},
    "zafaraniyeh": {"city": "تهران", "name": "زعفرانیه", "price": 100_000_000_000, "kind": "🏰 عمارت لوکس"},
    "saadatabad": {"city": "تهران", "name": "سعادت‌آباد", "price": 75_000_000_000, "kind": "🏢 آپارتمان لوکس"},
    "shahrak_gharb": {"city": "تهران", "name": "شهرک غرب", "price": 80_000_000_000, "kind": "🏡 ویلایی"},
    "pasdaran": {"city": "تهران", "name": "پاسداران", "price": 70_000_000_000, "kind": "🏢 آپارتمان"},
    "vanak": {"city": "تهران", "name": "ونک", "price": 65_000_000_000, "kind": "🏙️ برج مسکونی"},
    "elahieh": {"city": "تهران", "name": "الهیه", "price": 85_000_000_000, "kind": "🏰 پنت‌هاوس"},
    "ekbatan": {"city": "تهران", "name": "شهرک اکباتان", "price": 35_000_000_000, "kind": "🏢 آپارتمان"},
    # املاک قدیمی کرمان برای حفظ مالکیت و اجاره‌های قبلی نگه داشته شده‌اند.
    "kosar": {"city": "کرمان", "name": "میدان کوثر", "price": 10_000_000_000, "kind": "🏢 آپارتمان"},
    "jomhouri": {"city": "کرمان", "name": "میدان جمهوری", "price": 8_000_000_000, "kind": "🏢 آپارتمان"},
    "hem mat": {"city": "کرمان", "name": "شهرک همت", "price": 12_000_000_000, "kind": "🏡 ویلایی"},
    "shahab": {"city": "کرمان", "name": "شهرک شهاب", "price": 5_000_000_000, "kind": "🏢 آپارتمان"},
}
TEHRAN_PROPERTY_KEYS = tuple(k for k, v in PROPERTIES.items() if v["city"] == "تهران")
GISHA_PROPERTY_KEYS = ("gisha", "gisha_2", "gisha_3", "gisha_4", "gisha_5", "gisha_6")
RENT_INTERVAL = 24 * 60 * 60
RENT_PERCENT = 20
MIN_BET = 10
MAX_BET = 1_000_000_000

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# دورهای فعال فقط تا زمان اجرای همین نمونه ربات در حافظه نگهداری می‌شوند.
ACTIVE_ROCKETS = {}


# -------------------- دیتابیس --------------------
class DBConnection:
    """Small SQLite-style adapter backed by Neon PostgreSQL."""
    def __init__(self):
        if not DATABASE_URL:
            raise RuntimeError("متغیر DATABASE_URL برای اتصال به Neon در Render تنظیم نشده است.")
        self.conn = psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=15)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type:
                self.conn.rollback()
            else:
                self.conn.commit()
        finally:
            self.conn.close()
        return False

    def execute(self, sql, params=()):
        sql = sql.replace("?", "%s")
        sql = sql.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
        sql = sql.replace("BIGINT PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
        if "INSERT OR REPLACE INTO active_rockets" in sql:
            sql = sql.replace(
                "INSERT OR REPLACE INTO active_rockets(user_id, bet, started_at, crash_at) VALUES(%s,%s,%s,%s)",
                "INSERT INTO active_rockets(user_id, bet, started_at, crash_at) VALUES(%s,%s,%s,%s) ON CONFLICT (user_id) DO UPDATE SET bet=EXCLUDED.bet, started_at=EXCLUDED.started_at, crash_at=EXCLUDED.crash_at"
            )
        return self.conn.execute(sql, params)

    def rollback(self):
        self.conn.rollback()


def db():
    return DBConnection()


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                points BIGINT NOT NULL DEFAULT 0,
                joined_at BIGINT NOT NULL,
                last_daily BIGINT NOT NULL DEFAULT 0,
                last_tea BIGINT NOT NULL DEFAULT 0,
                last_zenix BIGINT NOT NULL DEFAULT 0,
                referred_by BIGINT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id BIGINT PRIMARY KEY AUTOINCREMENT,
                user_id BIGINT NOT NULL,
                amount BIGINT NOT NULL,
                reason TEXT NOT NULL,
                created_at BIGINT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS active_rockets (
                user_id BIGINT PRIMARY KEY,
                bet BIGINT NOT NULL,
                started_at REAL NOT NULL,
                crash_at REAL NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS homes (
                id BIGINT PRIMARY KEY AUTOINCREMENT,
                user_id BIGINT NOT NULL,
                property_key TEXT NOT NULL,
                bought_at BIGINT NOT NULL,
                rented BIGINT NOT NULL DEFAULT 0,
                next_rent_at BIGINT NOT NULL DEFAULT 0
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS home_listings (
                id BIGINT PRIMARY KEY AUTOINCREMENT,
                home_id BIGINT NOT NULL UNIQUE,
                seller_id BIGINT NOT NULL,
                price BIGINT NOT NULL CHECK (price > 0),
                created_at BIGINT NOT NULL
            )
        """)
        # هر کاربر فقط یک همسر فعال دارد؛ برای هر زوج دو ردیف متقارن نگه می‌داریم.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS marriages (
                user_id BIGINT PRIMARY KEY,
                spouse_id BIGINT NOT NULL UNIQUE,
                married_at BIGINT NOT NULL,
                CHECK (user_id <> spouse_id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS relationship_cooldowns (
                user_id BIGINT PRIMARY KEY,
                last_sex_at BIGINT NOT NULL DEFAULT 0
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS command_cooldowns (
                chat_id BIGINT NOT NULL,
                user_id BIGINT NOT NULL,
                command_key TEXT NOT NULL,
                last_at BIGINT NOT NULL,
                PRIMARY KEY (chat_id, user_id, command_key)
            )
        """)
        # هر واحد تهران فقط یک مالک دارد؛ گیشا چهار ویلای مستقل و قابل خرید دارد.
        keys_sql = ",".join("'" + k.replace("'", "''") + "'" for k in TEHRAN_PROPERTY_KEYS)
        conn.execute("DROP INDEX IF EXISTS homes_one_owner_per_tehran_property")
        conn.execute(f"CREATE UNIQUE INDEX homes_one_owner_per_tehran_property ON homes(property_key) WHERE property_key IN ({keys_sql})")
        # هر بازیکن حداکثر یکی از شش ویلای گیشا را می‌تواند داشته باشد.
        conn.execute("DROP INDEX IF EXISTS homes_one_gisha_villa_per_player")
        conn.execute("CREATE UNIQUE INDEX homes_one_gisha_villa_per_player ON homes(user_id) WHERE property_key IN ('gisha','gisha_2','gisha_3','gisha_4','gisha_5','gisha_6')")
        # افزودن ستون جایزه گفتن «زنیکس» به دیتابیس‌های قدیمی، بدون پاک شدن اطلاعات قبلی.
        columns = {row["column_name"] for row in conn.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name='users'"
        ).fetchall()}
        if "last_zenix" not in columns:
            conn.execute("ALTER TABLE users ADD COLUMN last_zenix BIGINT NOT NULL DEFAULT 0")

        # اگر سرویس وسط بازی ری‌استارت شده باشد، شرط دور نیمه‌تمام برگردانده می‌شود.
        interrupted = conn.execute(
            "SELECT user_id, bet FROM active_rockets"
        ).fetchall()
        for game in interrupted:
            conn.execute(
                "UPDATE users SET points = points + ? WHERE user_id=?",
                (game["bet"], game["user_id"]),
            )
            conn.execute(
                "INSERT INTO transactions(user_id, amount, reason, created_at) VALUES(?,?,?,?)",
                (game["user_id"], game["bet"], "بازپرداخت دور موشک نیمه‌تمام پس از راه‌اندازی مجدد", int(time.time())),
            )
        conn.execute("DELETE FROM active_rockets")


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


def debit_points(user_id, amount, reason):
    """کسر موجودی به شکل اتمی؛ از منفی شدن موجودی جلوگیری می‌کند."""
    with db() as conn:
        cur = conn.execute(
            "UPDATE users SET points = points - ? WHERE user_id=? AND points >= ?",
            (amount, user_id, amount),
        )
        if cur.rowcount != 1:
            return False
        conn.execute(
            "INSERT INTO transactions(user_id, amount, reason, created_at) VALUES(?,?,?,?)",
            (user_id, -amount, reason, int(time.time())),
        )
        return True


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
        add_points(valid_referrer, REFERRAL_BONUS, "پاداش دعوت دوست")
        referral_paid = True
    return True, referral_paid


# -------------------- منوها و ابزارها --------------------
def main_menu():
    # چیدمان دسته‌بندی‌شده برای دسترسی سریع‌تر به بخش‌های اصلی
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🚀  موشک", callback_data="rocket"),
         InlineKeyboardButton("🎰  کازینو", callback_data="casino")],
        [InlineKeyboardButton("💎  کیف پول", callback_data="wallet"),
         InlineKeyboardButton("🎁  جایزه روزانه", callback_data="daily")],
        [InlineKeyboardButton("👥  دعوت دوستان", callback_data="invite"),
         InlineKeyboardButton("🏆  لیگ برترین‌ها", callback_data="leaderboard")],
        [InlineKeyboardButton("☕  چایخانه زنیکس", callback_data="tea"),
         InlineKeyboardButton("📚  راهنما", callback_data="help")],
        [InlineKeyboardButton("🏠  بازار املاک ZENIX", callback_data="homes")],
    ])


def back_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔙 بازگشت به منو", callback_data="menu")]
    ])


def format_points(value):
    return f"{value:,}"


def amount_keyboard(game):
    label = "🚀 موشک" if game == "rocket" else "🎰 اسلات"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("۱۰,۰۰۰", callback_data=f"bet_{game}_10000"),
         InlineKeyboardButton("۱۰۰,۰۰۰", callback_data=f"bet_{game}_100000")],
        [InlineKeyboardButton("۱,۰۰۰,۰۰۰", callback_data=f"bet_{game}_1000000"),
         InlineKeyboardButton("✍️ مبلغ دلخواه", callback_data=f"custom_{game}")],
        [InlineKeyboardButton("🔙 بازگشت", callback_data="menu")],
    ])


def retry_keyboard(game):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔁 انتخاب دوباره مبلغ", callback_data=f"retry_{game}")],
        [InlineKeyboardButton("🪙 مشاهده کیف پول", callback_data="wallet")],
        [InlineKeyboardButton("🔙 منوی اصلی", callback_data="menu")],
    ])


# -------------------- سیستم املاک --------------------
def property_keyboard(city):
    # شهرها جدا نمایش داده می‌شوند و املاک هر شهر از گران‌ترین به ارزان‌ترین مرتب‌اند.
    properties = [(key, prop) for key, prop in PROPERTIES.items() if prop["city"] == city]
    properties.sort(key=lambda item: item[1]["price"], reverse=True)
    rows = [[InlineKeyboardButton(f"🏙️ املاک {city}", callback_data=f"homes_{'tehran' if city == 'تهران' else 'kerman'}")]]
    for key, prop in properties:
        with db() as conn:
            owned = conn.execute("SELECT 1 FROM homes WHERE property_key=? LIMIT 1", (key,)).fetchone()
        price_label = f"{prop['price']//1_000_000_000:,} میلیارد"
        rent_label = f"{prop['price'] * RENT_PERCENT // 100 // 1_000_000_000:,} میلیارد/روز"
        label = f"🔴 فروخته شد | {prop['name']}" if owned else f"🏠 {prop['name']} • خرید {price_label} • اجاره {rent_label}"
        rows.append([InlineKeyboardButton(label, callback_data="home_unavailable" if owned else f"home_buy_{key.replace(' ', '_')}")])
    rows += [
        [InlineKeyboardButton("👑 صاحبان خانه‌ها", callback_data="home_owners"), InlineKeyboardButton("🛍️ بازار فروش بازیکنان", callback_data="home_market")],
        [InlineKeyboardButton("🏘️ خانه‌های من", callback_data="home_mine")],
        [InlineKeyboardButton("🔙 انتخاب شهر", callback_data="homes")],
    ]
    return InlineKeyboardMarkup(rows)

def cities_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🌆 املاک تهران", callback_data="homes_tehran")],
        [InlineKeyboardButton("🌳 املاک کرمان", callback_data="homes_kerman")],
        [InlineKeyboardButton("🏘️ خانه‌های من", callback_data="home_mine")],
        [InlineKeyboardButton("🔙 منوی اصلی", callback_data="menu")],
    ])

def homes_keyboard(user_id):
    with db() as conn:
        homes = conn.execute("SELECT id, property_key, rented, next_rent_at FROM homes WHERE user_id=? ORDER BY id", (user_id,)).fetchall()
        listed = {r["home_id"] for r in conn.execute("SELECT home_id FROM home_listings WHERE seller_id=?", (user_id,)).fetchall()}
    rows = []
    for home in homes:
        prop = PROPERTIES.get(home["property_key"])
        if not prop:
            continue
        status = "🛍️ آگهی فروش" if home["id"] in listed else ("🟢 اجاره به ربات فعال" if home["rented"] else "⚪ آماده استفاده")
        rows.append([InlineKeyboardButton(f"🏠 {prop['name']} | {status}", callback_data=f"home_detail_{home['id']}")])
    rows += [
        [InlineKeyboardButton("🛍️ بازار فروش بازیکنان", callback_data="home_market")],
        [InlineKeyboardButton("🏙️ بازار املاک", callback_data="homes")],
        [InlineKeyboardButton("🔙 منوی اصلی", callback_data="menu")],
    ]
    return InlineKeyboardMarkup(rows), homes

async def home_listing_price_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    home_id = context.user_data.get("awaiting_home_listing_price")
    if not home_id or update.message is None or update.effective_user is None:
        return
    raw = (update.message.text or "").replace(",", "").replace("٬", "").strip()
    if not raw.isdigit() or int(raw) <= 0:
        await update.message.reply_text("❌ قیمت باید یک عدد مثبت باشد. مثال: 60000000000")
        return
    price = int(raw)
    uid = update.effective_user.id
    with db() as conn:
        home = conn.execute("SELECT id, property_key FROM homes WHERE id=? AND user_id=?", (home_id, uid)).fetchone()
        if not home:
            context.user_data.pop("awaiting_home_listing_price", None)
            await update.message.reply_text("این خانه دیگر در مالکیت تو نیست.")
            return
        conn.execute("INSERT INTO home_listings(home_id, seller_id, price, created_at) VALUES(?,?,?,?) ON CONFLICT(home_id) DO UPDATE SET seller_id=EXCLUDED.seller_id, price=EXCLUDED.price, created_at=EXCLUDED.created_at", (home_id, uid, price, int(time.time())))
    context.user_data.pop("awaiting_home_listing_price", None)
    prop = PROPERTIES.get(home["property_key"], {"name": "ملک"})
    await update.message.reply_text(
        f"🛍️ آگهی فروش ثبت شد!\n━━━━━━━━━━━━━━━━━━\n🏠 {prop['name']}\n💰 قیمت پیشنهادی: {format_points(price)} {CURRENCY}\n\nملک در بازار فروش بازیکنان نمایش داده می‌شود. هر بازیکنی بخواهد می‌تواند با همین قیمت آن را بخرد.",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🛍️ مشاهده بازار فروش", callback_data="home_market")], [InlineKeyboardButton("🏘️ خانه‌های من", callback_data="home_mine")]])
    )

async def pay_due_rents(app):
    now = int(time.time())
    with db() as conn:
        due = conn.execute("SELECT id, user_id, property_key, next_rent_at FROM homes WHERE rented=1 AND next_rent_at<=?", (now,)).fetchall()
        for home in due:
            prop = PROPERTIES.get(home["property_key"])
            if not prop:
                continue
            rent = prop["price"] * RENT_PERCENT // 100
            # پرداخت تمام دوره‌های ۲۴ ساعته‌ای که در زمان خاموشی سرویس گذشته‌اند.
            periods = max(1, (now - home["next_rent_at"]) // RENT_INTERVAL + 1)
            total = rent * periods
            conn.execute("UPDATE users SET points=points+? WHERE user_id=?", (total, home["user_id"]))
            conn.execute("INSERT INTO transactions(user_id, amount, reason, created_at) VALUES(?,?,?,?)",
                         (home["user_id"], total, f"اجاره خودکار ملک {prop['name']} ({periods} دوره)", now))
            conn.execute("UPDATE homes SET next_rent_at=? WHERE id=?", (home["next_rent_at"] + periods * RENT_INTERVAL, home["id"]))

async def rental_scheduler(app):
    while True:
        try:
            await pay_due_rents(app)
        except Exception:
            logger.exception("خطا در پرداخت خودکار اجاره املاک")
        await asyncio.sleep(60)

async def post_init(app):
    app.create_task(rental_scheduler(app))

# -------------------- فرمان‌ها --------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if update.message is None or user is None:
        return
    referrer_id = None
    if context.args:
        match = re.fullmatch(r"ref_(\d+)", context.args[0])
        if match:
            referrer_id = int(match.group(1))

    created, referral_paid = register_user(user, referrer_id)
    current = user_row(user.id)
    balance = format_points(current["points"] if current else 0)
    if created:
        welcome = (
            f"🎉 خوش اومدی، {user.first_name or 'قهرمان'}!\n"
            f"🎁 هدیه شروع: **{format_points(START_BONUS)} {CURRENCY}**"
        )
        if referral_paid:
            welcome += f"\n👥 پاداش دعوت برای دوستت ثبت شد: {format_points(REFERRAL_BONUS)} {CURRENCY}"
    else:
        welcome = f"✨ خوش برگشتی، {user.first_name or 'قهرمان'}!"

    chat = update.effective_chat
    if chat and chat.type in ("group", "supergroup"):
        welcome_text = (
            "🐉 **ZENIX | دنیای رقابت و جایزه** 🐉\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"{welcome}\n\n"
            f"💎 موجودی فعلی: **{balance} {CURRENCY}**\n\n"
            "🎮 بازی کن، جایزه جمع کن و در لیگ برترین‌ها بدرخش!\n"
            "💬 هر ۵ دقیقه با گفتن «زنیکس» جایزه گروهی بگیر."
        )
    else:
        welcome_text = (
            "🐉 **به دنیای ZENIX خوش اومدی!** 🐉\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"{welcome}\n\n"
            f"💎 کیف پول: **{balance} {CURRENCY}**\n"
            "🚀 موشک | 🎰 کازینو | 🎁 جایزه روزانه\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "از منوی زیر انتخاب کن و ماجراجویی رو شروع کن:"
        )

    await update.message.reply_text(
        welcome_text,
        reply_markup=main_menu(),
        parse_mode=ParseMode.MARKDOWN,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "🐉📚 **راهنمای کامل ZENIX**\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "🎮 **امکانات پنل اصلی**\n"
        "🚀 موشک: مبلغ شرط را انتخاب کن؛ ضریب بالا می‌رود و پیش از سقوط برداشت بزن.\n"
        "🎰 کازینو: مبلغ را انتخاب کن و با Reply به پیام بازی، ایموجی 🎰 را بفرست.\n"
        "💎 کیف پول: موجودی و چهار تراکنش آخر را ببین.\n"
        "🎁 جایزه روزانه: هر ۲۴ ساعت یک‌بار جایزه بگیر.\n"
        f"👥 دعوت دوستان: با لینک اختصاصی، برای هر عضو جدید {format_points(REFERRAL_BONUS)} {CURRENCY} جایزه بگیر.\n"
        "🏆 لیگ برترین‌ها: رتبه ۱۰ کاربر برتر را ببین.\n"
        "💍 ازدواج: روی پیام یک نفر ریپلای کن و «ازدواج» بفرست؛ اگر هر دو مجرد باشید ازدواج ثبت می‌شود.\n"
        "❤️ رابطه: با نوشتن «سکس» (هر ۲ دقیقه یک‌بار) شوخی متنی اجرا می‌شود؛ صاحب ربات از محدودیت معاف است.\n"
        "💔 طلاق: فقط بنویس «طلاق» تا از همسر ثبت‌شده‌ات جدا شوی.\n"
        "☕ چایخانه: هر ۶ ساعت جایزه چایخانه بگیر.\n"
        "🏠 املاک: شهر کرمان را انتخاب کن، خانه بخر و در صورت تمایل آن را به ربات اجاره بده.\n"
        "   🏡 خانه‌های من: وضعیت اجاره و جزئیات ملک‌هایت را ببین.\n"
        f"   💰 اجاره فعال: هر ۲۴ ساعت {RENT_PERCENT}٪ قیمت خرید خانه به‌صورت خودکار به حسابت واریز می‌شود.\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "⌨️ **دستورهای عمومی**\n"
        "/start — نمایش پنل اصلی\n"
        "/help — نمایش همین راهنمای کامل\n"
        "/grouphelp — راهنمای استفاده در گروه\n"
        "/myid — نمایش آیدی عددی تلگرام\n"
        "/transfer @username AMOUNT — انتقال اعتبار؛ مثال: /transfer @friend 50000\n"
        "در گروه با نوشتن «زنیکس» هر ۵ دقیقه جایزه گروهی بگیر؛ برای دیدن رتبه‌بندی هم «برترین ها» را بفرست.\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "👑 **دستورهای مدیر ربات**\n"
        "/admin — پنل مدیریت\n"
        "/addme AMOUNT یا /charge AMOUNT — شارژ حساب مدیر\n"
        "/stats — آمار کاربران و مجموع موجودی\n"
        "/addpoints USER_ID AMOUNT — افزودن اعتبار به کاربر\n"
        "/removepoints USER_ID AMOUNT — کسر اعتبار از کاربر\n"
        "/broadcast متن پیام — ارسال پیام همگانی\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"🎁 هدیه شروع: {format_points(START_BONUS)} {CURRENCY} | جایزه روزانه: {format_points(DAILY_BONUS)} {CURRENCY}\n"
        f"☕ جایزه چایخانه: {format_points(TEA_BONUS)} {CURRENCY} هر ۶ ساعت | 🐉 جایزه گروهی: {format_points(ZENIX_CHAT_BONUS)} {CURRENCY} هر ۵ دقیقه\n"
        "⚠️ اعتبارها مجازی‌اند و ارزش پول واقعی ندارند.\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "🏙️ **املاک شهر کرمان**\n"
        "🏢 میدان کوثر — ۱۰ میلیارد\n"
        "🏢 میدان جمهوری — ۸ میلیارد\n"
        "🏡 شهرک همت (ویلایی) — ۱۲ میلیارد\n"
        "🏢 شهرک شهاب — ۵ میلیارد"
    )
    await update.message.reply_text(text, reply_markup=main_menu(), parse_mode=ParseMode.MARKDOWN)


async def grouphelp_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🐉 راه‌اندازی ZENIX در گروه\\n\\n"
        "۱) ربات @ZenixPointBot را از طریق Add Members به گروه اضافه کنید.\\n"
        "۲) در گروه دستور /start را بزنید تا منوی بازی نمایش داده شود.\\n"
        "۳) اعضا می‌توانند از دکمه‌های موشک، کازینو، کیف پول و جایزه روزانه استفاده کنند.\\n"
        "۴) برای مبلغ دلخواه، عدد را در پاسخ (Reply) به پیام درخواست مبلغ بفرستید.\\n\\n"
        "ربات برای کارکرد دکمه‌ها نیاز به مدیر بودن در گروه ندارد."
    )


def admin_main_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("👥 فهرست کاربران", callback_data="admin_users_0")],
        [InlineKeyboardButton("💰 شارژ حساب خودم", callback_data="admin_user_" + str(ADMIN_ID))],
        [InlineKeyboardButton("🎁 انتقال به کاربر", callback_data="admin_transfer_start")],
        [InlineKeyboardButton("📊 آمار ربات", callback_data="admin_stats")],
    ])


async def show_admin_panel(message):
    await message.reply_text(
        "👑 **ZENIX CONTROL CENTER**\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "🛡 پنل اختصاصی مدیریت\n"
        "👥 مدیریت کاربران  •  💎 اعتباردهی\n"
        "📊 گزارش و آمار زنده ربات\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "یک بخش را برای ادامه انتخاب کن:",
        reply_markup=admin_main_keyboard(),
        parse_mode=ParseMode.MARKDOWN,
    )


async def panel_start_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message and (update.message.text or "").strip() == "پنل":
        key = f"panel:{update.effective_chat.id}:{update.effective_user.id}"
        now = time.monotonic()
        if now - context.application.bot_data.get(key, 0) < 4:
            return
        context.application.bot_data[key] = now
        await start(update, context)


async def admin_panel_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None or update.effective_user is None:
        return
    if (update.message.text or "").strip() != "پنل مدیریت":
        return
    if ADMIN_ID is None or update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ شما دسترسی مدیریت ندارید.")
        return
    key = f"admin_panel:{update.effective_chat.id}:{update.effective_user.id}"
    now = time.monotonic()
    if now - context.application.bot_data.get(key, 0) < 4:
        return
    context.application.bot_data[key] = now
    register_user(update.effective_user)
    await show_admin_panel(update.message)


async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID is None or update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ شما دسترسی مدیریت ندارید.")
        return
    key = f"admin_panel:{update.effective_chat.id}:{update.effective_user.id}"
    now = time.monotonic()
    if now - context.application.bot_data.get(key, 0) < 4:
        return
    context.application.bot_data[key] = now
    register_user(update.effective_user)
    await show_admin_panel(update.message)


def admin_user_list_keyboard(page=0):
    page_size = 8
    with db() as conn:
        total = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
        users = conn.execute(
            "SELECT user_id, username, first_name, points FROM users ORDER BY points DESC LIMIT ? OFFSET ?",
            (page_size, page * page_size),
        ).fetchall()
    rows = []
    for user in users:
        name = ("@" + user["username"]) if user["username"] else (user["first_name"] or "کاربر")
        label = f"{name[:22]} | {format_points(user['points'])}"
        rows.append([InlineKeyboardButton(label, callback_data=f"admin_user_{user['user_id']}")])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ قبلی", callback_data=f"admin_users_{page-1}"))
    if (page + 1) * page_size < total:
        nav.append(InlineKeyboardButton("بعدی ➡️", callback_data=f"admin_users_{page+1}"))
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton("🔙 پنل مدیریت", callback_data="admin_home")])
    return InlineKeyboardMarkup(rows), total


def admin_amount_keyboard(target_id):
    rows = [
        [InlineKeyboardButton("💎 ۱ میلیون", callback_data=f"admin_give_{target_id}_1000000"),
         InlineKeyboardButton("💎 ۱۰ میلیون", callback_data=f"admin_give_{target_id}_10000000"),
         InlineKeyboardButton("💎 ۵۰ میلیون", callback_data=f"admin_give_{target_id}_50000000")],
        [InlineKeyboardButton("💎 ۱۰۰ میلیون", callback_data=f"admin_give_{target_id}_100000000")],
        [InlineKeyboardButton("✍️ مبلغ دلخواه", callback_data=f"admin_custom_{target_id}")],
        [InlineKeyboardButton("🔙 فهرست کاربران", callback_data="admin_users_0")],
    ]
    return InlineKeyboardMarkup(rows)


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID is None or update.effective_user.id != ADMIN_ID:
        return
    with db() as conn:
        users = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
        points = conn.execute("SELECT COALESCE(SUM(points),0) AS n FROM users").fetchone()["n"]
    await update.message.reply_text(
        f"📊 آمار ZENIX\n👥 کاربران: {users:,}\n🪙 مجموع موجودی: {format_points(points)} {CURRENCY}"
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
    if sign < 0:
        if not debit_points(target_id, amount, "کسر توسط مدیر"):
            await update.message.reply_text("موجودی کاربر کافی نیست.")
            return
    else:
        add_points(target_id, amount, "افزایش توسط مدیر")
    await update.message.reply_text("✅ موجودی کاربر تغییر کرد.")


async def addpoints_command(update, context):
    await change_points_command(update, context, 1)


async def addme_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID is None or update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ این دستور مخصوص مدیر ربات است.")
        return
    if len(context.args) == 0:
        prompt = await update.message.reply_text(
            "💰 چه مقدار زنیکس پوینت به حسابت اضافه کنم؟\\n"
            "فقط عدد را بفرست؛ مثال: 500000",
            reply_markup=ForceReply(selective=True),
        )
        context.user_data["admin_addme_prompt_id"] = prompt.message_id
        return
    if len(context.args) != 1 or not context.args[0].replace(",", "").replace("٬", "").isdigit():
        await update.message.reply_text("فرمت درست: /addme AMOUNT یا فقط /addme")
        return
    amount = int(context.args[0].replace(",", "").replace("٬", ""))
    if amount <= 0 or amount > 10**15:
        await update.message.reply_text("مبلغ نامعتبر است.")
        return
    if user_row(ADMIN_ID) is None:
        register_user(update.effective_user)
    add_points(ADMIN_ID, amount, "شارژ حساب مدیر")
    await update.message.reply_text(
        f"✅ {format_points(amount)} {CURRENCY} به حسابت اضافه شد.\\n"
        f"موجودی جدید: {format_points(user_row(ADMIN_ID)['points'])} {CURRENCY}"
    )


async def myid_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"آیدی عددی تلگرامت: `{update.effective_user.id}`", parse_mode=ParseMode.MARKDOWN)


async def removepoints_command(update, context):
    await change_points_command(update, context, -1)


async def transfer_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """انتقال امن امتیاز به کاربری که قبلاً ربات را Start کرده است."""
    sender_id = update.effective_user.id
    if len(context.args) != 2:
        await update.message.reply_text(
            "فرمت درست:\n/transfer @username AMOUNT\n"
            "مثال: /transfer @friend 50000"
        )
        return

    username = context.args[0].strip().lstrip("@").lower()
    amount_text = context.args[1].replace(",", "").replace("٬", "")
    if not username or not amount_text.isdigit():
        await update.message.reply_text("تگ و مبلغ را درست وارد کن؛ مثال: /transfer @friend 50000")
        return
    amount = int(amount_text)
    if amount <= 0 or amount > 10**15:
        await update.message.reply_text("مبلغ انتقال نامعتبر است.")
        return

    # BEGIN IMMEDIATE از انتقال هم‌زمان و خرج‌کردن دوباره یک موجودی جلوگیری می‌کند.
    try:
        with db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            receiver = conn.execute(
                "SELECT user_id, username FROM users WHERE lower(username)=? LIMIT 1",
                (username,),
            ).fetchone()
            sender = conn.execute(
                "SELECT points FROM users WHERE user_id=?", (sender_id,)
            ).fetchone()
            if receiver is None:
                conn.rollback()
                await update.message.reply_text(
                    "این تگ در ربات پیدا نشد. گیرنده باید یک‌بار ربات را /start کرده باشد و نام کاربری تلگرامش ثبت شده باشد."
                )
                return
            if receiver["user_id"] == sender_id:
                conn.rollback()
                await update.message.reply_text("نمی‌توانی به خودت امتیاز انتقال بدهی.")
                return
            if sender is None or sender["points"] < amount:
                conn.rollback()
                current = sender["points"] if sender else 0
                await update.message.reply_text(
                    f"⛔ موجودی کافی نیست.\nموجودی فعلی: {format_points(current)} {CURRENCY}"
                )
                return

            conn.execute("UPDATE users SET points=points-? WHERE user_id=?", (amount, sender_id))
            conn.execute("UPDATE users SET points=points+? WHERE user_id=?", (amount, receiver["user_id"]))
            now = int(time.time())
            conn.execute(
                "INSERT INTO transactions(user_id, amount, reason, created_at) VALUES(?,?,?,?)",
                (sender_id, -amount, f"انتقال به @{username}", now),
            )
            conn.execute(
                "INSERT INTO transactions(user_id, amount, reason, created_at) VALUES(?,?,?,?)",
                (receiver["user_id"], amount, f"دریافت از کاربر {sender_id}", now),
            )
    except psycopg.Error:
        logger.exception("Point transfer failed")
        await update.message.reply_text("انتقال انجام نشد؛ لطفاً کمی بعد دوباره تلاش کن.")
        return

    await update.message.reply_text(
        f"✅ انتقال با موفقیت انجام شد.\n"
        f"گیرنده: @{username}\n"
        f"مبلغ: {format_points(amount)} {CURRENCY}\n"
        f"موجودی جدید تو: {format_points(user_row(sender_id)['points'])} {CURRENCY}"
    )
    try:
        await context.bot.send_message(
            chat_id=receiver["user_id"],
            text=f"🎁 {format_points(amount)} {CURRENCY} از یک کاربر دریافت کردی.\nموجودی: {format_points(user_row(receiver['user_id'])['points'])} {CURRENCY}",
        )
    except Exception:
        # انتقال ثبت شده؛ ناتوانی در ارسال اعلان نباید انتقال را برگرداند.
        logger.info("Could not notify transfer recipient %s", receiver["user_id"])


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


# -------------------- بازی موشک --------------------
def current_multiplier(started_at):
    elapsed = max(0.0, time.monotonic() - started_at)
    return round(math.exp(0.22 * elapsed), 2)


async def rocket_flight(context: ContextTypes.DEFAULT_TYPE, uid: int):
    """ضریب را تا نقطه سقوط بالا می‌برد و پیام بازی را تازه می‌کند."""
    while uid in ACTIVE_ROCKETS:
        game = ACTIVE_ROCKETS[uid]
        await asyncio.sleep(0.7)
        if uid not in ACTIVE_ROCKETS:
            return
        game = ACTIVE_ROCKETS[uid]
        multiplier = current_multiplier(game["started_at"])

        if multiplier >= game["crash_at"]:
            ACTIVE_ROCKETS.pop(uid, None)
            with db() as conn:
                conn.execute("DELETE FROM active_rockets WHERE user_id=?", (uid,))
            try:
                await context.bot.edit_message_text(
                    f"💥 موشک سقوط کرد!\n"
                    f"ضریب سقوط: {game['crash_at']:.2f}x\n"
                    f"شرط از دست رفت: {format_points(game['bet'])} {CURRENCY}",
                    chat_id=game["chat_id"],
                    message_id=game["message_id"],
                    reply_markup=back_menu(),
                )
            except Exception:
                logger.exception("Could not update crashed rocket message")
            return

        try:
            await context.bot.edit_message_text(
                f"🚀 **ZENIX ROCKET در حال پرواز است!**\n\n"
                f"ضریب فعلی: **{multiplier:.2f}x**\n"
                f"شرط: {format_points(game['bet'])} {CURRENCY}\n"
                f"دریافتی فعلی: {format_points(int(game['bet'] * multiplier))} {CURRENCY}\n\n"
                "قبل از سقوط، دکمه برداشت را بزن.",
                chat_id=game["chat_id"],
                message_id=game["message_id"],
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("💰 برداشت جایزه", callback_data="cashout_rocket")
                ]]),
                parse_mode=ParseMode.MARKDOWN,
            )
        except Exception:
            # خطای ویرایش پیام نباید باعث توقف محاسبه نقطه سقوط شود.
            logger.debug("Rocket live update failed", exc_info=True)


async def begin_rocket(query, context, uid, bet):
    if uid in ACTIVE_ROCKETS:
        await query.edit_message_text("🚀 یک دور موشک فعال داری؛ اول همان دور را تمام کن.")
        return
    if bet < MIN_BET or bet > MAX_BET:
        await query.edit_message_text("مبلغ شرط خارج از محدوده مجاز است.", reply_markup=back_menu())
        return
    if not debit_points(uid, bet, "شرط بازی موشک"):
        await query.edit_message_text("موجودی ZENIX POINT برای این شرط کافی نیست.", reply_markup=back_menu())
        return

    sent = await query.message.reply_text(
        "🚀 **موشک در حال آماده‌سازی است...**\nضریب: **1.00x**",
        parse_mode=ParseMode.MARKDOWN,
    )
    ACTIVE_ROCKETS[uid] = {
        "bet": bet,
        "started_at": time.monotonic(),
        "crash_at": round(random.uniform(5.0, 12.0), 2),
        "chat_id": sent.chat_id,
        "message_id": sent.message_id,
    }
    with db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO active_rockets(user_id, bet, started_at, crash_at) VALUES(?,?,?,?)",
            (uid, bet, time.time(), ACTIVE_ROCKETS[uid]["crash_at"]),
        )
    context.application.create_task(rocket_flight(context, uid))


async def cashout_rocket(query, uid):
    game = ACTIVE_ROCKETS.get(uid)
    if not game:
        await query.answer("دور فعالی پیدا نشد؛ شاید موشک سقوط کرده باشد.", show_alert=True)
        return

    multiplier = current_multiplier(game["started_at"])
    if multiplier >= game["crash_at"]:
        ACTIVE_ROCKETS.pop(uid, None)
        with db() as conn:
            conn.execute("DELETE FROM active_rockets WHERE user_id=?", (uid,))
        try:
            await query.edit_message_text(
                f"💥 موشک سقوط کرد!\nضریب سقوط: {game['crash_at']:.2f}x\n"
                f"شرط {format_points(game['bet'])} {CURRENCY} از دست رفت.",
                reply_markup=back_menu(),
            )
        except Exception:
            pass
        return

    ACTIVE_ROCKETS.pop(uid, None)
    with db() as conn:
        conn.execute("DELETE FROM active_rockets WHERE user_id=?", (uid,))
    prize = int(game["bet"] * multiplier)
    add_points(uid, prize, "برد و برداشت بازی موشک")
    await query.edit_message_text(
        f"🚀 برداشت موفق!\n"
        f"ضریب برداشت: {multiplier:.2f}x\n"
        f"شرط: {format_points(game['bet'])} {CURRENCY}\n"
        f"واریزی: {format_points(prize)} {CURRENCY}\n"
        f"موجودی: {format_points(user_row(uid)['points'])} {CURRENCY}",
        reply_markup=back_menu(),
    )


# -------------------- دریافت مبلغ شارژ مدیر --------------------
async def admin_amount_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None or update.effective_user is None:
        return
    if ADMIN_ID is None or update.effective_user.id != ADMIN_ID:
        return
    self_prompt_id = context.user_data.get("admin_addme_prompt_id")
    target_prompt_id = context.user_data.get("admin_credit_prompt_id")
    transfer_target_prompt_id = context.user_data.get("admin_transfer_target_prompt_id")
    transfer_amount_prompt_id = context.user_data.get("admin_transfer_amount_prompt_id")
    reply = update.message.reply_to_message

    # Step 1: choose the transfer recipient by numeric ID or by replying to their message.
    if transfer_target_prompt_id and reply and (
        reply.message_id == transfer_target_prompt_id
        or (reply.from_user and not reply.from_user.is_bot and reply.from_user.id != ADMIN_ID)
    ):
        recipient = None
        if reply.message_id != transfer_target_prompt_id and reply.from_user:
            recipient = reply.from_user.id
        raw_target = (update.message.text or "").strip()
        if recipient is None and raw_target.isdigit():
            recipient = int(raw_target)
        if recipient is None or recipient == ADMIN_ID or user_row(recipient) is None:
            await update.message.reply_text("⛔ کاربر پیدا نشد. باید قبلاً ربات را /start کرده باشد؛ آیدی عددی بده یا به پیام خودش ریپلای کن.")
            return
        context.user_data.pop("admin_transfer_target_prompt_id", None)
        context.user_data["admin_transfer_target"] = recipient
        prompt = await update.message.reply_text(
            "💸 مبلغ انتقال را بفرست. نمونه: 1میل یا 500هزار یا «همه» برای تمام موجودی مدیر.",
            reply_markup=ForceReply(selective=True),
        )
        context.user_data["admin_transfer_amount_prompt_id"] = prompt.message_id
        return

    # Step 2: enter amount for the selected recipient.
    if transfer_amount_prompt_id and reply and reply.message_id == transfer_amount_prompt_id:
        raw = (update.message.text or "").strip().replace(",", "").replace("٬", "").replace(" ", "").lower()
        recipient = context.user_data.get("admin_transfer_target")
        if raw in ("همه", "all"):
            sender = user_row(ADMIN_ID)
            amount = sender["points"] if sender else 0
        else:
            normalized = raw.replace("میلیون", "میل").replace("میلیارد", "میلیارد")
            match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(میل|هزار|میلیارد)?", normalized)
            if not match:
                await update.message.reply_text("⛔ مبلغ نامعتبر است. مثال: 1میل، 10میل، 500هزار یا همه.")
                return
            number = float(match.group(1))
            unit = match.group(2) or ""
            factor = {"": 1, "هزار": 1_000, "میل": 1_000_000, "میلیارد": 1_000_000_000}[unit]
            amount = int(number * factor)
        if not recipient or user_row(recipient) is None or amount <= 0:
            await update.message.reply_text("⛔ مبلغ یا گیرنده نامعتبر است.")
            return
        if not debit_points(ADMIN_ID, amount, "انتقال مدیر به کاربر"):
            await update.message.reply_text("⛔ موجودی مدیر برای این انتقال کافی نیست.")
            return
        add_points(recipient, amount, "دریافت انتقال از مدیر")
        context.user_data.pop("admin_transfer_target", None)
        context.user_data.pop("admin_transfer_amount_prompt_id", None)
        await update.message.reply_text(
            f"✅ انتقال انجام شد!\\n👤 گیرنده: {recipient}\\n"
            f"💰 مبلغ: {format_points(amount)} {CURRENCY}\\n"
            f"🪙 موجودی مدیر: {format_points(user_row(ADMIN_ID)['points'])}"
        )
        try:
            await context.bot.send_message(recipient, f"🎁 مدیر ZENIX برایت {format_points(amount)} {CURRENCY} فرستاد!")
        except Exception:
            pass
        return

    if not reply:
        return
    is_self = bool(self_prompt_id and reply.message_id == self_prompt_id)
    is_target = bool(target_prompt_id and reply.message_id == target_prompt_id)
    if not (is_self or is_target):
        return
    raw = (update.message.text or "").replace(",", "").replace("٬", "").strip()
    if not raw.isdigit() or int(raw) <= 0 or int(raw) > 10**15:
        await update.message.reply_text("⛔ مبلغ نامعتبر است. فقط یک عدد مثبت بفرست.")
        return
    amount = int(raw)
    target_id = ADMIN_ID if is_self else context.user_data.get("admin_credit_target")
    if not target_id or user_row(target_id) is None:
        await update.message.reply_text("کاربر موردنظر پیدا نشد.")
        return
    add_points(target_id, amount, "شارژ حساب مدیر" if is_self else "شارژ توسط مدیر")
    context.user_data.pop("admin_addme_prompt_id", None)
    context.user_data.pop("admin_credit_prompt_id", None)
    context.user_data.pop("admin_credit_target", None)
    await update.message.reply_text(
        f"✅ {format_points(amount)} {CURRENCY} به حساب کاربر اضافه شد.\n"
        f"موجودی جدید: {format_points(user_row(target_id)['points'])} {CURRENCY}"
    )


# -------------------- نمایش برترین‌ها با نوشتن عبارت در چت --------------------
async def leaderboard_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    with db() as conn:
        leaders = conn.execute(
            "SELECT first_name, username, points FROM users ORDER BY points DESC LIMIT 10"
        ).fetchall()
    lines = ["🏆✨ ۱۰ نفر برتر ZENIX ✨🏆", "━━━━━━━━━━━━━━━━━━"]
    for i, user in enumerate(leaders, 1):
        name = ("@" + user["username"]) if user["username"] else (user["first_name"] or "کاربر")
        lines.append(f"{i}. {name} — {format_points(user['points'])} {CURRENCY}")
    if not leaders:
        lines.append("هنوز کاربری در رتبه‌بندی ثبت نشده است.")
    await update.message.reply_text("\n".join(lines))


# -------------------- ازدواج، رابطه و طلاق در گروه --------------------
RELATIONSHIP_REWARD = 2_000_000
SEX_STICKER_ID = "CAACAgQAAxkBAAFZG6RrHCGcCpW2NxA9b3Xk2thRKyKMvgACvBgAAm-RCFEhPDuJu9c_7T0E"
MARRIAGE_STICKER_ID = "CAACAgQAAxkBAAFZG6hrHCHvJll8Vhz3XJx_SiyfREOFigAC9hYAAhP_CVF9UcGmCqN5SD0E"
NIGERSTAN_STICKER_ID = "CAACAgQAAxkBAAFZHsBrHHHM_c0RfGTLvDRC_CrwYg7-EwAC_xcAAvWkCFE0J5RZYm2vyT0E"

async def relationship_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    actor = update.effective_user
    chat = update.effective_chat
    if msg is None or actor is None or chat is None:
        return
    if chat.type not in ("group", "supergroup"):
        return
    action = (msg.text or "").strip()
    if action not in ("ازدواج", "سکس", "طلاق"):
        return

    actor_row = user_row(actor.id)
    if not actor_row:
        await msg.reply_text("📌 اول در خصوصی ربات دستور /start را بزن تا در ZENIX ثبت شوی.")
        return

    sticker_to_send = None

    # ازدواج تنها دستوری است که باید روی پیام طرف مقابل ریپلای شود.
    if action == "ازدواج":
        reply = msg.reply_to_message
        if reply is None or reply.from_user is None:
            await msg.reply_text("💍 برای ازدواج، روی پیام شخص موردنظرت ریپلای کن و بنویس «ازدواج».")
            return
        target = reply.from_user
        if target.is_bot or target.id == actor.id:
            await msg.reply_text("😅 برای ازدواج باید روی پیام یک کاربر دیگر ریپلای کنی.")
            return
        target_row = user_row(target.id)
        if not target_row:
            await msg.reply_text("📌 طرف مقابل باید یک‌بار در خصوصی ربات دستور /start را بزند تا در ZENIX ثبت شود.")
            return

        with db() as conn:
            actor_marriage = conn.execute(
                "SELECT spouse_id FROM marriages WHERE user_id=?", (actor.id,)
            ).fetchone()
            target_marriage = conn.execute(
                "SELECT spouse_id FROM marriages WHERE user_id=?", (target.id,)
            ).fetchone()
            if actor_marriage:
                result = "💍 تو همین الان متأهلی! اول باید طلاق بگیری."
            elif target_marriage:
                result = f"💍 {target.first_name or 'این کاربر'} متأهله و نمی‌تونه دوباره ازدواج کنه."
            else:
                now = int(time.time())
                conn.execute("SAVEPOINT marriage_create")
                try:
                    conn.execute(
                        "INSERT INTO marriages(user_id, spouse_id, married_at) VALUES(?,?,?)",
                        (actor.id, target.id, now),
                    )
                    conn.execute(
                        "INSERT INTO marriages(user_id, spouse_id, married_at) VALUES(?,?,?)",
                        (target.id, actor.id, now),
                    )
                    conn.execute("RELEASE SAVEPOINT marriage_create")
                    result = (
                        "💍🎉 **مبارکه! ازدواج ثبت شد!**\n"
                        f"❤️ {actor.first_name or 'کاربر'} و {target.first_name or 'کاربر'} از امروز زوج ZENIX هستن."
                    )
                    sticker_to_send = MARRIAGE_STICKER_ID
                except psycopg.errors.UniqueViolation:
                    conn.execute("ROLLBACK TO SAVEPOINT marriage_create")
                    conn.execute("RELEASE SAVEPOINT marriage_create")
                    result = "💍 یکی از شما همین الان با شخص دیگری ازدواج کرده؛ امکان ثبت ازدواج نیست."

    else:
        # برای سکس و طلاق نیازی به ریپلای نیست؛ همسر از دیتابیس پیدا می‌شود.
        with db() as conn:
            actor_marriage = conn.execute(
                "SELECT spouse_id FROM marriages WHERE user_id=?", (actor.id,)
            ).fetchone()
            if not actor_marriage:
                result = "🙂 مجردی! اول باید ازدواج کنی." if action == "سکس" else "💔 مجردی! همسری نداری که ازش طلاق بگیری."
            else:
                spouse_id = int(actor_marriage["spouse_id"])
                spouse_row = conn.execute(
                    "SELECT first_name FROM users WHERE user_id=?", (spouse_id,)
                ).fetchone()
                spouse_name = spouse_row["first_name"] if spouse_row else "همسرت"
                if action == "طلاق":
                    conn.execute("DELETE FROM marriages WHERE user_id IN (?,?)", (actor.id, spouse_id))
                    result = f"💔 **طلاق ثبت شد.**\n{actor.first_name or 'کاربر'} و {spouse_name or 'همسر'} دیگه همسر هم نیستن."
                else:
                    now = int(time.time())
                    cooldown_row = conn.execute(
                        "SELECT last_sex_at FROM relationship_cooldowns WHERE user_id=?",
                        (actor.id,),
                    ).fetchone()
                    last_sex = int(cooldown_row["last_sex_at"]) if cooldown_row else 0
                    remaining = 120 - (now - last_sex)
                    if actor.id != ADMIN_ID and remaining > 0:
                        mins, secs = divmod(remaining, 60)
                        result = f"⏳ برای این بخش باید کمی صبر کنی؛ {mins}:{secs:02d} تا استفاده بعدی مونده."
                    else:
                        for uid in (actor.id, spouse_id):
                            if uid != ADMIN_ID:
                                conn.execute(
                                    "INSERT INTO relationship_cooldowns(user_id,last_sex_at) VALUES(?,?) "
                                    "ON CONFLICT(user_id) DO UPDATE SET last_sex_at=EXCLUDED.last_sex_at",
                                    (uid, now),
                                )
                            conn.execute(
                                "UPDATE users SET points=points+? WHERE user_id=?",
                                (RELATIONSHIP_REWARD, uid),
                            )
                            conn.execute(
                                "INSERT INTO transactions(user_id, amount, reason, created_at) VALUES(?,?,?,?)",
                                (uid, RELATIONSHIP_REWARD, "پاداش رابطه زوج ZENIX", now),
                            )
                        actor_name = actor.first_name or "کاربر"
                        partner_name = spouse_name or "همسرت"
                        result = (
                            f"💞✨ {actor_name} و {partner_name} یه قرار دونفره داشتن!\n"
                            f"❤️ به هر دوی شما {format_points(RELATIONSHIP_REWARD)} {CURRENCY} جایزه رسید."
                        )
                        if ADMIN_ID is not None and ADMIN_ID in (actor.id, spouse_id):
                            babies = random.randint(2, 6)
                            result += f"\n👶🎉 خبر بامزه: صاحب ZENIX و همسرش صاحب {babies} قلو شدن!"
                        sticker_to_send = SEX_STICKER_ID

    await msg.reply_text(result, parse_mode=ParseMode.MARKDOWN)
    if sticker_to_send:
        try:
            await context.bot.send_sticker(
                chat_id=chat.id,
                sticker=sticker_to_send,
                reply_to_message_id=msg.message_id,
            )
        except Exception:
            logger.exception("Could not send relationship sticker")


# -------------------- جایزه گفتن «زنیکس» در گروه --------------------
async def zenix_chat_reward(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None or update.effective_user is None or update.effective_chat is None:
        return
    if update.effective_chat.type not in ("group", "supergroup"):
        return
    user = update.effective_user
    register_user(user)
    now = int(time.time())
    with db() as conn:
        row = conn.execute("SELECT last_zenix FROM users WHERE user_id=?", (user.id,)).fetchone()
        last = row["last_zenix"] if row else 0
        remaining = ZENIX_CHAT_COOLDOWN - (now - last)
        if remaining <= 0:
            conn.execute("UPDATE users SET last_zenix=? WHERE user_id=?", (now, user.id))
    if remaining > 0:
        minutes, seconds = divmod(remaining, 60)
        await update.message.reply_text(
            f"⏳ {user.first_name or 'دوست من'}، هنوز جایزه آماده نیست!\n"
            f"{minutes} دقیقه و {seconds} ثانیه تا جایزه بعدی باقی مانده."
        )
        return
    add_points(user.id, ZENIX_CHAT_BONUS, "جایزه گفتن زنیکس در گروه")
    await update.message.reply_text(
        f"🐉✨ زنیکس صدات رو شنید!\n"
        f"🎁 {format_points(ZENIX_CHAT_BONUS)} {CURRENCY} گرفتی!\n"
        f"🪙 موجودی: {format_points(user_row(user.id)['points'])} {CURRENCY}"
    )


async def casino_emoji_spin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None or update.effective_user is None:
        return
    bet = context.user_data.get("casino_pending_bet")
    reply = update.message.reply_to_message
    if not bet or not reply or reply.message_id != context.user_data.get("casino_prompt_id"):
        return
    if (update.message.text or "").strip() != "🎰":
        return

    uid = update.effective_user.id
    if not debit_points(uid, int(bet), "شرط دستگاه اسلات"):
        context.user_data.pop("casino_pending_bet", None)
        context.user_data.pop("casino_prompt_id", None)
        await update.message.reply_text(
            f"⛔ موجودی کافی نیست.\\nشرط: {format_points(int(bet))} {CURRENCY}\\n"
            f"موجودی: {format_points(user_row(uid)['points'])} {CURRENCY}",
            reply_markup=retry_keyboard("casino"),
        )
        return

    context.user_data.pop("casino_pending_bet", None)
    context.user_data.pop("casino_prompt_id", None)
    dice_msg = await update.message.reply_dice(emoji="🎰")
    value = dice_msg.dice.value
    if value in (1, 22, 43, 64):
        multiplier = 10
    elif value % 4 == 0:
        multiplier = 2
    else:
        multiplier = 0
    prize = int(bet) * multiplier
    if prize:
        add_points(uid, prize, "جایزه دستگاه اسلات")
        outcome = f"🎉 بردی! {multiplier} برابر شرطت را گرفتی."
    else:
        outcome = "😅 این بار گردونه‌ها جور نشدن؛ دوباره شانس‌ات رو امتحان کن."

    await update.message.reply_text(
        "🎰✨ **ZENIX CASINO** ✨🎰\\n\\n"
        f"🎲 نتیجه دستگاه: `{value}`\\n{outcome}\\n"
        f"💰 جایزه: {format_points(prize)} {CURRENCY}\\n"
        f"🪙 موجودی: {format_points(user_row(uid)['points'])} {CURRENCY}",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🎰 بازی دوباره", callback_data="casino")],
            [InlineKeyboardButton("🔙 منوی اصلی", callback_data="menu")],
        ]),
        parse_mode=ParseMode.MARKDOWN,
    )


# -------------------- ورودی مبلغ و چرخاندن اسلات --------------------
async def text_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    game = context.user_data.get("awaiting_bet")
    if not game or update.message is None:
        return
    expected_prompt_id = context.user_data.get("amount_prompt_id")
    if update.effective_chat and update.effective_chat.type in ("group", "supergroup"):
        reply = update.message.reply_to_message
        if not reply or reply.message_id != expected_prompt_id:
            return
    raw = (update.message.text or "").replace(",", "").replace("٬", "").strip()
    if not raw.isdigit():
        await update.message.reply_text("فقط مبلغ را به عدد وارد کن؛ مثال: 50000")
        return
    bet = int(raw)
    if bet < MIN_BET or bet > MAX_BET:
        await update.message.reply_text(
            f"حداقل شرط {format_points(MIN_BET)} و حداکثر {format_points(MAX_BET)} {CURRENCY} است."
        )
        return
    context.user_data.pop("awaiting_bet", None)
    context.user_data.pop("amount_prompt_id", None)

    if game == "rocket":
        if update.effective_user.id in ACTIVE_ROCKETS:
            await update.message.reply_text("یک دور موشک فعال داری.")
            return
        if not debit_points(update.effective_user.id, bet, "شرط بازی موشک"):
            await update.message.reply_text(
                f"⛔ موجودی کافی نیست.\\nشرط انتخابی: {format_points(bet)} {CURRENCY}\\n"
                f"موجودی فعلی: {format_points(user_row(update.effective_user.id)['points'])} {CURRENCY}",
                reply_markup=retry_keyboard("rocket"),
            )
            return
        sent = await update.message.reply_text(
            "🚀 **ZENIX ROCKET شروع شد!**\nضریب: **1.00x**",
            parse_mode=ParseMode.MARKDOWN,
        )
        uid = update.effective_user.id
        ACTIVE_ROCKETS[uid] = {
            "bet": bet,
            "started_at": time.monotonic(),
            "crash_at": round(random.uniform(5.0, 12.0), 2),
            "chat_id": sent.chat_id,
            "message_id": sent.message_id,
        }
        with db() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO active_rockets(user_id, bet, started_at, crash_at) VALUES(?,?,?,?)",
                (uid, bet, time.time(), ACTIVE_ROCKETS[uid]["crash_at"]),
            )
        context.application.create_task(rocket_flight(context, uid))
    else:
        context.user_data["casino_pending_bet"] = bet
        prompt = await update.message.reply_text(
            "🎰✨ **ZENIX CASINO | تالار شانس** ✨🎰\\n\\n"
            f"💎 شرط انتخابی: {format_points(bet)} {CURRENCY}\\n"
            "👇 شکلک زیر را کپی کن و در پاسخ (Reply) به همین پیام بفرست:\\n\\n"
            "🎰\\n\\n🍀 منتظر حرکت تو هستم!",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=back_menu(),
        )
        context.user_data["casino_prompt_id"] = prompt.message_id



# -------------------- دکمه‌ها --------------------
async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    uid = query.from_user.id
    action = query.data
    # تمام دکمه‌های مدیریتی پیش از هر پاسخ دیگری فقط برای صاحب ربات باز می‌شوند.
    if action.startswith("admin_") and (ADMIN_ID is None or uid != ADMIN_ID):
        await query.answer("⛔ شما دسترسی مدیریت ندارید.", show_alert=True)
        return
    await query.answer()
    row = user_row(uid)
    if row is None:
        register_user(query.from_user)
        row = user_row(uid)

    if action == "homes":
        await query.edit_message_text(
            "🏙️✨ **بازار املاک ZENIX** ✨🏙️\n━━━━━━━━━━━━━━━━━━\n"
            "برای جلوگیری از قاطی‌شدن املاک، اول شهر را انتخاب کن.\n"
            "📊 املاک هر شهر از گران‌ترین به ارزان‌ترین مرتب شده‌اند.\n"
            "🏡 گیشا ۶ ویلا دارد: دو ویلا ۴۰۰، یکی ۴۱۰، دو ویلای جدید ۳۵۰ و یک دوبلکس VIP 💎 به قیمت ۸۰۰ میلیارد.\n"
            "💸 فروش فوری به ربات: نصف قیمت پایه | فروش به بازیکنان: قیمت دلخواه تو",
            reply_markup=cities_keyboard(), parse_mode=ParseMode.MARKDOWN)
        return

    if action in ("homes_tehran", "homes_kerman"):
        city = "تهران" if action == "homes_tehran" else "کرمان"
        intro = ("🏡 گیشا: دو ویلا ۴۰۰، یک ویلا ۴۱۰، دو ویلای جدید ۳۵۰ و یک دوبلکس VIP 💎 به قیمت ۸۰۰ میلیارد.\n" if city == "تهران" else "🏘️ این فهرست فقط املاک شهر کرمان را نشان می‌دهد.\n")
        await query.edit_message_text(
            f"🏙️✨ **بازار املاک {city}** ✨🏙️\n━━━━━━━━━━━━━━━━━━\n" + intro +
            "📊 مرتب‌سازی: گران‌ترین به ارزان‌ترین\n"
            "🟥 ملک فروخته‌شده دیگر از ربات قابل خرید نیست.\n"
            "💸 فروش فوری به ربات: نصف قیمت پایه | فروش به بازیکنان: قیمت دلخواه تو\n\n"
            "یک ملک را انتخاب کن:",
            reply_markup=property_keyboard(city), parse_mode=ParseMode.MARKDOWN)
        return

    if action == "home_unavailable":
        await query.answer("🔒 این ملک قبلاً خریداری شده و فقط از بازار بازیکنان ممکن است دوباره فروخته شود.", show_alert=True)
        return

    if action == "home_owners":
        with db() as conn:
            owners = conn.execute("SELECT h.property_key, h.user_id, u.username, u.first_name FROM homes h LEFT JOIN users u ON u.user_id=h.user_id WHERE h.property_key IN (" + ",".join("?" for _ in TEHRAN_PROPERTY_KEYS) + ") ORDER BY CASE h.property_key " + " ".join(f"WHEN '{k}' THEN {PROPERTIES[k]['price']}" for k in TEHRAN_PROPERTY_KEYS) + " ELSE 0 END DESC", TEHRAN_PROPERTY_KEYS).fetchall()
        lines = ["👑🏠 **فهرست صاحبان املاک تهران**", "━━━━━━━━━━━━━━━━━━"]
        if not owners:
            lines.append("هنوز هیچ‌کدام از خانه‌ها خریداری نشده‌اند.")
        for i, owner in enumerate(owners, 1):
            prop = PROPERTIES[owner["property_key"]]
            who = ("@" + owner["username"]) if owner["username"] else (owner["first_name"] or "بازیکن")
            lines.append(f"{i}. **{prop['name']}** — {prop['price']//1_000_000_000} میلیارد\n👤 {who} | آیدی: `{owner['user_id']}`")
        await query.edit_message_text("\n\n".join(lines), parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازار املاک", callback_data="homes")]]))
        return

    if action == "home_market":
        with db() as conn:
            listings = conn.execute("SELECT l.id, l.home_id, l.seller_id, l.price, h.property_key, u.username, u.first_name FROM home_listings l JOIN homes h ON h.id=l.home_id LEFT JOIN users u ON u.user_id=l.seller_id ORDER BY l.price ASC LIMIT 30").fetchall()
        lines = ["🛍️✨ **بازار فروش بازیکنان** ✨🛍️", "━━━━━━━━━━━━━━━━━━", "هر ملک با قیمت ثابت فروشنده عرضه شده؛ برای خرید روی آگهی بزن."]
        rows = []
        if not listings:
            lines.append("\nفعلاً آگهی فروشی ثبت نشده است.")
        for item in listings:
            prop = PROPERTIES.get(item["property_key"], {"name": "ملک"})
            seller = ("@" + item["username"]) if item["username"] else (item["first_name"] or str(item["seller_id"]))
            lines.append(f"\n🏠 **{prop['name']}** | فروشنده: {seller} | قیمت: {format_points(item['price'])}")
            rows.append([InlineKeyboardButton(f"🛒 خرید {prop['name']} | {item['price']//1_000_000_000} میلیارد", callback_data=f"home_listing_buy_{item['id']}")])
        rows += [[InlineKeyboardButton("👑 صاحبان خانه‌ها", callback_data="home_owners")], [InlineKeyboardButton("🔙 بازار املاک", callback_data="homes")]]
        await query.edit_message_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(rows))
        return

    if action == "home_mine":
        keyboard, homes = homes_keyboard(uid)
        if not homes:
            message = "🏠 **خانه‌های من**\n\nهنوز خانه‌ای نخریده‌ای. از بازار املاک یک خانه انتخاب کن!"
        else:
            lines = ["🏠 **املاک من در ZENIX**", "━━━━━━━━━━━━━━━━━━"]
            for home in homes:
                prop = PROPERTIES.get(home["property_key"])
                if prop:
                    status = "🟢 اجاره به ربات فعال" if home["rented"] else "⚪ اجاره داده نشده"
                    lines.append(f"{prop['name']} — {prop['kind']}\n💰 قیمت: {format_points(prop['price'])}\n{status}")
            message = "\n\n".join(lines)
        await query.edit_message_text(message, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN)
        return

    if action.startswith("home_buy_"):
        raw_key = action[len("home_buy_"):]
        key = raw_key if raw_key in PROPERTIES else raw_key.replace("_", " ")
        prop = PROPERTIES.get(key)
        if not prop:
            await query.answer("این ملک پیدا نشد.", show_alert=True)
            return
        rent = prop["price"] * RENT_PERCENT // 100
        await query.edit_message_text(
            f"🏡✨ **پیش‌نمایش خرید ملک** ✨🏡\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"📍 {prop['city']} | **{prop['name']}**\n"
            f"{prop['kind']}\n\n"
            f"💰 **قیمت خرید:** {format_points(prop['price'])} {CURRENCY}\n"
            f"💵 **اجاره به ربات:** {format_points(rent)} {CURRENCY} در هر ۲۴ ساعت\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"❓ **از خرید این ملک مطمئن هستی؟**\n"
            f"با تأیید، مبلغ خرید از کیف پولت کسر می‌شود.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ بله، خرید را تأیید می‌کنم", callback_data=f"home_confirm_{key}")],
                [InlineKeyboardButton("❌ انصراف", callback_data=f"homes_{'tehran' if prop['city'] == 'تهران' else 'kerman'}")],
            ]),
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    if action.startswith("home_confirm_"):
        raw_key = action[len("home_confirm_"):]
        key = raw_key if raw_key in PROPERTIES else raw_key.replace("_", " ")
        prop = PROPERTIES.get(key)
        if not prop:
            await query.answer("این ملک پیدا نشد.", show_alert=True)
            return
        try:
            with db() as conn:
                if key in GISHA_PROPERTY_KEYS:
                    already_has_villa = conn.execute("SELECT 1 FROM homes WHERE user_id=? AND property_key IN ('gisha','gisha_2','gisha_3','gisha_4','gisha_5','gisha_6') LIMIT 1", (uid,)).fetchone()
                    if already_has_villa:
                        raise ValueError("gisha_limit")
                paid = conn.execute("UPDATE users SET points=points-? WHERE user_id=? AND points>=?", (prop["price"], uid, prop["price"]))
                if not paid.rowcount:
                    raise ValueError("balance")
                cur = conn.execute("INSERT INTO homes(user_id, property_key, bought_at) VALUES(?,?,?) RETURNING id", (uid, key, int(time.time())))
                home_id = cur.fetchone()["id"]
                conn.execute("INSERT INTO transactions(user_id, amount, reason, created_at) VALUES(?,?,?,?)", (uid, -prop["price"], f"خرید ملک {prop['name']}", int(time.time())))
        except ValueError as exc:
            if str(exc) == "gisha_limit":
                await query.answer("هر بازیکن فقط می‌تواند صاحب یکی از شش ویلای گیشا باشد.", show_alert=True)
            else:
                await query.answer("موجودی زنیکس پوینتت برای خرید این خانه کافی نیست.", show_alert=True)
            return
        except psycopg.errors.UniqueViolation:
            await query.answer("🔒 این خانه همین الان توسط بازیکن دیگری خریداری شد!", show_alert=True)
            return
        await query.edit_message_text(
            f"🎉 **تبریک! خانه‌ات خریداری شد.**\n━━━━━━━━━━━━━━━━━━\n🏠 {prop['name']}\n{prop['kind']}\n💰 مبلغ خرید: {format_points(prop['price'])} {CURRENCY}\n\nحالا می‌توانی خانه را به ربات اجاره بدهی و هر ۲۴ ساعت ۲۰٪ قیمت خرید را دریافت کنی.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔑 اجاره به ربات", callback_data=f"home_rent_{home_id}")], [InlineKeyboardButton("🏠 خانه‌های من", callback_data="home_mine")], [InlineKeyboardButton("🔙 منوی املاک", callback_data="homes")]]),
            parse_mode=ParseMode.MARKDOWN)
        return

    if action.startswith("home_listing_buy_"):
        listing_id = int(action.rsplit("_", 1)[1])
        try:
            with db() as conn:
                listing = conn.execute("SELECT l.*, h.property_key FROM home_listings l JOIN homes h ON h.id=l.home_id WHERE l.id=? FOR UPDATE", (listing_id,)).fetchone()
                if not listing:
                    raise ValueError("gone")
                if listing["seller_id"] == uid:
                    raise ValueError("self")
                if listing["property_key"] in GISHA_PROPERTY_KEYS:
                    already_has_villa = conn.execute("SELECT 1 FROM homes WHERE user_id=? AND property_key IN ('gisha','gisha_2','gisha_3','gisha_4','gisha_5','gisha_6') LIMIT 1", (uid,)).fetchone()
                    if already_has_villa:
                        raise ValueError("gisha_limit")
                debit = conn.execute("UPDATE users SET points=points-? WHERE user_id=? AND points>=?", (listing["price"], uid, listing["price"]))
                if not debit.rowcount:
                    raise ValueError("balance")
                conn.execute("UPDATE users SET points=points+? WHERE user_id=?", (listing["price"], listing["seller_id"]))
                conn.execute("UPDATE homes SET user_id=?, rented=0, next_rent_at=0 WHERE id=? AND user_id=?", (uid, listing["home_id"], listing["seller_id"]))
                conn.execute("DELETE FROM home_listings WHERE id=?", (listing_id,))
                now = int(time.time())
                prop = PROPERTIES.get(listing["property_key"], {"name": "ملک"})
                conn.execute("INSERT INTO transactions(user_id, amount, reason, created_at) VALUES(?,?,?,?)", (uid, -listing["price"], f"خرید از بازیکن: {prop['name']}", now))
                conn.execute("INSERT INTO transactions(user_id, amount, reason, created_at) VALUES(?,?,?,?)", (listing["seller_id"], listing["price"], f"فروش ملک به بازیکن: {prop['name']}", now))
        except ValueError as exc:
            msg = {"gone": "این آگهی دیگر موجود نیست.", "self": "نمی‌توانی آگهی خودت را بخری.", "balance": "موجودی کافی نداری.", "gisha_limit": "هر بازیکن فقط می‌تواند صاحب یکی از شش ویلای گیشا باشد."}.get(str(exc), "خرید انجام نشد.")
            await query.answer(msg, show_alert=True)
            return
        prop = PROPERTIES.get(listing["property_key"], {"name": "ملک"})
        await query.edit_message_text(f"🎉 خرید با موفقیت انجام شد!\n🏠 {prop['name']} اکنون متعلق به توست.\n💰 مبلغ پرداختی: {format_points(listing['price'])} {CURRENCY}", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏘️ خانه‌های من", callback_data="home_mine")], [InlineKeyboardButton("🛍️ بازار فروش", callback_data="home_market")]]))
        return

    if action.startswith("home_list_"):
        home_id = int(action.rsplit("_", 1)[1])
        with db() as conn:
            home = conn.execute("SELECT id FROM homes WHERE id=? AND user_id=?", (home_id, uid)).fetchone()
            listing = conn.execute("SELECT id FROM home_listings WHERE home_id=?", (home_id,)).fetchone()
        if not home:
            await query.answer("این خانه متعلق به تو نیست.", show_alert=True)
            return
        if listing:
            await query.answer("این خانه از قبل در بازار فروش است.", show_alert=True)
            return
        context.user_data["awaiting_home_listing_price"] = home_id
        await query.message.reply_text("💰 قیمت فروش خانه را به زنیکس پوینت وارد کن.\nمثال: 60000000000\n\nبا ثبت قیمت، آگهی در بازار فروش بازیکنان قرار می‌گیرد.")
        return

    if action.startswith("home_unlist_"):
        home_id = int(action.rsplit("_", 1)[1])
        with db() as conn:
            cur = conn.execute("DELETE FROM home_listings WHERE home_id=? AND seller_id=?", (home_id, uid))
        if not cur.rowcount:
            await query.answer("آگهی پیدا نشد.", show_alert=True)
            return
        await query.edit_message_text("✅ آگهی فروش حذف شد؛ خانه همچنان در مالکیت توست.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏘️ خانه‌های من", callback_data="home_mine")]]))
        return

    if action.startswith("home_sellbot_"):
        home_id = int(action.rsplit("_", 1)[1])
        with db() as conn:
            home = conn.execute("SELECT * FROM homes WHERE id=? AND user_id=? FOR UPDATE", (home_id, uid)).fetchone()
            if not home:
                await query.answer("این خانه متعلق به تو نیست.", show_alert=True)
                return
            prop = PROPERTIES.get(home["property_key"])
            if not prop:
                await query.answer("اطلاعات ملک پیدا نشد.", show_alert=True)
                return
            payout = prop["price"] // 2
            conn.execute("UPDATE users SET points=points+? WHERE user_id=?", (payout, uid))
            conn.execute("DELETE FROM home_listings WHERE home_id=?", (home_id,))
            conn.execute("DELETE FROM homes WHERE id=? AND user_id=?", (home_id, uid))
            conn.execute("INSERT INTO transactions(user_id, amount, reason, created_at) VALUES(?,?,?,?)", (uid, payout, f"فروش فوری به ربات: {prop['name']}", int(time.time())))
        await query.edit_message_text(f"🤝 خانه به ZENIX فروخته شد!\n🏠 {prop['name']}\n💰 مبلغ واریزی (۵۰٪ قیمت پایه): **{format_points(payout)} {CURRENCY}**", parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏘️ خانه‌های من", callback_data="home_mine")], [InlineKeyboardButton("🏙️ بازار املاک", callback_data="homes")]]))
        return

    if action.startswith("home_detail_"):
        home_id = int(action.rsplit("_", 1)[1])
        with db() as conn:
            home = conn.execute("SELECT * FROM homes WHERE id=? AND user_id=?", (home_id, uid)).fetchone()
        if not home:
            await query.answer("این خانه متعلق به حساب تو نیست.", show_alert=True)
            return
        prop = PROPERTIES.get(home["property_key"])
        if not prop:
            return
        status = "🟢 اجاره به ربات فعال" if home["rented"] else "⚪ اجاره داده نشده"
        rent = prop["price"] * RENT_PERCENT // 100
        buttons_row = []
        if not home["rented"]:
            buttons_row.append([InlineKeyboardButton("🔑 اجاره دادن به ربات", callback_data=f"home_rent_{home_id}")])
        else:
            buttons_row.append([InlineKeyboardButton("⏸ توقف اجاره", callback_data=f"home_stop_{home_id}")])
        with db() as conn:
            current_listing = conn.execute("SELECT id, price FROM home_listings WHERE home_id=?", (home_id,)).fetchone()
        if current_listing:
            buttons_row.append([InlineKeyboardButton("❌ حذف آگهی فروش", callback_data=f"home_unlist_{home_id}")])
        else:
            buttons_row.append([InlineKeyboardButton("🛍️ ثبت آگهی با قیمت دلخواه", callback_data=f"home_list_{home_id}")])
        buttons_row.append([InlineKeyboardButton("💸 فروش فوری به ربات (نصف قیمت)", callback_data=f"home_sellbot_{home_id}")])
        buttons_row += [[InlineKeyboardButton("🔙 خانه‌های من", callback_data="home_mine")]]
        await query.edit_message_text(
            f"🏠 **جزئیات ملک**\n━━━━━━━━━━━━━━━━━━\n📍 {prop['city']}، {prop['name']}\n{prop['kind']}\n💰 قیمت خرید: {format_points(prop['price'])} {CURRENCY}\n💵 اجاره هر ۲۴ ساعت: {format_points(rent)} {CURRENCY}\n📋 وضعیت: {status}",
            reply_markup=InlineKeyboardMarkup(buttons_row), parse_mode=ParseMode.MARKDOWN)
        return

    if action.startswith("home_rent_"):
        home_id = int(action.rsplit("_", 1)[1])
        with db() as conn:
            home = conn.execute("SELECT * FROM homes WHERE id=? AND user_id=?", (home_id, uid)).fetchone()
            if not home:
                await query.answer("این خانه متعلق به حساب تو نیست.", show_alert=True)
                return
            if home["rented"]:
                await query.answer("این خانه از قبل به ربات اجاره داده شده است.", show_alert=True)
                return
            next_at = int(time.time()) + RENT_INTERVAL
            conn.execute("UPDATE homes SET rented=1, next_rent_at=? WHERE id=?", (next_at, home_id))
        prop = PROPERTIES[home["property_key"]]
        rent = prop["price"] * RENT_PERCENT // 100
        await query.edit_message_text(
            f"🤝 **قرارداد اجاره با ZENIX فعال شد!**\n━━━━━━━━━━━━━━━━━━\n🏠 {prop['name']}\n💵 مبلغ هر ۲۴ ساعت: **{format_points(rent)} {CURRENCY}**\n⏰ اولین واریز ۲۴ ساعت دیگر انجام می‌شود و پس از آن خودکار به حسابت می‌آید.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 خانه‌های من", callback_data="home_mine")], [InlineKeyboardButton("🔙 منوی اصلی", callback_data="menu")]]), parse_mode=ParseMode.MARKDOWN)
        return

    if action.startswith("home_stop_"):
        home_id = int(action.rsplit("_", 1)[1])
        with db() as conn:
            cur = conn.execute("UPDATE homes SET rented=0, next_rent_at=0 WHERE id=? AND user_id=?", (home_id, uid))
        if not cur.rowcount:
            await query.answer("این خانه متعلق به حساب تو نیست.", show_alert=True)
            return
        await query.edit_message_text("⏸ اجاره این خانه متوقف شد. از این به بعد پرداخت خودکار انجام نمی‌شود.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 خانه‌های من", callback_data="home_mine")]]))
        return

    if action == "admin_home":
        if ADMIN_ID is None or uid != ADMIN_ID:
            await query.answer("⛔ شما دسترسی مدیریت ندارید.", show_alert=True)
            return
        await query.edit_message_text("👑 پنل مدیریت ZENIX", reply_markup=admin_main_keyboard())
        return

    if action.startswith("admin_users_"):
        if ADMIN_ID is None or uid != ADMIN_ID:
            await query.answer("⛔ شما دسترسی مدیریت ندارید.", show_alert=True)
            return
        page = int(action.rsplit("_", 1)[1])
        keyboard, total = admin_user_list_keyboard(page)
        await query.edit_message_text(f"👥 فهرست کاربران ({total} نفر)\nبرای شارژ، یک کاربر را انتخاب کن:", reply_markup=keyboard)
        return

    if action.startswith("admin_user_"):
        if ADMIN_ID is None or uid != ADMIN_ID:
            await query.answer("⛔ شما دسترسی مدیریت ندارید.", show_alert=True)
            return
        target_id = int(action.rsplit("_", 1)[1])
        target = user_row(target_id)
        if target is None:
            await query.answer("کاربر پیدا نشد.", show_alert=True)
            return
        name = target["first_name"] or target["username"] or str(target_id)
        await query.edit_message_text(
            f"👤 کاربر: {name}\n🆔 آیدی: {target_id}\n🪙 موجودی: {format_points(target['points'])} {CURRENCY}\n\nمبلغ شارژ را انتخاب کن:",
            reply_markup=admin_amount_keyboard(target_id),
        )
        return

    if action.startswith("admin_give_"):
        if ADMIN_ID is None or uid != ADMIN_ID:
            await query.answer("⛔ شما دسترسی مدیریت ندارید.", show_alert=True)
            return
        _, _, target_text, amount_text = action.split("_", 3)
        target_id, amount = int(target_text), int(amount_text)
        if user_row(target_id) is None:
            await query.answer("کاربر پیدا نشد.", show_alert=True)
            return
        add_points(target_id, amount, "شارژ توسط مدیر")
        await query.edit_message_text(
            f"✅ {format_points(amount)} {CURRENCY} به حساب کاربر اضافه شد.\nموجودی جدید: {format_points(user_row(target_id)['points'])}",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 پنل مدیریت", callback_data="admin_home")]])
        )
        return

    if action.startswith("admin_custom_"):
        if ADMIN_ID is None or uid != ADMIN_ID:
            await query.answer("⛔ شما دسترسی مدیریت ندارید.", show_alert=True)
            return
        target_id = int(action.rsplit("_", 1)[1])
        if user_row(target_id) is None:
            await query.answer("کاربر پیدا نشد.", show_alert=True)
            return
        prompt = await query.message.reply_text(
            "✍️ مبلغ دلخواه را فقط به عدد و در پاسخ به همین پیام بفرست:",
            reply_markup=ForceReply(selective=True),
        )
        context.user_data["admin_credit_target"] = target_id
        context.user_data["admin_credit_prompt_id"] = prompt.message_id
        return

    if action == "admin_addme":
        if ADMIN_ID is None or uid != ADMIN_ID:
            await query.answer("⛔ شما دسترسی مدیریت ندارید.", show_alert=True)
            return
        target_id = ADMIN_ID
        await query.edit_message_text("💰 شارژ حساب خودت؛ مبلغ را انتخاب کن:", reply_markup=admin_amount_keyboard(target_id))
        return

    if action == "admin_transfer_start":
        if ADMIN_ID is None or uid != ADMIN_ID:
            await query.answer("⛔ این بخش مخصوص مدیر است.", show_alert=True)
            return
        prompt = await query.message.reply_text(
            "🎁 **انتقال از موجودی مدیر**\\n\\n"
            "برای انتخاب گیرنده، یا آیدی عددی او را در پاسخ به این پیام بفرست، "
            "یا در گروه به پیام خودش ریپلای کن و یک پیام دلخواه بفرست.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=ForceReply(selective=True),
        )
        context.user_data["admin_transfer_target_prompt_id"] = prompt.message_id
        return

    if action == "admin_stats":
        if ADMIN_ID is None or uid != ADMIN_ID:
            await query.answer("این بخش مخصوص مدیر است.", show_alert=True)
            return
        with db() as conn:
            users_count = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
            points_total = conn.execute("SELECT COALESCE(SUM(points),0) AS n FROM users").fetchone()["n"]
        await query.message.reply_text(
            f"📊 آمار ZENIX\\n👥 کاربران: {users_count:,}\\n"
            f"🪙 مجموع موجودی: {format_points(points_total)} {CURRENCY}"
        )
        return

    if action == "menu":
        context.user_data.pop("awaiting_bet", None)
        context.user_data.pop("amount_prompt_id", None)
        await query.edit_message_text("🐉 **ZENIX | منوی اصلی**\n━━━━━━━━━━━━━━━━━━\nیکی از بخش‌های زیر رو انتخاب کن:", reply_markup=main_menu())
        return

    if action == "wallet":
        row = user_row(uid)
        with db() as conn:
            recent = conn.execute(
                "SELECT amount, reason, created_at FROM transactions WHERE user_id=? ORDER BY created_at DESC LIMIT 4",
                (uid,),
            ).fetchall()
        history = []
        for item in recent:
            sign = "+" if item["amount"] > 0 else "−"
            history.append(f"{'🟢' if item['amount'] > 0 else '🔴'} {sign}{format_points(abs(item['amount']))} — {item['reason']}")
        history_text = "\n".join(history) if history else "هنوز تراکنشی ثبت نشده است."
        await query.edit_message_text(
            "💎 **کیف پول ZENIX**\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"👤 {query.from_user.first_name or 'کاربر'}\n"
            f"💰 موجودی قابل استفاده:\n**{format_points(row['points'])} {CURRENCY}**\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🧾 **آخرین گردش حساب**\n" + history_text,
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
                f"🎁 تبریک! {format_points(DAILY_BONUS)} {CURRENCY} گرفتی.\n"
                f"موجودی جدید: {format_points(user_row(uid)['points'])} {CURRENCY}",
                reply_markup=back_menu(),
            )
        return

    if action == "invite":
        me = await context.bot.get_me()
        link = f"https://t.me/{me.username}?start=ref_{uid}"
        await query.edit_message_text(
            f"👥 **دعوت دوستان**\n\n"
            f"این لینک رو برای دوستت بفرست:\n{link}\n\n"
            f"با ورود هر دوست جدید از طریق لینک تو، "
            f"{format_points(REFERRAL_BONUS)} {CURRENCY} می‌گیری.",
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
        medals = {1: "🥇", 2: "🥈", 3: "🥉"}
        lines = ["🏆 **تالار افتخار ZENIX** 🏆", "━━━━━━━━━━━━━━━━━━"]
        for i, r in enumerate(leaders, 1):
            name = ("@" + r["username"]) if r["username"] else (r["first_name"] or "کاربر")
            lines.append(f"{medals.get(i, f'{i}.')} **{name}**\n   💎 {format_points(r['points'])} {CURRENCY}")
        if not leaders:
            lines.append("هنوز کسی در جدول ثبت نشده؛ اولین نفر تو باش!")
        lines.append("━━━━━━━━━━━━━━━━━━")
        lines.append("🔥 هر بازی و جایزه تو رو به صدر جدول نزدیک‌تر می‌کنه.")
        await query.edit_message_text(
            "\n".join(lines), reply_markup=back_menu(), parse_mode=ParseMode.MARKDOWN
        )
        return

    if action in ("retry_rocket", "retry_casino"):
        game = "rocket" if action == "retry_rocket" else "casino"
        context.user_data["awaiting_bet"] = game
        title = "🚀 **ZENIX ROCKET**" if game == "rocket" else "🎰 **ZENIX CASINO**"
        await query.edit_message_text(
            f"{title}\\n\\nمبلغ جدید را انتخاب کن یا مبلغ دلخواه را وارد کن.",
            reply_markup=amount_keyboard(game),
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    if action == "rocket":
        context.user_data["awaiting_bet"] = "rocket"
        await query.edit_message_text(
            "🚀 **ZENIX ROCKET | پرواز تا جایزه**\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "💡 هرچه بیشتر صبر کنی، ضریب بالاتر می‌رود؛ اما ریسک سقوط هم بیشتر می‌شود.\n"
            "🎯 در لحظه مناسب برداشت کن و سودت رو ثبت کن.\n\n"
            f"حداقل شرط: {format_points(MIN_BET)} {CURRENCY}\n"
            "👇 مبلغ ورود به پرواز رو انتخاب کن:",
            reply_markup=amount_keyboard("rocket"),
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    if action == "casino":
        context.user_data["awaiting_bet"] = "casino"
        await query.edit_message_text(
            "🎰✨ **ZENIX CASINO | تالار شانس** ✨🎰\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🎲 سه گردونه، یک شانس تازه!\n"
            "بعد از انتخاب مبلغ، 🎰 را در پاسخ به پیام ربات بفرست تا بازی انجام شود.\n\n"
            f"💎 حداقل بازی: {format_points(MIN_BET)} {CURRENCY}\n"
            "👇 مبلغ بازی رو انتخاب کن:",
            reply_markup=amount_keyboard("casino"),
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    if action.startswith("custom_"):
        game = action.split("_", 1)[1]
        context.user_data["awaiting_bet"] = game
        prompt = await query.message.reply_text(
            f"✍️ مبلغ شرط را به عدد وارد کن و به همین پیام پاسخ بده.\\n"
            f"مثال: 50000\\n"
            f"حداقل {format_points(MIN_BET)} و حداکثر {format_points(MAX_BET)} {CURRENCY}.",
            reply_markup=ForceReply(selective=True),
        )
        context.user_data["amount_prompt_id"] = prompt.message_id
        await query.edit_message_text(
            "منتظر مبلغ دلخواه شما هستم. برای لغو، «بازگشت به منو» را بزن.",
            reply_markup=back_menu(),
        )
        return

    if action.startswith("bet_"):
        _, game, amount_text = action.split("_", 2)
        bet = int(amount_text)
        context.user_data.pop("awaiting_bet", None)
        if game == "rocket":
            if uid in ACTIVE_ROCKETS:
                await query.edit_message_text("یک دور موشک فعال داری.", reply_markup=back_menu())
                return
            if not debit_points(uid, bet, "شرط بازی موشک"):
                await query.edit_message_text(
                    f"⛔ موجودی کافی نیست.\\nشرط انتخابی: {format_points(bet)} {CURRENCY}\\n"
                    f"موجودی فعلی: {format_points(user_row(uid)['points'])} {CURRENCY}",
                    reply_markup=retry_keyboard("rocket"),
                )
                return
            sent = await query.message.reply_text(
                "🚀 **ZENIX ROCKET شروع شد!**\nضریب: **1.00x**",
                parse_mode=ParseMode.MARKDOWN,
            )
            ACTIVE_ROCKETS[uid] = {
                "bet": bet,
                "started_at": time.monotonic(),
                "crash_at": round(random.uniform(5.0, 12.0), 2),
                "chat_id": sent.chat_id,
                "message_id": sent.message_id,
            }
            context.application.create_task(rocket_flight(context, uid))
            await query.edit_message_text("🚀 دور موشک شروع شد. پیام بعدی را برای ضریب زنده دنبال کن.")
        else:
            context.user_data["casino_pending_bet"] = bet
            prompt = await query.message.reply_text(
                "🎰✨ **ZENIX CASINO | تالار شانس** ✨🎰\n\n"
                f"💎 شرط انتخابی: {format_points(bet)} {CURRENCY}\n"
                "👇 شکلک زیر را کپی کن و در پاسخ (Reply) به همین پیام بفرست تا دستگاه بچرخد:\n\n"
                "🎰\n\n🍀 شاید این بار شانس با تو باشد!",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=back_menu(),
            )
            context.user_data["casino_prompt_id"] = prompt.message_id
        return

    if action == "cashout_rocket":
        await cashout_rocket(query, uid)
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
                f"☕ چای تازه آماده‌ست!\n{format_points(TEA_BONUS)} {CURRENCY} چایخونه گرفتی.\n"
                f"موجودی: {format_points(user_row(uid)['points'])} {CURRENCY}",
                reply_markup=back_menu(),
            )
        return

    if action == "help":
        help_text = (
            "🐉📚 **راهنمای کامل ZENIX**\n━━━━━━━━━━━━━━━━━━\n"
            "🎮 **امکانات پنل**\n"
            "🚀 موشک: شرط بگذار، ضریب را دنبال کن و پیش از سقوط برداشت بزن.\n"
            "🎰 کازینو: شرط انتخاب کن و با Reply ایموجی 🎰 را بفرست.\n"
            "💎 کیف پول: موجودی و گردش حساب.\n"
            "🎁 جایزه روزانه: هر ۲۴ ساعت.\n"
            f"👥 دعوت دوستان: {format_points(REFERRAL_BONUS)} {CURRENCY} برای هر عضو جدید دعوت‌شده.\n"
            "🏆 لیگ برترین‌ها: رتبه ۱۰ نفر برتر.\n"
            "☕ چایخانه: هر ۶ ساعت.\n"
            "💍 ازدواج: روی پیام کاربر مجرد ریپلای کن و «ازدواج» بفرست.\n"
            "❤️ برای رابطه و 💔 طلاق فقط خود کلمه را در گروه بفرست؛ رابطه هر ۲ دقیقه یک‌بار است (مدیر معاف است).\n"
            "🏠 املاک تهران: از بیشتر محله‌ها یک خانه و از گیشا شش ویلا با قیمت‌های ۴۰۰، ۴۰۰، ۴۱۰، ۸۰۰ (دوبلکس VIP 💎)، ۳۵۰ و ۳۵۰ میلیارد وجود دارد.\n"
            "👑 صاحبان خانه‌ها: نمایش محله و آیدی مالک، مرتب از گران‌ترین.\n"
            "🛍️ بازار بازیکنان: ثبت آگهی با قیمت دلخواه و خرید مستقیم با قیمت ثابت.\n"
            "💸 فروش فوری به ربات: دریافت نصف قیمت پایه خانه.\n"
            f"💰 اجاره املاک: هر ۲۴ ساعت {RENT_PERCENT}٪ قیمت خرید، خودکار به حساب مالک واریز می‌شود.\n"
            "🏘️ خانه‌های من: مشاهده ملک‌ها و وضعیت اجاره یا توقف اجاره.\n"
            "━━━━━━━━━━━━━━━━━━\n⌨️ **دستورهای عمومی**\n"
            "/start — پنل اصلی\n/help — راهنمای کامل\n/grouphelp — راهنمای گروه\n/myid — آیدی عددی\n"
            "/transfer @username AMOUNT — انتقال اعتبار\n"
            "در گروه: «زنیکس» برای جایزه هر ۵ دقیقه و «برترین ها» برای جدول رتبه‌بندی.\n"
            "━━━━━━━━━━━━━━━━━━\n👑 **دستورهای مدیر**\n"
            "/admin — پنل مدیریت\n/addme AMOUNT یا /charge AMOUNT — شارژ مدیر\n"
            "/stats — آمار ربات\n/addpoints USER_ID AMOUNT — افزایش موجودی\n"
            "/removepoints USER_ID AMOUNT — کسر موجودی\n/broadcast متن پیام — پیام همگانی\n"
            "━━━━━━━━━━━━━━━━━━\n🏙️ **بازار املاک تهران**\n"
            "🏠 گیشا ۵۰ | ستارخان ۴۰ | نیاوران ۹۰ | زعفرانیه ۱۰۰ میلیارد\n"
            "🏠 سعادت‌آباد ۷۵ | شهرک غرب ۸۰ | پاسداران ۷۰ | ونک ۶۵ میلیارد\n"
            "🏠 الهیه ۸۵ | اکباتان ۳۵ میلیارد\n"
            "🛍️ فروش به بازیکنان با قیمت دلخواه و فروش فوری به ربات با نصف قیمت پایه\n"
            "⚠️ اعتبارها مجازی‌اند و ارزش پول واقعی ندارند."
        )
        await query.edit_message_text(help_text, reply_markup=back_menu(), parse_mode=ParseMode.MARKDOWN)
        return


async def nigerstan_sticker_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    chat = update.effective_chat
    if msg is None or chat is None or chat.type not in ("group", "supergroup") or not msg.text:
        return
    trigger = "".join(msg.text.casefold().split()).replace("ي", "ی").replace("ك", "ک")
    if trigger not in {"نیگرستان", "نگرستان"}:
        return
    try:
        await context.bot.send_sticker(
            chat_id=chat.id,
            sticker=NIGERSTAN_STICKER_ID,
            reply_to_message_id=msg.message_id,
        )
    except Exception:
        logger.exception("Could not send the Nigerstan sticker")
        await msg.reply_text("استیکر ارسال نشد؛ دسترسی ربات یا شناسه استیکر را بررسی کن.")


async def zenix_soft_pause_guard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if msg is None or user is None or chat is None or not msg.text:
        return

    raw = msg.text.strip().casefold()
    compact = "".join(raw.split()).replace("ي", "ی").replace("ك", "ک")
    pause_words = {
        "زنیکسخاموشخاموش", "زنیکسخاموشخاموشبشه",
        "زنیکسخواموشخواموش", "زنیکسخواموشخواموشبشه",
        "زنیکسخاموش", "زنیکسخواموش",
    }
    resume_words = {"زنیکسروشنروشن", "زنیکسروشنشو", "زنیکسروشن"}
    pause = compact in pause_words
    resume = compact in resume_words
    paused = bool(context.application.bot_data.get("zenix_paused", False))

    if pause or resume:
        if ADMIN_ID is None or user.id != ADMIN_ID:
            if paused:
                raise ApplicationHandlerStop
            return
        context.application.bot_data["zenix_paused"] = pause
        await msg.reply_text(
            "🌙 زنیکس فعلاً خاموش شد. برای روشن کردن بگو «زنیکس روشن روشن»."
            if pause else "☀️ زنیکس دوباره روشن شد!"
        )
        raise ApplicationHandlerStop

    if paused:
        raise ApplicationHandlerStop

    # Persistent atomic throttling also prevents duplicate replies across Render workers.
    throttle_map = {
        "پنل": ("panel", 5),
        "پنلمدیریت": ("admin_panel", 5),
        "سکس": ("sex", 120),
        "ازدواج": ("marriage", 5),
        "طلاق": ("divorce", 5),
    }
    command = throttle_map.get(compact)
    if command:
        command_key, cooldown_seconds = command
        now = int(time.time())
        with db() as conn:
            allowed = conn.execute(
                """
                INSERT INTO command_cooldowns(chat_id, user_id, command_key, last_at)
                VALUES(?,?,?,?)
                ON CONFLICT(chat_id, user_id, command_key)
                DO UPDATE SET last_at=EXCLUDED.last_at
                WHERE command_cooldowns.last_at <= EXCLUDED.last_at - ?
                RETURNING last_at
                """,
                (chat.id, user.id, command_key, now, cooldown_seconds),
            ).fetchone()
        if not allowed:
            raise ApplicationHandlerStop


def main():
    if not BOT_TOKEN:
        raise RuntimeError("متغیر BOT_TOKEN در Environment تنظیم نشده است.")
    init_db()
    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()
    app.add_handler(MessageHandler(filters.ALL, zenix_soft_pause_guard), group=-2)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("grouphelp", grouphelp_command))
    app.add_handler(CommandHandler("admin", admin_command))
    app.add_handler(CommandHandler("myid", myid_command))
    app.add_handler(CommandHandler("addme", addme_command))
    app.add_handler(CommandHandler("charge", addme_command))
    app.add_handler(CommandHandler("transfer", transfer_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("addpoints", addpoints_command))
    app.add_handler(CommandHandler("removepoints", removepoints_command))
    app.add_handler(CommandHandler("broadcast", broadcast_command))
    app.add_handler(MessageHandler(filters.Regex(r"^\s*پنل\s*$"), panel_start_text), group=-1)
    app.add_handler(MessageHandler(filters.Regex(r"^\s*پنل مدیریت\s*$"), admin_panel_text), group=-1)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, home_listing_price_text), group=2)
    app.add_handler(MessageHandler(filters.Regex(r"^\s*(?:ازدواج|سکس|طلاق)\s*$"), relationship_chat), group=-1)
    app.add_handler(MessageHandler(filters.Regex(r"^\s*(?:برترین ها|برترین‌های?|برترینها)\s*$"), leaderboard_text), group=-1)
    app.add_handler(MessageHandler(filters.Regex(r"^\s*زنیکس\s*$"), zenix_chat_reward), group=-1)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, nigerstan_sticker_text), group=-1)
    app.add_handler(MessageHandler(filters.Regex(r"^\s*🎰\s*$"), casino_emoji_spin), group=-1)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, admin_amount_input), group=0)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_amount), group=1)
    app.add_handler(CallbackQueryHandler(buttons))
    logger.info("ZENIX BOT is running")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
