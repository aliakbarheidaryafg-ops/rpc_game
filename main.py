import os
import time
import threading
import requests

from contextlib import asynccontextmanager
from fastapi import FastAPI


# ==========================================
# CONFIGURATION
# ==========================================

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = os.getenv("ADMIN_ID", "").strip()

API_URL = f"https://botapi.rubika.ir/v3/{TOKEN}"

API_TIMEOUT = 40
POLLING_DELAY = 3
SEND_INTERVAL = 2

bot_running = False
last_error = None
last_success = None

stop_event = threading.Event()

session = requests.Session()

send_lock = threading.Lock()
last_send_time = 0

# وضعیت انتظار کاربران
user_states = {}

state_lock = threading.Lock()


# ==========================================
# KEYBOARDS
# ==========================================

def main_keyboard():

    return {
        "resize_keyboard": True,
        "one_time_keyboard": False,
        "rows": [

            {
                "buttons": [
                    {
                        "id": "get_id",
                        "type": "Simple",
                        "button_text": "🔎 دریافت شناسه"
                    }
                ]
            },

            {
                "buttons": [
                    {
                        "id": "help",
                        "type": "Simple",
                        "button_text": "📚 راهنما"
                    },
                    {
                        "id": "myid",
                        "type": "Simple",
                        "button_text": "👤 شناسه من"
                    }
                ]
            },

            {
                "buttons": [
                    {
                        "id": "about",
                        "type": "Simple",
                        "button_text": "ℹ️ درباره ربات"
                    }
                ]
            }

        ]
    }


# ==========================================
# API REQUEST
# ==========================================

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
        raise Exception(str(result))

    return result.get("data", {})


# ==========================================
# SEND MESSAGE
# ==========================================

def send_message(
    chat_id,
    text,
    keyboard=None,
    keyboard_type=None
):

    global last_send_time
    global last_error

    with send_lock:

        elapsed = time.time() - last_send_time

        if elapsed < SEND_INTERVAL:
            time.sleep(SEND_INTERVAL - elapsed)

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

        delays = [5, 10, 20, 30]

        for attempt in range(len(delays) + 1):

            try:

                result = api("sendMessage", data)

                last_send_time = time.time()
                last_error = None

                return result

            except Exception as error:

                error_text = str(error)

                if "TOO_REQUESTS" in error_text:

                    if attempt >= len(delays):
                        last_error = error_text
                        raise

                    wait = delays[attempt]

                    print("Rate limit. Waiting:", wait)

                    time.sleep(wait)

                    continue

                last_error = error_text
                raise


# ==========================================
# GET UPDATES
# ==========================================

def get_updates(offset_id=None):

    data = {
        "limit": 10
    }

    if offset_id:
        data["offset_id"] = str(offset_id)

    return api("getUpdates", data)


# ==========================================
# GET CHAT
# ==========================================

def get_chat_id(username):

    result = api(
        "getChat",
        {
            "chat_id": username
        }
    )

    chat = result.get("chat", {})

    if isinstance(chat, dict):

        return (
            chat.get("chat_id")
            or chat.get("id")
        )

    return result.get("chat_id")


# ==========================================
# ADMIN
# ==========================================

def is_admin(user_id):

    return (
        bool(ADMIN_ID)
        and str(user_id) == ADMIN_ID
    )


def admin_panel(chat_id):

    send_message(
        chat_id,
        "🛠 پنل مدیریت FunBox\n\n"
        "وضعیت ربات: فعال ✅\n"
        "سیستم دریافت پیام: فعال\n\n"
        "برای بازگشت از منوی اصلی استفاده کنید.",
        main_keyboard()
    )


# ==========================================
# START MENU
# ==========================================

def start_menu(chat_id):

    send_message(
        chat_id,

        "سلام! 👋\n\n"
        "به FunBox خوش آمدی.\n\n"
        "اینجا مجموعه‌ای از ابزارها و "
        "سرگرمی‌های روبیکا قرار می‌گیره.\n\n"
        "از منوی زیر یک گزینه انتخاب کن:",

        main_keyboard()
    )


# ==========================================
# USER ID
# ==========================================

def show_user_id(chat_id, sender_id):

    send_message(
        chat_id,

        "👤 شناسه کاربری شما:\n\n"
        f"{sender_id}\n\n"
        "می‌تونی شناسه رو کپی کنی."
    )


# ==========================================
# USERNAME SEARCH
# ==========================================

def request_username(chat_id, sender_id):

    with state_lock:

        user_states[str(sender_id)] = "waiting_username"

    send_message(
        chat_id,

        "🔎 دریافت شناسه\n\n"

        "نام کاربری کاربر یا کانال موردنظرت "
        "رو ارسال کن.\n\n"

        "مثال:\n"
        "@username\n\n"

        "برای لغو عملیات /cancel رو بفرست."
    )


