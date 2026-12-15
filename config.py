"""Konfiguratsiya. Maxfiy qiymatlar faqat .env faylida saqlanadi."""
import os
from dotenv import load_dotenv
load_dotenv()
BOT_TOKEN=os.getenv("BOT_TOKEN","").strip()
OWNER_ID=int(os.getenv("OWNER_ID","0") or 0)
TIMEZONE=os.getenv("TIMEZONE","Asia/Tashkent")
DB_PATH=os.getenv("DB_PATH","kinolar.db")
BACKUP_CHANNEL_ID=int(os.getenv("BACKUP_CHANNEL_ID","0") or 0)
LOG_LEVEL=os.getenv("LOG_LEVEL","INFO")
