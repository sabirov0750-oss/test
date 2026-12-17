# Telegram Kino Bot — texnik arxitektura va amalga oshirish holati

Loyiha Python 3.11, Aiogram 3 va PostgreSQL asosida ishlab chiqiladi. Ushbu README arxitektura talablarini va ayni branchdagi kodning haqiqiy holatini qayd etadi.

## Tizim qismlari
1. Foydalanuvchi Telegram bot: kino kodi/qidiruv, yangi va top kinolar, kino ko‘rish, Premium, profil.
2. Admin bot paneli: kino kontenti, majburiy obuna, to‘lov, tarif, foydalanuvchi, statistika, broadcast va sozlamalar.
3. Telegram WebApp katalogi.
4. Web Panel va sessiya boshqaruvi.

## Foydalanuvchi oqimi
/start foydalanuvchini PostgreSQL bazasiga yozadi, referal parametrini qabul qiladi va majburiy Telegram obunasini tekshiradi. Asosiy menyu: 🔢 Kino kodi, 🔍 Kino qidirish, 🆕 Yangi kinolar, 🔥 Top kinolar, ⭐ Premium, 👤 Profil, ℹ️ Yordam. Kino kartasida poster, nom, kod, yil, janr, tavsif va ko‘rish tugmasi bo‘ladi.

## Admin bo‘limlari
- 🎬 Kinolar: qo‘shish, qism biriktirish, ro‘yxat, tahrirlash va o‘chirish.
- 📊 Statistika: jami, faol va bloklangan foydalanuvchilar, kinolar, ko‘rishlar, to‘lovlar.
- 📣 Xabar yuborish: matn, rasm, video yoki forward postni nusxalash.
- 📢 Kanalga post: kanal/guruhga kontent yuborish.
- 👥 Foydalanuvchilar: qidirish, profil, bloklash/blokdan chiqarish va Premium boshqaruvi.
- 🔒 Majburiy manbalar: Telegram kanal/guruh, tashqi URL, boshqa bot.
- ⭐ Premium/VIP: kun va narx bo‘yicha tariflar.
- 💳 To‘lovlar: chekni ko‘rish, tasdiqlash yoki sabab bilan rad etish.
- 📢 Reklama, ⚙️ matnlar/sozlamalar, 🌐 WebApp, 👨‍💼 admin rollari, 🔗 referal, 🖥 Web Panel.

Har bir admin amali backendda ruxsat bilan himoyalanishi shart. Har bir ichki menyuda orqaga va asosiy menyuga qaytish bo‘lishi kerak.

## Kontent modeli
- Bitta kino — bitta kod.
- Bitta kodga serial qismlari.
- Har bir kino/qismga til va sifat variantlari (480p/720p/1080p; O‘zbekcha/Ruscha).
- Kirish turlari: free, premium, vip yoki pullik.
- Metadata: kod, nom, yil, janr, poster, tavsif.
- Telegram manba posti uchun chat_id va message_id saqlanadi; bot `copy_message` orqali uzatadi. Lokal serverda videoni qayta saqlash shart emas.

## Majburiy obuna turlari
1. Telegram kanal/guruh: Telegram API bilan membership tekshiruvi.
2. Shaxsiy/join-request manbasi: taklif havolasi; a’zolikni tekshirish Telegram API imkoniyati bilan cheklangan.
3. Instagram/sayt kabi tashqi URL: faqat tugma, obuna deb API orqali tasdiqlanmaydi.
4. Boshqa Telegram bot: yo‘naltiruvchi tugma.
Yangi manbalar eski foydalanuvchilarga ham keyingi so‘rovdan boshlab tatbiq qilinadi.

## Premium va to‘lov
Admin ixtiyoriy kun, narx va premium/vip turidagi tarif yaratadi. Foydalanuvchi karta ma’lumotini oladi, chek rasmini yuboradi. Admin tasdiqlasa muddat uzayadi; rad etsa sabab foydalanuvchiga yuboriladi. To‘lov holatlari pending/approved/rejected. Tasdiqlash tranzaksion va takroriy tasdiqqa chidamli bo‘lishi kerak.

## PostgreSQL jadvallari
users, admins, movies, movie_parts, movie_variants, channels, tariffs, payments, cards, views, referrals, settings, advertisements, movie_requests, web_sessions. Migratsiyalar idempotent bo‘lishi, mavjud ma’lumotlarni o‘chirmasligi kerak.

## Ishlab chiqish bosqichlari
1. PostgreSQL, menyu, admin huquqlari, /start va majburiy obuna.
2. Kino/serial, variantlar, qism, qidiruv va CRUD.
3. Premium/VIP, tariflar, chek va to‘lov.
4. Admin statistika, foydalanuvchilar, broadcast, kanal postlari, reklama.
5. Referal, WebApp va Web Panel.
6. Sinov, restart, migratsiya, xatolar va xavfsizlik.

## Konfiguratsiya
Hosting Variables yoki `.env`:
- `BOT_TOKEN`
- `OWNER_ID`
- `DATABASE_URL` (PostgreSQL)
- `TIMEZONE`
- ixtiyoriy `WEBAPP_URL`, `LOG_LEVEL`

