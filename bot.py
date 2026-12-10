import time
import threading

from datetime import datetime
from urllib.parse import urlparse

from config import (
    ADMIN_ID,
    POLLING_RETRY_DELAY,
    POLLING_IDLE_DELAY
)

from database import (
    db,
    get_state,
    set_state,
    update_state,
    clear_state,
    get_user_requests,
    get_pending_requests,
    get_statistics
)

from rubika import (
    api,
    safe_send,
    button,
    row,
    forward_file
)


# =====================================
# POLLING CONTROL
# =====================================

polling_lock = threading.Lock()

stop_event = threading.Event()

polling_thread = None

last_poll_success = None

last_poll_error = None


# =====================================
# KEYBOARDS
# =====================================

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


CATEGORIES = {

    "cat_game": "بازی",

    "cat_tools": "ابزار",

    "cat_social": "شبکه اجتماعی",

    "cat_education": "آموزشی",

    "cat_other": "سایر"

}


# =====================================
# ADMIN SECURITY
# =====================================

def is_admin(sender_id):

    if not ADMIN_ID:
        return False

    if sender_id is None:
        return False

    return str(sender_id).strip() == str(ADMIN_ID).strip()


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


def show_my_id(sender_id, chat_id):

    safe_send(
        chat_id,
        f"""🆔 اطلاعات شناسه شما

Sender ID:
{sender_id}

Chat ID:
{chat_id}

برای دسترسی مدیریتی، Sender ID را در متغیر ADMIN_ID قرار بده."""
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

در مرحله آخر امکان ویرایش اطلاعات وجود دارد.

در هر مرحله می‌توانی ثبت را لغو کنی."""

    if active:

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

        safe_send(
            chat_id,
            text,
            main_keyboard()
        )


# =====================================
# REGISTRATION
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

    set_state(
        user_id,
        "name",
        {
            "chat_id": str(chat_id)
        }
    )

    show_current_step(user_id, chat_id)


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
            "📁 فایل APK را همین‌جا ارسال کن:",

        "edit_category":
            "📂 دسته‌بندی جدید را انتخاب کن:"
    }

    if step in ["category", "edit_category"]:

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
# URL
# =====================================

def valid_url(value):

    try:

        parsed = urlparse(value)

        return (
            parsed.scheme in ["http", "https"]
            and bool(parsed.netloc)
        )

    except Exception:

        return False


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
            "نام فایل: " +
            data.get("apk_file_name", "نامشخص")
        )

    else:

        apk_info = (
            "روش APK: لینک\n"
            "لینک: " +
            data.get("apk_link", "")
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

    update_state(
        user_id,
        state,
        "confirm"
    )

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
# EDIT MENU
# =====================================

def edit_menu(user_id, chat_id):

    state = get_state(user_id)

    if not state:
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
# ADMIN NOTIFICATION
# =====================================

def notify_admin(
    request_id,
    user_id,
    chat_id,
    data
):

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

برای بررسی از پنل مدیریت استفاده کن."""

    safe_send(ADMIN_ID, text)

    if data.get("apk_type") == "file":

        try:

            forward_file(
                chat_id,
                ADMIN_ID,
                data.get("apk_file_message_id")
            )

        except Exception as error:

            print("APK forward error:", error)


# =====================================
# SAVE REGISTRATION
# =====================================

def finish_registration(user_id, chat_id):

    con = db()

    try:

        cur = con.cursor()

        cur.execute(
            """
            SELECT step, data
            FROM states
            WHERE user_id=?
            """,
            (str(user_id),)
        )

        result = cur.fetchone()

        if not result or result["step"] != "confirm":
            return

        import json

        data = json.loads(result["data"])

        if not isinstance(data, dict):
            return

        if not data.get("name"):
            return

        cur.execute(
            """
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
            """,
            (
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
            )
        )

        request_id = cur.lastrowid

        cur.execute(
            "DELETE FROM states WHERE user_id=?",
            (str(user_id),)
        )

        con.commit()

    except Exception as error:

        con.rollback()

        print("Registration error:", error)

        safe_send(
            chat_id,
            "❌ خطا در ذخیره درخواست. دوباره تلاش کن."
        )

        return

    finally:

        con.close()

    safe_send(
        chat_id,
        f"""✅ درخواست شما ثبت شد.

شماره درخواست: {request_id}

وضعیت: در انتظار بررسی

پس از بررسی مدیریت، نتیجه به شما اطلاع داده خواهد شد.""",
        main_keyboard()
    )

    notify_admin(
        request_id,
        user_id,
        chat_id,
        data
    )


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

        safe_send(
            chat_id,
            "لطفاً یک متن معتبر ارسال کن."
        )

        return True

    fields = {

        "name": ("name", "description", 100),

        "description": ("description", "version", 2000),

        "version": ("version", "category", 30)

    }

    if step in fields:

        key, next_step, maximum = fields[step]

        if len(text) > maximum:

            safe_send(
                chat_id,
                "متن بیش از حد طولانی است."
            )

            return True

        data[key] = text

        set_state(
            user_id,
            next_step,
            data
        )

        show_current_step(user_id, chat_id)

        return True

    edit_fields = {

        "edit_name": ("name", 100),

        "edit_description": ("description", 2000),

        "edit_version": ("version", 30)

    }

    if step in edit_fields:

        key, maximum = edit_fields[step]

        if len(text) > maximum:

            safe_send(
                chat_id,
                "متن بیش از حد طولانی است."
            )

            return True

        data[key] = text

        set_state(
            user_id,
            "confirm",
            data
        )

        show_preview(user_id, chat_id)

        return True

    if step in ["apk_link", "edit_apk_link"]:

        if not valid_url(text):

            safe_send(
                chat_id,
                "❌ لینک معتبر نیست.\nلطفاً لینک http یا https ارسال کن."
            )

            return True

        data["apk_type"] = "link"

        data["apk_link"] = text

        data.pop("apk_file_message_id", None)

        data.pop("apk_file_name", None)

        data.pop("apk_file_size", None)

        set_state(
            user_id,
            "confirm",
            data
        )

        show_preview(user_id, chat_id)

        return True

    if step in ["apk_file", "edit_apk_file"]:

        safe_send(
            chat_id,
            "در این مرحله باید خود فایل APK را ارسال کنی."
        )

        return True

    if step == "admin_reject_reason":

        if not is_admin(user_id):
            return True

        admin_reject_finish(
            user_id,
            chat_id,
            text
        )

        return True

    if step == "confirm":

        safe_send(
            chat_id,
            "لطفاً از دکمه‌های ویرایش، تأیید یا لغو استفاده کن."
        )

        return True

    if step in ["category", "edit_category"]:

        show_current_step(user_id, chat_id)

        return True

    return False


# =====================================
# FILE HANDLER
# =====================================

def handle_file(user_id, chat_id, message):

    state = get_state(user_id)

    if not state:

        safe_send(
            chat_id,
            "برای ارسال APK ابتدا ثبت اپلیکیشن را شروع کن."
        )

        return

    if state["step"] not in ["apk_file", "edit_apk_file"]:

        safe_send(
            chat_id,
            "در مرحله فعلی نیازی به ارسال فایل نیست."
        )

        return

    file_data = message.get("file")

    if not isinstance(file_data, dict):

        safe_send(
            chat_id,
            "فایل معتبر دریافت نشد."
        )

        return

    file_name = file_data.get("file_name", "")

    file_id = file_data.get("file_id", "")

    if not file_name.lower().endswith(".apk"):

        safe_send(
            chat_id,
            "❌ فایل APK نیست. لطفاً فایل با پسوند apk ارسال کن."
        )

        return

    if not file_id:

        safe_send(
            chat_id,
            "شناسه فایل دریافت نشد. دوباره ارسال کن."
        )

        return

    data = state["data"]

    data["apk_type"] = "file"

    data["apk_file_message_id"] = message.get(
        "message_id",
        ""
    )

    data["apk_file_name"] = file_name

    data["apk_file_size"] = file_data.get("size", "")

    data.pop("apk_link", None)

    set_state(
        user_id,
        "confirm",
        data
    )

    show_preview(user_id, chat_id)


# =====================================
# USER STATUS
# =====================================

def show_status(user_id, chat_id):

    items = get_user_requests(user_id)

    if not items:

        safe_send(
            chat_id,
            "هنوز هیچ درخواستی ثبت نکرده‌ای.",
            main_keyboard()
        )

        return

    result = "📦 درخواست‌های شما:\n\n"

    statuses = {

        "pending": "⏳ در انتظار بررسی",

        "approved": "✅ تأیید شده",

        "rejected": "❌ رد شده"

    }

    for item in items:

        status = statuses.get(
            item["status"],
            item["status"]
        )

        result += (
            f"شماره: {item['id']}\n"
            f"نام: {item['app_name']}\n"
            f"وضعیت: {status}\n\n"
        )

    safe_send(
        chat_id,
        result,
        main_keyboard()
    )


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


def admin_stats(chat_id):

    stats = get_statistics()

    safe_send(
        chat_id,
        f"""📊 آمار None Store

📦 مجموع درخواست‌ها: {stats['total']}

⏳ در انتظار بررسی: {stats['pending']}

✅ تأیید شده: {stats['approved']}

❌ رد شده: {stats['rejected']}""",
        admin_keyboard()
    )


def admin_pending(chat_id):

    items = get_pending_requests()

    if not items:

        safe_send(
            chat_id,
            "در حال حاضر درخواست جدیدی وجود ندارد.",
            admin_keyboard()
        )

        return

    keyboard = []

    for item in items:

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
# ADMIN DETAIL
# =====================================

def admin_request_detail(chat_id, request_id):

    from database import get_request

    item = get_request(request_id)

    if not item:

        safe_send(
            chat_id,
            "درخواست پیدا نشد."
        )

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

نام فایل:
{item['apk_file_name'] or 'ندارد'}

وضعیت:
{item['status']}"""

    if item["status"] != "pending":

        safe_send(
            chat_id,
            text,
            admin_keyboard()
        )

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
# APPROVE
# =====================================

def admin_approve(chat_id, request_id):

    con = db()

    try:

        cur = con.cursor()

        cur.execute(
            """
            SELECT user_id, chat_id, app_name, status
            FROM requests
            WHERE id=?
            """,
            (int(request_id),)
        )

        item = cur.fetchone()

        if not item:

            safe_send(chat_id, "درخواست پیدا نشد.")
            return

        if item["status"] != "pending":

            safe_send(chat_id, "این درخواست قبلاً بررسی شده است.")
            return

        cur.execute(
            """
            UPDATE requests
            SET status='approved'
            WHERE id=? AND status='pending'
            """,
            (int(request_id),)
        )

        if cur.rowcount == 0:

            safe_send(chat_id, "این درخواست قبلاً بررسی شده است.")
            return

        con.commit()

    except Exception as error:

        con.rollback()

        print("Approve error:", error)

        safe_send(chat_id, "خطا در ثبت تأیید.")
        return

    finally:

        con.close()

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
# REJECT
# =====================================

def admin_reject_start(user_id, chat_id, request_id):

    if not is_admin(user_id):
        return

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

حالا دلیل رد درخواست را ارسال کن.

برای لغو عملیات /cancel را بفرست."""
    )


