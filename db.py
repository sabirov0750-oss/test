"""SQLite ma'lumotlar bazasi. Barcha videolar Telegram file_id orqali saqlanadi."""
import aiosqlite
from config import DB_PATH
DB=None

async def init_db():
    global DB
    DB=await aiosqlite.connect(DB_PATH)
    DB.row_factory=aiosqlite.Row
    await DB.execute("PRAGMA foreign_keys=ON")
    await DB.executescript("""
    CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY, username TEXT, full_name TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, last_seen TEXT DEFAULT CURRENT_TIMESTAMP, tariff_until TEXT, is_banned INTEGER DEFAULT 0, ban_reason TEXT, referred_by INTEGER);
    CREATE TABLE IF NOT EXISTS admins(user_id INTEGER PRIMARY KEY, permissions TEXT NOT NULL DEFAULT 'movies,users,channels,payments,broadcast,stats,settings');
    CREATE TABLE IF NOT EXISTS movies(id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL, title TEXT, year TEXT, genre TEXT, description TEXT, video_file_id TEXT NOT NULL, cover_file_id TEXT, is_paid INTEGER DEFAULT 0, price INTEGER DEFAULT 0, views_count INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(code));
    CREATE TABLE IF NOT EXISTS movie_parts(id INTEGER PRIMARY KEY AUTOINCREMENT, movie_id INTEGER NOT NULL, video_file_id TEXT NOT NULL, part_no INTEGER NOT NULL, FOREIGN KEY(movie_id) REFERENCES movies(id) ON DELETE CASCADE);
    CREATE TABLE IF NOT EXISTS channels(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, chat_id TEXT, url TEXT NOT NULL, kind TEXT DEFAULT 'telegram', active INTEGER DEFAULT 1, position INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS cards(id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT NOT NULL, holder TEXT NOT NULL, bank TEXT, active INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS tariffs(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, days INTEGER NOT NULL, price INTEGER NOT NULL, active INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, tariff_id INTEGER, movie_id INTEGER, amount INTEGER NOT NULL, receipt_file_id TEXT NOT NULL, status TEXT DEFAULT 'pending', reject_reason TEXT, reviewed_by INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP, reviewed_at TEXT);
    CREATE TABLE IF NOT EXISTS views(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, movie_id INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS referrals(user_id INTEGER PRIMARY KEY, referrer_id INTEGER NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
    CREATE INDEX IF NOT EXISTS idx_movies_code ON movies(code);
    CREATE INDEX IF NOT EXISTS idx_movies_title ON movies(title);
    CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(status);
    CREATE INDEX IF NOT EXISTS idx_users_created ON users(created_at);
    """)
    await DB.commit()
    await DB.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('fake_subscription','0')")
    await DB.commit()

async def _one(sql,args=()):
    async with DB.execute(sql,args) as c: return await c.fetchone()
async def _all(sql,args=()):
    async with DB.execute(sql,args) as c: return await c.fetchall()
async def _run(sql,args=()):
    cur=await DB.execute(sql,args); await DB.commit(); return cur.lastrowid
async def add_user(uid,username,name,ref=None):
    await _run("INSERT OR IGNORE INTO users(user_id,username,full_name,referred_by) VALUES(?,?,?,?)",(uid,username,name,ref))
    await _run("UPDATE users SET username=?,full_name=?,last_seen=CURRENT_TIMESTAMP WHERE user_id=?",(username,name,uid))
    if ref and ref!=uid:
        await _run("INSERT OR IGNORE INTO referrals(user_id,referrer_id) VALUES(?,?)",(uid,ref))
async def get_user(uid): return await _one("SELECT * FROM users WHERE user_id=?",(uid,))
async def all_users(): return await _all("SELECT user_id FROM users WHERE is_banned=0")
async def ban(uid,reason): await _run("UPDATE users SET is_banned=1,ban_reason=? WHERE user_id=?",(reason,uid))
async def unban(uid): await _run("UPDATE users SET is_banned=0,ban_reason=NULL WHERE user_id=?",(uid,))
async def set_vip(uid,days):
    await _run("INSERT OR IGNORE INTO users(user_id) VALUES(?)",(uid,))
    await _run("UPDATE users SET tariff_until=MAX(COALESCE(tariff_until,CURRENT_TIMESTAMP),CURRENT_TIMESTAMP,datetime('now',?)) WHERE user_id=?",(f"+{days} days",uid))
async def add_movie(code,title,year,genre,description,video,cover,is_paid,price):
    return await _run("INSERT INTO movies(code,title,year,genre,description,video_file_id,cover_file_id,is_paid,price) VALUES(?,?,?,?,?,?,?,?,?)",(code,title,year,genre,description,video,cover,is_paid,price))
