"""WebApp katalog (Telegram Mini App) va Web Panel (admin kuzatuv paneli)."""
import hashlib, hmac, io, json, time, logging
from collections import OrderedDict
from urllib.parse import parse_qsl
from aiohttp import web
import db
from channels import check_subscription
from config import BOT_TOKEN
from utils import e, fmt_dt

log = logging.getLogger(__name__)
_cover_cache = OrderedDict()
_cover_cache_bytes = 0
_COVER_CACHE_MAX_BYTES = 32 * 1024 * 1024


def _cover_cached(file_id):
    data = _cover_cache.get(file_id)
    if data is not None:
        _cover_cache.move_to_end(file_id)
    return data


def _cache_cover(file_id, data):
    """Poster keshini item soni emas, umumiy RAM hajmi bo‘yicha cheklaydi."""
    global _cover_cache_bytes
    if len(data) > _COVER_CACHE_MAX_BYTES:
        return
    previous = _cover_cache.pop(file_id, None)
    if previous is not None:
        _cover_cache_bytes -= len(previous)
    while _cover_cache and _cover_cache_bytes + len(data) > _COVER_CACHE_MAX_BYTES:
        _, removed = _cover_cache.popitem(last=False)
        _cover_cache_bytes -= len(removed)
    _cover_cache[file_id] = data
    _cover_cache_bytes += len(data)

CATALOG_HTML = """<!doctype html><html lang="uz"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<title>Kino katalogi</title>
<style>
:root{color-scheme:light dark}
body{margin:0;font-family:system-ui,sans-serif;background:var(--tg-theme-bg-color,#fff);color:var(--tg-theme-text-color,#111)}
header{position:sticky;top:0;padding:10px;background:var(--tg-theme-bg-color,#fff)}
input{width:100%;box-sizing:border-box;padding:10px 12px;border-radius:10px;border:1px solid #8885;font-size:16px;background:transparent;color:inherit}
#grid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;padding:10px}
.card{border-radius:12px;overflow:hidden;background:var(--tg-theme-secondary-bg-color,#f2f2f2);cursor:pointer}
.card img{width:100%;aspect-ratio:2/3;object-fit:cover;display:block;background:#8883}
.card div{padding:8px;font-size:14px}.card small{opacity:.7;display:block}
#msg{padding:20px;text-align:center}
</style></head><body>
<header><input id="q" placeholder="🔍 Kino nomi yoki janr..." autocomplete="off"></header>
<div id="msg"></div><div id="grid"></div>
<script>
const tg=window.Telegram&&Telegram.WebApp; if(tg){tg.ready();tg.expand();}
const grid=document.getElementById('grid'),msg=document.getElementById('msg');let bot='',timer;
async function load(q){
  msg.textContent='Yuklanmoqda...';grid.textContent='';
  try{
    const r=await fetch('/api/movies?q='+encodeURIComponent(q||''),{headers:{'X-Init-Data':tg?tg.initData:''}});
    const j=await r.json();
    if(!r.ok){msg.textContent=j.error==='subscribe'?'📢 Katalogdan foydalanish uchun botda majburiy kanallarga obuna bo‘ling va /start bosing.':j.error==='banned'?'⛔ Hisobingiz bloklangan.':'Ruxsat yo‘q. Katalogni bot ichidan oching.';return;}
    bot=j.bot;msg.textContent=j.movies.length?'':'Hech narsa topilmadi.';
    for(const m of j.movies){
      const c=document.createElement('div');c.className='card';
      const i=document.createElement('img');i.loading='lazy';i.src='/cover/'+m.id;i.alt='';
      const d=document.createElement('div');d.textContent=m.title||'Nomsiz';
      const s=document.createElement('small');s.textContent=[m.year,m.genre,m.access!=='free'?'💎':''].filter(Boolean).join(' · ');
      d.appendChild(s);c.append(i,d);
      c.onclick=()=>{const u='https://t.me/'+bot+'?start='+encodeURIComponent(m.code);tg?tg.openTelegramLink(u):location.href=u;};
      grid.appendChild(c);
    }
  }catch(x){msg.textContent='Xatolik. Qayta urinib ko‘ring.';}
}
document.getElementById('q').addEventListener('input',ev=>{clearTimeout(timer);timer=setTimeout(()=>load(ev.target.value),300);});
load('');
</script></body></html>"""


def verify_init(init_data):
    """Telegram WebApp initData imzosini va yangiligini tekshiradi; user id qaytaradi."""
    try:
        if not BOT_TOKEN or not init_data or len(init_data) > 4096:
            return None
        items = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
        # Takroriy kalitlar imzo tekshiruvini chalkashtirishi mumkin — rad etamiz.
        if len({k for k, _ in items}) != len(items):
            return None
        pairs = dict(items)
        received_hash = pairs.pop("hash", None)
        auth_date = int(pairs.get("auth_date", "0"))
        now = int(time.time())
        # WebApp sahifasi uzoq ochiq qolishi mumkin; 6 soatlik amal muddati,
        # kelajakdagi timestamp uchun esa 60 soniyalik soat farqi ruxsat etiladi.
        if not received_hash or auth_date <= 0 or auth_date > now + 60 or now - auth_date > 6 * 60 * 60:
            return None
        check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        expected_hash = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected_hash, received_hash):
            return None
        user = json.loads(pairs["user"])
        uid = int(user["id"])
        return uid if uid > 0 else None
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return None


async def index(request):
    return web.Response(text=CATALOG_HTML, content_type="text/html")


