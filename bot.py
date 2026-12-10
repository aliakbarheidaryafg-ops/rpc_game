from admin import admin_test
from database import db_test
from rubika import rubika_test

def start_bot():
    print("Bot Connected")
    admin_test()
    db_test()
    rubika_test()
