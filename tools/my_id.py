def show_user_id(chat_id, sender_id, send_message, main_keyboard):

    send_message(
        chat_id,

        "👤 شناسه کاربری شما:\n\n"

        f"{sender_id}\n\n"

        "این شناسه برای شناسایی حساب شما استفاده می‌شود.",

        main_keyboard()
    )
