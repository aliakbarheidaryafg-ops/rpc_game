import sqlite3
import json

from config import DATABASE_PATH


def db():

    con = sqlite3.connect(
        DATABASE_PATH,
        timeout=30
    )

    con.row_factory = sqlite3.Row

    con.execute("PRAGMA busy_timeout=30000")

    return con


def init_db():

    con = db()
    cur = con.cursor()

    cur.execute("PRAGMA journal_mode=WAL")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS requests (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            user_id TEXT,

            app_name TEXT,

            description TEXT,

            version TEXT,

            category TEXT,

            download_link TEXT,

            status TEXT DEFAULT 'pending'

        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS states (

            user_id TEXT PRIMARY KEY,

            step TEXT,

            data TEXT

        )
    """)

    existing = {
        row["name"]
        for row in cur.execute(
            "PRAGMA table_info(requests)"
        ).fetchall()
    }

    columns = {

        "chat_id": "TEXT",

        "apk_type": "TEXT",

        "apk_link": "TEXT",

        "apk_file_message_id": "TEXT",

        "apk_file_name": "TEXT",

        "apk_file_size": "TEXT",

        "created_at": "TEXT"

    }

    for name, sql_type in columns.items():

        if name not in existing:

            cur.execute(
                f"ALTER TABLE requests ADD COLUMN {name} {sql_type}"
            )

    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_requests_user
        ON requests(user_id)
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_requests_status
        ON requests(status)
    """)

    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_requests_created
        ON requests(created_at)
    """)

    con.commit()
    con.close()


# =====================================
# USER STATES
# =====================================

def get_state(user_id):

    con = db()

    result = con.execute(
        """
        SELECT step, data
        FROM states
        WHERE user_id=?
        """,
        (str(user_id),)
    ).fetchone()

    con.close()

    if not result:
        return None

    try:
        data = json.loads(result["data"])
    except Exception:
        data = {}

    return {
        "step": result["step"],
        "data": data
    }


def set_state(user_id, step, data):

    con = db()

    con.execute(
        """
        INSERT OR REPLACE INTO states
        (user_id, step, data)
        VALUES (?, ?, ?)
        """,
        (
            str(user_id),
            str(step),
            json.dumps(
                data,
                ensure_ascii=False
            )
        )
    )

    con.commit()
    con.close()


def update_state(user_id, state, step=None):

    if step:
        state["step"] = step

    set_state(
        user_id,
        state["step"],
        state["data"]
    )


def clear_state(user_id):

    con = db()

    con.execute(
        "DELETE FROM states WHERE user_id=?",
        (str(user_id),)
    )

    con.commit()
    con.close()


# =====================================
# REQUEST HELPERS
# =====================================

def get_request(request_id):

    con = db()

    result = con.execute(
        "SELECT * FROM requests WHERE id=?",
        (int(request_id),)
    ).fetchone()

    con.close()

    return result


def get_user_requests(user_id, limit=20):

    con = db()

    result = con.execute(
        """
        SELECT id, app_name, status
        FROM requests
        WHERE user_id=?
        ORDER BY id DESC
        LIMIT ?
        """,
        (str(user_id), int(limit))
    ).fetchall()

    con.close()

    return result


def get_pending_requests(limit=10):

    con = db()

    result = con.execute(
        """
        SELECT id, app_name, user_id
        FROM requests
        WHERE status='pending'
        ORDER BY id DESC
        LIMIT ?
        """,
        (int(limit),)
    ).fetchall()

    con.close()

    return result


def get_statistics():

    con = db()

    total = con.execute(
        "SELECT COUNT(*) FROM requests"
    ).fetchone()[0]

    pending = con.execute(
        "SELECT COUNT(*) FROM requests WHERE status='pending'"
    ).fetchone()[0]

    approved = con.execute(
        "SELECT COUNT(*) FROM requests WHERE status='approved'"
    ).fetchone()[0]

    rejected = con.execute(
        "SELECT COUNT(*) FROM requests WHERE status='rejected'"
    ).fetchone()[0]

    con.close()

    return {
        "total": total,
        "pending": pending,
        "approved": approved,
        "rejected": rejected
    }