SQLite production fallback yo‘q. Botni ishga tushirish: `python bot.py`.

## Ushbu branchdagi amalga oshirish holati
**Kiritilgan:** PostgreSQL asyncpg ulanishi va sxema; foydalanuvchi/kinolar/tarif/to‘lov/obuna jadvallari; kod va nom bo‘yicha qidiruv; free/premium/vip kirish maydoni; Telegram source chat/message saqlash ustunlari; kanal postini forward qilish orqali qabul qilish va copy_message; kino qismlari; chek tasdiqlash/rad etish; tariflar; broadcast copy; asosiy statistika; .env misoli.

**Hali to‘liq bajarilmagan:** variantlar (til/sifat) uchun admin UI va foydalanuvchi tanlovi; har bir variantning mustaqil pullik xaridi; tashqi bot obunasini ishonchli tasdiqlash; admin huquqlarini barcha handlerlarda mayda granular tekshirish; foydalanuvchini to‘liq qidirish/bloklash/Premium boshqaruvi UI; kanalga rejalashtirilgan post; reklama boshqaruvi; bot matnlarini DB orqali tahrirlash; referal mukofot mexanizmi; WebApp katalog va Web Panel; avtomatik testlar va hostingda real PostgreSQL bilan end-to-end tekshiruv.

Ushbu branchdagi kodni real token va PostgreSQL bilan sinamasdan “100% tayyor” deb hisoblamang. Botning barcha funksiyalari, migration va deployment sinovlari yakunlanishi kerak.


## Telegram menyu dizayni — skrinshotlarga mos
Admin menyusi ReplyKeyboardMarkup ko‘rinishida qayta joylashtirildi: ikki ustunli tugmalar, ayrim muhim bo‘limlar to‘liq qator, pastda Orqaga/Eski-yangi panel. 🎬 Kinolar ichida Kino/Serial/Drama/Anime tanlash, yuklash turi, post yasash, kanal posti, topish/tahrirlash, ro‘yxat va janrlar uchun alohida menyular bor. Majburiy kanallar va Premium/VIP uchun ham alohida tugma panellari yaratildi. Foydalanuvchi menyusi alohida saqlandi.

Dizayn namuna skrinshotlaridagi Telegram standart klaviaturalariga moslangan; Telegram chat ranglari va tugma ko‘rinishini Telegram ilovasi o‘zi belgilaydi. Tugmalar paneli va har bir funksiyaning backend amali bir xil narsa emas: WebApp, Web Panel, reklama sozlamalari, matn/tugma muharriri, kanalga post, adminlar ruxsati va ayrim qo‘shimcha bo‘limlar hali to‘liq funksional qilib yakunlanishi kerak.


## 2026-12-17 — tuzatishlar va tekshiruv holati

Ushbu ishchi branchda qo‘shimcha tuzatishlar:
- Foydalanuvchi menyusidagi FSM holatlari, majburiy obuna va bloklangan foydalanuvchi tekshiruvlari yaxshilandi.
- Kino yuborishda `file_id` ishlamasa, manba Telegram postidan nusxalash sinab ko‘riladi; asosiy video xatosi boshqa qismlarni yuborishni to‘xtatmaydi.
- Chek yuborishdan oldin to‘lov holati va summasi tekshiriladi.
- To‘lovni tasdiqlash va kino/Premium huquqini berish bitta PostgreSQL tranzaksiyasiga o‘tkazildi.
- Admin panelidagi noto‘g‘ri VIP yorlig‘i va kino kirish turini tanlash tugmalari tuzatildi.
- Janrlar ro‘yxati, ommaviy kirish turi, yangi kino xabari, matn sozlamalari, ulashish, kanal tartibi va Premium boshqaruvining ayrim amallari ulandi.
- CI tekshiruvi Python sintaksisi bilan birga asosiy modullar importini ham tekshiradi.

**Hali yakunlanmagan va real muhitda tekshirilishi shart bo‘lgan qismlar:**
- WebApp katalogi va Web Panel backend/frontend hali yaratilmagan; `WEBAPP_URL` faqat tashqi manzil sozlamasi.
- Til/sifat variantlarini qo‘shish va foydalanuvchiga tanlatish to‘liq ulanmagan.
- Reklama yaratish/tahrirlash, dinamik tugma nomlari va pastki menyu muharriri, eski/yangi panel dizayni to‘liq ishlamaydi.
- Premium kanal/guruhni alohida boshqarish va oldindan muddat tugash eslatmalari yakunlanmagan.
- Referal mukofoti va to‘liq avtomatik hisob-kitob yo‘q.
- CI import/sintaksis tekshiruvi Telegram tokeni va haqiqiy PostgreSQL bilan end-to-end sinov o‘rnini bosmaydi.

`main` branchga o‘zgarish kiritilmagan. Yakuniy ishchi branch: `kinobot-final-fixes`.


## Deploy yo‘riqnomasi
Bot-Hosting.net va PostgreSQL orqali ishga tushirish bo‘yicha o‘zbekcha bosqichlar: [DEPLOY_UZ.md](DEPLOY_UZ.md).