async def api_movies(request):
    bot = request.app["bot"]
    # Telegram initData har doim tekshiriladi. web_sub faqat obuna shartini
    # boshqaradi; uni o‘chirish katalogni hammaga ochib yubormasligi kerak.
    uid = verify_init(request.headers.get("X-Init-Data", ""))
    if not uid:
        return web.json_response({"error": "auth"}, status=401)
    await db.touch_user(uid)
    user = await db.get_user(uid)
    if user and user.get("is_banned"):
        return web.json_response({"error": "banned"}, status=403)
    if await db.get_setting("web_sub", "1") == "1":
        if not await db.is_admin(uid) and not await check_subscription(bot, uid):
            return web.json_response({"error": "subscribe"}, status=403)
    q = request.query.get("q", "").strip()[:60]
    rows = await db.search_movies(q, 60) if q else await db.new_movies()
    me = await bot.me()
    return web.json_response({"bot": me.username, "movies": [
        {"id": m["id"], "code": m["code"], "title": m.get("title"), "year": m.get("year"),
         "genre": m.get("genre"), "access": m.get("access_type")} for m in rows]})


async def cover(request):
    try:
        mid = int(request.match_info["mid"])
    except ValueError:
        raise web.HTTPNotFound()
    m = await db.movie_id(mid)
    if not m or not m.get("cover_file_id"):
        raise web.HTTPNotFound()
    fid = m["cover_file_id"]
    data = _cover_cached(fid)
    if data is None:
        buf = io.BytesIO()
        try:
            await request.app["bot"].download(fid, destination=buf)
        except Exception:
            raise web.HTTPNotFound()
        data = buf.getvalue()
        _cache_cover(fid, data)
    return web.Response(body=data, content_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


# ───────── Web Panel ─────────
async def panel_uid(request):
    return await db.verify_session(request.cookies.get("sid", ""))


async def panel(request):
    token = request.query.get("token")
    if token:
        if not await db.verify_session(token):
            return web.Response(text="Havola eskirgan. Botdan yangisini oling.", status=403)
        resp = web.HTTPFound("/panel")
        resp.set_cookie("sid", token, httponly=True, secure=True, samesite="Lax", max_age=7200)
        raise resp
    if not await panel_uid(request):
        return web.Response(text="Kirish uchun botdagi 🌐 Web Panel tugmasidan havola oling.", status=401)
    s = await db.stats()
    top = await db.top_movies()
    pend = await db.pending_payments()
    prem = await db.premium_users(20)
    rows = "".join(f"<tr><td>{e(m['code'])}</td><td>{e(m.get('title') or '')}</td><td>{e(m.get('access_type'))}</td><td>{m['views_count']}</td></tr>" for m in top)
    prow = "".join(f"<tr><td>#{p['id']}</td><td>{p['user_id']}</td><td>{p['amount']:,}</td><td>{fmt_dt(p['created_at'])}</td></tr>" for p in pend)
    urow = "".join(f"<tr><td>{u['user_id']}</td><td>{e(u.get('username') or '')}</td><td>{fmt_dt(u.get('tariff_until'))}</td><td>{fmt_dt(u.get('vip_until'))}</td></tr>" for u in prem)
    html_ = f"""<!doctype html><html lang="uz"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Web Panel</title><style>:root{{color-scheme:light dark}}body{{font-family:system-ui,sans-serif;margin:16px;max-width:900px}}
.k{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}}.k div{{padding:12px;border-radius:10px;background:#8881}}
table{{border-collapse:collapse;width:100%;margin-bottom:20px}}td,th{{border-bottom:1px solid #8883;padding:6px;text-align:left}}</style></head><body>
<h2>🌐 Web Panel</h2><div class="k"><div>👥 Foydalanuvchilar<br><b>{s['users']}</b></div><div>🟢 Faol (30 kun)<br><b>{s['active']}</b></div>
<div>🎬 Kinolar<br><b>{s['movies']}</b></div><div>👁 Ko‘rishlar<br><b>{s['views']}</b></div><div>💎 Premium/VIP<br><b>{s['vip']}</b></div>
<div>💰 Tushum<br><b>{s['revenue']:,} so‘m</b></div></div>
<h3>🔥 Top kinolar</h3><table><tr><th>Kod</th><th>Nom</th><th>Tur</th><th>👁</th></tr>{rows}</table>
<h3>💳 Kutilayotgan cheklar ({len(pend)})</h3><table><tr><th>ID</th><th>User</th><th>Summa</th><th>Vaqt</th></tr>{prow}</table>
<p>Cheklarni tasdiqlash botning admin panelida bajariladi.</p>
<h3>⭐ Faol Premium/VIP</h3><table><tr><th>ID</th><th>Username</th><th>Premium</th><th>VIP</th></tr>{urow}</table>
<form method="post" action="/panel/logout"><button>Chiqish</button></form></body></html>"""
    return web.Response(text=html_, content_type="text/html", headers={"Cache-Control": "no-store"})


async def logout(request):
    sid = request.cookies.get("sid")
    if sid:
        await db.revoke_session(sid)
    resp = web.HTTPFound("/panel")
    resp.del_cookie("sid")
    raise resp


async def health(request):
    return web.Response(text="ok")


def create_app(bot):
    app = web.Application()
    app["bot"] = bot
    app.add_routes([web.get("/", index), web.get("/api/movies", api_movies), web.get("/cover/{mid}", cover),
                    web.get("/panel", panel), web.post("/panel/logout", logout), web.get("/health", health)])
    return app
