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

# کنترل فاصله ارسال پیام‌ها
send_lock = threading.Lock()
last_send_time = 0


# ==========================================
# RUBIKA API
# ==========================================

def api(method, data=None):

    if not TOKEN:
        raise Exception("BOT_TOKEN is missing")

    url = f"{API_URL}/{method}"

    response = session.post(
        url,
        json=data or {},
        timeout=API_TIMEOUT
    )

    response.raise_for_status()

    result = response.json()

    if not isinstance(result, dict):
        raise Exception("Invalid API response")

    if result.get("status") != "OK":
        raise Exception(f"Rubika API Error: {result}")

    return result.get("data", {})


# ==========================================
# SEND MESSAGE
# ==========================================

def send_message(chat_id, text):

    global last_send_time
    global last_error

    with send_lock:

        # فاصله بین ارسال پیام‌ها
        elapsed = time.time() - last_send_time

        if elapsed < SEND_INTERVAL:
            time.sleep(SEND_INTERVAL - elapsed)

        # تلاش مجدد در صورت محدودیت روبیکا
        delays = [5, 10, 20, 30]

        for attempt in range(len(delays) + 1):

            try:

                result = api(
                    "sendMessage",
                    {
                        "chat_id": str(chat_id),
                        "text": str(text)
                    }
                )

                last_send_time = time.time()
                last_error = None

                return result

            except Exception as error:

                error_text = str(error)

                if "TOO_REQUESTS" in error_text:

                    if attempt >= len(delays):
                        last_error = error_text
                        raise

                    wait_time = delays[attempt]

                    print(
                        f"Rate limit detected. Waiting {wait_time}s"
                    )

                    time.sleep(wait_time)

                    continue

                last_error = error_text
                raise

        return None


# ==========================================
# GET UPDATES
# ==========================================

def get_updates(offset_id=None):

    data = {
        "limit": 10
    }

    if offset_id is not None:
        data["offset_id"] = str(offset_id)

    return api("getUpdates", data)


# ==========================================
# ADMIN AUTHENTICATION
# ==========================================

def is_admin(user_id):

    if not ADMIN_ID or not user_id:
        return False

    return str(user_id) == ADMIN_ID


# ==========================================
# ADMIN COMMANDS
# ==========================================

def handle_admin(sender_id, chat_id, text):

    if text != "/admin":
        return False

    if not is_admin(sender_id):

        send_message(
            chat_id,
            "شما دسترسی مدیریت ندارید."
        )

        return True

    send_message(
        chat_id,
        "پنل مدیریت Magic Store فعال است. ✅"
    )

    return True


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

    if not chat_id:
        return

    if not isinstance(text, str):
        return

    text = text.strip()

    if not text:
        return

    print("Message received:", text)

    # شناسه کاربر
    if text == "/myid":

        send_message(
            chat_id,
            f"شناسه کاربری شما:\n{sender_id}"
        )

        return

    # دستورات مدیریت
    if handle_admin(sender_id, chat_id, text):
        return

    # شروع ربات
    if text == "/start":

        send_message(
            chat_id,
            "سلام! 👋\n"
            "به ربات Magic Store خوش آمدی.\n\n"
            "برای تست اتصال دستور /test را ارسال کن."
        )

    # تست اتصال
    elif text == "/test":

        send_message(
            chat_id,
            "اتصال ربات موفق بود! ✅"
        )

    # پیام‌های ناشناخته
    else:

        send_message(
            chat_id,
            "پیام شما دریافت شد."
        )


# ==========================================
# POLLING SYSTEM
# ==========================================

def polling():

    global bot_running
    global last_error
    global last_success

    offset_id = None

    print("Magic Store Bot Started")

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

                # پردازش ترتیبی پیام‌ها
                for update in updates:

                    if stop_event.is_set():
                        break

                    try:

                        handle_message(update)

                    except Exception as error:

                        last_error = str(error)

                        print(
                            "Message Error:",
                            error
                        )

                # به‌روزرسانی شناسه آخرین پیام
                offset_id = result.get(
                    "next_offset_id",
                    offset_id
                )

                last_success = time.time()

                # در صورت خالی بودن پیام‌ها کمی صبر کن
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

        print("Polling Stopped")


# ==========================================
# FASTAPI LIFECYCLE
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

        print("Magic Store Server Started")

    else:

        print("ERROR: BOT_TOKEN is missing")

    yield

    stop_event.set()


# ==========================================
# FASTAPI APPLICATION
# ==========================================

app = FastAPI(
    title="Magic Store",
    version="1.1",
    lifespan=lifespan
)


# ==========================================
# HOME ROUTE
# ==========================================

@app.get("/")
def home():

    return {
        "project": "Magic Store",
        "status": "running"
    }


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/health")
def health():

    return {
        "project": "Magic Store",
        "server": "running",
        "token_configured": bool(TOKEN),
        "admin_configured": bool(ADMIN_ID),
        "polling": bot_running,
        "last_success": last_success,
        "last_error": last_error
    }


# ==========================================
# END OF FILE
# ==========================================