def reject_request(chat_id, request_id, reason):

    con = db()

    try:

        cur = con.cursor()

        cur.execute(
            """
            SELECT user_id, chat_id, app_name, status
            FROM requests
            WHERE id=?
            """,
            (int(request_id),)
        )

        item = cur.fetchone()

        if not item:

            safe_send(chat_id, "درخواست پیدا نشد.")
            return

        if item["status"] != "pending":

            safe_send(chat_id, "این درخواست قبلاً بررسی شده است.")
            return

        cur.execute(
            """
            UPDATE requests
            SET status='rejected'
            WHERE id=? AND status='pending'
            """,
            (int(request_id),)
        )

        if cur.rowcount == 0:

            safe_send(chat_id, "این درخواست قبلاً بررسی شده است.")
            return

        con.commit()

    except Exception as error:

        con.rollback()

        print("Reject error:", error)

        safe_send(chat_id, "خطا در ثبت رد درخواست.")
        return

    finally:

        con.close()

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


def admin_reject_finish(user_id, chat_id, reason):

    if not is_admin(user_id):
        return

    state = get_state(user_id)

    if not state:
        return

    request_id = state["data"].get("request_id")

    if not request_id:
        clear_state(user_id)
        return

    clear_state(user_id)

    reject_request(
        chat_id,
        int(request_id),
        reason
    )


