import threading

from contextlib import asynccontextmanager

from fastapi import FastAPI

import config

from bot import polling


# ==========================================
# LIFESPAN
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    if config.TOKEN:

        config.stop_event.clear()

        thread = threading.Thread(
            target=polling,
            daemon=True,
            name="FunBox-Polling"
        )

        thread.start()

        print("FunBox Server Started")

    else:

        print(
            "ERROR: BOT_TOKEN is missing"
        )

    yield

    config.stop_event.set()

    print("FunBox Server Stopping")


# ==========================================
# FASTAPI
# ==========================================

app = FastAPI(

    title="FunBox",

    version="1.2",

    lifespan=lifespan

)


# ==========================================
# HOME
# ==========================================

@app.get("/")
def home():

    return {

        "project": "FunBox",

        "version": "1.2",

        "status": "running"

    }


# ==========================================
# HEALTH
# ==========================================

@app.get("/health")
def health():

    return {

        "project": "FunBox",

        "version": "1.2",

        "server": "running",

        "token_configured": bool(
            config.TOKEN
        ),

        "admin_configured": bool(
            config.ADMIN_ID
        ),

        "polling": config.bot_running,

        "received_count": config.received_count,

        "sent_count": config.sent_count,

        "last_success": config.last_success,

        "last_error": config.last_error

    }


# ==========================================
# END
# ==========================================
