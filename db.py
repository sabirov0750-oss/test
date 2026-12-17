
"""PostgreSQL ma'lumotlar qatlami.
SQLite ishlatilmaydi. Barcha so'rovlar asyncpg orqali bajariladi.
"""

import re
import asyncpg
from datetime import datetime, timezone
from config import DATABASE_URL

POOL = None


# =========================================================
# 1. DATABASE SCHEMA
# =========================================================

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id BIGINT PRIMARY KEY,
    username TEXT,
    full_name TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    tariff_until TIMESTAMPTZ,
    vip_until TIMESTAMPTZ,
    is_banned BOOLEAN NOT NULL DEFAULT FALSE,
    ban_reason TEXT,
    referred_by BIGINT
);

ALTER TABLE users ADD COLUMN IF NOT EXISTS username TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS full_name TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW();
ALTER TABLE users ADD COLUMN IF NOT EXISTS last_seen TIMESTAMPTZ NOT NULL DEFAULT NOW();
ALTER TABLE users ADD COLUMN IF NOT EXISTS tariff_until TIMESTAMPTZ;
ALTER TABLE users ADD COLUMN IF NOT EXISTS vip_until TIMESTAMPTZ;
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_banned BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS ban_reason TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS referred_by BIGINT;


CREATE TABLE IF NOT EXISTS admins (
    user_id BIGINT PRIMARY KEY,
    permissions TEXT NOT NULL DEFAULT
    'movies,users,channels,payments,broadcast,stats,settings'
);


