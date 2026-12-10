from fastapi import FastAPI

from config import (
    PROJECT_NAME,
    VERSION,
    TOKEN,
    ADMIN_ID
)

from database import init_db

from bot import (
    start_polling,
    stop_polling,
    get_polling_status
)


app = FastAPI(
    title=PROJECT_NAME,
    version=VERSION
)


# =====================================
# STARTUP
# =====================================

@app.on_event("startup")
def startup():

    print("================================")
    print("Starting None Store Bot...")
    print("================================")

    try:

        print("Initializing database...")

        init_db()

        print("Database ready.")

    except Exception as error:

        print("DATABASE ERROR:", error)

        raise

    if not TOKEN:

        print("ERROR: BOT_TOKEN is missing.")

        return

    if not ADMIN_ID:

        print(
            "WARNING: ADMIN_ID is not configured. "
            "Admin access is disabled."
        )

    start_polling()

    print("None Store Bot startup completed.")


# =====================================
# SHUTDOWN
# =====================================

@app.on_event("shutdown")
def shutdown():

    stop_polling()

    print("Server shutting down.")


# =====================================
# HOME
# =====================================

@app.get("/")
def home():

    return {
        "status": "online",
        "project": PROJECT_NAME,
        "version": VERSION,
        "bot": get_polling_status()
    }


# =====================================
# HEALTH
# =====================================

@app.get("/health")
def health():

    bot = get_polling_status()

    return {
        "status": "healthy",
        "service": "None Store Bot",
        "polling": bot["running"],
        "last_poll_success": bot["last_success"],
        "last_poll_error": bot["last_error"]
    }


# =====================================
# PING
# =====================================

@app.get("/ping")
def ping():

    return {
        "status": "awake"
    }
