import os
import json
import time
import sqlite3
import threading
import requests

from datetime import datetime
from fastapi import FastAPI

app = FastAPI()

# =====================================
# CONFIG
# =====================================

TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = os.getenv("ADMIN_ID", "").strip()

API = f"https://botapi.rubika.ir/v3/{TOKEN}"

DB_NAME = os.getenv("DATABASE_PATH", "bot.db")

running = True


# =====================================
# DATABASE
# =====================================

def db():
    return sqlite3.connect(DB_NAME, timeout=30)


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

    # افزودن ستون‌های جدید بدون حذف اطلاعات قبلی

    existing = {
        row[1] for row in
        cur.execute("PRAGMA table_info(requests)").fetchall()
    }

    new_columns = {
        "chat_id": "TEXT",
        "apk_type": "TEXT",
        "apk_link": "TEXT",
        "apk_file_message_id": "TEXT",
        "apk_file_name": "TEXT",
        "apk_file_size": "TEXT",
        "created_at": "TEXT"
    }

    for name, sql_type in new_columns.items():

        if name not in existing:

            cur.execute(
                f"ALTER TABLE requests ADD COLUMN {name} {sql_type}"
            )

    con.commit()
    con.close()


# =====================================
# RUBIKA API
# =====================================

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


def send(chat_id, text, keyboard=None, remove_keyboard=False):

    data = {
        "chat_id": chat_id,
        "text": text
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


# =====================================
# KEYBOARD
# =====================================

def button(text, button_id):

    return {
        "id": button_id,
        "type": "Simple",
        "button_text": text
    }


def row(*buttons):

    return {
        "buttons": list(buttons)
    }


def main_keyboard():

    return [
        row(
            button("🟢 ثبت اپلیکیشن", "register")
        ),
        row(
            button("📦 پیگیری درخواست", "status"),
            button("ℹ️ راهنما", "help")
        )
    ]


def cancel_keyboard():

    return [
        row(
            button("ℹ️ راهنما", "help"),
            button("❌ لغو ثبت", "cancel_reg")
        )
    ]


def cancel_confirm_keyboard():

    return [
        row(
            button("✅ بله، لغو کن", "cancel_yes"),
            button("↩️ ادامه ثبت", "cancel_no")
        )
    ]


# =====================================
# USER STATE
# =====================================

def get_state(user_id):

    con = db()
    cur = con.cursor()

    cur.execute(
        "SELECT step, data FROM states WHERE user_id=?",
        (user_id,)
    )

    result = cur.fetchone()

    con.close()

    if not result:
        return None

    step, raw_data = result

    try:
        data = json.loads(raw_data)
    except Exception:
        data = {}

    return {
        "step": step,
        "data": data
    }


def set_state(user_id, step, data):

    con = db()
    cur = con.cursor()

    cur.execute("""
        INSERT OR REPLACE INTO states
        (user_id, step, data)
        VALUES (?, ?, ?)
    """, (
        user_id,
        step,
        json.dumps(data, ensure_ascii=False)
    ))

    con.commit()
    con.close()


def clear_state(user_id):

    con = db()
    cur = con.cursor()

    cur.execute(
        "DELETE FROM states WHERE user_id=?",
        (user_id,)
    )

    con.commit()
    con.close()


def update_state(user_id, state, step=None):

    if step:
        state["step"] = step

    set_state(
        user_id,
        state["step"],
        state["data"]
    )


# =====================================
# MAIN MENU
# =====================================

def main_menu(chat_id):

    send(
        chat_id,
        """سلام! 👋

به سامانه ثبت اپلیکیشن None Store خوش آمدی.

از منوی زیر استفاده کن:""",
        main_keyboard()
    )


# =====================================
# HELP
# =====================================

def show_help(chat_id, active=False):

    text = """ℹ️ راهنمای ربات

🟢 ثبت اپلیکیشن:
اطلاعات برنامه را وارد و درخواست انتشار ارسال کن.

📦 پیگیری:
وضعیت درخواست‌های قبلی خودت را ببین.

مراحل ثبت:
۱. نام اپلیکیشن
۲. توضیحات
۳. شماره نسخه
۴. دسته‌بندی
۵. فایل یا لینک APK
۶. تأیید نهایی

در صورت نیاز می‌توانی ثبت را لغو کنی."""

    if active:

        send(
            chat_id,
            text + "\n\nفرایند ثبت فعلی شما حفظ شده است.",
            [
                row(
                    button("↩️ ادامه ثبت", "resume_reg")
                )
            ]
        )

    else:

        send(chat_id, text, main_keyboard())


# =====================================
# REGISTRATION START
# =====================================

def start_register(user_id, chat_id):

    old = get_state(user_id)

    if old:

        send(
            chat_id,
            "شما در حال ثبت یک اپلیکیشن هستید.\n"
            "می‌خواهی همان ثبت را ادامه بدهی؟",
            [
                row(
                    button("↩️ ادامه ثبت", "resume_reg")
                ),
                row(
                    button("❌ لغو ثبت قبلی", "cancel_reg")
                )
            ]
        )

        return

    data = {
        "chat_id": chat_id
    }

    set_state(user_id, "name", data)

    show_current_step(user_id, chat_id)


# =====================================
# SHOW CURRENT STEP
# =====================================

def show_current_step(user_id, chat_id):

    state = get_state(user_id)

    if not state:
        main_menu(chat_id)
        return

    step = state["step"]

    prompts = {

        "name":
            "📝 نام اپلیکیشن را وارد کن:",

        "description":
            "📄 توضیحات اپلیکیشن را وارد کن:",

        "version":
            "🔢 شماره نسخه را وارد کن:\nمثلاً 1.0.0",

        "category":
            "📂 دسته‌بندی اپلیکیشن را انتخاب کن:",

        "apk_method":
            "📦 روش ارسال APK را انتخاب کن:",

        "apk_link":
            "🔗 لینک دانلود مستقیم APK را ارسال کن:",

        "apk_file":
            "📁 فایل APK را همین‌جا ارسال کن.",

        "confirm":
            "اطلاعات زیر را بررسی کن:"
    }

    if step == "category":

        keyboard = [
            row(
                button("🎮 بازی", "cat_game"),
                button("🛠 ابزار", "cat_tools")
            ),
            row(
                button("💬 اجتماعی", "cat_social"),
                button("📚 آموزشی", "cat_education")
            ),
            row(
                button("📦 سایر", "cat_other")
            ),
            *cancel_keyboard()
        ]

    elif step == "apk_method":

        keyboard = [
            row(
                button("📁 ارسال فایل APK", "apk_file"),
                button("🔗 ارسال لینک", "apk_link")
            ),
            *cancel_keyboard()
        ]

    elif step == "confirm":

        keyboard = [
            row(
                button("✅ تأیید و ارسال", "confirm_submit")
            ),
            row(
                button("❌ لغو ثبت", "cancel_reg")
            )
        ]

    else:

        keyboard = cancel_keyboard()

    send(
        chat_id,
        prompts.get(step, "لطفاً ادامه بده."),
        keyboard
    )


# =====================================
# CONFIRM CANCEL
# =====================================

def ask_cancel(user_id, chat_id):

    state = get_state(user_id)

    if not state:
        main_menu(chat_id)
        return

    send(
        chat_id,
        "⚠️ آیا مطمئنی می‌خواهی ثبت اپلیکیشن را لغو کنی؟",
        cancel_confirm_keyboard()
    )


def cancel_registration(user_id, chat_id):

    clear_state(user_id)

    send(
        chat_id,
        "❌ ثبت اپلیکیشن لغو شد.",
        main_keyboard()
    )


# =====================================
# CATEGORY
# =====================================

CATEGORIES = {

    "cat_game": "بازی",
    "cat_tools": "ابزار",
    "cat_social": "شبکه اجتماعی",
    "cat_education": "آموزشی",
    "cat_other": "سایر"
}


# =====================================
# APK LINK VALIDATION
# =====================================

def valid_url(value):

    value = value.strip().lower()

    return (
        value.startswith("https://")
        or value.startswith("http://")
    )


# =====================================
# PREVIEW
# =====================================

def show_preview(user_id, chat_id):

    state = get_state(user_id)

    if not state:
        return

    data = state["data"]

    if data.get("apk_type") == "file":

        apk_info = (
            "روش APK: فایل\n"
            "نام فایل: " + data.get("apk_file_name", "نامشخص")
        )

    else:

        apk_info = (
            "روش APK: لینک\n"
            "لینک: " + data.get("apk_link", "")
        )

    text = f"""📋 پیش‌نمایش درخواست

📝 نام:
{data.get('name', '')}

📄 توضیحات:
{data.get('description', '')}

🔢 نسخه:
{data.get('version', '')}

📂 دسته‌بندی:
{data.get('category', '')}

{apk_info}

اگر اطلاعات درست است، تأیید و ارسال را بزن."""

    update_state(user_id, state, "confirm")

    send(
        chat_id,
        text,
        [
            row(
                button("✅ تأیید و ارسال", "confirm_submit")
            ),
            row(
                button("❌ لغو ثبت", "cancel_reg")
            )
        ]
    )


# =====================================
# SAVE REQUEST
# =====================================

def save_request(user_id, chat_id):

    state = get_state(user_id)

    if not state:
        return None

    data = state["data"]

    con = db()
    cur = con.cursor()

    cur.execute("""
        INSERT INTO requests (
            user_id,
            chat_id,
            app_name,
            description,
            version,
            category,
            download_link,
            apk_type,
            apk_link,
            apk_file_message_id,
            apk_file_name,
            apk_file_size,
            status,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        user_id,
        chat_id,
        data.get("name", ""),
        data.get("description", ""),
        data.get("version", ""),
        data.get("category", ""),
        data.get("apk_link", ""),
        data.get("apk_type", ""),
        data.get("apk_link", ""),
        data.get("apk_file_message_id", ""),
        data.get("apk_file_name", ""),
        data.get("apk_file_size", ""),
        "pending",
        datetime.now().isoformat()
    ))

    request_id = cur.lastrowid

    con.commit()
    con.close()

    return request_id


# =====================================
# NOTIFY ADMIN
# =====================================

def notify_admin(request_id, user_id, chat_id, data):

    if not ADMIN_ID:
        return

    text = f"""🔔 درخواست جدید ثبت اپلیکیشن

شماره درخواست: {request_id}

شناسه کاربر:
{user_id}

نام اپلیکیشن:
{data.get('name', '')}

توضیحات:
{data.get('description', '')}

نسخه:
{data.get('version', '')}

دسته‌بندی:
{data.get('category', '')}

روش APK:
{data.get('apk_type', '')}

لینک:
{data.get('apk_link', 'ندارد')}

تأیید:
/approve {request_id}

رد:
/reject {request_id} دلیل"""

    send(ADMIN_ID, text)

    # فوروارد فایل اصلی برای ادمین

    if data.get("apk_type") == "file":

        try:

            api("forwardMessage", {
                "chat_id": chat_id,
                "message_id": data.get("apk_file_message_id"),
                "to_chat_id": ADMIN_ID
            })

        except Exception as error:

            print("APK forward error:", error)


# =====================================
# FINISH REGISTRATION
# =====================================

def finish_registration(user_id, chat_id):

    state = get_state(user_id)

    if not state or state["step"] != "confirm":
        return

    data = state["data"]

    request_id = save_request(user_id, chat_id)

    if not request_id:
        send(chat_id, "خطا در ذخیره درخواست.")
        return

    clear_state(user_id)

    send(
        chat_id,
        f"""✅ درخواست شما ثبت شد.

شماره درخواست: {request_id}

وضعیت: در انتظار بررسی

پس از بررسی مدیریت، نتیجه به شما اطلاع داده خواهد شد.""",
        main_keyboard()
    )

    if ADMIN_ID:

        try:
            notify_admin(
                request_id,
                user_id,
                chat_id,
                data
            )
        except Exception as error:
            print("Admin notification error:", error)

    else:

        print("ADMIN_ID is not configured.")


# =====================================
# HANDLE TEXT INPUT
# =====================================

def handle_text_input(user_id, chat_id, text):

    state = get_state(user_id)

    if not state:
        return False

    step = state["step"]
    data = state["data"]

    text = text.strip()

    if not text:
        send(chat_id, "لطفاً یک متن معتبر ارسال کن.")
        return True

    if step == "name":

        if len(text) > 100:
            send(chat_id, "نام اپلیکیشن نباید بیشتر از ۱۰۰ کاراکتر باشد.")
            return True

        data["name"] = text

        set_state(user_id, "description", data)

        show_current_step(user_id, chat_id)
        return True

    if step == "description":

        if len(text) > 2000:
            send(chat_id, "توضیحات بیش از حد طولانی است.")
            return True

        data["description"] = text

        set_state(user_id, "version", data)

        show_current_step(user_id, chat_id)
        return True

    if step == "version":

        if len(text) > 30:
            send(chat_id, "شماره نسخه معتبر نیست.")
            return True

        data["version"] = text

        set_state(user_id, "category", data)

        show_current_step(user_id, chat_id)
        return True

    if step == "apk_link":

        if not valid_url(text):

            send(
                chat_id,
                "❌ لینک معتبر نیست.\n"
                "لطفاً لینکی با http:// یا https:// ارسال کن."
            )

            return True

        data["apk_type"] = "link"
        data["apk_link"] = text

        set_state(user_id, "confirm", data)

        show_preview(user_id, chat_id)

        return True

    if step == "apk_file":

        send(
            chat_id,
            "در این مرحله باید خود فایل APK را ارسال کنی، نه متن یا لینک."
        )

        return True

    if step == "confirm":

        send(
            chat_id,
            "لطفاً از دکمه تأیید یا لغو استفاده کن."
        )

        return True

    return False


# =====================================
# HANDLE FILE
# =====================================

def handle_file(user_id, chat_id, message):

    state = get_state(user_id)

    if not state:
        return False

    if state["step"] != "apk_file":
        return False

    file_data = message.get("file")

    if not isinstance(file_data, dict):
        send(chat_id, "فایل معتبر دریافت نشد.")
        return True

    file_name = file_data.get("file_name", "")
    file_id = file_data.get("file_id", "")

    if not file_name.lower().endswith(".apk"):

        send(
            chat_id,
            "❌ فایل ارسال‌شده APK نیست.\n"
            "لطفاً یک فایل با پسوند apk ارسال کن."
        )

        return True

    if not file_id:

        send(chat_id, "شناسه فایل دریافت نشد. دوباره ارسال کن.")
        return True

    data = state["data"]

    data["apk_type"] = "file"
    data["apk_file_message_id"] = message.get("message_id", "")
    data["apk_file_name"] = file_name
    data["apk_file_size"] = file_data.get("size", "")

    set_state(user_id, "confirm", data)

    show_preview(user_id, chat_id)

    return True


# =====================================
# REQUEST STATUS
# =====================================

def show_status(user_id, chat_id):

    con = db()
    cur = con.cursor()

    cur.execute("""
        SELECT id, app_name, status
        FROM requests
        WHERE user_id=?
        ORDER BY id DESC
    """, (user_id,))

    rows = cur.fetchall()

    con.close()

    if not rows:

        send(
            chat_id,
            "هنوز هیچ درخواستی ثبت نکرده‌ای.",
            main_keyboard()
        )

        return

    result = "📦 درخواست‌های شما:\n\n"

    for request_id, name, status in rows:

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

    send(chat_id, result, main_keyboard())


# =====================================
# ADMIN COMMANDS
# =====================================

def admin_command(sender_id, chat_id, text):

    if not ADMIN_ID:
        return False

    if str(sender_id) != ADMIN_ID and str(chat_id) != ADMIN_ID:
        return False

    parts = text.split(maxsplit=2)

    if len(parts) < 2:
        return False

    command = parts[0]
    request_id = parts[1]

    if not request_id.isdigit():
        return False

    con = db()
    cur = con.cursor()

    cur.execute("""
        SELECT user_id, chat_id, app_name, status
        FROM requests
        WHERE id=?
    """, (request_id,))

    request = cur.fetchone()

    if not request:

        con.close()
        send(chat_id, "درخواست پیدا نشد.")
        return True

    user_id, user_chat_id, app_name, status = request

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

        send(
            user_chat_id or user_id,
            f"🎉 اپلیکیشن «{app_name}» تأیید شد."
        )

        send(chat_id, "✅ درخواست تأیید شد.")

        return True

    if command == "/reject":

        reason = (
            parts[2]
            if len(parts) > 2
            else "دلیل مشخص نشده است."
        )

        cur.execute("""
            UPDATE requests
            SET status='rejected'
            WHERE id=?
        """, (request_id,))

        con.commit()
        con.close()

        send(
            user_chat_id or user_id,
            f"""❌ اپلیکیشن «{app_name}» رد شد.

دلیل:
{reason}"""
        )

        send(chat_id, "درخواست رد شد.")

        return True

    con.close()

    return False


# =====================================
# BUTTON HANDLER
# =====================================

def handle_button(user_id, chat_id, button_id):

    state = get_state(user_id)

    # منوی اصلی و راهنما

    if button_id == "help":

        show_help(chat_id, bool(state))
        return True

    if button_id == "help_back":

        show_current_step(user_id, chat_id)
        return True

    if button_id == "register":

        start_register(user_id, chat_id)
        return True

    if button_id == "status":

        show_status(user_id, chat_id)
        return True

    if button_id == "resume_reg":

        show_current_step(user_id, chat_id)
        return True

    # لغو

    if button_id == "cancel_reg":

        ask_cancel(user_id, chat_id)
        return True

    if button_id == "cancel_yes":

        cancel_registration(user_id, chat_id)
        return True

    if button_id == "cancel_no":

        show_current_step(user_id, chat_id)
        return True

    if not state:
        return False

    # دسته‌بندی

    if button_id in CATEGORIES:

        if state["step"] != "category":
            return True

        data = state["data"]

        data["category"] = CATEGORIES[button_id]

        set_state(user_id, "apk_method", data)

        show_current_step(user_id, chat_id)

        return True

    # روش APK

    if button_id == "apk_file":

        if state["step"] != "apk_method":
            return True

        set_state(user_id, "apk_file", state["data"])

        show_current_step(user_id, chat_id)

        return True

    if button_id == "apk_link":

        if state["step"] != "apk_method":
            return True

        set_state(user_id, "apk_link", state["data"])

        show_current_step(user_id, chat_id)

        return True

    # تأیید نهایی

    if button_id == "confirm_submit":

        if state["step"] != "confirm":
            return True

        finish_registration(user_id, chat_id)

        return True

    return False


# =====================================
# MESSAGE HANDLER
# =====================================

def handle_message(update):

    if not isinstance(update, dict):
        return

    message = update.get("new_message")

    if not isinstance(message, dict):
        return

    chat_id = update.get("chat_id")

    if not chat_id:
        return

    sender_id = message.get("sender_id")

    user_id = str(sender_id or chat_id)
    chat_id = str(chat_id)

    text = message.get("text", "")

    if not isinstance(text, str):
        text = ""

    # دکمه‌ها از aux_data خوانده می‌شوند

    aux_data = message.get("aux_data") or {}

    button_id = ""

    if isinstance(aux_data, dict):
        button_id = str(aux_data.get("button_id", ""))

    # اولویت اول: رویداد دکمه

    if button_id:

        if handle_button(user_id, chat_id, button_id):
            return

    # دستورات مدیریتی

    if text.startswith("/"):

        if admin_command(user_id, chat_id, text):
            return

    # دستورات عمومی قبل از مراحل ثبت

    if text in ["/start", "شروع", "منوی اصلی"]:

        state = get_state(user_id)

        if state:

            send(
                chat_id,
                "یک ثبت نیمه‌کاره داری.\n"
                "می‌خواهی ادامه بدهی یا آن را لغو کنی؟",
                [
                    row(
                        button("↩️ ادامه ثبت", "resume_reg")
                    ),
                    row(
                        button("❌ لغو ثبت", "cancel_reg")
                    )
                ]
            )

        else:

            main_menu(chat_id)

        return

    if text in ["راهنما", "ℹ️ راهنما"]:

        show_help(chat_id, bool(get_state(user_id)))
        return

    if text in ["❌ لغو ثبت", "لغو"]:

        ask_cancel(user_id, chat_id)
        return

    # اگر پیام فایل باشد، فقط فایل پردازش شود

    if message.get("file"):

        handle_file(user_id, chat_id, message)
        return

    # متن دکمه‌ها برای سازگاری با حالت‌هایی
    # که button_id ارسال نمی‌شود

    text_buttons = {
        "🟢 ثبت اپلیکیشن": "register",
        "📦 پیگیری درخواست": "status",
        "ℹ️ راهنما": "help",
        "🎮 بازی": "cat_game",
        "🛠 ابزار": "cat_tools",
        "💬 اجتماعی": "cat_social",
        "📚 آموزشی": "cat_education",
        "📦 سایر": "cat_other",
        "📁 ارسال فایل APK": "apk_file",
        "🔗 ارسال لینک": "apk_link",
        "✅ تأیید و ارسال": "confirm_submit",
        "↩️ ادامه ثبت": "resume_reg",
        "❌ لغو ثبت": "cancel_reg",
        "✅ بله، لغو کن": "cancel_yes"
    }

    if text in text_buttons:

        handle_button(
            user_id,
            chat_id,
            text_buttons[text]
        )

        return

    # در نهایت متن مربوط به مرحله فعلی

    if handle_text_input(user_id, chat_id, text):
        return

    main_menu(chat_id)


# =====================================
# POLLING
# =====================================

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

            new_offset = result.get("next_offset_id")

            if new_offset:
                offset_id = new_offset

        except Exception as error:

            print("Polling error:", error)

            time.sleep(5)


# =====================================
# SERVER
# =====================================

@app.on_event("startup")
def startup():

    init_db()

    if not TOKEN:

        print("BOT_TOKEN is missing")
        return

    thread = threading.Thread(
        target=polling,
        daemon=True
    )

    thread.start()

    print("Rubika App Bot started.")


@app.get("/")
def home():

    return {
        "status": "online",
        "project": "None Store App Registration Bot",
        "version": "2.0"
    }


@app.get("/health")
def health():

    return {
        "status": "healthy"
    }
