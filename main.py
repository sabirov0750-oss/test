"""Moslik uchun eski hosting sozlamalariga main.py kirish nuqtasi.

Asosiy ishga tushirish fayli bot.py. Hosting panelida STARTUP_FILE=main.py
qolib ketgan bo‘lsa ham, shu fayl bot.main() funksiyasini ishga tushiradi.
"""
import asyncio

from bot import main


if __name__ == "__main__":
    asyncio.run(main())
