import os
import time
import threading
import requests

from collections import OrderedDict
from contextlib import asynccontextmanager
from fastapi import FastAPI


# ==================================================
# CONFIG
# ==================================================

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = os.getenv("ADMIN_ID", "").strip()

API_URL = f"https://botapi.rubika.ir/v3/{TOKEN}"

API_TIMEOUT = 25
POLLING_DELAY = 3
SEND_INTERVAL = 2

MAX_PROCESSED = 5000

bot_running = False
last_error = None
last_success = None

stop_event = threading.Event()

session = requests.Session()

send_lock = threading.Lock()
poll_lock = threading.Lock()
state_lock = threading.Lock()
processed_lock = threading.Lock()

last_send_time = 0

user_states = {}

# ذخیره شناسه پیام‌های پردازش‌شده
processed_messages = OrderedDict()


# ==================================================
# MESSAGE DEDUPLICATION
# ==================================================

def get_update_key(update):

    message = (
        update.get("new_message")
        or update.get("message")
        or {}
    )

    if not isinstance(message, dict):
        return None

    message_id = message.get("message_id")

    if message_id:
        return str(message_id)

    return None


def already_processed(update):

    key = get_update_key(update)

    if not key:
        return False

    with processed_lock:

        if key in processed_messages:
            return True

        processed_messages[key] = time.time()

        while len(processed_messages) > MAX_PROCESSED:
            processed_messages.popitem(last=False)

    return False


# ==================================================
# KEYBOARDS
# ==================================================

def make_button(button_id, title):

    return {
        "id": button_id,
        "type": "Simple",
        "button_text": title
    }


def main_keyboard():

    return {
        "resize_keyboard": True,
        "one_time_keyboard": False,
        "rows": [
            {
                "buttons": [
                    make_button(
                        "get_id",
                        "🔎 دریافت شناسه"
                    )
                ]
            },
            {
                "buttons": [
                    make_button(
                        "help",
                        "📚 راهنما"
                    ),
                    make_button(
                        "myid",
                        "👤 شناسه من"
                    )
                ]
            },
            {
                "buttons": [
                    make_button(
                        "about",
                        "ℹ️ درباره ربات"
                    )
                ]
            }
        ]
    }


def admin_keyboard():

    return {
        "resize_keyboard": True,
        "one_time_keyboard": False,
        "rows": [
            {
                "buttons": [
                    make_button(
                        "admin_status",
                        "📊 وضعیت ربات"
                    )
                ]
            },
            {
                "buttons": [
                    make_button(
                        "admin_users",
                        "👥 وضعیت مدیر"
                    )
                ]
            },
            {
                "buttons": [
                    make_button(
                        "home",
                        "🏠 منوی اصلی"
                    )
                ]
            }
        ]
    }


# ==================================================
# API
# ==================================================

def api(method, data=None):

    if not TOKEN:
        raise Exception("BOT_TOKEN is missing")

    response = session.post(
        f"{API_URL}/{method}",
        json=data or {},
        timeout=API_TIMEOUT
    )

    response.raise_for_status()

    result = response.json()

    if not isinstance(result, dict):
        raise Exception("Invalid API response")

    if result.get("status") != "OK":

        raise Exception(
            f"Rubika API Error: {result}"
        )

    return result.get("data", {})


# ==================================================
# SEND MESSAGE
# ==================================================

def send_message(
    chat_id,
    text,
    keyboard=None,
    keyboard_type=None
):

    global last_send_time
    global last_error

    if not chat_id:
        return None

    with send_lock:

        elapsed = time.time() - last_send_time

        if elapsed < SEND_INTERVAL:

            time.sleep(
                SEND_INTERVAL - elapsed
            )

        data = {
            "chat_id": str(chat_id),
            "text": str(text)
        }

        if keyboard:

            if keyboard_type == "inline":

                data["inline_keypad"] = keyboard

            else:

                data["chat_keypad"] = keyboard
                data["chat_keypad_type"] = "New"

        elif keyboard_type == "remove":

            data["chat_keypad_type"] = "Remove"

        try:

            result = api(
                "sendMessage",
                data
            )

            last_send_time = time.time()
            last_error = None

            return result

        except Exception as error:

            error_text = str(error)

            if "TOO_REQUESTS" in error_text:

                print(
                    "Send rate limit:",
                    error_text
                )

            last_error = error_text

            print(
                "Send Error:",
                error_text
            )

            return None


# ==================================================
# GET UPDATES
# ==================================================

def get_updates(offset_id=None):

    data = {
        "limit": 10
    }

    if offset_id:
        data["offset_id"] = str(offset_id)

    return api(
        "getUpdates",
        data
    )


# ==================================================
# ADMIN
# ==================================================

def is_admin(sender_id):

    if not ADMIN_ID:
        return False

    return (
        str(sender_id).strip()
        == ADMIN_ID
    )


def admin_panel(chat_id):

    send_message(
        chat_id,

        "👑 به پنل مدیریت FunBox خوش آمدی.\n\n"
        "از گزینه‌های زیر استفاده کن.",

        admin_keyboard()
    )