CREATE TABLE IF NOT EXISTS movies (
    id BIGSERIAL PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    title TEXT,
    year TEXT,
    genre TEXT,
    description TEXT,
    video_file_id TEXT,
    source_chat_id BIGINT,
    source_message_id BIGINT,
    cover_file_id TEXT,
    media_type TEXT NOT NULL DEFAULT 'video',
    access_type TEXT NOT NULL DEFAULT 'free',
    is_paid BOOLEAN NOT NULL DEFAULT FALSE,
    price BIGINT NOT NULL DEFAULT 0,
    views_count BIGINT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE movies ADD COLUMN IF NOT EXISTS source_chat_id BIGINT;
ALTER TABLE movies ADD COLUMN IF NOT EXISTS source_message_id BIGINT;
ALTER TABLE movies ADD COLUMN IF NOT EXISTS access_type TEXT NOT NULL DEFAULT 'free';
ALTER TABLE movies ADD COLUMN IF NOT EXISTS media_type TEXT NOT NULL DEFAULT 'video';
ALTER TABLE movies ADD COLUMN IF NOT EXISTS is_paid BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE movies ADD COLUMN IF NOT EXISTS price BIGINT NOT NULL DEFAULT 0;
ALTER TABLE movies ADD COLUMN IF NOT EXISTS views_count BIGINT NOT NULL DEFAULT 0;

-- Kodni harf katta-kichikligidan qat’i nazar tez qidirish uchun.
CREATE INDEX IF NOT EXISTS idx_movies_code_normalized
ON movies (UPPER(BTRIM(code)));


CREATE TABLE IF NOT EXISTS movie_parts (
    id BIGSERIAL PRIMARY KEY,
    movie_id BIGINT NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
    part_no INTEGER NOT NULL,
    video_file_id TEXT,
    media_type TEXT NOT NULL DEFAULT 'video',
    source_chat_id BIGINT,
    source_message_id BIGINT,
    UNIQUE(movie_id, part_no)
);

ALTER TABLE movie_parts ADD COLUMN IF NOT EXISTS source_chat_id BIGINT;
ALTER TABLE movie_parts ADD COLUMN IF NOT EXISTS source_message_id BIGINT;
ALTER TABLE movie_parts ADD COLUMN IF NOT EXISTS media_type TEXT NOT NULL DEFAULT 'video';


CREATE TABLE IF NOT EXISTS movie_variants (
    id BIGSERIAL PRIMARY KEY,
    movie_id BIGINT NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
    part_id BIGINT REFERENCES movie_parts(id) ON DELETE CASCADE,
    language TEXT,
    quality TEXT,
    access_type TEXT NOT NULL DEFAULT 'free',
    price BIGINT NOT NULL DEFAULT 0,
    video_file_id TEXT,
    source_chat_id BIGINT,
    source_message_id BIGINT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


CREATE TABLE IF NOT EXISTS channels (
    id BIGSERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    chat_id TEXT,
    url TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'telegram',
    active BOOLEAN NOT NULL DEFAULT TRUE,
    position INTEGER NOT NULL DEFAULT 0
);


CREATE TABLE IF NOT EXISTS cards (
    id BIGSERIAL PRIMARY KEY,
    number TEXT NOT NULL,
    holder TEXT NOT NULL,
    bank TEXT,
    active BOOLEAN NOT NULL DEFAULT TRUE
);


CREATE TABLE IF NOT EXISTS tariffs (
    id BIGSERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    days INTEGER NOT NULL CHECK(days > 0),
    price BIGINT NOT NULL CHECK(price >= 0),
    kind TEXT NOT NULL DEFAULT 'premium',
    active BOOLEAN NOT NULL DEFAULT TRUE
);

ALTER TABLE tariffs ADD COLUMN IF NOT EXISTS kind TEXT NOT NULL DEFAULT 'premium';


CREATE TABLE IF NOT EXISTS payments (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(user_id),
    tariff_id BIGINT REFERENCES tariffs(id),
    movie_id BIGINT REFERENCES movies(id),
    amount BIGINT NOT NULL,
    receipt_file_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    reject_reason TEXT,
    reviewed_by BIGINT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reviewed_at TIMESTAMPTZ
);


CREATE TABLE IF NOT EXISTS movie_purchases (
    user_id BIGINT NOT NULL REFERENCES users(user_id),
    movie_id BIGINT NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
    payment_id BIGINT REFERENCES payments(id),
    purchased_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY(user_id, movie_id)
);


CREATE TABLE IF NOT EXISTS views (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT,
    movie_id BIGINT REFERENCES movies(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


CREATE TABLE IF NOT EXISTS referrals (
    user_id BIGINT PRIMARY KEY,
    referrer_id BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT ''
);


CREATE TABLE IF NOT EXISTS advertisements (
    id BIGSERIAL PRIMARY KEY,
    title TEXT,
    body TEXT NOT NULL,
    button_text TEXT,
    button_url TEXT,
    placement TEXT NOT NULL DEFAULT 'home',
    active BOOLEAN NOT NULL DEFAULT TRUE,
    starts_at TIMESTAMPTZ,
    ends_at TIMESTAMPTZ
);


CREATE TABLE IF NOT EXISTS movie_requests (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    request_text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


CREATE TABLE IF NOT EXISTS web_sessions (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ
);


CREATE INDEX IF NOT EXISTS idx_movies_code ON movies(code);
CREATE INDEX IF NOT EXISTS idx_movies_title ON movies(title);
CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(status);
CREATE INDEX IF NOT EXISTS idx_payments_user ON payments(user_id);
CREATE INDEX IF NOT EXISTS idx_users_created ON users(created_at);
CREATE INDEX IF NOT EXISTS idx_users_last_seen ON users(last_seen);
CREATE INDEX IF NOT EXISTS idx_views_movie ON views(movie_id);
CREATE INDEX IF NOT EXISTS idx_views_user ON views(user_id);
CREATE INDEX IF NOT EXISTS idx_parts_movie ON movie_parts(movie_id, part_no);
CREATE INDEX IF NOT EXISTS idx_variants_movie ON movie_variants(movie_id);
CREATE INDEX IF NOT EXISTS idx_channels_active ON channels(active);
"""


# =========================================================
# 2. DATABASE CONNECTION
# =========================================================

async def init_db():
    global POOL

    if POOL is not None:
        return

    if not DATABASE_URL:
        raise RuntimeError(
            "DATABASE_URL kiritilmagan. "
            "Bot-Hosting Environment bo'limida PostgreSQL ulanishini sozlang."
        )

    POOL = await asyncpg.create_pool(
        dsn=DATABASE_URL,
        min_size=1,
        max_size=10,
        command_timeout=60,
        max_inactive_connection_lifetime=300
    )

    try:
        async with POOL.acquire() as conn:
            async with conn.transaction():
                await conn.execute(SCHEMA)
                await conn.execute("""
                    INSERT INTO settings(key, value)
                    VALUES('fake_subscription', '0')
                    ON CONFLICT(key) DO NOTHING
                """)
    except Exception:
        await POOL.close()
        POOL = None
        raise


async def close():
    global POOL

    if POOL is not None:
        await POOL.close()
        POOL = None


def _pool():
    if POOL is None:
        raise RuntimeError(
            "Database ulanmagan. Avval init_db() chaqirilishi kerak."
        )
    return POOL


# =========================================================
# 3. SQL PARAMETER CONVERTER
# =========================================================

def _sql(query):
    """
    Eski handlerlardagi ? parametrlarini $1, $2 ko'rinishiga
    o'tkazadi. SQL matni ichidagi qo'shtirnoqli ? belgilariga tegmaydi.
    """

    result = []
    index = 0
    i = 0
    quote = None
    length = len(query)

    while i < length:
        char = query[i]

        if quote:
            result.append(char)

            if char == quote:
                if i + 1 < length and query[i + 1] == quote:
                    result.append(query[i + 1])
                    i += 2
                    continue

                quote = None

            elif char == "\\" and i + 1 < length:
                result.append(query[i + 1])
                i += 2
                continue

            i += 1
            continue

        if char in ("'", '"'):
            quote = char
            result.append(char)
            i += 1
            continue

        if char == "-" and i + 1 < length and query[i + 1] == "-":
            end = query.find("\n", i)
            if end == -1:
                result.append(query[i:])
                break
            result.append(query[i:end + 1])
            i = end + 1
            continue

        if char == "/" and i + 1 < length and query[i + 1] == "*":
            end = query.find("*/", i + 2)
            if end == -1:
                result.append(query[i:])
                break
            result.append(query[i:end + 2])
            i = end + 2
            continue

        if char == "?":
            index += 1
            result.append(f"${index}")
        else:
            result.append(char)

        i += 1

    return "".join(result)


# =========================================================
# 4. UNIVERSAL QUERY FUNCTIONS
# =========================================================

async def _one(sql, args=()):
    async with _pool().acquire() as conn:
        row = await conn.fetchrow(_sql(sql), *args)
        return dict(row) if row else None


async def _all(sql, args=()):
    async with _pool().acquire() as conn:
        rows = await conn.fetch(_sql(sql), *args)
        return [dict(row) for row in rows]


async def _run(sql, args=()):
    """
    INSERT/UPDATE/DELETE so'rovlarini bajaradi.
    Xatolarni yashirmaydi va avtomatik conflict qo'shmaydi.
    """

    query = sql.strip()

    # Eski SQLite uslubidagi INSERT OR IGNORE mosligi.
    if re.match(r"^INSERT\s+OR\s+IGNORE\s+INTO", query, re.I):
        query = re.sub(
            r"^INSERT\s+OR\s+IGNORE\s+INTO",
            "INSERT INTO",
            query,
            count=1,
            flags=re.I
        )

        if "ON CONFLICT" not in query.upper():
            query += " ON CONFLICT DO NOTHING"

    async with _pool().acquire() as conn:
        return await conn.execute(_sql(query), *args)


# =========================================================
# 5. USERS
# =========================================================

async def add_user(uid, username=None, name=None, ref=None):
    async with _pool().acquire() as conn:
        async with conn.transaction():
            await conn.execute("""
                INSERT INTO users(
                    user_id, username, full_name, referred_by
                )
                VALUES($1, $2, $3, $4)
                ON CONFLICT(user_id) DO UPDATE SET
                    username = EXCLUDED.username,
                    full_name = EXCLUDED.full_name,
                    last_seen = NOW()
            """, uid, username, name, ref if ref != uid else None)

            if ref and ref != uid:
                await conn.execute("""
                    INSERT INTO referrals(user_id, referrer_id)
                    VALUES($1, $2)
                    ON CONFLICT(user_id) DO NOTHING
                """, uid, ref)


async def get_user(uid):
    return await _one(
        "SELECT * FROM users WHERE user_id=?",
        (uid,)
    )


async def all_users():
    return await _all("""
        SELECT user_id
        FROM users
        WHERE is_banned=FALSE
        ORDER BY user_id
    """)


async def ban(uid, reason="Admin tomonidan bloklandi"):
    return await _run("""
        UPDATE users
        SET is_banned=TRUE, ban_reason=?
        WHERE user_id=?
    """, (reason, uid))


async def unban(uid):
    return await _run("""
        UPDATE users
        SET is_banned=FALSE, ban_reason=NULL
        WHERE user_id=?
    """, (uid,))


async def search_users(query, limit=20):
    return await _all("""
        SELECT *
        FROM users
        WHERE CAST(user_id AS TEXT) ILIKE ?
           OR COALESCE(username, '') ILIKE ?
           OR COALESCE(full_name, '') ILIKE ?
        ORDER BY last_seen DESC
        LIMIT ?
    """, (f"%{query}%", f"%{query}%", f"%{query}%", limit))


# =========================================================
# 6. MOVIES
# =========================================================

async def add_movie(
    code,
    title=None,
    year=None,
    genre=None,
    description=None,
    video=None,
    cover=None,
    is_paid=False,
    price=0,
    source_chat_id=None,
    source_message_id=None,
    access_type=None,
    media_type="video"
):
    access_type = access_type or ("paid" if is_paid else "free")

    row = await _one("""
        INSERT INTO movies(
            code, title, year, genre, description,
            video_file_id, cover_file_id, is_paid, price,
            source_chat_id, source_message_id,
            access_type, media_type
        )
        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        RETURNING id
    """, (
        code, title, year, genre, description,
        video, cover, bool(is_paid), price,
        source_chat_id, source_message_id,
        access_type, media_type
    ))

    return row["id"]


async def get_movie(code):
    """Kino kodini chetki bo‘sh joylarsiz va harf katta-kichikligidan qat’i nazar topadi."""
    normalized = str(code or "").strip()
    if not normalized or len(normalized) > 64:
        return None
    return await _one(
        """
        SELECT *
        FROM movies
        WHERE UPPER(BTRIM(code)) = UPPER(?)
        ORDER BY id ASC
        LIMIT 1
        """,
        (normalized,)
    )


async def movie_id(mid):
    return await _one(
        "SELECT * FROM movies WHERE id=?",
        (mid,)
    )


async def search_movies(q, limit=10, offset=0):
    return await _all("""
        SELECT *
        FROM movies
        WHERE COALESCE(title, '') ILIKE ?
           OR code ILIKE ?
        ORDER BY id DESC
        LIMIT ? OFFSET ?
    """, (f"%{q}%", f"%{q}%", limit, offset))


async def movie_list(limit=20, offset=0):
    return await _all("""
        SELECT *
        FROM movies
        ORDER BY id DESC
        LIMIT ? OFFSET ?
    """, (limit, offset))


async def top_movies():
    return await _all("""
        SELECT *
        FROM movies
        ORDER BY views_count DESC, id DESC
        LIMIT 10
    """)


async def new_movies():
    return await _all("""
        SELECT *
        FROM movies
        ORDER BY id DESC
        LIMIT 10
    """)


async def record_view(uid, mid):
    async with _pool().acquire() as conn:
        async with conn.transaction():
            await conn.execute("""
                INSERT INTO views(user_id, movie_id)
                VALUES($1, $2)
            """, uid, mid)

            await conn.execute("""
                UPDATE movies
                SET views_count=views_count+1
                WHERE id=$1
            """, mid)


async def delete_movie(mid):
    return await _run(
        "DELETE FROM movies WHERE id=?",
        (mid,)
    )


# =========================================================
# 7. MOVIE PARTS
# =========================================================

async def add_part(
    mid,
    file_id=None,
    source_chat_id=None,
    source_message_id=None,
    media_type="video"
):
    async with _pool().acquire() as conn:
        async with conn.transaction():
            await conn.fetchval("""
                SELECT id
                FROM movies
                WHERE id=$1
                FOR UPDATE
            """, mid)

            number = await conn.fetchval("""
                SELECT COALESCE(MAX(part_no), 0) + 1
                FROM movie_parts
                WHERE movie_id=$1
            """, mid)

            row = await conn.fetchrow("""
                INSERT INTO movie_parts(
                    movie_id, part_no, video_file_id,
                    source_chat_id, source_message_id, media_type
                )
                VALUES($1, $2, $3, $4, $5, $6)
                RETURNING id
            """, mid, number, file_id, source_chat_id,
                 source_message_id, media_type)

            return row["id"]


async def parts(mid):
    return await _all("""
        SELECT *
        FROM movie_parts
        WHERE movie_id=?
        ORDER BY part_no
    """, (mid,))


async def delete_part(part_id):
    return await _run(
        "DELETE FROM movie_parts WHERE id=?",
        (part_id,)
    )


# =========================================================
# 8. MOVIE VARIANTS
# =========================================================

async def add_variant(
    movie_id,
    language=None,
    quality=None,
    access_type="free",
    price=0,
    video_file_id=None,
    source_chat_id=None,
    source_message_id=None,
    part_id=None
):
    return await _one("""
        INSERT INTO movie_variants(
            movie_id, part_id, language, quality,
            access_type, price, video_file_id,
            source_chat_id, source_message_id
        )
        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
        RETURNING *
    """, (
        movie_id, part_id, language, quality,
        access_type, price, video_file_id,
        source_chat_id, source_message_id
    ))


async def variants(movie_id):
    return await _all("""
        SELECT *
        FROM movie_variants
        WHERE movie_id=?
        ORDER BY id
    """, (movie_id,))


async def delete_variant(variant_id):
    return await _run(
        "DELETE FROM movie_variants WHERE id=?",
        (variant_id,)
    )


# =========================================================
# 9. CHANNELS
# =========================================================

async def get_channels():
    return await _all("""
        SELECT *
        FROM channels
        WHERE active=TRUE
        ORDER BY position, id
    """)


async def add_channel(title, chat_id, url, kind="telegram"):
    return await _one("""
        INSERT INTO channels(title, chat_id, url, kind)
        VALUES(?, ?, ?, ?)
        RETURNING *
    """, (title, chat_id, url, kind))


async def remove_channel(cid):
    return await _run(
        "DELETE FROM channels WHERE id=?",
        (cid,)
    )


async def set_channel_active(cid, active=True):
    return await _run("""
        UPDATE channels
        SET active=?
        WHERE id=?
    """, (bool(active), cid))


# =========================================================
# 10. SETTINGS
# =========================================================

async def get_setting(key, default=""):
    row = await _one(
        "SELECT value FROM settings WHERE key=?",
        (key,)
    )
    return row["value"] if row else default


async def set_setting(key, value):
    return await _run("""
        INSERT INTO settings(key, value)
        VALUES(?, ?)
        ON CONFLICT(key)
        DO UPDATE SET value=EXCLUDED.value
    """, (key, str(value)))


# =========================================================
# 11. PAYMENT CARDS
# =========================================================

async def cards():
    return await _all("""
        SELECT *
        FROM cards
        WHERE active=TRUE
        ORDER BY id
    """)


async def add_card(number, holder, bank=""):
    return await _one("""
        INSERT INTO cards(number, holder, bank)
        VALUES(?, ?, ?)
        RETURNING *
    """, (number, holder, bank))


async def remove_card(card_id):
    return await _run(
        "UPDATE cards SET active=FALSE WHERE id=?",
        (card_id,)
    )


# =========================================================
# 12. TARIFFS
# =========================================================

async def tariffs(active=True):
    if active:
        return await _all("""
            SELECT *
            FROM tariffs
            WHERE active=TRUE
            ORDER BY days, id
        """)

    return await _all("""
        SELECT *
        FROM tariffs
        ORDER BY days, id
    """)


async def add_tariff(title, days, price, kind="premium"):
    if int(days) <= 0:
        raise ValueError("Tarif muddati 0 dan katta bo'lishi kerak.")

    if int(price) < 0:
        raise ValueError("Tarif narxi manfiy bo'lishi mumkin emas.")

    if kind not in ("premium", "vip"):
        raise ValueError("Tarif turi premium yoki vip bo'lishi kerak.")

    return await _one("""
        INSERT INTO tariffs(title, days, price, kind)
        VALUES(?, ?, ?, ?)
        RETURNING *
    """, (title, int(days), int(price), kind))


async def set_tariff_active(tariff_id, active=True):
    return await _run("""
        UPDATE tariffs
        SET active=?
        WHERE id=?
    """, (bool(active), tariff_id))


# =========================================================
# 13. PAYMENTS
# =========================================================

async def payment(uid, tariff_id, movie_id, amount, receipt):
    return await _one("""
        INSERT INTO payments(
            user_id, tariff_id, movie_id, amount, receipt_file_id
        )
        VALUES(?, ?, ?, ?, ?)
        RETURNING id
    """, (uid, tariff_id, movie_id, amount, receipt))


async def pending_payments():
    return await _all("""
        SELECT *
        FROM payments
        WHERE status='pending'
        ORDER BY created_at, id
    """)


async def get_payment(pid):
    return await _one(
        "SELECT * FROM payments WHERE id=?",
        (pid,)
    )


async def approve_payment(pid, admin):
    """To‘lovni va unga beriladigan huquqni bitta DB tranzaksiyasida tasdiqlaydi."""
    async with _pool().acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT * FROM payments WHERE id=$1 AND status='pending' FOR UPDATE",
                pid,
            )
            if not row:
                return None
            payment_row = dict(row)
            tariff_info = None

            if payment_row.get("tariff_id"):
                tariff = await conn.fetchrow(
                    "SELECT title,days,kind FROM tariffs WHERE id=$1",
                    payment_row["tariff_id"],
                )
                if not tariff:
                    raise RuntimeError("To‘lovga bog‘langan tarif topilmadi.")
                tariff_info = dict(tariff)
                column = "vip_until" if tariff_info.get("kind") == "vip" else "tariff_until"
                await conn.execute(
                    f"""
                    UPDATE users
                    SET {column}=GREATEST(COALESCE({column},NOW()),NOW())
                        + ($1 * INTERVAL '1 day')
                    WHERE user_id=$2
                    """,
                    int(tariff_info["days"]),
                    payment_row["user_id"],
                )
            elif payment_row.get("movie_id"):
                await conn.execute(
                    """
                    INSERT INTO movie_purchases(user_id,movie_id,payment_id)
                    VALUES($1,$2,$3)
                    ON CONFLICT(user_id,movie_id) DO NOTHING
                    """,
                    payment_row["user_id"],
                    payment_row["movie_id"],
                    pid,
                )
            else:
                raise RuntimeError("To‘lovda tarif yoki kino ID mavjud emas.")

            await conn.execute(
                """
                UPDATE payments
                SET status='approved', reviewed_by=$1, reviewed_at=NOW()
                WHERE id=$2
                """,
                admin,
                pid,
            )
            payment_row["tariff_info"] = tariff_info
            return payment_row


async def review_payment(pid, admin, status, reason=""):
    if status not in ("approved", "rejected"):
        raise ValueError("To'lov holati noto'g'ri.")

    async with _pool().acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow("""
                SELECT *
                FROM payments
                WHERE id=$1 AND status='pending'
                FOR UPDATE
            """, pid)

            if not row:
                return None

            await conn.execute("""
                UPDATE payments
                SET status=$1,
                    reviewed_by=$2,
                    reject_reason=$3,
                    reviewed_at=NOW()
                WHERE id=$4
            """, status, admin, reason, pid)

            return dict(row)


# =========================================================
# 14. MOVIE PURCHASES
# =========================================================

async def has_movie_access(uid, mid):
    row = await _one("""
        SELECT 1 AS ok
        FROM movie_purchases
        WHERE user_id=? AND movie_id=?
    """, (uid, mid))

    return bool(row)


async def grant_movie_access(uid, mid, payment_id=None):
    return await _run("""
        INSERT INTO movie_purchases(user_id, movie_id, payment_id)
        VALUES(?, ?, ?)
        ON CONFLICT(user_id, movie_id) DO NOTHING
    """, (uid, mid, payment_id))


async def user_purchases(uid):
    return await _all("""
        SELECT mp.*, m.code, m.title
        FROM movie_purchases mp
        JOIN movies m ON m.id=mp.movie_id
        WHERE mp.user_id=?
        ORDER BY mp.purchased_at DESC
    """, (uid,))


# =========================================================
# 15. PREMIUM / VIP
# =========================================================

async def activate_tariff(uid, days, kind="premium"):
    if int(days) <= 0:
        raise ValueError("Tarif muddati musbat bo'lishi kerak.")

    if kind not in ("premium", "vip"):
        raise ValueError("Tarif turi noto'g'ri.")

    column = "vip_until" if kind == "vip" else "tariff_until"

    async with _pool().acquire() as conn:
        result = await conn.execute(f"""
            UPDATE users
            SET {column} =
                GREATEST(COALESCE({column}, NOW()), NOW())
                + ($1 * INTERVAL '1 day')
            WHERE user_id=$2
        """, int(days), uid)

        return result


async def set_vip(uid, days):
    return await activate_tariff(uid, days, "vip")


async def has_tariff(uid, kind="premium"):
    user = await get_user(uid)

    if not user:
        return False

    column = "vip_until" if kind == "vip" else "tariff_until"
    expires = user.get(column)

    if not expires:
        return False

    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)

    return expires > datetime.now(timezone.utc)


async def has_premium(uid):
    return (
        await has_tariff(uid, "premium")
        or await has_tariff(uid, "vip")
    )


# =========================================================
# 16. REFERRALS
# =========================================================

async def referral_count(uid):
    row = await _one("""
        SELECT COUNT(*) AS total
        FROM referrals
        WHERE referrer_id=?
    """, (uid,))

    return row["total"] if row else 0


async def referral_list(uid, limit=50):
    return await _all("""
        SELECT r.user_id, r.created_at,
               u.username, u.full_name
        FROM referrals r
        LEFT JOIN users u ON u.user_id=r.user_id
        WHERE r.referrer_id=?
        ORDER BY r.created_at DESC
        LIMIT ?
    """, (uid, limit))


# =========================================================
# 17. STATISTICS
# =========================================================

async def stats():
    row = await _one("""
        SELECT
            (SELECT COUNT(*) FROM users) AS users,
            (SELECT COUNT(*) FROM users
                WHERE last_seen > NOW() - INTERVAL '30 days'
                AND is_banned=FALSE) AS active,
            (SELECT COUNT(*) FROM users
                WHERE is_banned=TRUE) AS banned,
            (SELECT COUNT(*) FROM movies) AS movies,
            (SELECT COUNT(*) FROM payments
                WHERE status='pending') AS pending,
            (SELECT COUNT(*) FROM payments
                WHERE status='approved') AS approved,
            (SELECT COUNT(*) FROM views) AS views,
            (SELECT COUNT(*) FROM users
                WHERE tariff_until > NOW()
                OR vip_until > NOW()) AS vip
    """)

    return row or {
        "users": 0,
        "active": 0,
        "banned": 0,
        "movies": 0,
        "pending": 0,
        "approved": 0,
        "views": 0,
        "vip": 0
    }


# =========================================================
# 18. ADMINS
# =========================================================

async def get_admin(uid):
    return await _one(
        "SELECT * FROM admins WHERE user_id=?",
        (uid,)
    )


async def add_admin(uid, permissions):
    return await _run("""
        INSERT INTO admins(user_id, permissions)
        VALUES(?, ?)
        ON CONFLICT(user_id)
        DO UPDATE SET permissions=EXCLUDED.permissions
    """, (uid, permissions))


async def remove_admin(uid):
    return await _run(
        "DELETE FROM admins WHERE user_id=?",
        (uid,)
    )


# =========================================================
# 19. MOVIE REQUESTS
# =========================================================

async def add_movie_request(uid, request_text):
    return await _one("""
        INSERT INTO movie_requests(user_id, request_text)
        VALUES(?, ?)
        RETURNING *
    """, (uid, request_text))


async def movie_requests(status=None, limit=50):
    if status:
        return await _all("""
            SELECT *
            FROM movie_requests
            WHERE status=?
            ORDER BY created_at DESC
            LIMIT ?
        """, (status, limit))

    return await _all("""
        SELECT *
        FROM movie_requests
        ORDER BY created_at DESC
        LIMIT ?
    """, (limit,))


async def update_movie_request(request_id, status):
    return await _run("""
        UPDATE movie_requests
        SET status=?
        WHERE id=?
    """, (status, request_id))



# =========================================================
# 20. ADVERTISEMENTS
# =========================================================

async def create_advertisement(title, body, button_text=None, button_url=None, placement="home"):
    if not str(body or "").strip():
        raise ValueError("Reklama matni bo‘sh bo‘lmasin.")
    if placement not in {"home", "movie"}:
        raise ValueError("Reklama joyi noto‘g‘ri.")
    return await _one("""
        INSERT INTO advertisements(title, body, button_text, button_url, placement)
        VALUES(?, ?, ?, ?, ?)
        RETURNING *
    """, (title, body, button_text, button_url, placement))


async def active_advertisements(placement="home", limit=5):
    return await _all("""
        SELECT *
        FROM advertisements
        WHERE active=TRUE
          AND placement=?
          AND (starts_at IS NULL OR starts_at<=NOW())
          AND (ends_at IS NULL OR ends_at>NOW())
        ORDER BY id DESC
        LIMIT ?
    """, (placement, limit))


async def set_advertisement_active(ad_id, active):
    return await _run(
        "UPDATE advertisements SET active=? WHERE id=?",
        (bool(active), ad_id)
    )


async def delete_advertisement(ad_id):
    return await _run(
        "DELETE FROM advertisements WHERE id=?",
        (ad_id,)
    )