async def get_movie(code): return await _one("SELECT * FROM movies WHERE code=?",(code,))
async def movie_id(mid): return await _one("SELECT * FROM movies WHERE id=?",(mid,))
async def search_movies(q,limit=10,offset=0): return await _all("SELECT * FROM movies WHERE COALESCE(title,'') LIKE ? ORDER BY id DESC LIMIT ? OFFSET ?",(f"%{q}%",limit,offset))
async def movie_list(limit=20,offset=0): return await _all("SELECT * FROM movies ORDER BY id DESC LIMIT ? OFFSET ?",(limit,offset))
async def top_movies(): return await _all("SELECT * FROM movies ORDER BY views_count DESC,id DESC LIMIT 10")
async def new_movies(): return await _all("SELECT * FROM movies ORDER BY id DESC LIMIT 10")
async def record_view(uid,mid):
    await _run("INSERT INTO views(user_id,movie_id) VALUES(?,?)",(uid,mid))
    await _run("UPDATE movies SET views_count=views_count+1 WHERE id=?",(mid,))
async def delete_movie(mid): await _run("DELETE FROM movies WHERE id=?",(mid,))
async def add_part(mid,file_id):
    row=await _one("SELECT COALESCE(MAX(part_no),0)+1 n FROM movie_parts WHERE movie_id=?",(mid,))
    return await _run("INSERT INTO movie_parts(movie_id,video_file_id,part_no) VALUES(?,?,?)",(mid,file_id,row["n"]))
async def parts(mid): return await _all("SELECT * FROM movie_parts WHERE movie_id=? ORDER BY part_no",(mid,))
async def get_channels(): return await _all("SELECT * FROM channels WHERE active=1 ORDER BY position,id")
async def add_channel(title,chat_id,url,kind): return await _run("INSERT INTO channels(title,chat_id,url,kind) VALUES(?,?,?,?)",(title,chat_id,url,kind))
async def remove_channel(cid): await _run("DELETE FROM channels WHERE id=?",(cid,))
async def get_setting(k,default=""): 
    r=await _one("SELECT value FROM settings WHERE key=?",(k,)); return r["value"] if r else default
async def set_setting(k,v): await _run("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(k,str(v)))
async def cards(): return await _all("SELECT * FROM cards WHERE active=1 ORDER BY id")
async def add_card(number,holder,bank=""):
    await _run("INSERT INTO cards(number,holder,bank) VALUES(?,?,?)",(number,holder,bank))
async def tariffs(active=True): return await _all("SELECT * FROM tariffs"+(" WHERE active=1" if active else "")+" ORDER BY days")
async def add_tariff(title,days,price): return await _run("INSERT INTO tariffs(title,days,price) VALUES(?,?,?)",(title,days,price))
async def payment(uid,tariff_id,movie_id,amount,receipt):
    return await _run("INSERT INTO payments(user_id,tariff_id,movie_id,amount,receipt_file_id) VALUES(?,?,?,?,?)",(uid,tariff_id,movie_id,amount,receipt))
async def pending_payments(): return await _all("SELECT * FROM payments WHERE status='pending' ORDER BY id")
async def get_payment(pid): return await _one("SELECT * FROM payments WHERE id=?",(pid,))
async def review_payment(pid,admin,status,reason=""):
    r=await _one("SELECT * FROM payments WHERE id=? AND status='pending'",(pid,))
    if not r: return None
    await _run("UPDATE payments SET status=?,reviewed_by=?,reject_reason=?,reviewed_at=CURRENT_TIMESTAMP WHERE id=? AND status='pending'",(status,admin,reason,pid))
    return r
async def stats():
    out={}
    for key,sql in [("users","SELECT COUNT(*) n FROM users"),("movies","SELECT COUNT(*) n FROM movies"),("pending","SELECT COUNT(*) n FROM payments WHERE status='pending'"),("approved","SELECT COUNT(*) n FROM payments WHERE status='approved'"),("views","SELECT COUNT(*) n FROM views"),("vip","SELECT COUNT(*) n FROM users WHERE tariff_until>CURRENT_TIMESTAMP")]:
        r=await _one(sql); out[key]=r["n"]
    return out
async def get_admin(uid): return await _one("SELECT * FROM admins WHERE user_id=?",(uid,))
async def add_admin(uid,permissions): await _run("INSERT INTO admins(user_id,permissions) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET permissions=excluded.permissions",(uid,permissions))
async def remove_admin(uid): await _run("DELETE FROM admins WHERE user_id=?",(uid,))
async def has_premium(uid):
    r=await get_user(uid); return bool(r and r["tariff_until"] and r["tariff_until"]>__import__('datetime').datetime.utcnow().isoformat(sep=' '))
async def activate_tariff(uid,days):
    await _run("UPDATE users SET tariff_until=datetime(MAX(COALESCE(tariff_until,CURRENT_TIMESTAMP),CURRENT_TIMESTAMP),?) WHERE user_id=?",(f"+{days} days",uid))
async def close(): 
    if DB: await DB.close()
