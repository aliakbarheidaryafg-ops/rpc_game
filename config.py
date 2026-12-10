import os

TOKEN = os.getenv("BOT_TOKEN", "").strip()

ADMIN_ID = os.getenv("ADMIN_ID", "").strip()

DATABASE_PATH = os.getenv("DATABASE_PATH", "bot.db")

API = f"https://botapi.rubika.ir/v3/{TOKEN}"

PROJECT_NAME = "None Store App Registration Bot"

VERSION = "4.1"

API_TIMEOUT = 40

POLLING_TIMEOUT = 35

POLLING_RETRY_DELAY = 5

POLLING_IDLE_DELAY = 1.5
