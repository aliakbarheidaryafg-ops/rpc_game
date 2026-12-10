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

# Request timeout in seconds
API_TIMEOUT = 40

# Polling retry delay
POLLING_DELAY = 5

# Shared bot status
bot_running = False
last_error = None
last_success = None

# Stop polling when server shuts down
stop_event = threading.Event()

# HTTP session
session = requests.Session()


# ==========================================
# RUBIKA API
# ==========================================

def api(method, data=None):
    """
    Send a request to Rubika Bot API.
    """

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
    """
    Send a text message to a chat.
    """

    return api(
        "sendMessage",
        {
            "chat_id": str(chat_id),
            "text": str(text)
        }
    )


# ==========================================
# GET UPDATES
# ==========================================

def get_updates(offset_id=None):
    """
    Receive new updates from Rubika.
    """

    data = {
        "limit": 20
    }

    if offset_id is not None:
        data["offset_id"] = str(offset_id)

    return api("getUpdates", data)


# ==========================================
# ADMIN AUTHENTICATION
# ==========================================

def is_admin(user_id):
    """
    Check administrator identity.
    """

    if not ADMIN_ID or not user_id:
        return False

    return str(user_id) == ADMIN_ID


# ==========================================
# ADMIN COMMANDS
# ==========================================

def handle_admin(sender_id, chat_id, text):
    """
    Handle administrator commands.
    """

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
    """
    Process incoming messages.
    """

    # Read message data
    message = (
        update.get("new_message")
        or update.get("message")
        or {}
    )

    if not isinstance(message, dict):
        return

    # Extract chat and sender information
    chat_id = (
        update.get("chat_id")
        or message.get("chat_id")
    )

    sender_id = message.get("sender_id")

    # Extract message text
    text = message.get("text", "")

    if not chat_id:
        return

    if not isinstance(text, str):
        return

    text = text.strip()

    if not text:
        return

    print("Message received:", text)

    # Get user ID
    if text == "/myid":

        send_message(
            chat_id,
            f"شناسه کاربری شما:\n{sender_id}"
        )

        return

    # Handle administrator commands
    if handle_admin(sender_id, chat_id, text):
        return

    # Start command
    if text == "/start":

        send_message(
            chat_id,
            "سلام! 👋\n"
            "به ربات Magic Store خوش آمدی.\n\n"
            "برای تست اتصال دستور /test را ارسال کن."
        )

    # Test command
    elif text == "/test":

        send_message(
            chat_id,
            "اتصال ربات موفق بود! ✅"
        )

    # Unknown commands and messages
    else:

        send_message(
            chat_id,
            "پیام شما دریافت شد."
        )


# ==========================================
# POLLING SYSTEM
# ==========================================

def polling():
    """
    Continuously receive updates from Rubika.
    """

    global bot_running
    global last_error
    global last_success

    offset_id = None

    print("Magic Store Bot Started")

    bot_running = True

    try:

        while not stop_event.is_set():

            try:

                # Receive updates
                result = get_updates(offset_id)

                if not isinstance(result, dict):
                    raise Exception("Invalid updates response")

                updates = result.get("updates", [])

                if not isinstance(updates, list):
                    raise Exception("Invalid updates list")

                # Process received updates
                for update in updates:

                    try:

                        handle_message(update)

                    except Exception as error:

                        print(
                            "Message Error:",
                            error
                        )

                # Update polling offset
                offset_id = result.get(
                    "next_offset_id",
                    offset_id
                )

                # Update health information
                last_success = time.time()
                last_error = None

                # Avoid unnecessary requests
                if not updates:
                    stop_event.wait(1)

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
    """
    Start and stop the bot with FastAPI.
    """

    # Start polling thread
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

    # Stop polling when server shuts down
    stop_event.set()


# ==========================================
# FASTAPI APPLICATION
# ==========================================

app = FastAPI(
    title="Magic Store",
    version="1.0",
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
