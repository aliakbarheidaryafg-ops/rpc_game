import time
import config


def request_username(
    chat_id,
    sender_id,
    send_message,
    main_keyboard
):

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


def lookup_chat_id(username, api):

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


def process_username(
    chat_id,
    username,
    api,
    send_message,
    main_keyboard
):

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

        result_id = lookup_chat_id(username, api)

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
