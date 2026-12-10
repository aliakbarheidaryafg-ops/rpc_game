import os

ADMIN_ID = os.getenv("ADMIN_ID", "").strip()

def is_admin(user_id):
    return bool(ADMIN_ID) and str(user_id) == ADMIN_ID

def handle_admin(sender, chat, text):
    if text == "/admin":
        if not is_admin(sender):
            return False

        from rubika import send_message
        send_message(chat, "پنل مدیریت Magic Store فعال است.")
        return True

    return False