def admin_status(chat_id):

    status = (
        "فعال ✅"
        if bot_running
        else "غیرفعال ❌"
    )

    error = last_error or "بدون خطا"

    send_message(
        chat_id,

        "📊 وضعیت ربات\n\n"
        f"وضعیت Polling: {status}\n"
        f"آخرین خطا: {error}\n"
        f"شناسه مدیر تنظیم شده: "
        f"{'بله' if ADMIN_ID else 'خیر'}",

        admin_keyboard()
    )


def admin_info(chat_id):

    send_message(
        chat_id,

        "👥 اطلاعات مدیریت\n\n"
        "شناسایی مدیر: فعال ✅\n"
        "سطح دسترسی: مدیر اصلی\n"
        "دسترسی کاربران عادی: محدود",

        admin_keyboard()
    )


# ==================================================
# START MENU
# ==================================================

def start_menu(chat_id):

    send_message(
        chat_id,

        "سلام! 👋\n\n"
        "به FunBox خوش آمدی.\n\n"
        "مجموعه‌ای از ابزارها و سرگرمی‌های روبیکا.\n\n"
        "از منوی زیر استفاده کن:",

        main_keyboard()
    )


# ==================================================
# USER ID
# ==================================================

def show_user_id(chat_id, sender_id):

    send_message(
        chat_id,

        "👤 شناسه کاربری شما:\n\n"
        f"{sender_id}\n\n"
        "این شناسه برای شناسایی حساب شما استفاده می‌شود.",

        main_keyboard()
    )


# ==================================================
# USERNAME SEARCH
# ==================================================

def get_chat_id(username):

    result = api(
        "getChat",
        {
            "chat_id": username
        }
    )

    chat = result.get("chat", {})

    if not isinstance(chat, dict):
        return None

    return (
        chat.get("chat_id")
        or chat.get("user_id")
        or chat.get("id")
    )


def request_username(chat_id, sender_id):

    with state_lock:

        user_states[str(sender_id)] = {
            "state": "waiting_username",
            "time": time.time()
        }

    send_message(
        chat_id,

        "🔎 دریافت شناسه\n\n"
        "نام کاربری کاربر یا کانال را بفرست.\n\n"
        "مثال:\n"
        "@username\n\n"
        "برای لغو /cancel را ارسال کن.",

        main_keyboard()
    )


def process_username(chat_id, username):

    username = username.strip()

    if not username.startswith("@"):

        send_message(
            chat_id,
            "❌ نام کاربری باید با @ شروع شود.",
            main_keyboard()
        )

        return

    if len(username) < 2 or len(username) > 100:

        send_message(
            chat_id,
            "❌ طول نام کاربری معتبر نیست.",
            main_keyboard()
        )

        return

    send_message(
        chat_id,
        "⏳ در حال بررسی نام کاربری..."
    )

    try:

        result_id = get_chat_id(username)

        if not result_id:

            send_message(
                chat_id,

                "❌ شناسه دریافت نشد.\n\n"
                "ممکن است API روبیکا از جستجوی "
                "مستقیم نام کاربری پشتیبانی نکند.\n\n"
                "در این صورت باید شناسه از طریق "
                "یک چت یا آپدیت قابل دسترسی دریافت شود.",

                main_keyboard()
            )

            return

        send_message(
            chat_id,

            "✅ اطلاعات دریافت شد.\n\n"
            f"نام کاربری: {username}\n\n"
            f"شناسه:\n{result_id}",

            main_keyboard()
        )

    except Exception as error:

        print(
            "Username Lookup Error:",
            error
        )

        send_message(
            chat_id,

            "❌ دریافت شناسه ناموفق بود.\n\n"
            "پاسخ API:\n"
            f"{str(error)[:700]}",

            main_keyboard()
        )


# ==================================================
# HELP
# ==================================================

def show_help(chat_id):

    send_message(
        chat_id,

        "📚 راهنمای FunBox\n\n"
        "🔎 دریافت شناسه:\n"
        "نام کاربری با @ ارسال کن.\n\n"
        "👤 شناسه من:\n"
        "شناسه حساب خودت را دریافت کن.\n\n"
        "/start - منوی اصلی\n"
        "/myid - شناسه کاربری\n"
        "/admin - پنل مدیریت\n"
        "/cancel - لغو عملیات",

        main_keyboard()
    )


# ==================================================
# ABOUT
# ==================================================

def show_about(chat_id):

    send_message(
        chat_id,

        "🎮 FunBox\n\n"
        "مجموعه ابزارها و سرگرمی‌های روبیکا.\n\n"
        "نسخه: 1.1\n"
        "وضعیت: فعال ✅",

        main_keyboard()
    )


# ==================================================
# EXTRACT MESSAGE
# ==================================================

def extract_message(update):

    message = (
        update.get("new_message")
        or update.get("message")
        or {}
    )

    if not isinstance(message, dict):
        return None

    return message


# ==================================================
# MESSAGE HANDLER
# ==================================================

