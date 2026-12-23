"""PostgreSQL ma'lumotlar qatlami (asyncpg). SQLite ishlatilmaydi."""
import re, hashlib, secrets
from datetime import datetime, timezone
import asyncpg
from config import DATABASE_URL, OWNER_ID

POOL = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
 user_id BIGINT PRIMARY KEY, username TEXT, full_name TEXT,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), last_seen TIMESTAMPTZ NOT NULL DEFAULT NOW(),
 tariff_until TIMESTAMPTZ, vip_until TIMESTAMPTZ, is_banned BOOLEAN NOT NULL DEFAULT FALSE,
 ban_reason TEXT, referred_by BIGINT
);
ALTER TABLE users ADD COLUMN IF NOT EXISTS tariff_reminded TIMESTAMPTZ;
ALTER TABLE users ADD COLUMN IF NOT EXISTS vip_reminded TIMESTAMPTZ;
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
ALTER TABLE movies ADD COLUMN IF NOT EXISTS content_type TEXT;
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
ALTER TABLE movie_variants ADD COLUMN IF NOT EXISTS media_type TEXT NOT NULL DEFAULT 'video';
CREATE TABLE IF NOT EXISTS channels (
 id BIGSERIAL PRIMARY KEY, title TEXT NOT NULL, chat_id TEXT, url TEXT NOT NULL,
 kind TEXT NOT NULL DEFAULT 'telegram', active BOOLEAN NOT NULL DEFAULT TRUE,
 position INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS cards (
 id BIGSERIAL PRIMARY KEY, number TEXT NOT NULL, holder TEXT NOT NULL,
 bank TEXT, active BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS payment_systems (
 id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, number TEXT NOT NULL,
 active BOOLEAN NOT NULL DEFAULT TRUE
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
ALTER TABLE payments ADD COLUMN IF NOT EXISTS variant_id BIGINT REFERENCES movie_variants(id) ON DELETE SET NULL;
-- Xarid vaqtida tarif shartlarini saqlash: keyinchalik tarif tahrirlansa ham
-- avval yuborilgan chek eski muddat va tur bo‘yicha tasdiqlanadi.
ALTER TABLE payments ADD COLUMN IF NOT EXISTS tariff_title TEXT;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS tariff_days INTEGER;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS tariff_kind TEXT;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS payment_type TEXT;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS receipt_type TEXT NOT NULL DEFAULT 'photo';
UPDATE payments SET payment_type=CASE
    WHEN tariff_id IS NOT NULL THEN 'tariff'
    WHEN variant_id IS NOT NULL THEN 'variant'
    WHEN movie_id IS NOT NULL THEN 'movie'
    ELSE 'unknown'
END WHERE payment_type IS NULL;
ALTER TABLE payments DROP CONSTRAINT IF EXISTS payments_movie_id_fkey;
ALTER TABLE payments ADD CONSTRAINT payments_movie_id_fkey FOREIGN KEY (movie_id) REFERENCES movies(id) ON DELETE SET NULL;
CREATE TABLE IF NOT EXISTS movie_purchases (
 user_id BIGINT NOT NULL REFERENCES users(user_id), movie_id BIGINT NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
 payment_id BIGINT REFERENCES payments(id), purchased_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
 PRIMARY KEY(user_id,movie_id)
);
CREATE TABLE IF NOT EXISTS variant_purchases (
 user_id BIGINT NOT NULL REFERENCES users(user_id), variant_id BIGINT NOT NULL REFERENCES movie_variants(id) ON DELETE CASCADE,
 payment_id BIGINT REFERENCES payments(id), purchased_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
 PRIMARY KEY(user_id,variant_id)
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
-- Aiogram FSM: holatlar va bosqich ma'lumotlari restartdan keyin saqlanadi.
CREATE TABLE IF NOT EXISTS fsm_storage (
 storage_key TEXT PRIMARY KEY,
 state TEXT,
 data JSONB NOT NULL DEFAULT '{}'::jsonb,
 updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_fsm_storage_updated ON fsm_storage(updated_at);
CREATE TABLE IF NOT EXISTS join_requests (
 user_id BIGINT NOT NULL, chat_id TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), PRIMARY KEY(user_id,chat_id)
);
CREATE TABLE IF NOT EXISTS scheduled_posts (
 id BIGSERIAL PRIMARY KEY, chat_id TEXT NOT NULL, from_chat BIGINT NOT NULL, message_id BIGINT NOT NULL,
 run_at TIMESTAMPTZ NOT NULL, done BOOLEAN NOT NULL DEFAULT FALSE,
 attempts INTEGER NOT NULL DEFAULT 0, next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), last_error TEXT
);
ALTER TABLE scheduled_posts ADD COLUMN IF NOT EXISTS attempts INTEGER NOT NULL DEFAULT 0;
ALTER TABLE scheduled_posts ADD COLUMN IF NOT EXISTS next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT NOW();
ALTER TABLE scheduled_posts ADD COLUMN IF NOT EXISTS last_error TEXT;
ALTER TABLE scheduled_posts ADD COLUMN IF NOT EXISTS locked_until TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS idx_movies_code ON movies(code);
CREATE INDEX IF NOT EXISTS idx_movies_title ON movies(title);
CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(status);
CREATE INDEX IF NOT EXISTS idx_users_created ON users(created_at);
CREATE INDEX IF NOT EXISTS idx_users_last_seen ON users(last_seen);
CREATE INDEX IF NOT EXISTS idx_views_movie ON views(movie_id);
CREATE INDEX IF NOT EXISTS idx_parts_movie ON movie_parts(movie_id, part_no);
CREATE INDEX IF NOT EXISTS idx_variants_movie ON movie_variants(movie_id);
CREATE INDEX IF NOT EXISTS idx_payments_pending_user
    ON payments(user_id,payment_type,tariff_id,movie_id,variant_id) WHERE status='pending';
CREATE INDEX IF NOT EXISTS idx_scheduled_posts_due
    ON scheduled_posts(run_at,next_attempt_at,id) WHERE done=FALSE AND attempts<8;
"""

DEFAULT_GENRES = ["Jangari", "Komediya", "Drama", "Melodrama", "Qo‘rqinchli", "Fantastika", "Sarguzasht",
                  "Detektiv", "Tarixiy", "Multfilm", "Hind kino", "Turk seriali", "Koreys dramasi", "Anime", "Triller"]


async def init_db():
    global POOL
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL kiritilmagan. PostgreSQL ulanish manzilini sozlang.")
    POOL = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=10, command_timeout=60)
    async with POOL.acquire() as conn:
        await conn.execute(SCHEMA)
        # 30 kundan ortiq yangilanmagan, tugallanmay qolgan FSM jarayonlarini tozalash.
        await conn.execute("DELETE FROM fsm_storage WHERE updated_at < NOW()-INTERVAL '30 days'")
        await conn.execute("INSERT INTO settings(key,value) VALUES('fake_subscription','0') ON CONFLICT(key) DO NOTHING")
        # Eski kartalarni bir marta yangi to‘lov tizimlari jadvaliga ko‘chirish
        await conn.execute("""INSERT INTO payment_systems(name,number)
            SELECT COALESCE(NULLIF(bank,''),holder),number FROM cards
            WHERE NOT EXISTS (SELECT 1 FROM payment_systems)""")


def _sql(query):
    """Replace ? placeholders without changing quoted strings or SQL comments."""
    out = []
    i = 0
    number = 0
    length = len(query)
    state = "normal"
    block_depth = 0
    dollar_tag = None

    while i < length:
        ch = query[i]
        nxt = query[i + 1] if i + 1 < length else ""

        if state == "normal":
            if ch == "-" and nxt == "-":
                out.extend((ch, nxt))
                i += 2
                state = "line_comment"
                continue
            if ch == "/" and nxt == "*":
                out.extend((ch, nxt))
                i += 2
                state = "block_comment"
                block_depth = 1
                continue
            if ch == "'":
                out.append(ch)
                i += 1
                state = "single_quote"
                continue
            if ch == '"':
                out.append(ch)
                i += 1
                state = "double_quote"
                continue
            if ch == "$":
                match = re.match(r"\$[A-Za-z_][A-Za-z_0-9]*\$|\$\$", query[i:])
                if match:
                    dollar_tag = match.group(0)
                    out.append(dollar_tag)
                    i += len(dollar_tag)
                    state = "dollar_quote"
                    continue
            if ch == "?":
                number += 1
                out.append(f"${number}")
            else:
                out.append(ch)
            i += 1
            continue

        if state == "single_quote":
            out.append(ch)
            i += 1
            if ch == "'":
                if i < length and query[i] == "'":
                    out.append(query[i])
                    i += 1
                else:
                    state = "normal"
            continue

        if state == "double_quote":
            out.append(ch)
            i += 1
            if ch == '"':
                if i < length and query[i] == '"':
                    out.append(query[i])
                    i += 1
                else:
                    state = "normal"
            continue

        if state == "line_comment":
            out.append(ch)
            i += 1
            if ch == "\n":
                state = "normal"
            continue

        if state == "block_comment":
            if ch == "/" and nxt == "*":
                out.extend((ch, nxt))
                i += 2
                block_depth += 1
            elif ch == "*" and nxt == "/":
                out.extend((ch, nxt))
                i += 2
                block_depth -= 1
                if block_depth == 0:
                    state = "normal"
            else:
                out.append(ch)
                i += 1
            continue

        if state == "dollar_quote":
            if query.startswith(dollar_tag, i):
                out.append(dollar_tag)
                i += len(dollar_tag)
                state = "normal"
                dollar_tag = None
            else:
                out.append(ch)
                i += 1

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


# ───────── foydalanuvchilar ─────────
async def add_user(uid, username, name, ref=None):
    """Foydalanuvchini yozadi. Yangi foydalanuvchi referal orqali kelgan bo‘lsa, referrer ID qaytaradi."""
    if ref == uid:
        ref = None
    async with POOL.acquire() as c:
        async with c.transaction():
            if ref and not await c.fetchval("SELECT 1 FROM users WHERE user_id=$1", ref):
                ref = None
            row = await c.fetchrow("""INSERT INTO users(user_id,username,full_name,referred_by)
                VALUES($1,$2,$3,$4) ON CONFLICT(user_id) DO UPDATE SET
                username=EXCLUDED.username, full_name=EXCLUDED.full_name, last_seen=NOW()
                RETURNING (xmax=0) AS inserted""", uid, username, name, ref)
            if row["inserted"] and ref:
                await c.execute("INSERT INTO referrals(user_id,referrer_id) VALUES($1,$2) ON CONFLICT(user_id) DO NOTHING", uid, ref)
                return ref
    return None


async def get_user(uid): return await _one("SELECT * FROM users WHERE user_id=?", (uid,))


async def touch_user(uid):
    """Oxirgi faollik vaqtini yangilaydi; statistikadagi 30 kunlik faol foydalanuvchi to‘g‘ri hisoblanadi."""
    return await _one("UPDATE users SET last_seen=NOW() WHERE user_id=? RETURNING *", (uid,))
async def all_users(): return await _all("SELECT user_id FROM users WHERE is_banned=FALSE")
async def ban(uid, reason): await _run("UPDATE users SET is_banned=TRUE,ban_reason=? WHERE user_id=?", (reason, uid))
async def unban(uid): await _run("UPDATE users SET is_banned=FALSE,ban_reason=NULL WHERE user_id=?", (uid,))


async def find_user(q):
    q = (q or "").strip().lstrip("@")
    if q.isdigit():
        return await get_user(int(q))
    return await _one("SELECT * FROM users WHERE LOWER(username)=LOWER(?)", (q,))


async def referral_count(uid):
    r = await _one("SELECT COUNT(*) AS n FROM referrals WHERE referrer_id=?", (uid,))
    return r["n"] if r else 0


async def top_referrers(limit=10):
    return await _all("SELECT referrer_id, COUNT(*) AS n FROM referrals GROUP BY referrer_id ORDER BY n DESC LIMIT ?", (limit,))


async def reward_referrer(ref):
    """Referal mukofoti: sozlamadagi kun soni qadar Premium. Berilgan kun sonini qaytaradi."""
    days = int(await get_setting("ref_reward_days", "0") or 0)
    if days > 0:
        await activate_tariff(ref, days, "premium")
    return days


# ───────── kinolar ─────────
async def add_movie(code, title, year, genre, description, video, cover, is_paid, price,
                    source_chat_id=None, source_message_id=None, access_type=None, media_type="video", content_type=None):
    async with POOL.acquire() as c:
        row = await c.fetchrow("""INSERT INTO movies(code,title,year,genre,description,video_file_id,cover_file_id,is_paid,price,
        source_chat_id,source_message_id,access_type,media_type,content_type)
        VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14) RETURNING id""",
                               code, title, year, genre, description, video, cover, bool(is_paid), price,
                               source_chat_id, source_message_id, access_type or ("premium" if is_paid else "free"), media_type, content_type)
        return row["id"]


async def get_movie(code): return await _one("SELECT * FROM movies WHERE code=?", (code,))
async def movie_id(mid): return await _one("SELECT * FROM movies WHERE id=?", (mid,))


async def search_movies(q, limit=10, offset=0):
    """Nom/janr bo‘yicha literal qidiruv; wildcard belgilar SQL patternga aylanmaydi."""
    q = (q or "").strip()[:60]
    if not q:
        return []
    limit = min(max(int(limit), 1), 50)
    offset = max(int(offset), 0)
    return await _all(
        """SELECT * FROM movies
           WHERE POSITION(LOWER(?) IN LOWER(code)) > 0
              OR POSITION(LOWER(?) IN LOWER(COALESCE(title,''))) > 0
              OR POSITION(LOWER(?) IN LOWER(COALESCE(genre,''))) > 0
           ORDER BY id DESC LIMIT ? OFFSET ?""",
        (q, q, q, limit, offset),
    )


async def movie_list(limit=20, offset=0): return await _all("SELECT * FROM movies ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset))
async def top_movies(): return await _all("SELECT * FROM movies ORDER BY views_count DESC,id DESC LIMIT 10")
async def new_movies(): return await _all("SELECT * FROM movies ORDER BY id DESC LIMIT 10")


async def record_view(uid, mid):
    async with POOL.acquire() as c:
        async with c.transaction():
            await c.execute("INSERT INTO views(user_id,movie_id) VALUES($1,$2)", uid, mid)
            await c.execute("UPDATE movies SET views_count=views_count+1 WHERE id=$1", mid)


async def delete_movie(mid): await _run("DELETE FROM movies WHERE id=?", (mid,))


async def update_movie(mid, **fields):
    allowed_cols = ("title", "year", "genre", "description", "cover_file_id", "access_type", "is_paid", "price", "content_type")
    cols = [k for k in allowed_cols if k in fields]
    if not cols:
        return
    sets = ",".join(f"{c}=?" for c in cols)
    await _run(f"UPDATE movies SET {sets} WHERE id=?", (*[fields[c] for c in cols], mid))


async def bulk_access(access):
    await _run("UPDATE movies SET access_type=?, is_paid=?", (access, access != "free"))


async def add_part(mid, file_id=None, source_chat_id=None, source_message_id=None, media_type="video"):
    async with POOL.acquire() as c:
        async with c.transaction():
            await c.execute("SELECT 1 FROM movies WHERE id=$1 FOR UPDATE", mid)
            n = await c.fetchval("SELECT COALESCE(MAX(part_no),0)+1 FROM movie_parts WHERE movie_id=$1", mid)
            row = await c.fetchrow("""INSERT INTO movie_parts(movie_id,part_no,video_file_id,source_chat_id,source_message_id,media_type)
            VALUES($1,$2,$3,$4,$5,$6) RETURNING id""", mid, n, file_id, source_chat_id, source_message_id, media_type)
            return row["id"]


async def parts(mid): return await _all("SELECT * FROM movie_parts WHERE movie_id=? ORDER BY part_no", (mid,))


# ───────── variantlar (til / sifat) ─────────
async def add_variant(mid, language, quality, access_type, price, file_id, chat, msg_id, media_type="video"):
    return await _one("""INSERT INTO movie_variants(movie_id,language,quality,access_type,price,video_file_id,source_chat_id,source_message_id,media_type)
        VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9) RETURNING id""", (mid, language, quality, access_type, price, file_id, chat, msg_id, media_type))


async def variants(mid): return await _all("SELECT * FROM movie_variants WHERE movie_id=? ORDER BY language,quality,id", (mid,))
async def variant(vid): return await _one("SELECT * FROM movie_variants WHERE id=?", (vid,))


async def has_variant_access(uid, vid):
    return bool(await _one("SELECT 1 AS ok FROM variant_purchases WHERE user_id=? AND variant_id=?", (uid, vid)))


# ───────── kanallar / majburiy obuna ─────────
async def get_channels(): return await _all("SELECT * FROM channels WHERE active=TRUE ORDER BY position,id")


async def add_channel(title, chat_id, url, kind):
    return await _one("""INSERT INTO channels(title,chat_id,url,kind,position)
        VALUES($1,$2,$3,$4,(SELECT COALESCE(MAX(position),0)+1 FROM channels)) RETURNING *""", (title, chat_id, url, kind))


async def remove_channel(cid): await _run("DELETE FROM channels WHERE id=?", (cid,))


async def move_channel(cid, direction):
    rows = await get_channels()
    ids = [r["id"] for r in rows]
    if cid not in ids:
        return
    i = ids.index(cid)
    j = i - 1 if direction == "up" else i + 1
    if not 0 <= j < len(ids):
        return
    ids[i], ids[j] = ids[j], ids[i]
    async with POOL.acquire() as c:
        async with c.transaction():
            for pos, x in enumerate(ids, 1):
                await c.execute("UPDATE channels SET position=$1 WHERE id=$2", pos, x)


async def add_join_request(uid, chat_id):
    await _run("""INSERT INTO join_requests(user_id,chat_id) VALUES(?,?)
        ON CONFLICT(user_id,chat_id) DO UPDATE SET status='pending', created_at=NOW()""", (uid, str(chat_id)))


async def has_join_request(uid, chat_id):
    # Faqat hali kutilayotgan so‘rov obuna sharti sifatida qabul qilinadi.
    # Rad etilgan so‘rov qayta tekshiruvda foydalanuvchini o‘tkazib yubormasligi kerak.
    return bool(await _one(
        "SELECT 1 AS ok FROM join_requests WHERE user_id=? AND chat_id=? AND status='pending'",
        (uid, str(chat_id)),
    ))


async def pending_join_requests(limit=20):
    return await _all("SELECT * FROM join_requests WHERE status='pending' ORDER BY created_at LIMIT ?", (limit,))


async def set_join_status(uid, chat_id, status):
    await _run("UPDATE join_requests SET status=? WHERE user_id=? AND chat_id=?", (status, uid, str(chat_id)))


# ───────── sozlamalar ─────────
async def get_setting(k, default=""):
    r = await _one("SELECT value FROM settings WHERE key=?", (k,))
    return r["value"] if r else default


async def set_setting(k, v):
    await _run("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value", (k, str(v)))


async def toggle_setting(k, default="0"):
    v = "0" if await get_setting(k, default) == "1" else "1"
    await set_setting(k, v)
    return v == "1"


async def genres():
    v = await get_setting("genres", "")
    return [x for x in v.split("|") if x] or list(DEFAULT_GENRES)


async def set_genres(lst): await set_setting("genres", "|".join(lst))


# ───────── to‘lov va tariflar ─────────
async def payment_systems(): return await _all("SELECT * FROM payment_systems WHERE active=TRUE ORDER BY id")
async def add_payment_system(name, number): await _run("INSERT INTO payment_systems(name,number) VALUES(?,?)", (name, number))
async def delete_payment_system(pid): await _run("DELETE FROM payment_systems WHERE id=?", (pid,))


async def tariffs(active=True):
    return await _all("SELECT * FROM tariffs" + (" WHERE active=TRUE" if active else "") + " ORDER BY days")


async def tariff(tid): return await _one("SELECT * FROM tariffs WHERE id=?", (tid,))


async def add_tariff(title, days, price, kind="premium"):
    if not 1 <= days <= 365:
        raise ValueError("Muddat 1–365 kun bo‘lishi kerak")
    return await _one("INSERT INTO tariffs(title,days,price,kind) VALUES($1,$2,$3,$4) RETURNING *", (title, days, price, kind))


async def update_tariff(tid, **fields):
    cols = [k for k in ("title", "days", "price", "active") if k in fields]
    if not cols:
        return
    if "days" in fields and not 1 <= fields["days"] <= 365:
        raise ValueError("Muddat 1–365 kun bo‘lishi kerak")
    sets = ",".join(f"{c}=?" for c in cols)
    await _run(f"UPDATE tariffs SET {sets} WHERE id=?", (*[fields[c] for c in cols], tid))


async def payment(uid, tariff_id, movie_id_, amount, receipt, variant_id=None, tariff_snapshot=None, receipt_type="photo"):
    """Chekni takroriy yuborishdan himoya qilib, tranzaksiyada yaratadi."""
    async with POOL.acquire() as c:
        async with c.transaction():
            # Bitta foydalanuvchining chek yuborishlari ketma-ket bajariladi.
            await c.execute("SELECT pg_advisory_xact_lock($1::bigint)", int(uid))
            payment_type = "tariff" if tariff_id else "variant" if variant_id else "movie" if movie_id_ else "unknown"
            if payment_type == "unknown":
                raise ValueError("To‘lov turi aniqlanmadi.")
            existing = await c.fetchrow(
                """SELECT id FROM payments
                   WHERE user_id=$1 AND status='pending' AND payment_type=$2
                     AND tariff_id IS NOT DISTINCT FROM $3
                     AND movie_id IS NOT DISTINCT FROM $4
                     AND variant_id IS NOT DISTINCT FROM $5
                   ORDER BY id DESC LIMIT 1 FOR UPDATE""",
                uid, payment_type, tariff_id, movie_id_, variant_id,
            )
            if existing:
                # Eski chek xabari tugmasi endi tasdiqlashga yaramaydi:
                # eski yozuv pending holatidan chiqariladi, yangisi yangi ID oladi.
                await c.execute(
                    "UPDATE payments SET status='replaced',reviewed_at=NOW() WHERE id=$1 AND status='pending'",
                    existing["id"],
                )

            tariff = None
            if payment_type == "tariff":
                if tariff_snapshot:
                    tariff = {
                        "title": tariff_snapshot["title"],
                        "days": int(tariff_snapshot["days"]),
                        "kind": tariff_snapshot["kind"],
                    }
                else:
                    tariff = await c.fetchrow(
                        "SELECT title,days,kind FROM tariffs WHERE id=$1 AND active=TRUE FOR SHARE",
                        tariff_id,
                    )
                    if not tariff:
                        raise ValueError("Tanlangan tarif topilmadi yoki o‘chirilgan.")
            row = await c.fetchrow("""INSERT INTO payments(
                user_id,tariff_id,movie_id,amount,receipt_file_id,variant_id,
                tariff_title,tariff_days,tariff_kind,payment_type,receipt_type
            ) VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11) RETURNING id""",
                uid, tariff_id, movie_id_, amount, receipt, variant_id,
                tariff["title"] if tariff else None,
                tariff["days"] if tariff else None,
                tariff["kind"] if tariff else None, payment_type, receipt_type)
            return {"id": row["id"], "existing": bool(existing), "replaced": bool(existing)}

async def pending_payments(): return await _all("SELECT * FROM payments WHERE status='pending' ORDER BY id")
async def get_payment(pid): return await _one("SELECT * FROM payments WHERE id=?", (pid,))


async def review_payment(pid, admin, status, reason=""):
    """Rad etish (yoki boshqa holat): faqat 'pending' holatdagi chek, tranzaksiya ichida."""
    async with POOL.acquire() as c:
        async with c.transaction():
            r = await c.fetchrow("SELECT * FROM payments WHERE id=$1 AND status='pending' FOR UPDATE", pid)
            if not r:
                return None
            await c.execute("UPDATE payments SET status=$1,reviewed_by=$2,reject_reason=$3,reviewed_at=NOW() WHERE id=$4", status, admin, reason, pid)
            return dict(r)


async def approve_payment(pid, admin):
    """Tasdiqlash + tarif/kino ochish — bitta tranzaksiyada. Takroriy tasdiqqa chidamli."""
    async with POOL.acquire() as c:
        async with c.transaction():
            r = await c.fetchrow("SELECT * FROM payments WHERE id=$1 AND status='pending' FOR UPDATE", pid)
            if not r:
                return None

            # To‘lov turi alohida saqlanadi: variant o‘chirilganda variant_id
            # NULL bo‘lib qoladi, lekin uni butun kino xaridi deb talqin qilmaymiz.
            payment_type = r.get("payment_type")
            if not payment_type:
                payment_type = ("tariff" if r["tariff_id"] else
                                "variant" if r["variant_id"] else
                                "movie" if r["movie_id"] else "unknown")

            days = kind = None
            if payment_type == "tariff":
                if not r["tariff_id"]:
                    return None
                if r.get("tariff_days") is not None:
                    days, kind = r["tariff_days"], r.get("tariff_kind") or "premium"
                else:
                    t = await c.fetchrow("SELECT days,kind FROM tariffs WHERE id=$1", r["tariff_id"])
                    if not t:
                        return None
                    days, kind = t["days"], t["kind"]
                if not days or days < 1:
                    return None
            elif payment_type == "variant":
                if not r["variant_id"]:
                    return None
            elif payment_type == "movie":
                if not r["movie_id"]:
                    return None
            else:
                return None

            await c.execute("UPDATE payments SET status='approved',reviewed_by=$1,reviewed_at=NOW() WHERE id=$2", admin, pid)
            if payment_type == "tariff":
                col = "vip_until" if kind == "vip" else "tariff_until"
                await c.execute(f"UPDATE users SET {col}=GREATEST(COALESCE({col},NOW()),NOW())+make_interval(days=>$1::int) WHERE user_id=$2",
                                days, r["user_id"])
            elif payment_type == "variant":
                await c.execute("INSERT INTO variant_purchases(user_id,variant_id,payment_id) VALUES($1,$2,$3) ON CONFLICT DO NOTHING",
                                r["user_id"], r["variant_id"], pid)
            elif payment_type == "movie":
                await c.execute("INSERT INTO movie_purchases(user_id,movie_id,payment_id) VALUES($1,$2,$3) ON CONFLICT DO NOTHING",
                                r["user_id"], r["movie_id"], pid)
            return dict(r)

async def activate_tariff(uid, days, kind="premium"):
    if not 1 <= days <= 365:
        raise ValueError("Muddat 1–365 kun bo‘lishi kerak")
    col = "vip_until" if kind == "vip" else "tariff_until"
    async with POOL.acquire() as c:
        await c.execute(f"""UPDATE users SET {col}=GREATEST(COALESCE({col},NOW()),NOW())+make_interval(days=>$1::int)
        WHERE user_id=$2""", days, uid)


async def set_vip(uid, days): await activate_tariff(uid, days, "vip")
async def clear_subscription(uid): await _run("UPDATE users SET tariff_until=NULL,vip_until=NULL WHERE user_id=?", (uid,))


async def sub_state(uid):
    """(premium_faol, vip_faol) — muddat real vaqtda tekshiriladi."""
    u = await get_user(uid)
    now = datetime.now(timezone.utc)
    p = bool(u and u.get("tariff_until") and u["tariff_until"] > now)
    v = bool(u and u.get("vip_until") and u["vip_until"] > now)
    return p, v


async def has_premium(uid):
    p, v = await sub_state(uid)
    return p or v


async def premium_users(limit=50):
    return await _all("""SELECT user_id,username,full_name,tariff_until,vip_until FROM users
        WHERE tariff_until>NOW() OR vip_until>NOW()
        ORDER BY GREATEST(COALESCE(tariff_until,NOW()),COALESCE(vip_until,NOW())) DESC LIMIT ?""", (limit,))


async def has_movie_access(uid, mid):
    return bool(await _one("SELECT 1 AS ok FROM movie_purchases WHERE user_id=? AND movie_id=?", (uid, mid)))


async def grant_movie_access(uid, mid, payment_id=None):
    await _run("INSERT INTO movie_purchases(user_id,movie_id,payment_id) VALUES(?,?,?) ON CONFLICT(user_id,movie_id) DO NOTHING", (uid, mid, payment_id))


async def payment_admins():
    rows = await _all("SELECT user_id FROM admins WHERE permissions LIKE '%payments%'")
    return {OWNER_ID} | {r["user_id"] for r in rows}


# ───────── statistika / adminlar ─────────
async def stats():
    async with POOL.acquire() as c:
        vals = await c.fetchrow("""SELECT
        (SELECT COUNT(*) FROM users) users,
        (SELECT COUNT(*) FROM users WHERE last_seen>NOW()-INTERVAL '30 days' AND is_banned=FALSE) active,
        (SELECT COUNT(*) FROM users WHERE is_banned=TRUE) banned,
        (SELECT COUNT(*) FROM movies) movies,
        (SELECT COUNT(*) FROM payments WHERE status='pending') pending,
        (SELECT COUNT(*) FROM payments WHERE status='approved') approved,
        (SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='approved') revenue,
        (SELECT COUNT(*) FROM views) views,
        (SELECT COUNT(*) FROM movie_requests WHERE status='new') requests,
        (SELECT COUNT(*) FROM users WHERE tariff_until>NOW() OR vip_until>NOW()) vip""")
        return dict(vals)


async def get_admin(uid): return await _one("SELECT * FROM admins WHERE user_id=?", (uid,))
async def list_admins(): return await _all("SELECT * FROM admins ORDER BY user_id")


async def add_admin(uid, permissions):
    await _run("INSERT INTO admins(user_id,permissions) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET permissions=EXCLUDED.permissions", (uid, permissions))


async def remove_admin(uid): await _run("DELETE FROM admins WHERE user_id=?", (uid,))


async def is_admin(uid):
    return uid == OWNER_ID or bool(await get_admin(uid))


async def web_panel_allowed(uid):
    """Web Panel daromad/to‘lov va statistika ma’lumotlarini ko‘rsatadi."""
    if uid == OWNER_ID:
        return True
    admin = await get_admin(uid)
    permissions = (admin.get("permissions") or "").split(",") if admin else []
    return "stats" in permissions and "payments" in permissions


# ───────── reklama, so‘rovlar, rejalashtirilgan postlar ─────────
async def add_ad(body, button_text, button_url, placement):
    await _run("INSERT INTO advertisements(body,button_text,button_url,placement) VALUES(?,?,?,?)", (body, button_text, button_url, placement))


async def ads(): return await _all("SELECT * FROM advertisements ORDER BY id DESC LIMIT 30")


async def active_ad(placement):
    return await _one("""SELECT * FROM advertisements WHERE active=TRUE AND placement=?
        AND (starts_at IS NULL OR starts_at<=NOW()) AND (ends_at IS NULL OR ends_at>NOW()) ORDER BY random() LIMIT 1""", (placement,))


async def toggle_ad(aid): await _run("UPDATE advertisements SET active=NOT active WHERE id=?", (aid,))
async def delete_ad(aid): await _run("DELETE FROM advertisements WHERE id=?", (aid,))


async def add_request(uid, text): await _run("INSERT INTO movie_requests(user_id,request_text) VALUES(?,?)", (uid, text))
async def requests_new(limit=20): return await _all("SELECT * FROM movie_requests WHERE status='new' ORDER BY id LIMIT ?", (limit,))
async def request_done(rid): await _run("UPDATE movie_requests SET status='done' WHERE id=?", (rid,))


async def schedule_post(chat_id, from_chat, message_id, minutes):
    await _run("INSERT INTO scheduled_posts(chat_id,from_chat,message_id,run_at) VALUES(?,?,?,NOW()+make_interval(mins=>?::int))",
               (str(chat_id), from_chat, message_id, minutes))


async def due_posts():
    # Bir nechta worker bir vaqtda ishlasa ham bitta postni ikki marta
    # olmasligi uchun qatorlar tranzaksiyada SKIP LOCKED bilan band qilinadi.
    async with POOL.acquire() as c:
        async with c.transaction():
            rows = await c.fetch("""WITH picked AS (
                SELECT id FROM scheduled_posts
                WHERE done=FALSE AND run_at<=NOW() AND next_attempt_at<=NOW()
                  AND attempts<8 AND (locked_until IS NULL OR locked_until<=NOW())
                ORDER BY run_at,id
                FOR UPDATE SKIP LOCKED LIMIT 20
            )
            UPDATE scheduled_posts AS p
            SET locked_until=NOW()+INTERVAL '10 minutes'
            FROM picked WHERE p.id=picked.id
            RETURNING p.*""")
            return [dict(row) for row in rows]


async def post_done(pid):
    await _run("UPDATE scheduled_posts SET done=TRUE,last_error=NULL,locked_until=NULL WHERE id=?", (pid,))


async def post_failed(pid, error):
    # Xatoda lock bo‘shatiladi, keyingi urinish exponential backoff bilan.
    return await _one("""UPDATE scheduled_posts SET attempts=attempts+1,
        next_attempt_at=NOW()+make_interval(mins=>LEAST(60,POWER(2,attempts)::int)),
        last_error=?,locked_until=NULL WHERE id=? AND done=FALSE
        RETURNING attempts""", (str(error)[:500], pid))


# ───────── web sessiyalar ─────────
async def create_session(uid, hours=2):
    token = secrets.token_urlsafe(32)
    h = hashlib.sha256(token.encode()).hexdigest()
    await _run("INSERT INTO web_sessions(user_id,token_hash,expires_at) VALUES(?,?,NOW()+make_interval(hours=>?::int))", (uid, h, hours))
    return token


async def verify_session(token):
    if not token:
        return None
    h = hashlib.sha256(token.encode()).hexdigest()
    r = await _one("SELECT user_id FROM web_sessions WHERE token_hash=? AND revoked_at IS NULL AND expires_at>NOW()", (h,))
    if r and await web_panel_allowed(r["user_id"]):
        return r["user_id"]
    return None


async def revoke_session(token):
    await _run("UPDATE web_sessions SET revoked_at=NOW() WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))


async def close():
    global POOL
    if POOL:
        await POOL.close()
        POOL = None
