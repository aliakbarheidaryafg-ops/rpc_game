import os
import requests

TOKEN = os.getenv("BOT_TOKEN", "").strip()

API_URL = f"https://botapi.rubika.ir/v3/{TOKEN}"

session = requests.Session()

def api(method, data=None):
    if not TOKEN:
        raise Exception("BOT_TOKEN is missing")

    response = session.post(
        API_URL + "/" + method,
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

def get_updates(last_id=None):
    data = {}

    if last_id is not None:
        data["offset_id"] = str(last_id)

    result = api("getUpdates", data)

    if isinstance(result, list):
        return result

    return result.get("updates", [])
