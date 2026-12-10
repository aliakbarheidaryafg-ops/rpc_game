import os
import requests

TOKEN = os.getenv("BOT_TOKEN", "").strip()
API_URL = f"https://botapi.rubika.ir/v3/{TOKEN}"

session = requests.Session()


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
