import requests
import time

from config import API, TOKEN, API_TIMEOUT


session = requests.Session()


def api(method, data=None):

    if not TOKEN:
        raise Exception("BOT_TOKEN is missing")

    url = f"{API}/{method}"

    response = session.post(
        url,
        json=data or {},
        timeout=API_TIMEOUT
    )

    response.raise_for_status()

    result = response.json()

    if result.get("status") != "OK":

        raise Exception(
            f"Rubika API Error: {result}"
        )

    return result.get("data", {})


# =====================================
# MESSAGE
# =====================================

def send(
    chat_id,
    text,
    keyboard=None,
    remove_keyboard=False
):

    data = {
        "chat_id": str(chat_id),
        "text": str(text)
    }

    if keyboard:

        data["chat_keypad_type"] = "New"

        data["chat_keypad"] = {
            "resize_keyboard": True,
            "on_time_keyboard": False,
            "rows": keyboard
        }

    elif remove_keyboard:

        data["chat_keypad_type"] = "Remove"

    return api("sendMessage", data)


def safe_send(
    chat_id,
    text,
    keyboard=None
):

    if not chat_id:
        return None

    try:

        return send(
            chat_id,
            text,
            keyboard
        )

    except Exception as error:

        print("Send error:", error)

        return None


# =====================================
# FILE FORWARD
# =====================================

def forward_file(
    source_chat,
    destination_chat,
    message_id
):

    if not message_id:
        return None

    return api(
        "forwardMessage",
        {
            "chat_id": str(destination_chat),
            "from_chat_id": str(source_chat),
            "message_id": str(message_id)
        }
    )


# =====================================
# KEYBOARD HELPERS
# =====================================

def button(text, button_id):

    return {
        "id": str(button_id),
        "type": "Simple",
        "button_text": text
    }


def row(*buttons):

    return {
        "buttons": list(buttons)
    }
