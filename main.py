import threading

from fastapi import FastAPI

from config import (
    PROJECT_NAME,
    VERSION,
    TOKEN
)

from database import init_db

from bot import polling


app = FastAPI(
    title=PROJECT_NAME,
    version=VERSION
)


# =====================================
# STARTUP
# =====================================

@app.on_event("startup")
def startup():

    print("Initializing database...")

    init_db()

    print("Database ready.")

    if not TOKEN:

        print("ERROR: BOT_TOKEN is missing.")

        return

    thread = threading.Thread(
        target=polling,
        daemon=True,
        name="RubikaPolling"
    )

    thread.start()

    print("None Store Bot started.")


# =====================================
# SHUTDOWN
# =====================================

@app.on_event("shutdown")
def shutdown():

    import bot

    bot.running = False

    print("Server shutting down.")


# =====================================
# HOME
# =====================================

@app.get("/")
def home():

    return {
        "status": "online",
        "project": PROJECT_NAME,
        "version": VERSION
    }


# =====================================
# HEALTH CHECK
# =====================================

@app.get("/health")
def health():

    return {
        "status": "healthy",
        "service": "None Store Bot"
    }


# =====================================
# KEEP ALIVE CHECK
# =====================================

@app.get("/ping")
def ping():

    return {
        "status": "awake"
    }