def handle_message(update):

    if not isinstance(update, dict):
        return

    if already_processed(update):
        print("Duplicate update ignored")
        return

    message = extract_message(update)

    if not message:
        return

    chat_id = (
        update.get("chat_id")
        or message.get("chat_id")
    )

    sender_id = message.get("sender_id")

    text = message.get("text", "")

    if not chat_id or not sender_id:
        return

    if not isinstance(text, str):
        return

    text = text.strip()

    if not text:
        return

    user_key = str(sender_id)

    admin = is_admin(sender_id)

    print(
        "Message:",
        text[:100],
        "| Admin:",
        admin
    )

    # لغو عملیات
    if text == "/cancel":

        with state_lock:
            user_states.pop(user_key, None)

        send_message(
            chat_id,
            "عملیات لغو شد. ✅",
            admin_keyboard() if admin else main_keyboard()
        )

        return

    # شروع
    if text == "/start":

        with state_lock:
            user_states.pop(user_key, None)

        if admin:
            admin_panel(chat_id)
        else:
            start_menu(chat_id)

        return

    # پنل مدیریت
    if text == "/admin":

        if admin:
            admin_panel(chat_id)
        else:
            send_message(
                chat_id,
                "⛔ دسترسی مدیریت ندارید.",
                main_keyboard()
            )

        return

    # منوی اصلی
    if text == "🏠 منوی اصلی":

        with state_lock:
            user_states.pop(user_key, None)

        start_menu(chat_id)

        return

    # دستورات مخصوص مدیر
    if text == "📊 وضعیت ربات":

        if admin:
            admin_status(chat_id)
        else:
            send_message(
                chat_id,
                "⛔ دسترسی ندارید."
            )

        return

    if text == "👥 وضعیت مدیر":

        if admin:
            admin_info(chat_id)
        else:
            send_message(
                chat_id,
                "⛔ دسترسی ندارید."
            )

        return

    # شناسه کاربر
    if text in ("/myid", "👤 شناسه من"):

        show_user_id(
            chat_id,
            sender_id
        )

        return

    # راهنما
    if text == "📚 راهنما":

        show_help(chat_id)

        return

    # درباره
    if text == "ℹ️ درباره ربات":

        show_about(chat_id)

        return

    # جستجوی شناسه
    if text == "🔎 دریافت شناسه":

        request_username(
            chat_id,
            sender_id
        )

        return

    # بررسی وضعیت انتظار
    with state_lock:

        state_data = user_states.get(user_key)

    if state_data:

        if (
            state_data.get("state")
            == "waiting_username"
        ):

            with state_lock:
                user_states.pop(user_key, None)

            process_username(
                chat_id,
                text
            )

            return

    # ورود مستقیم نام کاربری
    if text.startswith("@"):

        process_username(
            chat_id,
            text
        )

        return

    # پیام ناشناخته
    send_message(
        chat_id,

        "متوجه پیامت نشدم! 🤔\n\n"
        "از دکمه‌های منو استفاده کن.",

        admin_keyboard() if admin else main_keyboard()
    )


# ==================================================
# POLLING
# ==================================================

def polling():

    global bot_running
    global last_error
    global last_success

    if not poll_lock.acquire(blocking=False):

        print("Polling already running")
        return

    offset_id = None

    print("FunBox Polling Started")

    bot_running = True

    try:

        while not stop_event.is_set():

            try:

                result = get_updates(offset_id)

                if not isinstance(result, dict):
                    raise Exception("Invalid updates response")

                updates = result.get("updates", [])

                if not isinstance(updates, list):
                    raise Exception("Invalid updates list")

                for update in updates:

                    if stop_event.is_set():
                        break

                    try:

                        handle_message(update)

                    except Exception as error:

                        last_error = str(error)

                        print(
                            "Message Handler Error:",
                            error
                        )

                next_offset = result.get(
                    "next_offset_id"
                )

                if next_offset:

                    offset_id = str(next_offset)

                last_success = time.time()

                if not updates:

                    stop_event.wait(2)

            except Exception as error:

                last_error = str(error)

                print(
                    "Polling Error:",
                    error
                )

                stop_event.wait(POLLING_DELAY)

    finally:

        bot_running = False

        poll_lock.release()

        print("FunBox Polling Stopped")


# ==================================================
# FASTAPI LIFESPAN
# ==================================================

@asynccontextmanager
async def lifespan(app):

    if TOKEN:

        stop_event.clear()

        thread = threading.Thread(
            target=polling,
            daemon=True
        )

        thread.start()

        print("FunBox Server Started")

    else:

        print("ERROR: BOT_TOKEN is missing")

    yield

    stop_event.set()


# ==================================================
# FASTAPI
# ==================================================

app = FastAPI(
    title="FunBox",
    version="1.1",
    lifespan=lifespan
)


# ==================================================
# HOME
# ==================================================

@app.get("/")
def home():

    return {
        "project": "FunBox",
        "version": "1.1",
        "status": "running"
    }


# ==================================================
# HEALTH
# ==================================================

@app.get("/health")
def health():

    return {
        "project": "FunBox",
        "version": "1.1",
        "server": "running",
        "token_configured": bool(TOKEN),
        "admin_configured": bool(ADMIN_ID),
        "polling": bot_running,
        "last_success": last_success,
        "last_error": last_error
    }


# ==================================================
# END
# ==================================================
