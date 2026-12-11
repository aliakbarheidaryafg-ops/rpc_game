import time
import config


# ==========================================
# API CLIENT
# ==========================================

def api(method, data=None):

    if not config.TOKEN:
        raise Exception("BOT_TOKEN is missing")

    response = config.session.post(
        f"{config.API_URL}/{method}",
        json=data or {},
        timeout=config.API_TIMEOUT
    )

    response.raise_for_status()

    result = response.json()

    if not isinstance(result, dict):
        raise Exception("Invalid API response")

    if result.get("status") != "OK":
        raise Exception(
            f"Rubika API Error: {result}"
        )

    return result.get("data", {})


# ==========================================
# MESSAGE EXTRACTION
# ==========================================

def extract_message(update):

    if not isinstance(update, dict):
        return None

    message = (
        update.get("new_message")
        or update.get("message")
        or {}
    )

    if not isinstance(message, dict):
        return None

    return message


# ==========================================
# UPDATE IDENTIFICATION
# ==========================================

def get_update_key(update):

    message = extract_message(update)

    if not message:
        return None

    message_id = message.get("message_id")

    chat_id = (
        update.get("chat_id")
        or message.get("chat_id")
    )

    if not message_id or not chat_id:
        return None

    return f"{chat_id}:{message_id}"


# ==========================================
# DUPLICATE PROTECTION
# ==========================================

def already_processed(update):

    key = get_update_key(update)

    if not key:
        return False

    with config.processed_lock:

        if key in config.processed_messages:
            return True

        config.processed_messages[key] = time.time()

        while len(config.processed_messages) > config.MAX_PROCESSED:

            config.processed_messages.popitem(
                last=False
            )

    return False


# ==========================================
# KEYBOARD BUTTON
# ==========================================

def make_button(button_id, title):

    return {
        "id": button_id,
        "type": "Simple",
        "button_text": title
    }


# ==========================================
# MAIN KEYBOARD
# ==========================================

def main_keyboard():

    return {
        "resize_keyboard": True,
        "one_time_keyboard": False,

        "rows": [

            {
                "buttons": [
                    make_button(
                        "get_id",
                        "🔎 دریافت شناسه"
                    )
                ]
            },

            {
                "buttons": [
                    make_button(
                        "help",
                        "📚 راهنما"
                    ),

                    make_button(
                        "myid",
                        "👤 شناسه من"
                    )
                ]
            },

            {
                "buttons": [
                    make_button(
                        "about",
                        "ℹ️ درباره ربات"
                    )
                ]
            }

        ]
    }


# ==========================================
# ADMIN KEYBOARD
# ==========================================

def admin_keyboard():

    return {
        "resize_keyboard": True,
        "one_time_keyboard": False,

        "rows": [

            {
                "buttons": [
                    make_button(
                        "admin_status",
                        "📊 وضعیت ربات"
                    )
                ]
            },

            {
                "buttons": [
                    make_button(
                        "admin_users",
                        "👥 وضعیت مدیر"
                    )
                ]
            },

            {
                "buttons": [
                    make_button(
                        "home",
                        "🏠 منوی اصلی"
                    )
                ]
            }

        ]
    }


# ==========================================
# SEND MESSAGE
# ==========================================

def send_message(
    chat_id,
    text,
    keyboard=None,
    keyboard_type=None
):

    if not chat_id:
        return None

    with config.send_lock:

        elapsed = (
            time.time() - config.last_send_time
        )

        if elapsed < config.SEND_INTERVAL:

            time.sleep(
                config.SEND_INTERVAL - elapsed
            )

        data = {
            "chat_id": str(chat_id),
            "text": str(text)
        }

        if keyboard:

            if keyboard_type == "inline":

                data["inline_keypad"] = keyboard

            else:

                data["chat_keypad"] = keyboard
                data["chat_keypad_type"] = "New"

        elif keyboard_type == "remove":

            data["chat_keypad_type"] = "Remove"

        try:

            result = api(
                "sendMessage",
                data
            )

            config.last_send_time = time.time()

            config.sent_count += 1

            config.last_error = None

            return result

        except Exception as error:

            config.last_error = str(error)

            print(
                "Send Error:",
                error
            )

            return None


