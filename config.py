import os
import time
import threading
import requests

from collections import OrderedDict

# ==========================================
# CONFIG
# ==========================================

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = os.getenv("ADMIN_ID", "").strip()

API_URL = f"https://botapi.rubika.ir/v3/{TOKEN}"

API_TIMEOUT = 25

POLLING_DELAY = 3

SEND_INTERVAL = 2

MAX_PROCESSED = 5000

USER_STATE_TIMEOUT = 300

# ==========================================
# RUNTIME STATE
# ==========================================

bot_running = False

last_error = None

last_success = None

last_send_time = 0

received_count = 0

sent_count = 0

# ==========================================
# THREADING
# ==========================================

stop_event = threading.Event()

send_lock = threading.Lock()

poll_lock = threading.Lock()

state_lock = threading.Lock()

processed_lock = threading.Lock()

# ==========================================
# SESSION
# ==========================================

session = requests.Session()

# ==========================================
# STORAGE
# ==========================================

user_states = {}

processed_messages = OrderedDict()

# آخرین Offset دریافت‌شده
current_offset = None
