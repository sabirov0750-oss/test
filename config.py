"""Environment konfiguratsiyasi."""
import os
from dotenv import load_dotenv

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
TIMEZONE = os.getenv("TIMEZONE", "Asia/Tashkent")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip().rstrip("/")
# PORT berilsa (yoki WEBAPP_URL bo‘lsa) WebApp katalog va Web Panel serveri ishga tushadi.
PORT = int(os.getenv("PORT", "0") or 0)