# =====================================
# ADMIN COMMANDS
# =====================================

def admin_command(sender_id, chat_id, text):

    if not is_admin(sender_id):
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

        admin_approve(
            chat_id,
            int(parts[1])
        )

        return True

    if command == "/reject":

        if len(parts) < 2 or not parts[1].isdigit():

            safe_send(chat_id, "فرمت صحیح:\n/reject ID دلیل")
            return True

        request_id = int(parts[1])

        if len(parts) < 3:

            admin_reject_start(
                sender_id,
                chat_id,
                request_id
            )

        else:

            reject_request(
                chat_id,
                request_id,
                parts[2]
            )

        return True

    return False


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

    # مدیریت: بررسی مجوز قبل از هر عملیات

    if button_id.startswith("admin_"):

        if not is_admin(user_id):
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

        parts = button_id.split("_", 2)

        if len(parts) == 3 and parts[2].isdigit():

            action = parts[1]

            request_id = int(parts[2])

            if action == "view":

                admin_request_detail(
                    chat_id,
                    request_id
                )

            elif action == "approve":

                admin_approve(
                    chat_id,
                    request_id
                )

            elif action == "reject":

                admin_reject_start(
                    user_id,
                    chat_id,
                    request_id
                )

        return True

    if not state:
        return False

    step = state["step"]

    # ویرایش

    if button_id == "edit_menu":

        edit_steps = [
            "confirm",
            "edit_name",
            "edit_description",
            "edit_version",
            "edit_category",
            "edit_apk",
            "edit_apk_file",
            "edit_apk_link"
        ]

        if step not in edit_steps:
            return True

        set_state(
            user_id,
            "confirm",
            state["data"]
        )

        edit_menu(user_id, chat_id)

        return True

    if button_id == "back_preview":

        show_preview(user_id, chat_id)
        return True

    edit_buttons = {

        "edit_name": "📝 نام جدید اپلیکیشن را وارد کن:",

        "edit_description": "📄 توضیحات جدید را وارد کن:",

        "edit_version": "🔢 نسخه جدید را وارد کن:"

    }

    if button_id in edit_buttons:

        set_state(
            user_id,
            button_id,
            state["data"]
        )

        safe_send(
            chat_id,
            edit_buttons[button_id],
            [
                row(
                    button("↩️ بازگشت به ویرایش", "edit_menu")
                )
            ]
        )

        return True

    if button_id == "edit_category":

        set_state(
            user_id,
            "edit_category",
            state["data"]
        )

        show_current_step(
            user_id,
            chat_id
        )

        return True

    if button_id == "edit_apk":

        set_state(
            user_id,
            "edit_apk",
            state["data"]
        )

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
                    button("↩️ بازگشت", "edit_menu")
                )
            ]
        )

        return True

    if button_id == "edit_apk_file":

        if step != "edit_apk":
            return True

        set_state(
            user_id,
            "edit_apk_file",
            state["data"]
        )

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

        if step != "edit_apk":
            return True

        set_state(
            user_id,
            "edit_apk_link",
            state["data"]
        )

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

        if step not in ["category", "edit_category"]:
            return True

        data = state["data"]

        data["category"] = CATEGORIES[button_id]

        if step == "edit_category":

            set_state(
                user_id,
                "confirm",
                data
            )

            show_preview(user_id, chat_id)

        else:

            set_state(
                user_id,
                "apk_method",
                data
            )

            show_current_step(user_id, chat_id)

        return True

    # APK

    if button_id == "apk_file":

        if step != "apk_method":
            return True

        set_state(
            user_id,
            "apk_file",
            state["data"]
        )

        show_current_step(user_id, chat_id)

        return True

    if button_id == "apk_link":

        if step != "apk_method":
            return True

        set_state(
            user_id,
            "apk_link",
            state["data"]
        )

        show_current_step(user_id, chat_id)

        return True

    # تأیید

    if button_id == "confirm_submit":

        if step != "confirm":
            return True

        finish_registration(
            user_id,
            chat_id
        )

        return True

    return False


