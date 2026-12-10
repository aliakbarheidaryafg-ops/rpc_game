import time

from rubika import get_updates, send_message
from admin import handle_admin
from database import init_db


def handle_message(update):

    message = update.get("new_message", {})

    if not message:
        return

    chat_id = update.get("chat_id")
    sender_id = message.get("sender_id")
    text = message.get("text", "").strip()

    if not chat_id:
        return

    print("Message received:", text)

    if handle_admin(sender_id, chat_id, text):
        return

    if text == "/start":
        send_message(
            chat_id,
            "سلام! 👋\nبه ربات Magic Store خوش آمدی."
        )

    elif text == "/test":
        send_message(chat_id, "اتصال ربات موفق است! ✅")

    else:
        send_message(chat_id, "پیام شما دریافت شد.")


def start_bot():

    init_db()

    offset_id = None

    print("Magic Store Bot Started")

    while True:
        try:
            result = get_updates(offset_id)

            updates = result.get("updates", [])

            offset_id = result.get(
                "next_offset_id",
                offset_id
            )

            for update in updates:
                try:
                    handle_message(update)
                except Exception as error:
                    print("Message Error:", error)

        except Exception as error:
            print("Polling Error:", error)
            time.sleep(5)
