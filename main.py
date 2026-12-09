import os
import time
import sqlite3
import threading
import requests

from fastapi import FastAPI

app = FastAPI()

# =========================
# CONFIG
# =========================

TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = os.getenv("ADMIN_ID", "")

API = f"https://botapi.rubika.ir/v3/{TOKEN}"

DB_NAME = "bot.db"

running = True


# =========================
# DATABASE
# =========================

def db():

    return sqlite3.connect(DB_NAME)


def init_db():

    con = db()
    cur = con.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT,
            app_name TEXT,
            description TEXT,
            version TEXT,
            category TEXT,
            download_link TEXT,
            status TEXT DEFAULT 'pending'
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS states (
            user_id TEXT PRIMARY KEY,
            step TEXT,
            data TEXT
        )
    """)

    con.commit()
    con.close()


# =========================
# RUBIKA API
# =========================

def api(method, data=None):

    response = requests.post(
        f"{API}/{method}",
        json=data or {},
        timeout=40
    )

    response.raise_for_status()

    result = response.json()

    if result.get("status") != "OK":
        raise Exception(str(result))

    return result.get("data", {})


def send(chat_id, text):

    return api("sendMessage", {
        "chat_id": chat_id,
        "text": text
    })


# =========================
# USER STATES
# =========================

def set_state(user_id, step, data=""):

    con = db()
    cur = con.cursor()

    cur.execute("""
        INSERT OR REPLACE INTO states
        (user_id, step, data)
        VALUES (?, ?, ?)
    """, (user_id, step, data))

    con.commit()
    con.close()


def get_state(user_id):

    con = db()
    cur = con.cursor()

    cur.execute(
        "SELECT step, data FROM states WHERE user_id=?",
        (user_id,)
    )

    result = cur.fetchone()

    con.close()

    return result


def clear_state(user_id):

    con = db()
    cur = con.cursor()

    cur.execute(
        "DELETE FROM states WHERE user_id=?",
        (user_id,)
    )

    con.commit()
    con.close()


# =========================
# MAIN MENU
# =========================

def main_menu(chat_id):

    send(chat_id,
    """سلام! به ربات ثبت اپلیکیشن خوش آمدی.

یکی از گزینه‌های زیر را انتخاب کن:

🟢 ثبت اپلیکیشن
📦 پیگیری درخواست
ℹ️ راهنما""")

    api("sendMessage", {
        "chat_id": chat_id,
        "text": "منوی اصلی:",
        "chat_keypad_type": "New",
        "chat_keypad": {
            "resize_keyboard": True,
            "one_time_keyboard": False,
            "rows": [
                {
                    "buttons": [
                        {
                            "id": "register",
                            "type": "Simple",
                            "button_text": "🟢 ثبت اپلیکیشن"
                        }
                    ]
                },
                {
                    "buttons": [
                        {
                            "id": "status",
                            "type": "Simple",
                            "button_text": "📦 پیگیری درخواست"
                        },
                        {
                            "id": "help",
                            "type": "Simple",
                            "button_text": "ℹ️ راهنما"
                        }
                    ]
                }
            ]
        }
    })


# =========================
# REGISTER APPLICATION
# =========================

def start_register(chat_id):

    clear_state(chat_id)

    set_state(chat_id, "name")

    send(chat_id,
    "📝 ثبت اپلیکیشن\n\n"
    "نام اپلیکیشن را وارد کن:\n\n"
    "برای لغو، کلمه لغو را بفرست.")


def save_request(chat_id, data):

    values = data.split("|")

    if len(values) != 5:
        send(chat_id, "خطا در اطلاعات. دوباره تلاش کن.")
        clear_state(chat_id)
        return

    con = db()
    cur = con.cursor()

    cur.execute("""
        INSERT INTO requests
        (user_id, app_name, description, version,
         category, download_link)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (chat_id, *values))

    request_id = cur.lastrowid

    con.commit()
    con.close()

    clear_state(chat_id)

    send(chat_id,
    f"""✅ درخواست ثبت شد.

شماره درخواست: {request_id}

درخواست شما برای بررسی ارسال شد.
پس از بررسی، نتیجه به شما اطلاع داده می‌شود.""")

    if ADMIN_ID:

        admin_text = f"""🔔 درخواست جدید ثبت اپلیکیشن

شماره: {request_id}

نام: {values[0]}

توضیحات:
{values[1]}

نسخه: {values[2]}

دسته‌بندی: {values[3]}

لینک دانلود:
{values[4]}

برای تأیید:
/approve {request_id}

برای رد:
/reject {request_id} دلیل رد"""

        send(ADMIN_ID, admin_text)


# =========================
# REGISTRATION PROCESS
# =========================

def handle_registration(chat_id, text):

    state = get_state(chat_id)

    if not state:
        return False

    step, data = state

    if text == "لغو":

        clear_state(chat_id)
        send(chat_id, "❌ ثبت اپلیکیشن لغو شد.")
        return True

    if step == "name":

        set_state(chat_id, "description", text)

        send(chat_id, "توضیحات اپلیکیشن را وارد کن:")
        return True

    if step == "description":

        set_state(chat_id, "version", data + "|" + text)

        send(chat_id, "شماره نسخه اپلیکیشن را وارد کن:")
        return True

    if step == "version":

        set_state(chat_id, "category", data + "|" + text)

        send(chat_id,
        "دسته‌بندی اپلیکیشن را وارد کن:\n\n"
        "بازی\n"
        "ابزار\n"
        "شبکه اجتماعی\n"
        "آموزشی\n"
        "سایر")

        return True

    if step == "category":

        set_state(chat_id, "link", data + "|" + text)

        send(chat_id, "لینک دانلود مستقیم اپلیکیشن را وارد کن:")
        return True

    if step == "link":

        if not text.startswith(("https://", "http://")):

            send(chat_id, "❌ لینک معتبر نیست. لطفاً لینک را با https:// وارد کن.")
            return True

        final_data = data + "|" + text

        save_request(chat_id, final_data)

        return True

    return False


