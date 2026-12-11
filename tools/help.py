def show_help(chat_id, send_message, main_keyboard):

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
