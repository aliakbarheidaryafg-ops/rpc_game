import time

import config


# ==========================================
# API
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
# MESSAGE DEDUPLICATION
# ==========================================

def extract_message(update):

    message = (
        update.get("new_message")
        or update.get("message")
        or {}
    )

    if not isinstance(message, dict):
        return None

    return message


def get_update_key(update):

    message = extract_message(update)

    if not message:
        return None

    message_id = message.get("message_id")

    chat_id = (
        update.get("chat_id")
        or message.get("chat_id")
    )

    if not message_id:
        return None

    return f"{chat_id}:{message_id}"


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
# KEYBOARDS
# ==========================================

def make_button(button_id, title):

    return {
        "id": button_id,
        "type": "Simple",
        "button_text": title
    }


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
# GET UPDATES
# ==========================================

def get_updates(offset_id=None):

    data = {
        "limit": 10
    }

    if offset_id:

        data["offset_id"] = str(offset_id)

    return api(
        "getUpdates",
        data
    )


# ==========================================
# ADMIN
# ==========================================

def is_admin(sender_id):

    if not config.ADMIN_ID:
        return False

    return (
        str(sender_id).strip()
        == config.ADMIN_ID
    )


def admin_panel(chat_id):

    send_message(
        chat_id,

        "👑 به پنل مدیریت FunBox خوش آمدی.\n\n"
        "از گزینه‌های زیر استفاده کن.",

        admin_keyboard()
    )


def admin_status(chat_id):

    status = (
        "فعال ✅"
        if config.bot_running
        else "غیرفعال ❌"
    )

    error = config.last_error or "بدون خطا"

    send_message(
        chat_id,

        "📊 وضعیت ربات\n\n"

        f"وضعیت Polling: {status}\n"

        f"آخرین خطا: {error}\n"

        f"پیام‌های دریافتی: {config.received_count}\n"

        f"پیام‌های ارسالی: {config.sent_count}\n"

        f"شناسه مدیر تنظیم شده: "
        f"{'بله' if config.ADMIN_ID else 'خیر'}",

        admin_keyboard()
    )


def admin_info(chat_id):

    send_message(
        chat_id,

        "👥 اطلاعات مدیریت\n\n"

        "شناسایی مدیر: فعال ✅\n"

        "سطح دسترسی: مدیر اصلی\n"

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
# USERNAME SEARCH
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

            "پاسخ API:\n"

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

        "نسخه: 1.2\n"

        "وضعیت: فعال ✅",

        main_keyboard()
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

    config.received_count += 1

    user_key = str(sender_id)

    admin = is_admin(sender_id)

    print(
        "Message:",
        text[:100],
        "| Admin:",
        admin
    )

    # ----------------------
    # CANCEL
    # ----------------------

    if text == "/cancel":

        with config.state_lock:

            config.user_states.pop(
                user_key,
                None
            )

        send_message(
            chat_id,

            "عملیات لغو شد. ✅",

            admin_keyboard() if admin else main_keyboard()
        )

        return

    # ----------------------
    # START
    # ----------------------

    if text == "/start":

        with config.state_lock:

            config.user_states.pop(
                user_key,
                None
            )

        if admin:

            admin_panel(chat_id)

        else:

            start_menu(chat_id)

        return

    # ----------------------
    # ADMIN PANEL
    # ----------------------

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

    # ----------------------
    # HOME
    # ----------------------

    if text == "🏠 منوی اصلی":

        with config.state_lock:

            config.user_states.pop(
                user_key,
                None
            )

        start_menu(chat_id)

        return

    # ----------------------
    # ADMIN STATUS
    # ----------------------

    if text == "📊 وضعیت ربات":

        if admin:

            admin_status(chat_id)

        else:

            send_message(
                chat_id,
                "⛔ دسترسی ندارید."
            )

        return

    # ----------------------
    # ADMIN INFO
    # ----------------------

    if text == "👥 وضعیت مدیر":

        if admin:

            admin_info(chat_id)

        else:

            send_message(
                chat_id,
                "⛔ دسترسی ندارید."
            )

        return

    # ----------------------
    # USER ID
    # ----------------------

    if text in (
        "/myid",
        "👤 شناسه من"
    ):

        show_user_id(
            chat_id,
            sender_id
        )

        return

    # ----------------------
    # HELP
    # ----------------------

    if text == "📚 راهنما":

        show_help(chat_id)

        return

    # ----------------------
    # ABOUT
    # ----------------------

    if text == "ℹ️ درباره ربات":

        show_about(chat_id)

        return

    # ----------------------
    # GET ID
    # ----------------------

    if text == "🔎 دریافت شناسه":

        request_username(
            chat_id,
            sender_id
        )

        return

    # ----------------------
    # USER STATE
    # ----------------------

    with config.state_lock:

        state_data = config.user_states.get(
            user_key
        )

    if state_data:

        if state_data.get("state") == "waiting_username":

            state_time = state_data.get("time", 0)

            if time.time() - state_time > config.USER_STATE_TIMEOUT:

                with config.state_lock:

                    config.user_states.pop(
                        user_key,
                        None
                    )

                send_message(
                    chat_id,

                    "⌛ زمان عملیات به پایان رسید.\n"
                    "دوباره درخواست دریافت شناسه بده.",

                    main_keyboard()
                )

                return

            with config.state_lock:

                config.user_states.pop(
                    user_key,
                    None
                )

            process_username(
                chat_id,
                text
            )

            return

    # ----------------------
    # DIRECT USERNAME
    # ----------------------

    if text.startswith("@"):

        process_username(
            chat_id,
            text
        )

        return

    # ----------------------
    # UNKNOWN MESSAGE
    # ----------------------

    send_message(
        chat_id,

        "متوجه پیامت نشدم! 🤔\n\n"
        "از دکمه‌های منو استفاده کن.",

        admin_keyboard() if admin else main_keyboard()
    )


# ==========================================
# POLLING
# ==========================================

def polling():

    if not config.poll_lock.acquire(
        blocking=False
    ):

        print("Polling already running")

        return

    print("FunBox Polling Started")

    config.bot_running = True

    offset_id = config.current_offset

    try:

        while not config.stop_event.is_set():

            try:

                result = get_updates(offset_id)

                if not isinstance(result, dict):

                    raise Exception(
                        "Invalid updates response"
                    )

                updates = result.get(
                    "updates",
                    []
                )

                if not isinstance(updates, list):

                    raise Exception(
                        "Invalid updates list"
                    )

                for update in updates:

                    if config.stop_event.is_set():
                        break

                    try:

                        handle_message(update)

                    except Exception as error:

                        config.last_error = str(error)

                        print(
                            "Message Handler Error:",
                            error
                        )

                next_offset = result.get(
                    "next_offset_id"
                )

                if next_offset:

                    offset_id = str(next_offset)

                    config.current_offset = offset_id

                config.last_success = time.time()

                if not updates:

                    config.stop_event.wait(2)

            except Exception as error:

                config.last_error = str(error)

                print(
                    "Polling Error:",
                    error
                )

                config.stop_event.wait(
                    config.POLLING_DELAY
                )

    finally:

        config.bot_running = False

        config.poll_lock.release()

        print("FunBox Polling Stopped")