# ==========================================
# ADMIN CHECK
# ==========================================

def is_admin(sender_id):

    if not config.ADMIN_ID:
        return False

    return (
        str(sender_id).strip()
        == config.ADMIN_ID
    )


# ==========================================
# ADMIN PANEL
# ==========================================

def admin_panel(chat_id):

    send_message(
        chat_id,

        "👑 به پنل مدیریت FunBox خوش آمدی.\n\n"
        "از گزینه‌های زیر استفاده کن.",

        admin_keyboard()
    )


# ==========================================
# ADMIN STATUS
# ==========================================

def admin_status(chat_id):

    status = (
        "فعال ✅"
        if config.bot_running
        else "غیرفعال ❌"
    )

    webhook_status = (
        "فعال ✅"
        if config.webhook_registered
        else "غیرفعال ❌"
    )

    error = config.last_error or "بدون خطا"

    send_message(
        chat_id,

        "📊 وضعیت ربات\n\n"

        f"وضعیت سرور: {status}\n"

        f"وضعیت Webhook: {webhook_status}\n\n"

        f"آخرین خطا: {error}\n\n"

        f"پیام‌های دریافتی: {config.received_count}\n"

        f"پیام‌های ارسالی: {config.sent_count}\n"

        f"شناسه مدیر تنظیم شده: "
        f"{'بله' if config.ADMIN_ID else 'خیر'}",

        admin_keyboard()
    )


# ==========================================
# ADMIN INFORMATION
# ==========================================

def admin_info(chat_id):

    send_message(
        chat_id,

        "👥 اطلاعات مدیریت\n\n"

        "شناسایی مدیر: فعال ✅\n\n"

        "سطح دسترسی: مدیر اصلی\n\n"

        "دسترسی کاربران عادی: محدود",

        admin_keyboard()
    )


# ==========================================
# START MENU
# ==========================================

def start_menu(chat_id):

    send_message(
        chat_id,

        "سلام! 👋\n\n"

        "به FunBox خوش آمدی.\n\n"

        "مجموعه‌ای از ابزارها و سرگرمی‌های روبیکا.\n\n"

        "از منوی زیر استفاده کن:",

        main_keyboard()
    )


# ==========================================
# USER ID
# ==========================================

def show_user_id(chat_id, sender_id):

    send_message(
        chat_id,

        "👤 شناسه کاربری شما:\n\n"

        f"{sender_id}\n\n"

        "این شناسه برای شناسایی حساب شما استفاده می‌شود.",

        main_keyboard()
    )


# ==========================================
# USERNAME LOOKUP
# ==========================================

def get_chat_id(username):

    result = api(
        "getChat",
        {
            "chat_id": username
        }
    )

    chat = result.get("chat", {})

    if not isinstance(chat, dict):
        return None

    return (
        chat.get("chat_id")
        or chat.get("user_id")
        or chat.get("id")
    )


# ==========================================
# REQUEST USERNAME
# ==========================================

def request_username(chat_id, sender_id):

    with config.state_lock:

        config.user_states[str(sender_id)] = {
            "state": "waiting_username",
            "time": time.time()
        }

    send_message(
        chat_id,

        "🔎 دریافت شناسه\n\n"

        "نام کاربری کاربر یا کانال را بفرست.\n\n"

        "مثال:\n"
        "@username\n\n"

        "برای لغو /cancel را ارسال کن.",

        main_keyboard()
    )


# ==========================================
# PROCESS USERNAME
# ==========================================

