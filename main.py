import os
import time
import threading
import requests

from fastapi import FastAPI

=========================

CONFIG

=========================

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = os.getenv("ADMIN_ID", "").strip()

API_URL = f"https://botapi.rubika.ir/v3/{TOKEN}"

app = FastAPI(title="Magic Store")

session = requests.Session()

bot_running = False
last_error = None
last_success = None

=========================

RUBIKA API

=========================

def api(method, data=None):

if not TOKEN:
    raise Exception("BOT_TOKEN is missing")

response = session.post(
    f"{API_URL}/{method}",
    json=data or {},
    timeout=40
)

response.raise_for_status()

result = response.json()

if result.get("status") != "OK":
    raise Exception(str(result))

return result.get("data", {})

def send_message(chat_id, text):

return api("sendMessage", {
    "chat_id": str(chat_id),
    "text": str(text)
})

def get_updates(offset_id=None):

data = {"limit": 20}

if offset_id:
    data["offset_id"] = str(offset_id)

return api("getUpdates", data)

=========================

ADMIN

=========================

def is_admin(user_id):

return (
    bool(ADMIN_ID)
    and bool(user_id)
    and str(user_id) == ADMIN_ID
)

def handle_admin(sender_id, chat_id, text):

if text != "/admin":
    return False

if not is_admin(sender_id):
    send_message(chat_id, "شما دسترسی مدیریت ندارید.")
    return True

send_message(chat_id, "پنل مدیریت Magic Store فعال است.")

return True

=========================

MESSAGE HANDLER

=========================

def handle_message(update):

message = update.get("new_message") or {}

if not message:
    return

chat_id = update.get("chat_id")
sender_id = message.get("sender_id")
text = message.get("text", "").strip()

if not chat_id or not text:
    return

print("Message received:", text)

if handle_admin(sender_id, chat_id, text):
    return

if text == "/start":

    send_message(
        chat_id,
        "سلام! 👋\n"
        "به ربات Magic Store خوش آمدی.\n\n"
        "برای تست اتصال دستور /test را ارسال کن."
    )

elif text == "/test":

    send_message(
        chat_id,
        "اتصال ربات موفق بود! ✅"
    )

else:

    send_message(
        chat_id,
        "پیام شما دریافت شد."
    )

=========================

POLLING

=========================

def polling():

global bot_running
global last_error
global last_success

offset_id = None

print("Magic Store Bot Started")

bot_running = True

while True:

    try:

        result = get_updates(offset_id)

        updates = result.get("updates", [])

        for update in updates:

            try:
                handle_message(update)

            except Exception as error:
                print("Message Error:", error)

        offset_id = result.get(
            "next_offset_id",
            offset_id
        )

        last_success = time.time()
        last_error = None

        if not updates:
            time.sleep(1)

    except Exception as error:

        last_error = str(error)

        print("Polling Error:", error)

        time.sleep(5)

=========================

FASTAPI

=========================

@app.on_event("startup")
def startup():

if not TOKEN:
    print("ERROR: BOT_TOKEN is missing")
    return

thread = threading.Thread(
    target=polling,
    daemon=True
)

thread.start()

print("Magic Store Server Started")

@app.get("/")
def home():

return {
    "project": "Magic Store",
    "status": "running"
}

@app.get("/health")
def health():

return {
    "server": "running",
    "token_configured": bool(TOKEN),
    "polling": bot_running,
    "last_success": last_success,
    "last_error": last_error
}
