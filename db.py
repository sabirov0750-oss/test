"""PostgreSQL ma'lumotlar qatlami. SQLite ishlatilmaydi."""
import re
import asyncpg
from config import DATABASE_URL

POOL = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
 user_id BIGINT PRIMARY KEY, username TEXT, full_name TEXT,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), last_seen TIMESTAMPTZ NOT NULL DEFAULT NOW(),
 tariff_until TIMESTAMPTZ, vip_until TIMESTAMPTZ, is_banned BOOLEAN NOT NULL DEFAULT FALSE,
 ban_reason TEXT, referred_by BIGINT
);
CREATE TABLE IF NOT EXISTS admins (
 user_id BIGINT PRIMARY KEY, permissions TEXT NOT NULL DEFAULT 'movies,users,channels,payments,broadcast,stats,settings'
);
CREATE TABLE IF NOT EXISTS movies (
 id BIGSERIAL PRIMARY KEY, code TEXT NOT NULL UNIQUE, title TEXT, year TEXT, genre TEXT,
 description TEXT, video_file_id TEXT, source_chat_id BIGINT, source_message_id BIGINT,
 cover_file_id TEXT, media_type TEXT NOT NULL DEFAULT 'video', access_type TEXT NOT NULL DEFAULT 'free', is_paid BOOLEAN NOT NULL DEFAULT FALSE,
 price BIGINT NOT NULL DEFAULT 0, views_count BIGINT NOT NULL DEFAULT 0,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE movies ADD COLUMN IF NOT EXISTS source_chat_id BIGINT;
ALTER TABLE movies ADD COLUMN IF NOT EXISTS source_message_id BIGINT;
ALTER TABLE movies ADD COLUMN IF NOT EXISTS access_type TEXT NOT NULL DEFAULT 'free';
ALTER TABLE movies ADD COLUMN IF NOT EXISTS media_type TEXT NOT NULL DEFAULT 'video';
CREATE TABLE IF NOT EXISTS movie_parts (
 id BIGSERIAL PRIMARY KEY, movie_id BIGINT NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
 part_no INTEGER NOT NULL, video_file_id TEXT, media_type TEXT NOT NULL DEFAULT 'video', source_chat_id BIGINT, source_message_id BIGINT,
 UNIQUE(movie_id, part_no)
);
ALTER TABLE movie_parts ADD COLUMN IF NOT EXISTS source_chat_id BIGINT;
ALTER TABLE movie_parts ADD COLUMN IF NOT EXISTS source_message_id BIGINT;
ALTER TABLE movie_parts ADD COLUMN IF NOT EXISTS media_type TEXT NOT NULL DEFAULT 'video';
CREATE TABLE IF NOT EXISTS movie_variants (
 id BIGSERIAL PRIMARY KEY, movie_id BIGINT NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
 part_id BIGINT REFERENCES movie_parts(id) ON DELETE CASCADE,
 language TEXT, quality TEXT, access_type TEXT NOT NULL DEFAULT 'free',
 price BIGINT NOT NULL DEFAULT 0, video_file_id TEXT,
 source_chat_id BIGINT, source_message_id BIGINT,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS channels (
 id BIGSERIAL PRIMARY KEY, title TEXT NOT NULL, chat_id TEXT, url TEXT NOT NULL,
 kind TEXT NOT NULL DEFAULT 'telegram', active BOOLEAN NOT NULL DEFAULT TRUE,
 position INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS cards (
 id BIGSERIAL PRIMARY KEY, number TEXT NOT NULL, holder TEXT NOT NULL,
 bank TEXT, active BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS tariffs (
 id BIGSERIAL PRIMARY KEY, title TEXT NOT NULL, days INTEGER NOT NULL CHECK(days > 0),
 price BIGINT NOT NULL CHECK(price >= 0), kind TEXT NOT NULL DEFAULT 'premium',
 active BOOLEAN NOT NULL DEFAULT TRUE
);
ALTER TABLE tariffs ADD COLUMN IF NOT EXISTS kind TEXT NOT NULL DEFAULT 'premium';
CREATE TABLE IF NOT EXISTS payments (
 id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(user_id),
 tariff_id BIGINT REFERENCES tariffs(id), movie_id BIGINT REFERENCES movies(id),
 amount BIGINT NOT NULL, receipt_file_id TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
 reject_reason TEXT, reviewed_by BIGINT, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
 reviewed_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS movie_purchases (
 user_id BIGINT NOT NULL REFERENCES users(user_id), movie_id BIGINT NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
 payment_id BIGINT REFERENCES payments(id), purchased_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
 PRIMARY KEY(user_id,movie_id)
);
CREATE TABLE IF NOT EXISTS views (
 id BIGSERIAL PRIMARY KEY, user_id BIGINT, movie_id BIGINT REFERENCES movies(id) ON DELETE SET NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS referrals (
 user_id BIGINT PRIMARY KEY, referrer_id BIGINT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS advertisements (
 id BIGSERIAL PRIMARY KEY, title TEXT, body TEXT NOT NULL, button_text TEXT, button_url TEXT,
 placement TEXT NOT NULL DEFAULT 'home', active BOOLEAN NOT NULL DEFAULT TRUE,
 starts_at TIMESTAMPTZ, ends_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS movie_requests (
 id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL, request_text TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'new', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS web_sessions (
 id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL, token_hash TEXT NOT NULL UNIQUE,
 expires_at TIMESTAMPTZ NOT NULL, revoked_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_movies_code ON movies(code);
CREATE INDEX IF NOT EXISTS idx_movies_title ON movies(title);
CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(status);
CREATE INDEX IF NOT EXISTS idx_users_created ON users(created_at);
CREATE INDEX IF NOT EXISTS idx_views_movie ON views(movie_id);
CREATE INDEX IF NOT EXISTS idx_parts_movie ON movie_parts(movie_id, part_no);
"""

async def init_db():
    global POOL
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL kiritilmagan. PostgreSQL ulanish manzilini sozlang.")
    POOL = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=10, command_timeout=60)
    async with POOL.acquire() as conn:
        await conn.execute(SCHEMA)
        await conn.execute("INSERT INTO settings(key,value) VALUES('fake_subscription','0') ON CONFLICT(key) DO NOTHING")

def _sql(query):
    # Eski handlerlardagi ? parametrlarini PostgreSQL $1, $2 ko'rinishiga o'tkazadi.
    i = 0
    out = []
    for ch in query:
        if ch == "?":
            i += 1
            out.append(f"${i}")
        else:
            out.append(ch)
    return "".join(out)

async def _one(sql, args=()):
    async with POOL.acquire() as c:
        row = await c.fetchrow(_sql(sql), *args)
        return dict(row) if row else None

async def _all(sql, args=()):
    async with POOL.acquire() as c:
        rows = await c.fetch(_sql(sql), *args)
        return [dict(r) for r in rows]

async def _run(sql, args=()):
    sql = _sql(sql.strip())
    sql = re.sub(r"^INSERT OR IGNORE INTO", "INSERT INTO", sql, flags=re.I)
    if sql.upper().startswith("INSERT INTO") and "ON CONFLICT" not in sql.upper():
        sql += " ON CONFLICT DO NOTHING"
    async with POOL.acquire() as c:
        return await c.execute(sql, *args)

async def add_user(uid, username, name, ref=None):
    async with POOL.acquire() as c:
        await c.execute("""INSERT INTO users(user_id,username,full_name,referred_by)
        VALUES($1,$2,$3,$4) ON CONFLICT(user_id) DO UPDATE SET
        username=EXCLUDED.username, full_name=EXCLUDED.full_name, last_seen=NOW()""", uid, username, name, ref)
        if ref and ref != uid:
            await c.execute("INSERT INTO referrals(user_id,referrer_id) VALUES($1,$2) ON CONFLICT(user_id) DO NOTHING", uid, ref)

async def get_user(uid): return await _one("SELECT * FROM users WHERE user_id=?", (uid,))
async def all_users(): return await _all("SELECT user_id FROM users WHERE is_banned=FALSE")
async def ban(uid, reason): await _run("UPDATE users SET is_banned=TRUE,ban_reason=? WHERE user_id=?", (reason,uid))
async def unban(uid): await _run("UPDATE users SET is_banned=FALSE,ban_reason=NULL WHERE user_id=?", (uid,))
async def add_movie(code,title,year,genre,description,video,cover,is_paid,price,source_chat_id=None,source_message_id=None,access_type=None,media_type='video'):
    async with POOL.acquire() as c:
        row=await c.fetchrow("""INSERT INTO movies(code,title,year,genre,description,video_file_id,cover_file_id,is_paid,price,source_chat_id,source_message_id,access_type,media_type)
        VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13) RETURNING id""",
        code,title,year,genre,description,video,cover,bool(is_paid),price,source_chat_id,source_message_id,access_type or ("premium" if is_paid else "free"),media_type)
        return row["id"]
async def get_movie(code): return await _one("SELECT * FROM movies WHERE code=?", (code,))
async def movie_id(mid): return await _one("SELECT * FROM movies WHERE id=?", (mid,))
async def search_movies(q,limit=10,offset=0):
    return await _all("SELECT * FROM movies WHERE COALESCE(title,'') ILIKE ? ORDER BY id DESC LIMIT ? OFFSET ?", (f"%{q}%",limit,offset))
async def movie_list(limit=20,offset=0): return await _all("SELECT * FROM movies ORDER BY id DESC LIMIT ? OFFSET ?",(limit,offset))
async def top_movies(): return await _all("SELECT * FROM movies ORDER BY views_count DESC,id DESC LIMIT 10")
async def new_movies(): return await _all("SELECT * FROM movies ORDER BY id DESC LIMIT 10")
async def record_view(uid,mid):
    async with POOL.acquire() as c:
        await c.execute("INSERT INTO views(user_id,movie_id) VALUES($1,$2)",uid,mid)
        await c.execute("UPDATE movies SET views_count=views_count+1 WHERE id=$1",mid)
async def delete_movie(mid): await _run("DELETE FROM movies WHERE id=?", (mid,))
async def add_part(mid,file_id=None,source_chat_id=None,source_message_id=None,media_type='video'):
    async with POOL.acquire() as c:
        n=await c.fetchval("SELECT COALESCE(MAX(part_no),0)+1 FROM movie_parts WHERE movie_id=$1",mid)
        row=await c.fetchrow("""INSERT INTO movie_parts(movie_id,part_no,video_file_id,source_chat_id,source_message_id,media_type)
        VALUES($1,$2,$3,$4,$5,$6) RETURNING id""",mid,n,file_id,source_chat_id,source_message_id,media_type)
        return row["id"]
async def parts(mid): return await _all("SELECT * FROM movie_parts WHERE movie_id=? ORDER BY part_no",(mid,))
async def get_channels(): return await _all("SELECT * FROM channels WHERE active=TRUE ORDER BY position,id")
async def add_channel(title,chat_id,url,kind): return await _one("INSERT INTO channels(title,chat_id,url,kind) VALUES($1,$2,$3,$4) RETURNING *",(title,chat_id,url,kind))
async def remove_channel(cid): await _run("DELETE FROM channels WHERE id=?", (cid,))
async def get_setting(k,default=""):
    r=await _one("SELECT value FROM settings WHERE key=?", (k,)); return r["value"] if r else default
async def set_setting(k,v):
    await _run("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value",(k,str(v)))
async def cards(): return await _all("SELECT * FROM cards WHERE active=TRUE ORDER BY id")
async def add_card(number,holder,bank=""): await _run("INSERT INTO cards(number,holder,bank) VALUES(?,?,?)",(number,holder,bank))
async def tariffs(active=True):
    return await _all("SELECT * FROM tariffs"+(" WHERE active=TRUE" if active else "")+" ORDER BY days")
async def add_tariff(title,days,price,kind="premium"):
    return await _one("INSERT INTO tariffs(title,days,price,kind) VALUES($1,$2,$3,$4) RETURNING *",(title,days,price,kind))
async def payment(uid,tariff_id,movie_id,amount,receipt):
    return await _one("INSERT INTO payments(user_id,tariff_id,movie_id,amount,receipt_file_id) VALUES($1,$2,$3,$4,$5) RETURNING id",(uid,tariff_id,movie_id,amount,receipt))
async def pending_payments(): return await _all("SELECT * FROM payments WHERE status='pending' ORDER BY id")
async def get_payment(pid): return await _one("SELECT * FROM payments WHERE id=?", (pid,))
async def review_payment(pid,admin,status,reason=""):
    async with POOL.acquire() as c:
        async with c.transaction():
            r=await c.fetchrow("SELECT * FROM payments WHERE id=$1 AND status='pending' FOR UPDATE",pid)
            if not r: return None
            await c.execute("UPDATE payments SET status=$1,reviewed_by=$2,reject_reason=$3,reviewed_at=NOW() WHERE id=$4",status,admin,reason,pid)
            return dict(r)
async def activate_tariff(uid,days,kind="premium"):
    col="vip_until" if kind=="vip" else "tariff_until"
    async with POOL.acquire() as c:
        await c.execute(f"""UPDATE users SET {col}=GREATEST(COALESCE({col},NOW()),NOW()) + ($1 * INTERVAL '1 day')
        WHERE user_id=$2""",days,uid)
async def set_vip(uid,days): await activate_tariff(uid,days,"vip")
async def has_tariff(uid, kind="premium"):
    """Faqat so‘ralgan tarif turining muddati faol bo‘lsa True qaytaradi."""
    r=await get_user(uid)
    if not r: return False
    from datetime import datetime, timezone
    column = "vip_until" if kind == "vip" else "tariff_until"
    expires = r.get(column)
    return bool(expires and expires > datetime.now(timezone.utc))

async def has_premium(uid):
    """Eski chaqiruvlar uchun: Premium yoki VIP faol bo‘lsa True."""
    return await has_tariff(uid, "premium") or await has_tariff(uid, "vip")
async def stats():
    async with POOL.acquire() as c:
        vals=await c.fetchrow("""SELECT
        (SELECT COUNT(*) FROM users) users,
        (SELECT COUNT(*) FROM users WHERE last_seen>NOW()-INTERVAL '30 days' AND is_banned=FALSE) active,
        (SELECT COUNT(*) FROM users WHERE is_banned=TRUE) banned,
        (SELECT COUNT(*) FROM movies) movies,
        (SELECT COUNT(*) FROM payments WHERE status='pending') pending,
        (SELECT COUNT(*) FROM payments WHERE status='approved') approved,
        (SELECT COUNT(*) FROM views) views,
        (SELECT COUNT(*) FROM users WHERE tariff_until>NOW() OR vip_until>NOW()) vip""")
        return dict(vals)
async def get_admin(uid): return await _one("SELECT * FROM admins WHERE user_id=?", (uid,))
async def add_admin(uid,permissions):
    await _run("INSERT INTO admins(user_id,permissions) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET permissions=EXCLUDED.permissions",(uid,permissions))
async def remove_admin(uid): await _run("DELETE FROM admins WHERE user_id=?", (uid,))
async def close():
    global POOL
    if POOL:
        await POOL.close()
        POOL=None

async def has_movie_access(uid,mid):
    r=await _one("SELECT 1 AS ok FROM movie_purchases WHERE user_id=? AND movie_id=?",(uid,mid))
    return bool(r)
async def grant_movie_access(uid,mid,payment_id=None):
    await _run("INSERT INTO movie_purchases(user_id,movie_id,payment_id) VALUES(?,?,?) ON CONFLICT(user_id,movie_id) DO NOTHING",(uid,mid,payment_id))
