import time
from rubika import get_updates, send_message
from admin import handle_admin
from database import init_db

def handle_message(message):
    sender = message.get("sender_id")
    text = message.get("text", "")
    chat = message.get("chat_id")

    if not chat:
        return

    if handle_admin(sender, chat, text):
        return

    if text == "/start":
        send_message(chat, "سلام! ربات Magic Store فعاله.")
    elif text == "/test":
        send_message(chat, "اتصال ربات موفق بود!")

def start_bot():
    init_db()
    last_id = None

    print("Magic Store Bot Started")

    while True:
        try:
            updates = get_updates(last_id)

            for update in updates:
                last_id = update.get("update_id")

                message = update.get("message")
                if message:
                    handle_message(message)

        except Exception as error:
            print("Polling Error:", error)
            time.sleep(5)
