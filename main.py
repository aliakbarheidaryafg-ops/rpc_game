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

polling_lock = threading.Lock()


# =====================================
# DATABASE
# =====================================

def db():
    con = sqlite3.connect(DB_NAME, timeout=30)
    con.row_factory = sqlite3.Row
    return con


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

    existing = {
        row["name"]
        for row in cur.execute(
            "PRAGMA table_info(requests)"
        ).fetchall()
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

    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_requests_user
        ON requests(user_id)
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_requests_status
        ON requests(status)
    """)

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


def safe_send(chat_id, text, keyboard=None):

    try:
        return send(chat_id, text, keyboard)

    except Exception as error:

        print("Send error:", error)

        return None


# =====================================
# KEYBOARD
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


def admin_keyboard():

    return [
        row(
            button("📋 درخواست‌های جدید", "admin_pending")
        ),
        row(
            button("📊 آمار درخواست‌ها", "admin_stats")
        ),
        row(
            button("🏠 منوی اصلی", "admin_home")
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
        (str(user_id),)
    )

    result = cur.fetchone()

    con.close()

    if not result:
        return None

    try:
        data = json.loads(result["data"])
    except Exception:
        data = {}

    return {
        "step": result["step"],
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
        str(user_id),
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
        (str(user_id),)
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
# ADMIN CHECK
# =====================================

def is_admin(sender_id, chat_id=None):

    if not ADMIN_ID:
        return False

    return (
        str(sender_id) == ADMIN_ID
        or str(chat_id) == ADMIN_ID
    )


# =====================================
# MAIN MENU
# =====================================

def main_menu(chat_id):

    safe_send(
        chat_id,
        """سلام! 👋

به سامانه ثبت اپلیکیشن None Store خوش آمدی.

از منوی زیر استفاده کن:""",
        main_keyboard()
    )


# =====================================
# MY ID
# =====================================

def show_my_id(sender_id, chat_id):

    # جلوگیری از نمایش شناسه در گروه
    if str(sender_id) != str(chat_id):

        safe_send(
            chat_id,
            "برای مشاهده شناسه، در گفت‌وگوی خصوصی با ربات از این دستور استفاده کن."
        )

        return

    safe_send(
        chat_id,
        f"""🆔 اطلاعات شناسه شما

Sender ID:
{sender_id}

Chat ID:
{chat_id}

برای تنظیم مدیر ربات، مقدار Sender ID یا شناسه مناسب چت خصوصی را در ADMIN_ID قرار بده."""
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
۶. بررسی و تأیید نهایی

در مرحله آخر امکان ویرایش تمام اطلاعات وجود دارد.

در هر مرحله می‌توانی ثبت را لغو کنی."""

    if active:

        state = get_state_by_chat(chat_id)

        safe_send(
            chat_id,
            text + "\n\nفرایند ثبت فعلی شما حفظ شده است.",
            [
                row(
                    button("↩️ ادامه ثبت", "resume_reg")
                )
            ]
        )

    else:

        safe_send(chat_id, text, main_keyboard())


def get_state_by_chat(chat_id):

    con = db()
    cur = con.cursor()

    cur.execute("""
        SELECT user_id, step, data
        FROM states
        WHERE json_extract(data, '$.chat_id')=?
        LIMIT 1
    """, (str(chat_id),))

    result = cur.fetchone()

    con.close()

    if not result:
        return None

    try:
        data = json.loads(result["data"])
    except Exception:
        data = {}

    return {
        "user_id": result["user_id"],
        "step": result["step"],
        "data": data
    }


# =====================================
# REGISTRATION START
# =====================================

def start_register(user_id, chat_id):

    old = get_state(user_id)

    if old:

        safe_send(
            chat_id,
            "شما یک ثبت نیمه‌کاره دارید.",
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
        "chat_id": str(chat_id)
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
            "📁 فایل APK را همین‌جا ارسال کن."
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

    else:

        keyboard = cancel_keyboard()

    safe_send(
        chat_id,
        prompts.get(step, "لطفاً ادامه بده."),
        keyboard
    )


# =====================================
# CANCEL
# =====================================

def ask_cancel(user_id, chat_id):

    state = get_state(user_id)

    if not state:
        main_menu(chat_id)
        return

    safe_send(
        chat_id,
        "⚠️ آیا مطمئنی می‌خواهی ثبت اپلیکیشن را لغو کنی؟",
        [
            row(
                button("✅ بله، لغو کن", "cancel_yes"),
                button("↩️ ادامه ثبت", "cancel_no")
            )
        ]
    )


def cancel_registration(user_id, chat_id):

    clear_state(user_id)

    safe_send(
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
# APK VALIDATION
# =====================================

def valid_url(value):

    value = value.strip()

    return (
        value.startswith("https://")
        or value.startswith("http://")
    )


# =====================================
# EDIT MENU
# =====================================

def edit_menu(user_id, chat_id):

    state = get_state(user_id)

    if not state:
        main_menu(chat_id)
        return

    safe_send(
        chat_id,
        "✏️ کدام قسمت را می‌خواهی ویرایش کنی؟",
        [
            row(
                button("📝 نام", "edit_name"),
                button("📄 توضیحات", "edit_description")
            ),
            row(
                button("🔢 نسخه", "edit_version"),
                button("📂 دسته‌بندی", "edit_category")
            ),
            row(
                button("📦 فایل یا لینک APK", "edit_apk")
            ),
            row(
                button("↩️ بازگشت به پیش‌نمایش", "back_preview")
            )
        ]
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

اگر اطلاعات صحیح است، تأیید و ارسال را بزن."""

    update_state(user_id, state, "confirm")

    safe_send(
        chat_id,
        text,
        [
            row(
                button("✏️ ویرایش اطلاعات", "edit_menu")
            ),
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

def finish_registration(user_id, chat_id):

    con = db()
    cur = con.cursor()

    try:

        cur.execute(
            "SELECT step, data FROM states WHERE user_id=?",
            (str(user_id),)
        )

        result = cur.fetchone()

        if not result or result["step"] != "confirm":

            con.close()
            return

        data = json.loads(result["data"])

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
            str(user_id),
            str(chat_id),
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

        # حذف وضعیت ثبت در همان تراکنش
        cur.execute(
            "DELETE FROM states WHERE user_id=?",
            (str(user_id),)
        )

        con.commit()

    except Exception as error:

        con.rollback()
        con.close()

        print("Registration save error:", error)

        safe_send(chat_id, "❌ خطا در ذخیره درخواست. دوباره تلاش کن.")
        return

    con.close()

    safe_send(
        chat_id,
        f"""✅ درخواست شما ثبت شد.

شماره درخواست: {request_id}

وضعیت: در انتظار بررسی

پس از بررسی مدیریت، نتیجه به شما اطلاع داده خواهد شد.""",
        main_keyboard()
    )

    if ADMIN_ID:

        notify_admin(
            request_id,
            user_id,
            chat_id,
            data
        )


# =====================================
# ADMIN NOTIFICATION
# =====================================

def notify_admin(request_id, user_id, chat_id, data):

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

برای بررسی از پنل مدیریت استفاده کن."""

    safe_send(ADMIN_ID, text)

    if data.get("apk_type") == "file":

        try:

            api("forwardMessage", {
                "chat_id": str(chat_id),
                "message_id": data.get("apk_file_message_id"),
                "to_chat_id": ADMIN_ID
            })

        except Exception as error:

            print("APK forward error:", error)


# =====================================
# TEXT INPUT
# =====================================

def handle_text_input(user_id, chat_id, text):

    state = get_state(user_id)

    if not state:
        return False

    step = state["step"]
    data = state["data"]

    text = text.strip()

    if not text:
        safe_send(chat_id, "لطفاً یک متن معتبر ارسال کن.")
        return True

    fields = {

        "name": {
            "next": "description",
            "key": "name",
            "max": 100,
            "error": "نام اپلیکیشن نباید بیشتر از ۱۰۰ کاراکتر باشد."
        },

        "description": {
            "next": "version",
            "key": "description",
            "max": 2000,
            "error": "توضیحات بیش از حد طولانی است."
        },

        "version": {
            "next": "category",
            "key": "version",
            "max": 30,
            "error": "شماره نسخه معتبر نیست."
        }
    }

    if step in fields:

        field = fields[step]

        if len(text) > field["max"]:

            safe_send(chat_id, field["error"])
            return True

        data[field["key"]] = text

        set_state(
            user_id,
            field["next"],
            data
        )

        show_current_step(user_id, chat_id)
        return True

    # ویرایش نام و توضیحات و نسخه

    edit_fields = {

        "edit_name": ("name", 100),
        "edit_description": ("description", 2000),
        "edit_version": ("version", 30)
    }

    if step in edit_fields:

        key, max_length = edit_fields[step]

        if len(text) > max_length:

            safe_send(chat_id, "متن بیش از حد طولانی است.")
            return True

        data[key] = text

        set_state(user_id, "confirm", data)

        show_preview(user_id, chat_id)
        return True

    if step == "apk_link" or step == "edit_apk_link":

        if not valid_url(text):

            safe_send(
                chat_id,
                "❌ لینک معتبر نیست.\n"
                "لطفاً لینکی با http:// یا https:// ارسال کن."
            )

            return True

        data["apk_type"] = "link"
        data["apk_link"] = text

        data.pop("apk_file_message_id", None)
        data.pop("apk_file_name", None)
        data.pop("apk_file_size", None)

        set_state(user_id, "confirm", data)

        show_preview(user_id, chat_id)
        return True

    if step == "apk_file" or step == "edit_apk_file":

        safe_send(
            chat_id,
            "در این مرحله باید خود فایل APK را ارسال کنی."
        )

        return True

    if step == "confirm":

        safe_send(
            chat_id,
            "لطفاً از دکمه‌های ویرایش، تأیید یا لغو استفاده کن."
        )

        return True

    if step == "category":

        safe_send(
            chat_id,
            "لطفاً دسته‌بندی را با استفاده از دکمه‌ها انتخاب کن.",
            [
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
                )
            ]
        )

        return True

    return False


# =====================================
# FILE HANDLER
# =====================================

def handle_file(user_id, chat_id, message):

    state = get_state(user_id)

    if not state:

        safe_send(chat_id, "برای ارسال APK ابتدا ثبت اپلیکیشن را شروع کن.")
        return True

    if state["step"] not in ["apk_file", "edit_apk_file"]:

        safe_send(
            chat_id,
            "در مرحله فعلی نیازی به ارسال فایل نیست."
        )

        return True

    file_data = message.get("file")

    if not isinstance(file_data, dict):

        safe_send(chat_id, "فایل معتبر دریافت نشد.")
        return True

    file_name = file_data.get("file_name", "")
    file_id = file_data.get("file_id", "")

    if not file_name.lower().endswith(".apk"):

        safe_send(
            chat_id,
            "❌ فایل ارسال‌شده APK نیست.\n"
            "لطفاً فایل با پسوند apk ارسال کن."
        )

        return True

    if not file_id:

        safe_send(chat_id, "شناسه فایل دریافت نشد. دوباره ارسال کن.")
        return True

    data = state["data"]

    data["apk_type"] = "file"
    data["apk_file_message_id"] = message.get("message_id", "")
    data["apk_file_name"] = file_name
    data["apk_file_size"] = file_data.get("size", "")

    data.pop("apk_link", None)

    set_state(user_id, "confirm", data)

    show_preview(user_id, chat_id)

    return True


# =====================================
# USER REQUEST STATUS
# =====================================

def show_status(user_id, chat_id):

    con = db()
    cur = con.cursor()

    cur.execute("""
        SELECT id, app_name, status
        FROM requests
        WHERE user_id=?
        ORDER BY id DESC
        LIMIT 20
    """, (str(user_id),))

    rows = cur.fetchall()

    con.close()

    if not rows:

        safe_send(
            chat_id,
            "هنوز هیچ درخواستی ثبت نکرده‌ای.",
            main_keyboard()
        )

        return

    result = "📦 درخواست‌های شما:\n\n"

    for item in rows:

        if item["status"] == "pending":
            status_text = "⏳ در انتظار بررسی"

        elif item["status"] == "approved":
            status_text = "✅ تأیید شده"

        else:
            status_text = "❌ رد شده"

        result += (
            f"شماره: {item['id']}\n"
            f"نام: {item['app_name']}\n"
            f"وضعیت: {status_text}\n\n"
        )

    safe_send(chat_id, result, main_keyboard())


# =====================================
# ADMIN PANEL
# =====================================

def admin_panel(chat_id):

    safe_send(
        chat_id,
        """🛡 پنل مدیریت None Store

به پنل مدیریت خوش آمدی.

از گزینه‌های زیر استفاده کن:""",
        admin_keyboard()
    )


# =====================================
# ADMIN STATISTICS
# =====================================

def admin_stats(chat_id):

    con = db()
    cur = con.cursor()

    cur.execute("SELECT COUNT(*) FROM requests")
    total = cur.fetchone()[0]

    cur.execute(
        "SELECT COUNT(*) FROM requests WHERE status='pending'"
    )
    pending = cur.fetchone()[0]

    cur.execute(
        "SELECT COUNT(*) FROM requests WHERE status='approved'"
    )
    approved = cur.fetchone()[0]

    cur.execute(
        "SELECT COUNT(*) FROM requests WHERE status='rejected'"
    )
    rejected = cur.fetchone()[0]

    con.close()

    safe_send(
        chat_id,
        f"""📊 آمار None Store

📦 مجموع درخواست‌ها: {total}

⏳ در انتظار بررسی: {pending}

✅ تأیید شده: {approved}

❌ رد شده: {rejected}""",
        admin_keyboard()
    )


# =====================================
# ADMIN PENDING REQUESTS
# =====================================

def admin_pending(chat_id):

    con = db()
    cur = con.cursor()

    cur.execute("""
        SELECT id, app_name, user_id
        FROM requests
        WHERE status='pending'
        ORDER BY id DESC
        LIMIT 10
    """)

    rows = cur.fetchall()

    con.close()

    if not rows:

        safe_send(
            chat_id,
            "در حال حاضر درخواست جدیدی وجود ندارد.",
            admin_keyboard()
        )

        return

    keyboard = []

    for item in rows:

        keyboard.append(
            row(
                button(
                    f"📱 {item['app_name']} | #{item['id']}",
                    f"admin_view_{item['id']}"
                )
            )
        )

    keyboard.append(
        row(
            button("↩️ بازگشت", "admin_home")
        )
    )

    safe_send(
        chat_id,
        "📋 درخواست‌های در انتظار بررسی:",
        keyboard
    )


# =====================================
# ADMIN REQUEST DETAIL
# =====================================

def admin_request_detail(chat_id, request_id):

    con = db()
    cur = con.cursor()

    cur.execute(
        "SELECT * FROM requests WHERE id=?",
        (request_id,)
    )

    item = cur.fetchone()

    con.close()

    if not item:

        safe_send(chat_id, "درخواست پیدا نشد.")
        return

    text = f"""📋 جزئیات درخواست

شماره: {item['id']}

نام:
{item['app_name']}

توضیحات:
{item['description']}

نسخه:
{item['version']}

دسته‌بندی:
{item['category']}

شناسه کاربر:
{item['user_id']}

نوع APK:
{item['apk_type']}

لینک:
{item['apk_link'] or 'ندارد'}

وضعیت:
{item['status']}"""

    if item["status"] != "pending":

        safe_send(chat_id, text, admin_keyboard())
        return

    safe_send(
        chat_id,
        text,
        [
            row(
                button("✅ تأیید", f"admin_approve_{request_id}"),
                button("❌ رد", f"admin_reject_{request_id}")
            ),
            row(
                button("↩️ بازگشت", "admin_pending")
            )
        ]
    )


# =====================================
# ADMIN APPROVE
# =====================================

def admin_approve(chat_id, request_id):

    con = db()
    cur = con.cursor()

    cur.execute("""
        SELECT user_id, chat_id, app_name, status
        FROM requests
        WHERE id=?
    """, (request_id,))

    item = cur.fetchone()

    if not item:

        con.close()
        safe_send(chat_id, "درخواست پیدا نشد.")
        return

    if item["status"] != "pending":

        con.close()
        safe_send(chat_id, "این درخواست قبلاً بررسی شده است.")
        return

    cur.execute("""
        UPDATE requests
        SET status='approved'
        WHERE id=? AND status='pending'
    """, (request_id,))

    changed = cur.rowcount

    con.commit()
    con.close()

    if not changed:
        safe_send(chat_id, "این درخواست قبلاً بررسی شده است.")
        return

    safe_send(
        item["chat_id"] or item["user_id"],
        f"🎉 اپلیکیشن «{item['app_name']}» تأیید شد."
    )

    safe_send(
        chat_id,
        f"✅ درخواست شماره {request_id} تأیید شد.",
        admin_keyboard()
    )


# =====================================
# ADMIN REJECT
# =====================================

def admin_reject_start(user_id, chat_id, request_id):

    set_state(
        user_id,
        "admin_reject_reason",
        {
            "chat_id": str(chat_id),
            "request_id": int(request_id)
        }
    )

    safe_send(
        chat_id,
        f"""❌ رد درخواست شماره {request_id}

حالا دلیل رد درخواست را به صورت پیام متنی ارسال کن.

برای لغو عملیات، /cancel را بفرست."""
    )


def admin_reject_finish(user_id, chat_id, reason):

    state = get_state(user_id)

    if not state:
        return

    request_id = state["data"].get("request_id")

    con = db()
    cur = con.cursor()

    cur.execute("""
        SELECT user_id, chat_id, app_name, status
        FROM requests
        WHERE id=?
    """, (request_id,))

    item = cur.fetchone()

    if not item:

        con.close()
        clear_state(user_id)
        safe_send(chat_id, "درخواست پیدا نشد.")
        return

    if item["status"] != "pending":

        con.close()
        clear_state(user_id)
        safe_send(chat_id, "این درخواست قبلاً بررسی شده است.")
        return

    cur.execute("""
        UPDATE requests
        SET status='rejected'
        WHERE id=? AND status='pending'
    """, (request_id,))

    changed = cur.rowcount

    con.commit()
    con.close()

    clear_state(user_id)

    if not changed:

        safe_send(chat_id, "این درخواست قبلاً بررسی شده است.")
        return

    safe_send(
        item["chat_id"] or item["user_id"],
        f"""❌ اپلیکیشن «{item['app_name']}» رد شد.

دلیل:
{reason}"""
    )

    safe_send(
        chat_id,
        f"❌ درخواست شماره {request_id} رد شد.",
        admin_keyboard()
    )


# =====================================
# ADMIN COMMANDS
# =====================================

def admin_command(sender_id, chat_id, text):

    if not is_admin(sender_id, chat_id):
        return False

    parts = text.split(maxsplit=2)

    command = parts[0]

    if command == "/admin":

        admin_panel(chat_id)
        return True

    if command == "/requests":

        admin_pending(chat_id)
        return True

    if command == "/stats":

        admin_stats(chat_id)
        return True

    if command == "/approve":

        if len(parts) < 2 or not parts[1].isdigit():

            safe_send(chat_id, "فرمت صحیح:\n/approve ID")
            return True

        admin_approve(chat_id, int(parts[1]))
        return True

    if command == "/reject":

        if len(parts) < 2 or not parts[1].isdigit():

            safe_send(chat_id, "فرمت صحیح:\n/reject ID دلیل")
            return True

        if len(parts) < 3:

            admin_reject_start(
                sender_id,
                chat_id,
                int(parts[1])
            )

        else:

            admin_reject_finish_direct(
                chat_id,
                int(parts[1]),
                parts[2]
            )

        return True

    return False


def admin_reject_finish_direct(chat_id, request_id, reason):

    con = db()
    cur = con.cursor()

    cur.execute("""
        SELECT user_id, chat_id, app_name, status
        FROM requests
        WHERE id=?
    """, (request_id,))

    item = cur.fetchone()

    if not item:

        con.close()
        safe_send(chat_id, "درخواست پیدا نشد.")
        return

    if item["status"] != "pending":

        con.close()
        safe_send(chat_id, "این درخواست قبلاً بررسی شده است.")
        return

    cur.execute("""
        UPDATE requests
        SET status='rejected'
        WHERE id=? AND status='pending'
    """, (request_id,))

    con.commit()
    con.close()

    safe_send(
        item["chat_id"] or item["user_id"],
        f"""❌ اپلیکیشن «{item['app_name']}» رد شد.

دلیل:
{reason}"""
    )

    safe_send(chat_id, "درخواست رد شد.", admin_keyboard())


# =====================================
# BUTTON HANDLER
# =====================================

def handle_button(user_id, chat_id, button_id):

    state = get_state(user_id)

    # عمومی

    if button_id == "help":

        show_help(chat_id, bool(state))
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

    # مدیریت

    if button_id.startswith("admin_"):

        if not is_admin(user_id, chat_id):
            return True

        if button_id == "admin_home":

            admin_panel(chat_id)
            return True

        if button_id == "admin_pending":

            admin_pending(chat_id)
            return True

        if button_id == "admin_stats":

            admin_stats(chat_id)
            return True

        parts = button_id.split("_")

        if len(parts) == 3 and parts[2].isdigit():

            action = parts[1]
            request_id = int(parts[2])

            if action == "view":

                admin_request_detail(chat_id, request_id)

            elif action == "approve":

                admin_approve(chat_id, request_id)

            elif action == "reject":

                admin_reject_start(
                    user_id,
                    chat_id,
                    request_id
                )

            return True

        return True

    if not state:
        return False

    # ویرایش

    if button_id == "edit_menu":

        if state["step"] != "confirm":
            return True

        edit_menu(user_id, chat_id)
        return True

    if button_id == "back_preview":

        show_preview(user_id, chat_id)
        return True

    edit_buttons = {

        "edit_name": "edit_name",
        "edit_description": "edit_description",
        "edit_version": "edit_version"
    }

    if button_id in edit_buttons:

        set_state(
            user_id,
            edit_buttons[button_id],
            state["data"]
        )

        prompts = {

            "edit_name": "📝 نام جدید اپلیکیشن را وارد کن:",

            "edit_description": "📄 توضیحات جدید را وارد کن:",

            "edit_version": "🔢 نسخه جدید را وارد کن:"
        }

        safe_send(
            chat_id,
            prompts[button_id],
            [
                row(
                    button("↩️ بازگشت به ویرایش", "edit_menu")
                )
            ]
        )

        return True

    if button_id == "edit_category":

        set_state(user_id, "edit_category", state["data"])

        safe_send(
            chat_id,
            "📂 دسته‌بندی جدید را انتخاب کن:",
            [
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
                row(
                    button("↩️ بازگشت", "back_preview")
                )
            ]
        )

        return True

    if button_id == "edit_apk":

        set_state(user_id, "edit_apk", state["data"])

        safe_send(
            chat_id,
            "📦 روش جدید APK را انتخاب کن:",
            [
                row(
                    button("📁 ارسال فایل APK", "edit_apk_file")
                ),
                row(
                    button("🔗 ارسال لینک", "edit_apk_link")
                ),
                row(
                    button("↩️ بازگشت", "back_preview")
                )
            ]
        )

        return True

    if button_id == "edit_apk_file":

        if state["step"] != "edit_apk":
            return True

        set_state(user_id, "edit_apk_file", state["data"])

        safe_send(
            chat_id,
            "📁 فایل APK جدید را ارسال کن.",
            [
                row(
                    button("↩️ بازگشت", "edit_apk")
                )
            ]
        )

        return True

    if button_id == "edit_apk_link":

        if state["step"] != "edit_apk":
            return True

        set_state(user_id, "edit_apk_link", state["data"])

        safe_send(
            chat_id,
            "🔗 لینک APK جدید را ارسال کن.",
            [
                row(
                    button("↩️ بازگشت", "edit_apk")
                )
            ]
        )

        return True

    # دسته‌بندی

    if button_id in CATEGORIES:

        if state["step"] not in ["category", "edit_category"]:
            return True

        data = state["data"]

        data["category"] = CATEGORIES[button_id]

        if state["step"] == "edit_category":

            set_state(user_id, "confirm", data)
            show_preview(user_id, chat_id)

        else:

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

    # تأیید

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

    text = text.strip()

    # شناسه

    if text == "/myid":

        show_my_id(user_id, chat_id)
        return

    # دستورات مدیریتی

    if text.startswith("/"):

        if admin_command(user_id, chat_id, text):
            return

    # لغو عملیات رد درخواست

    if text == "/cancel":

        state = get_state(user_id)

        if state and state["step"] == "admin_reject_reason":

            clear_state(user_id)

            admin_panel(chat_id)
            return

    # دستورات عمومی

    if text in ["/start", "شروع", "منوی اصلی"]:

        state = get_state(user_id)

        if state:

            safe_send(
                chat_id,
                "یک ثبت نیمه‌کاره داری.\nمی‌خواهی ادامه بدهی؟",
                [
                    row(
                        button("↩️ ادامه ثبت", "resume_reg"),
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

    # فایل

    if message.get("file"):

        handle_file(user_id, chat_id, message)
        return

    # وضعیت

    state = get_state(user_id)

    if state and state["step"] == "admin_reject_reason":

        if not is_admin(user_id, chat_id):
            return

        admin_reject_finish(user_id, chat_id, text)
        return

    # دکمه‌های متنی جایگزین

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

    if handle_text_input(user_id, chat_id, text):
        return

    if not state:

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

    print("None Store Bot V3 started.")


@app.get("/")
def home():

    return {
        "status": "online",
        "project": "None Store App Registration Bot",
        "version": "3.0"
    }


@app.get("/health")
def health():

    return {
        "status": "healthy"
    }