# =====================================
# BUTTON EXTRACTION
# =====================================

def extract_button_id(update, message):

    candidates = [

        message.get("button_id"),

        update.get("button_id"),

        message.get("data")

    ]

    for source in [message, update]:

        aux = source.get("aux_data")

        if isinstance(aux, dict):

            candidates.extend([
                aux.get("button_id"),
                aux.get("buttonId"),
                aux.get("data")
            ])

    for value in candidates:

        if isinstance(value, str) and value.strip():

            return value.strip()

    return None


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

    sender_id = message.get("sender_id")

    if not chat_id or not sender_id:
        return

    user_id = str(sender_id)

    chat_id = str(chat_id)

    text = message.get("text", "")

    if not isinstance(text, str):
        text = ""

    text = text.strip()

    # شناسه

    if text == "/myid":

        show_my_id(
            user_id,
            chat_id
        )

        return

    # دکمه واقعی

    button_id = extract_button_id(
        update,
        message
    )

    if button_id:

        if handle_button(
            user_id,
            chat_id,
            button_id
        ):

            return

    # دستورات مدیر

    if text.startswith("/"):

        if admin_command(
            user_id,
            chat_id,
            text
        ):

            return

    # لغو عملیات رد

    if text == "/cancel":

        state = get_state(user_id)

        if state and state["step"] == "admin_reject_reason":

            if is_admin(user_id):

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

        show_help(
            chat_id,
            bool(get_state(user_id))
        )

        return

    if text in ["❌ لغو ثبت", "لغو"]:

        ask_cancel(user_id, chat_id)

        return

    # فایل

    if message.get("file"):

        handle_file(
            user_id,
            chat_id,
            message
        )

        return

    state = get_state(user_id)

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

        "✏️ ویرایش اطلاعات": "edit_menu",

        "📝 نام": "edit_name",

        "📄 توضیحات": "edit_description",

        "🔢 نسخه": "edit_version",

        "📂 دسته‌بندی": "edit_category",

        "📦 فایل یا لینک APK": "edit_apk",

        "↩️ بازگشت به پیش‌نمایش": "back_preview",

        "↩️ بازگشت به ویرایش": "edit_menu",

        "↩️ بازگشت": "back_preview",

        "✅ تأیید و ارسال": "confirm_submit",

        "↩️ ادامه ثبت": "resume_reg",

        "❌ لغو ثبت": "cancel_reg",

        "✅ بله، لغو کن": "cancel_yes",

        "↩️ ادامه ثبت": "resume_reg"

    }

    if text in text_buttons:

        handle_button(
            user_id,
            chat_id,
            text_buttons[text]
        )

        return

    # دلیل رد درخواست

    if state and state["step"] == "admin_reject_reason":

        if is_admin(user_id):

            admin_reject_finish(
                user_id,
                chat_id,
                text
            )

        return

    if handle_text_input(
        user_id,
        chat_id,
        text
    ):

        return

    if not state:

        main_menu(chat_id)


