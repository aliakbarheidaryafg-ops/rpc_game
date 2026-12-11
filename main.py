import threading
import hmac
import time

from contextlib import asynccontextmanager

from fastapi import (
    FastAPI,
    Request,
    HTTPException,
    BackgroundTasks
)

import config

from bot import (
    api,
    process_webhook_payload
)


# ==========================================
# WEBHOOK REGISTRATION
# ==========================================

def register_webhook():

    if not config.TOKEN:
        raise Exception("BOT_TOKEN is missing")

    if not config.WEBHOOK_URL:
        raise Exception("WEBHOOK_URL is missing")

    if not config.WEBHOOK_SECRET:
        raise Exception("WEBHOOK_SECRET is missing")

    if not config.WEBHOOK_URL.startswith("https://"):
        raise Exception("Webhook URL must use HTTPS")

    result = api(
        "updateBotEndpoints",
        {
            "url": config.WEBHOOK_URL,
            "type": "ReceiveUpdate"
        }
    )

    config.webhook_registered = True

    config.webhook_error = None

    print("Webhook Registered Successfully")

    print(
        "Webhook URL:",
        config.WEBHOOK_URL
    )

    return result


# ==========================================
# LIFESPAN
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    config.bot_running = False

    config.webhook_registered = False

    if config.TOKEN:

        try:

            register_webhook()

            config.bot_running = True

            print("FunBox Webhook Server Started")

        except Exception as error:

            config.webhook_error = str(error)

            config.last_error = str(error)

            print(
                "Webhook Registration Error:",
                error
            )

    else:

        print("ERROR: BOT_TOKEN is missing")

    yield

    config.bot_running = False

    print("FunBox Server Stopping")


# ==========================================
# FASTAPI
# ==========================================

app = FastAPI(

    title="FunBox",

    version="2.0",

    lifespan=lifespan

)


# ==========================================
# HOME
# ==========================================

@app.get("/")
def home():

    return {

        "project": "FunBox",

        "version": "2.0",

        "status": "running",

        "mode": "webhook",

        "webhook": config.webhook_registered

    }


# ==========================================
# WEBHOOK
# ==========================================

@app.post("/webhook/{secret}")
async def webhook(

    secret: str,

    request: Request,

    background_tasks: BackgroundTasks

):

    # بررسی Secret
    if not hmac.compare_digest(
        secret,
        config.WEBHOOK_SECRET
    ):

        raise HTTPException(
            status_code=403,
            detail="Invalid webhook secret"
        )

    # دریافت JSON
    try:

        payload = await request.json()

    except Exception:

        raise HTTPException(
            status_code=400,
            detail="Invalid JSON"
        )

    if not isinstance(payload, (dict, list)):

        raise HTTPException(
            status_code=400,
            detail="Invalid update format"
        )

    # ثبت زمان دریافت
    config.received_count += 1

    config.last_success = time.time()

    # پردازش پس از پاسخ سریع به روبیکا
    background_tasks.add_task(
        process_webhook_payload,
        payload
    )

    return {

        "status": "OK",

        "received": True

    }


# ==========================================
# HEALTH
# ==========================================

@app.get("/health")
def health():

    return {

        "project": "FunBox",

        "version": "2.0",

        "server": "running",

        "mode": "webhook",

        "token_configured": bool(
            config.TOKEN
        ),

        "admin_configured": bool(
            config.ADMIN_ID
        ),

        "webhook_registered": (
            config.webhook_registered
        ),

        "webhook_error": (
            config.webhook_error
        ),

        "received_count": (
            config.received_count
        ),

        "sent_count": (
            config.sent_count
        ),

        "last_success": (
            config.last_success
        ),

        "last_error": (
            config.last_error
        )

    }


# ==========================================
# END
# ==========================================