# =========================
# ADMIN COMMANDS
# =========================

def admin_command(chat_id, text):

    if not ADMIN_ID or chat_id != ADMIN_ID:
        return False

    parts = text.split(maxsplit=2)

    if len(parts) < 2:
        return False

    command = parts[0]
    request_id = parts[1]

    con = db()
    cur = con.cursor()

    cur.execute("""
        SELECT user_id, app_name, status
        FROM requests WHERE id=?
    """, (request_id,))

    request = cur.fetchone()

    if not request:

        con.close()
        send(chat_id, "❌ درخواست پیدا نشد.")
        return True

    user_id, app_name, status = request

    if status != "pending":

        con.close()
        send(chat_id, "این درخواست قبلاً بررسی شده است.")
        return True

    if command == "/approve":

        cur.execute("""
            UPDATE requests
            SET status='approved'
            WHERE id=?
        """, (request_id,))

        con.commit()
        con.close()

        send(user_id,
        f"🎉 اپلیکیشن {app_name} تأیید شد.\n"
        "درخواست شما توسط مدیریت پذیرفته شد.")

        send(chat_id, "✅ درخواست تأیید شد.")

        return True

    if command == "/reject":

        reason = parts[2] if len(parts) > 2 else "دلیل مشخص نشده است."

        cur.execute("""
            UPDATE requests
            SET status='rejected'
            WHERE id=?
        """, (request_id,))

        con.commit()
        con.close()

        send(user_id,
        f"❌ اپلیکیشن {app_name} رد شد.\n\n"
        f"دلیل: {reason}")

        send(chat_id, "درخواست رد شد.")

        return True

    con.close()

    return False


# =========================
# REQUEST STATUS
# =========================

def show_status(chat_id):

    con = db()
    cur = con.cursor()

    cur.execute("""
        SELECT id, app_name, status
        FROM requests
        WHERE user_id=?
        ORDER BY id DESC
    """, (chat_id,))

    rows = cur.fetchall()

    con.close()

    if not rows:

        send(chat_id, "هنوز درخواستی ثبت نکرده‌ای.")
        return

    result = "📦 درخواست‌های شما:\n\n"

    for row in rows:

        request_id, name, status = row

        if status == "pending":
            status_text = "⏳ در انتظار بررسی"

        elif status == "approved":
            status_text = "✅ تأیید شده"

        else:
            status_text = "❌ رد شده"

        result += (
            f"شماره: {request_id}\n"
            f"نام: {name}\n"
            f"وضعیت: {status_text}\n\n"
        )

    send(chat_id, result)


# =========================
# MESSAGE HANDLER
# =========================

def handle_message(update):

    if not isinstance(update, dict):
        return

    message = update.get("new_message", {})

    if not isinstance(message, dict):
        return

    chat_id = update.get("chat_id")
    text = message.get("text", "")

    if not chat_id:
        return

    if not isinstance(text, str) or not text:
        return

    # Admin commands

    if admin_command(chat_id, text):
        return

    # Registration process

    if handle_registration(chat_id, text):
        return

    # Main commands

    if text in ["/start", "شروع", "منوی اصلی"]:

        main_menu(chat_id)
        return

    if text == "🟢 ثبت اپلیکیشن":

        start_register(chat_id)
        return

    if text == "📦 پیگیری درخواست":

        show_status(chat_id)
        return

    if text == "ℹ️ راهنما":

        send(chat_id,
        "راهنمای ثبت اپلیکیشن:\n\n"
        "۱. ثبت اپلیکیشن را انتخاب کن.\n"
        "۲. اطلاعات برنامه را وارد کن.\n"
        "۳. لینک دانلود را ارسال کن.\n"
        "۴. منتظر بررسی مدیریت بمان.")

        return

    main_menu(chat_id)


# =========================
# POLLING
# =========================

def polling():

    offset_id = None

    while running:

        try:

            data = {
                "limit": 100
            }

            if offset_id:
                data["offset_id"] = offset_id

            result = api("getUpdates", data)

            updates = result.get("updates", [])

            for update in updates:

                try:
                    handle_message(update)
                except Exception as error:
                    print("Message error:", error)

            offset_id = result.get("next_offset_id", offset_id)

        except Exception as error:

            print("Polling error:", error)
            time.sleep(5)


# =========================
# SERVER
# =========================

@app.on_event("startup")
def startup():

    init_db()

    if not TOKEN:

        print("ERROR: BOT_TOKEN is missing")
        return

    thread = threading.Thread(
        target=polling,
        daemon=True
    )

    thread.start()


@app.get("/")
def home():

    return {
        "status": "online",
        "project": "Rubika App Registration Bot",
        "version": "1.0"
    }


@app.get("/health")
def health():

    return {
        "status": "healthy"
    }