def process_username(chat_id, username):

    username = username.strip()

    if not username.startswith("@"):

        send_message(
            chat_id,

            "❌ نام کاربری باید با @ شروع شود.",

            main_keyboard()
        )

        return

    if len(username) < 2 or len(username) > 100:

        send_message(
            chat_id,

            "❌ طول نام کاربری معتبر نیست.",

            main_keyboard()
        )

        return

    send_message(
        chat_id,
        "⏳ در حال بررسی نام کاربری..."
    )

    try:

        result_id = get_chat_id(username)

        if not result_id:

            send_message(
                chat_id,

                "❌ شناسه دریافت نشد.\n\n"

                "ممکن است API روبیکا از جستجوی مستقیم "
                "نام کاربری پشتیبانی نکند.",

                main_keyboard()
            )

            return

        send_message(
            chat_id,

            "✅ اطلاعات دریافت شد.\n\n"

            f"نام کاربری: {username}\n\n"

            f"شناسه:\n{result_id}",

            main_keyboard()
        )

    except Exception as error:

        print(
            "Username Lookup Error:",
            error
        )

        send_message(
            chat_id,

            "❌ دریافت شناسه ناموفق بود.\n\n"

            "پاسخ API:\n\n"

            f"{str(error)[:700]}",

            main_keyboard()
        )


# ==========================================
# HELP
# ==========================================

def show_help(chat_id):

    send_message(
        chat_id,

        "📚 راهنمای FunBox\n\n"

        "🔎 دریافت شناسه:\n"
        "نام کاربری با @ ارسال کن.\n\n"

        "👤 شناسه من:\n"
        "شناسه حساب خودت را دریافت کن.\n\n"

        "/start - منوی اصلی\n"
        "/myid - شناسه کاربری\n"
        "/admin - پنل مدیریت\n"
        "/cancel - لغو عملیات",

        main_keyboard()
    )


# ==========================================
# ABOUT
# ==========================================

def show_about(chat_id):

    send_message(
        chat_id,

        "🎮 FunBox\n\n"

        "مجموعه ابزارها و سرگرمی‌های روبیکا.\n\n"

        "نسخه: 2.0\n\n"

        "حالت ارتباطی: Webhook\n\n"

        "وضعیت: فعال ✅",

        main_keyboard()
    )


# ==========================================
# USER STATE MANAGEMENT
# ==========================================

def cancel_user_state(sender_id):

    with config.state_lock:

        config.user_states.pop(
            str(sender_id),
            None
        )


def get_user_state(sender_id):

    with config.state_lock:

        return config.user_states.get(
            str(sender_id)
        )


# ==========================================
# MESSAGE HANDLER
# ==========================================