# =====================================
# POLLING STATUS
# =====================================

def get_polling_status():

    thread = polling_thread

    return {
        "running": bool(
            thread and thread.is_alive()
        ),

        "last_success": last_poll_success,

        "last_error": last_poll_error
    }


# =====================================
# POLLING LOOP
# =====================================

def polling():

    global last_poll_success
    global last_poll_error

    if not polling_lock.acquire(blocking=False):

        print("Polling is already running.")

        return

    print("Rubika polling started.")

    retry_delay = max(
        1,
        POLLING_RETRY_DELAY
    )

    try:

        while not stop_event.is_set():

            try:

                data = {
                    "limit": 100
                }

                offset_id = getattr(
                    polling,
                    "offset_id",
                    None
                )

                if offset_id is not None:

                    data["offset_id"] = offset_id

                result = api(
                    "getUpdates",
                    data
                )

                if not isinstance(result, dict):

                    raise Exception(
                        "Invalid getUpdates response"
                    )

                last_poll_success = datetime.now().isoformat()

                last_poll_error = None

                retry_delay = max(
                    1,
                    POLLING_RETRY_DELAY
                )

                updates = result.get(
                    "updates",
                    []
                )

                if not isinstance(updates, list):

                    raise Exception(
                        "Invalid updates format"
                    )

                for update in updates:

                    if stop_event.is_set():
                        break

                    try:

                        handle_message(update)

                    except Exception as error:

                        print(
                            "Message handling error:",
                            error
                        )

                new_offset = result.get(
                    "next_offset_id"
                )

                if new_offset is not None:

                    polling.offset_id = new_offset

                if not updates:

                    stop_event.wait(
                        POLLING_IDLE_DELAY
                    )

                elif new_offset is None:

                    stop_event.wait(1)

            except Exception as error:

                last_poll_error = str(error)

                print(
                    "Polling error:",
                    error
                )

                stop_event.wait(
                    retry_delay
                )

                retry_delay = min(
                    retry_delay * 2,
                    60
                )

    finally:

        polling_lock.release()

        print("Polling stopped.")


# =====================================
# START POLLING
# =====================================

def start_polling():

    global polling_thread

    if polling_thread and polling_thread.is_alive():

        print("Polling thread is already active.")

        return

    stop_event.clear()

    polling_thread = threading.Thread(
        target=polling,
        daemon=True,
        name="RubikaPolling"
    )

    polling_thread.start()

    print("Polling thread started.")


# =====================================
# STOP POLLING
# =====================================

def stop_polling():

    stop_event.set()

    print("Polling stop requested.")