def process_username(chat_id, sender_id, username):

    username = username.strip()

    if not username.startswith("@"):

        send_message(
            chat_id,
            "❌ نام کاربری باید با @ شروع بشه."
        )

        return

    if len(username) < 2 or len(username) > 100:

        send_message(
            chat_id,
            "❌ نام کاربری معتبر نیست."
        )

        return

    send_message(
        chat_id,
        "⏳ در حال جستجوی شناسه..."
    )

    try:

        result_id = get_chat_id(username)

        if not result_id:

            send_message(
                chat_id,

                "❌ شناسه پیدا نشد.\n\n"
                "ممکنه نام کاربری اشتباه باشه "
                "یا API روبیکا از جستجوی این حساب پشتیبانی نکنه."
            )

            return

        send_message(
            chat_id,

            "✅ شناسه با موفقیت دریافت شد!\n\n"

            f"🔹 نام کاربری: {username}\n\n"

            "🆔 شناسه:\n"

            f"{result_id}\n\n"

            "برای استفاده، شناسه بالا رو کپی کن.",

            main_keyboard()
        )

    except Exception as error:

        print("Username Error:", error)

        send_message(
            chat_id,

            "❌ دریافت شناسه ناموفق بود.\n\n"

            "دلایل احتمالی:\n"
            "• نام کاربری اشتباه است.\n"
            "• حساب قابل دسترسی نیست.\n"
            "• API روبیکا این جستجو را پشتیبانی نمی‌کند."
        )


# ==========================================
# HELP
# ==========================================

def show_help(chat_id):

    send_message(
        chat_id,

        "📚 راهنمای FunBox\n\n"

        "🔎 دریافت شناسه:\n"
        "نام کاربری با @ ارسال کن.\n\n"

        "👤 شناسه من:\n"
        "شناسه حساب خودت رو دریافت کن.\n\n"

        "/start - منوی اصلی\n"
        "/myid - شناسه کاربری\n"
        "/admin - پنل مدیریت\n"
        "/cancel - لغو عملیات",

        main_keyboard()
    )


# ==========================================
# ABOUT
# ==========================================

def show_about(chat_id):

    send_message(
        chat_id,

        "🎮 FunBox\n\n"

        "مجموعه ابزارها و سرگرمی‌های روبیکا.\n\n"

        "نسخه: 1.0\n"
        "وضعیت: فعال ✅",

        main_keyboard()
    )


# ==========================================
# MESSAGE HANDLER
# ==========================================

def handle_message(update):

    message = (
        update.get("new_message")
        or update.get("message")
        or {}
    )

    if not isinstance(message, dict):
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

    print("Message received:", text)

    user_key = str(sender_id)

    # لغو عملیات
    if text == "/cancel":

        with state_lock:
            user_states.pop(user_key, None)

        send_message(
            chat_id,
            "عملیات لغو شد. ✅",
            main_keyboard()
        )

        return

    # شروع
    if text == "/start":

        with state_lock:
            user_states.pop(user_key, None)

        start_menu(chat_id)

        return

    # شناسه کاربر
    if text == "/myid" or text == "👤 شناسه من":

        show_user_id(chat_id, sender_id)

        return

    # مدیریت
    if text == "/admin":

        if is_admin(sender_id):

            admin_panel(chat_id)

        else:

            send_message(
                chat_id,
                "⛔ دسترسی مدیریت ندارید."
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

    # منوی اصلی
    if text == "🏠 منوی اصلی":

        with state_lock:
            user_states.pop(user_key, None)

        start_menu(chat_id)

        return

    # درخواست شناسه
    if text == "🔎 دریافت شناسه":

        request_username(chat_id, sender_id)

        return

    # بررسی وضعیت کاربر
    with state_lock:

        state = user_states.get(user_key)

    if state == "waiting_username":

        with state_lock:
            user_states.pop(user_key, None)

        process_username(
            chat_id,
            sender_id,
            text
        )

        return

    # ورودی مستقیم username
    if text.startswith("@"):

        process_username(
            chat_id,
            sender_id,
            text
        )

        return

    # پیام ناشناخته
    send_message(
        chat_id,

        "متوجه پیامت نشدم! 🤔\n\n"
        "از دکمه‌های منو استفاده کن.",

        main_keyboard()
    )


# ==========================================
# POLLING
# ==========================================

def polling():

    global bot_running
    global last_error
    global last_success

    offset_id = None

    print("FunBox Started")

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

                        print("Message Error:", error)

                offset_id = result.get(
                    "next_offset_id",
                    offset_id
                )

                last_success = time.time()
                last_error = None

                if not updates:
                    stop_event.wait(2)

            except Exception as error:

                last_error = str(error)

                print("Polling Error:", error)

                stop_event.wait(POLLING_DELAY)

    finally:

        bot_running = False

        print("Polling Stopped")


# ==========================================
# FASTAPI LIFESPAN
# ==========================================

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


# ==========================================
# FASTAPI APP
# ==========================================

app = FastAPI(
    title="FunBox",
    version="1.0",
    lifespan=lifespan
)


# ==========================================
# HOME
# ==========================================

@app.get("/")
def home():

    return {
        "project": "FunBox",
        "version": "1.0",
        "status": "running"
    }


# ==========================================
# HEALTH
# ==========================================

@app.get("/health")
def health():

    return {
        "project": "FunBox",
        "server": "running",
        "token_configured": bool(TOKEN),
        "admin_configured": bool(ADMIN_ID),
        "polling": bot_running,
        "last_success": last_success,
        "last_error": last_error
    }


# ==========================================
# END
# ==========================================