def handle_message(update):

    if not isinstance(update, dict):
        return

    message = extract_message(update)

    if not message:
        return

    chat_id = (
        update.get("chat_id")
        or message.get("chat_id")
    )

    sender_id = message.get("sender_id")

    text = message.get("text", "")

    if not chat_id or not sender_id:
        return

    if not isinstance(text, str):
        return

    text = text.strip()

    if not text:
        return

    # جلوگیری از پیام تکراری
    if already_processed(update):

        print("Duplicate update ignored")

        return

    user_key = str(sender_id)

    admin = is_admin(sender_id)

    print(
        "Message:",
        text[:100],
        "| Admin:",
        admin
    )

    # ======================================
    # CANCEL
    # ======================================

    if text == "/cancel":

        cancel_user_state(sender_id)

        send_message(
            chat_id,

            "عملیات لغو شد. ✅",

            admin_keyboard() if admin else main_keyboard()
        )

        return

    # ======================================
    # START
    # ======================================

    if text == "/start":

        cancel_user_state(sender_id)

        if admin:

            admin_panel(chat_id)

        else:

            start_menu(chat_id)

        return

    # ======================================
    # ADMIN PANEL
    # ======================================

    if text == "/admin":

        if admin:

            admin_panel(chat_id)

        else:

            send_message(
                chat_id,
                "⛔ دسترسی مدیریت ندارید.",
                main_keyboard()
            )

        return

    # ======================================
    # HOME
    # ======================================

    if text == "🏠 منوی اصلی":

        cancel_user_state(sender_id)

        start_menu(chat_id)

        return

    # ======================================
    # ADMIN STATUS
    # ======================================

    if text == "📊 وضعیت ربات":

        if admin:

            admin_status(chat_id)

        else:

            send_message(
                chat_id,
                "⛔ دسترسی ندارید."
            )

        return

    # ======================================
    # ADMIN INFORMATION
    # ======================================

    if text == "👥 وضعیت مدیر":

        if admin:

            admin_info(chat_id)

        else:

            send_message(
                chat_id,
                "⛔ دسترسی ندارید."
            )

        return

    # ======================================
    # USER ID
    # ======================================

    if text in (
        "/myid",
        "👤 شناسه من"
    ):

        cancel_user_state(sender_id)

        show_user_id(
            chat_id,
            sender_id
        )

        return

    # ======================================
    # HELP
    # ======================================

    if text == "📚 راهنما":

        cancel_user_state(sender_id)

        show_help(chat_id)

        return

    # ======================================
    # ABOUT
    # ======================================

    if text == "ℹ️ درباره ربات":

        cancel_user_state(sender_id)

        show_about(chat_id)

        return

    # ======================================
    # GET ID
    # ======================================

    if text == "🔎 دریافت شناسه":

        request_username(
            chat_id,
            sender_id
        )

        return

    # ======================================
    # USER STATE
    # ======================================

    state_data = get_user_state(sender_id)

    if state_data:

        if state_data.get("state") == "waiting_username":

            state_time = state_data.get("time", 0)

            if time.time() - state_time > config.USER_STATE_TIMEOUT:

                cancel_user_state(sender_id)

                send_message(
                    chat_id,

                    "⌛ زمان عملیات به پایان رسید.\n"
                    "دوباره درخواست دریافت شناسه بده.",

                    main_keyboard()
                )

                return

            cancel_user_state(sender_id)

            process_username(
                chat_id,
                text
            )

            return

    # ======================================
    # DIRECT USERNAME
    # ======================================

    if text.startswith("@"):

        process_username(
            chat_id,
            text
        )

        return

    # ======================================
    # UNKNOWN MESSAGE
    # ======================================

    send_message(
        chat_id,

        "متوجه پیامت نشدم! 🤔\n\n"
        "از دکمه‌های منو استفاده کن.",

        admin_keyboard() if admin else main_keyboard()
    )


# ==========================================
# WEBHOOK UPDATE NORMALIZER
# ==========================================

def process_webhook_update(update):

    if not isinstance(update, dict):
        return

    # ساختار تو در تو
    nested = update.get("update")

    if isinstance(nested, dict):

        process_webhook_update(nested)

        return

    # ساختار data
    data = update.get("data")

    if isinstance(data, dict):

        if (
            "new_message" in data
            or "message" in data
        ):

            process_webhook_update(data)

            return

        if isinstance(data.get("updates"), list):

            process_webhook_payload(
                data["updates"]
            )

            return

    # ساختار مستقیم پیام
    if (
        "new_message" in update
        or "message" in update
    ):

        handle_message(update)

        return

    print(
        "Unknown Webhook Update:",
        str(update)[:500]
    )


# ==========================================
# WEBHOOK PAYLOAD
# ==========================================

def process_webhook_payload(payload):

    if isinstance(payload, list):

        for update in payload:

            try:

                process_webhook_update(update)

            except Exception as error:

                config.last_error = str(error)

                print(
                    "Webhook Handler Error:",
                    error
                )

        return

    if isinstance(payload, dict):

        updates = payload.get("updates")

        if isinstance(updates, list):

            process_webhook_payload(updates)

            return

        process_webhook_update(payload)

        return

    print("Invalid Webhook Payload")
