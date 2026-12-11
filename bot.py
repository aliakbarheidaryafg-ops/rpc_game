import time
import threading
import config

# ==================================================
# TOOL IMPORTS
# ==================================================

from tools.my_id import show_user_id

from tools.username_lookup import (
    request_username,
    process_username
)

from tools.help import show_help

from tools.about import show_about


# ==================================================
# API CLIENT
# ==================================================

def api(method, data=None):

    if not config.TOKEN:
        raise Exception("BOT_TOKEN is missing")

    response = config.session.post(
        f"{config.API_URL}/{method}",
        json=data or {},
        timeout=config.API_TIMEOUT
    )

    response.raise_for_status()

    try:
        result = response.json()

    except Exception:
        raise Exception(
            f"Invalid JSON response: {response.text[:500]}"
        )

    if not isinstance(result, dict):
        raise Exception("Invalid API response")

    if method == "updateBotEndpoints":
        print("WEBHOOK API RESPONSE:", result)

    if result.get("status") != "OK":

        raise Exception(
            f"Rubika API Error: {result}"
        )

    return result.get("data") or {}


# ==================================================
# MESSAGE EXTRACTION
# ==================================================

def extract_message(update):

    if not isinstance(update, dict):
        return None

    for key in (
        "new_message",
        "message",
        "inline_message"
    ):

        message = update.get(key)

        if isinstance(message, dict):
            return message

    return None


# ==================================================
# MESSAGE INFORMATION
# ==================================================

def get_chat_id(update, message):

    chat_id = (
        update.get("chat_id")
        or message.get("chat_id")
        or message.get("object_guid")
    )

    return str(chat_id) if chat_id else None


def get_sender_id(message):

    sender_id = (
        message.get("sender_id")
        or message.get("author_object_guid")
        or message.get("user_id")
    )

    if isinstance(sender_id, dict):

        sender_id = (
            sender_id.get("user_id")
            or sender_id.get("id")
        )

    return str(sender_id) if sender_id else None


def get_message_text(message):

    text = message.get("text")

    if isinstance(text, str) and text.strip():
        return text.strip()

    aux_data = message.get("aux_data")

    if isinstance(aux_data, dict):

        button_id = aux_data.get("button_id")

        if button_id:
            return str(button_id).strip()

    return ""


# ==================================================
# UPDATE IDENTIFICATION
# ==================================================

def get_update_key(update):

    if not isinstance(update, dict):
        return None

    message = extract_message(update)

    if not message:
        return None

    message_id = (
        message.get("message_id")
        or update.get("update_id")
    )

    chat_id = get_chat_id(update, message)

    if not message_id or not chat_id:
        return None

    return f"{chat_id}:{message_id}"


# ==================================================
# DUPLICATE PROTECTION
# ==================================================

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


# ==================================================
# KEYBOARD BUTTON
# ==================================================

def make_button(button_id, title):

    return {
        "id": button_id,
        "type": "Simple",
        "button_text": title
    }


# ==================================================
# MAIN KEYBOARD
# ==================================================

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


# ==================================================
# ADMIN KEYBOARD
# ==================================================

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


# ==================================================
# SEND MESSAGE
# ==================================================

def send_message(
    chat_id,
    text,
    keyboard=None,
    keyboard_type=None
):

    if not chat_id:
        return None

    with config.send_lock:

        try:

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

            result = api(
                "sendMessage",
                data
            )

            config.last_send_time = time.time()

            config.sent_count += 1

            config.last_error = None

            config.last_success = time.time()

            return result

        except Exception as error:

            config.last_send_time = time.time()

            config.last_error = str(error)

            print(
                "Send Error:",
                error
            )

            return None


# ==================================================
# ADMIN CHECK
# ==================================================

def is_admin(sender_id):

    if not config.ADMIN_ID or not sender_id:
        return False

    return (
        str(sender_id).strip()
        == str(config.ADMIN_ID).strip()
    )


# ==================================================
# ADMIN PANEL
# ==================================================

def admin_panel(chat_id):

    send_message(
        chat_id,

        "👑 به پنل مدیریت FunBox خوش آمدی.\n\n"
        "از گزینه‌های زیر استفاده کن.",

        admin_keyboard()
    )


# ==================================================
# ADMIN STATUS
# ==================================================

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

        f"آخرین خطا: {error[:700]}\n\n"

        f"درخواست‌های دریافتی: {config.received_count}\n"

        f"پیام‌های ارسالی: {config.sent_count}\n\n"

        f"شناسه مدیر تنظیم شده: "
        f"{'بله' if config.ADMIN_ID else 'خیر'}",

        admin_keyboard()
    )


# ==================================================
# ADMIN INFORMATION
# ==================================================

