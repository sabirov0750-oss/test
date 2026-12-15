"""Konfiguratsiya — .env dan o'qiladi"""
import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))
ADMIN_IDS = [int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()]
DB_PATH = os.getenv("DB_PATH", "kinolar.db")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

if OWNER_ID and OWNER_ID not in ADMIN_IDS:
    ADMIN_IDS.append(OWNER_ID)

def is_admin(uid: int) -> bool:
    return uid in ADMIN_IDS

def is_owner(uid: int) -> bool:
    return uid == OWNER_ID