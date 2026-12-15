"""Ma'lumotlar bazasi qatlami (SQLite + aiosqlite)"""
import aiosqlite
from config import DB_PATH

DB: aiosqlite.Connection = None

async def init_db():
    global DB
    DB = await aiosqlite.connect(DB_PATH)
    DB.row_factory = aiosqlite.Row
    await DB.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        full_name TEXT,
        tariff_until TEXT,
        is_banned INTEGER DEFAULT 0,
        ban_reason TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS movies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE NOT NULL,
        title TEXT NOT NULL,
        year TEXT,
        genre TEXT,
        description TEXT,
        video_file_id TEXT,
        is_paid INTEGER DEFAULT 0,
        price INTEGER DEFAULT 0,
        views_count INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS views (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        movie_id INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS purchases (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        movie_id INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, movie_id)
    );
    CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        movie_id INTEGER,
        amount INTEGER,
        status TEXT DEFAULT 'pending',
        receipt_file_id TEXT,
        reject_reason TEXT,
        reviewed_by INTEGER,
        reviewed_at TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS cards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        card_number TEXT,
        holder_name TEXT,
        is_active INTEGER DEFAULT 1,
        added_by INTEGER
    );
    CREATE TABLE IF NOT EXISTS channels (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id INTEGER,
        title TEXT,
        type TEXT,
        is_active INTEGER DEFAULT 1
    );
    """)
    await DB.commit()

# === USERS ===
async def get_user(uid):
    async with DB.execute("SELECT * FROM users WHERE user_id=?", (uid,)) as c:
        return await c.fetchone()

async def add_user(uid, username, full_name):
    await DB.execute(
        "INSERT OR IGNORE INTO users (user_id, username, full_name) VALUES (?, ?, ?)",
        (uid, username or "", full_name or "")
    )
    await DB.commit()

async def ban_user(uid, reason=""):
    await DB.execute("UPDATE users SET is_banned=1, ban_reason=? WHERE user_id=?", (reason, uid))
    await DB.commit()

async def unban_user(uid):
    await DB.execute("UPDATE users SET is_banned=0, ban_reason=NULL WHERE user_id=?", (uid,))
    await DB.commit()

async def get_all_users():
    async with DB.execute("SELECT user_id FROM users WHERE is_banned=0") as c:
        return [r["user_id"] for r in await c.fetchall()]

async def set_tariff(uid, until):
    await DB.execute("UPDATE users SET tariff_until=? WHERE user_id=?", (until, uid))
    await DB.commit()

# === MOVIES ===
async def add_movie(code, title, year, genre, desc, video_id, is_paid, price):
    await DB.execute(
        """INSERT INTO movies (code, title, year, genre, description, video_file_id, is_paid, price)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (code, title, year, genre, desc, video_id, is_paid, price)
    )
    await DB.commit()

async def get_movie_by_code(code):
    async with DB.execute("SELECT * FROM movies WHERE code=?", (code,)) as c:
        return await c.fetchone()

async def get_movie_by_id(mid):
    async with DB.execute("SELECT * FROM movies WHERE id=?", (mid,)) as c:
        return await c.fetchone()

async def search_movies(query):
    async with DB.execute("SELECT * FROM movies WHERE title LIKE ? LIMIT 10", (f"%{query}%",)) as c:
        return await c.fetchall()

async def increment_views(mid):
    await DB.execute("UPDATE movies SET views_count=views_count+1 WHERE id=?", (mid,))
    await DB.commit()

async def log_view(uid, mid):
    await DB.execute("INSERT INTO views (user_id, movie_id) VALUES (?, ?)", (uid, mid))
    await DB.commit()

async def get_top_movies():
    async with DB.execute("SELECT * FROM movies ORDER BY views_count DESC LIMIT 10") as c:
        return await c.fetchall()

async def get_new_movies():
    async with DB.execute("SELECT * FROM movies ORDER BY id DESC LIMIT 10") as c:
        return await c.fetchall()