def admin_info(chat_id):

    send_message(
        chat_id,

        "👥 اطلاعات مدیریت\n\n"

        "شناسایی مدیر: فعال ✅\n\n"

        "سطح دسترسی: مدیر اصلی\n\n"

        "دسترسی کاربران عادی: محدود",

        admin_keyboard()
    )


# ==================================================
# START MENU
# ==================================================

def start_menu(chat_id):

    send_message(
        chat_id,

        "سلام! 👋\n\n"

        "به FunBox خوش آمدی.\n\n"

        "مجموعه‌ای از ابزارها و سرگرمی‌های روبیکا.\n\n"

        "از منوی زیر استفاده کن:",

        main_keyboard()
    )


# ==================================================
# USER STATE MANAGEMENT
# ==================================================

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


# ==================================================
# MESSAGE HANDLER
# ==================================================

def handle_message(update):

    if not isinstance(update, dict):
        return

    message = extract_message(update)

    if not message:
        return

    chat_id = get_chat_id(update, message)

    sender_id = get_sender_id(message)

    text = get_message_text(message)

    if not chat_id or not sender_id:

        print(
            "Invalid message:",
            "missing chat_id or sender_id"
        )

        return

    if not text:
        return

    if already_processed(update):

        print("Duplicate update ignored")

        return

    user_key = str(sender_id)

    admin = is_admin(sender_id)

    print(
        "Message:",
        text[:100],
        "| Sender:",
        sender_id,
        "| Chat:",
        chat_id,
        "| Admin:",
        admin
    )

    # ======================================
    # CANCEL
    # ======================================

    if text in ("/cancel", "لغو"):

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

    if text in ("/start", "/start funbox"):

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

    if text in (
        "🏠 منوی اصلی",
        "home"
    ):

        cancel_user_state(sender_id)

        start_menu(chat_id)

        return

    # ======================================
    # ADMIN STATUS
    # ======================================

    if text in (
        "📊 وضعیت ربات",
        "admin_status"
    ):

        if admin:
            admin_status(chat_id)

        else:

            send_message(
                chat_id,
                "⛔ دسترسی ندارید.",
                main_keyboard()
            )

        return

    # ======================================
    # ADMIN INFORMATION
    # ======================================

    if text in (
        "👥 وضعیت مدیر",
        "admin_users"
    ):

        if admin:
            admin_info(chat_id)

        else:

            send_message(
                chat_id,
                "⛔ دسترسی ندارید.",
                main_keyboard()
            )

        return

    # ======================================
    # USER ID TOOL
    # ======================================

    if text in (
        "/myid",
        "👤 شناسه من",
        "myid"
    ):

        cancel_user_state(sender_id)

        show_user_id(
            chat_id,
            sender_id,
            send_message,
            main_keyboard
        )

        return

    # ======================================
    # HELP TOOL
    # ======================================

    if text in (
        "📚 راهنما",
        "help"
    ):

        cancel_user_state(sender_id)

        show_help(
            chat_id,
            send_message,
            main_keyboard
        )

        return

    # ======================================
    # ABOUT TOOL
    # ======================================

    if text in (
        "ℹ️ درباره ربات",
        "about"
    ):

        cancel_user_state(sender_id)

        show_about(
            chat_id,
            send_message,
            main_keyboard
        )

        return

    # ======================================
    # GET ID TOOL
    # ======================================

    if text in (
        "🔎 دریافت شناسه",
        "get_id"
    ):

        request_username(
            chat_id,
            sender_id,
            send_message,
            main_keyboard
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
                text,
                api,
                send_message,
                main_keyboard
            )

            return

    # ======================================
    # DIRECT USERNAME
    # ======================================

    if text.startswith("@"):

        process_username(
            chat_id,
            text,
            api,
            send_message,
            main_keyboard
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


# ==================================================
# WEBHOOK UPDATE NORMALIZER
# ==================================================

def process_webhook_update(update):

    if not isinstance(update, dict):
        return

    nested = update.get("update")

    if isinstance(nested, dict):

        process_webhook_update(nested)

        return

    data = update.get("data")

    if isinstance(data, dict):

        process_webhook_update(data)

        return

    updates = update.get("updates")

    if isinstance(updates, list):

        process_webhook_payload(updates)

        return

    message_keys = (
        "new_message",
        "message",
        "inline_message"
    )

    if any(key in update for key in message_keys):

        handle_message(update)

        return

    print(
        "Unknown Webhook Update:",
        str(update)[:1500]
    )


# ==================================================
# WEBHOOK PAYLOAD
# ==================================================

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

        try:

            process_webhook_update(payload)

        except Exception as error:

            config.last_error = str(error)

            print(
                "Webhook Handler Error:",
                error
            )

        return

    print(
        "Invalid Webhook Payload:",
        str(payload)[:500]
    )