async def get_all_movies():
    async with DB.execute("SELECT * FROM movies ORDER BY id DESC LIMIT 50") as c:
        return await c.fetchall()

async def delete_movie(mid):
    await DB.execute("DELETE FROM movies WHERE id=?", (mid,))
    await DB.commit()

# === PURCHASES ===
async def has_purchased(uid, mid):
    async with DB.execute("SELECT 1 FROM purchases WHERE user_id=? AND movie_id=?", (uid, mid)) as c:
        return await c.fetchone() is not None

async def add_purchase(uid, mid):
    await DB.execute("INSERT OR IGNORE INTO purchases (user_id, movie_id) VALUES (?, ?)", (uid, mid))
    await DB.commit()

# === PAYMENTS ===
async def add_payment(uid, mid, amount, receipt):
    cur = await DB.execute(
        "INSERT INTO payments (user_id, movie_id, amount, receipt_file_id) VALUES (?, ?, ?, ?)",
        (uid, mid, amount, receipt)
    )
    await DB.commit()
    return cur.lastrowid

async def get_payment(pid):
    async with DB.execute("SELECT * FROM payments WHERE id=?", (pid,)) as c:
        return await c.fetchone()

async def approve_payment(pid, admin_id):
    await DB.execute(
        "UPDATE payments SET status='approved', reviewed_by=?, reviewed_at=CURRENT_TIMESTAMP WHERE id=?",
        (admin_id, pid)
    )
    await DB.commit()

async def reject_payment(pid, admin_id, reason):
    await DB.execute(
        "UPDATE payments SET status='rejected', reject_reason=?, reviewed_by=?, reviewed_at=CURRENT_TIMESTAMP WHERE id=?",
        (reason, admin_id, pid)
    )
    await DB.commit()

async def get_pending_payments():
    async with DB.execute("SELECT * FROM payments WHERE status='pending' ORDER BY id DESC LIMIT 20") as c:
        return await c.fetchall()

async def count_pending_payment(uid):
    async with DB.execute(
        "SELECT COUNT(*) as c FROM payments WHERE user_id=? AND status='pending'", (uid,)
    ) as c:
        return (await c.fetchone())["c"]

# === CARDS ===
async def get_active_card():
    async with DB.execute("SELECT * FROM cards WHERE is_active=1 LIMIT 1") as c:
        return await c.fetchone()

async def add_card(number, holder, added_by):
    await DB.execute("UPDATE cards SET is_active=0")
    await DB.execute(
        "INSERT INTO cards (card_number, holder_name, is_active, added_by) VALUES (?, ?, 1, ?)",
        (number, holder, added_by)
    )
    await DB.commit()

# === CHANNELS ===
async def add_channel(chat_id, title, ctype):
    await DB.execute(
        "INSERT INTO channels (chat_id, title, type, is_active) VALUES (?, ?, ?, 1)",
        (chat_id, title, ctype)
    )
    await DB.commit()

async def get_channels(ctype):
    async with DB.execute("SELECT * FROM channels WHERE type=? AND is_active=1", (ctype,)) as c:
        return await c.fetchall()

async def delete_channel(cid):
    await DB.execute("DELETE FROM channels WHERE id=?", (cid,))
    await DB.commit()

# === STATS ===
async def get_stats():
    async with DB.execute("SELECT COUNT(*) as c FROM users") as c:
        tu = (await c.fetchone())["c"]
    async with DB.execute("SELECT COUNT(*) as c FROM movies") as c:
        tm = (await c.fetchone())["c"]
    async with DB.execute("SELECT COUNT(*) as c FROM payments WHERE status='pending'") as c:
        pp = (await c.fetchone())["c"]
    async with DB.execute("SELECT COUNT(*) as c FROM payments WHERE status='approved'") as c:
        ap = (await c.fetchone())["c"]
    return {"users": tu, "movies": tm, "pending": pp, "approved": ap}