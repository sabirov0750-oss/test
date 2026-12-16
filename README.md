# Telegram Kino Bot — To‘liq texnik arxitektura

Loyiha Python va Aiogram 3 asosida quriladi. Asosiy ma’lumotlar bazasi — PostgreSQL. Video fayllar serverga qayta yuklanmaydi: Telegram manba kanalidagi `chat_id` va `message_id` saqlanadi, foydalanuvchiga `copy_message` orqali yuboriladi.

> Ushbu hujjat loyiha uchun asosiy texnik talabnoma hisoblanadi. Hozirgi kod bazasi ushbu talablarning faqat bir qismini bajaradi; barcha bo‘limlar ishlab chiqilib, sinovdan o‘tkazilmaguncha loyiha tayyor deb hisoblanmaydi.

## 1. Tizim tarkibi

1. **Foydalanuvchi Telegram bot** — kino kodi va nomi bo‘yicha qidirish, katalog, kino ko‘rish, Premium, profil.
2. **Admin boshqaruv paneli** — kontent, foydalanuvchilar, obunalar, tariflar, to‘lovlar, reklama, statistika va ruxsatlar.
3. **Web katalog / Telegram WebApp** — kino katalogini ko‘rsatish.
4. **Web Panel** — qo‘shimcha boshqaruv va sessiyalar.

## 2. Foydalanuvchi bot oqimi

### /start
- Foydalanuvchi PostgreSQL bazasiga qo‘shiladi yoki mavjud profili yangilanadi.
- Har bir murojaatda majburiy obuna tekshiriladi.
- Talablar bajarilgach asosiy menyu ko‘rsatiladi.

### Asosiy menyu
- 🔢 Kino kodi
- 🔍 Kino qidirish
- 🆕 Yangi kinolar
- 🔥 Top kinolar
- ⭐ Premium
- 👤 Profil

### Kino kartasi
Poster, nom, yil, janr, tavsif va ko‘rish tugmasi ko‘rsatiladi. Bepul kontent darhol yuboriladi. Premium kontent faqat faol Premium/VIP huquqi bo‘lgan foydalanuvchiga beriladi; aks holda tarif tanlash oynasi ochiladi.

## 3. Admin panel

| Bo‘lim | Talablar |
|---|---|
| 🎬 Kinolar | Kino, serial, drama, anime qo‘shish; variantlar, qismlar, tahrirlash va o‘chirish |
| 📊 Statistika | Jami/faol/bloklagan foydalanuvchilar, ko‘rishlar, daromad |
| 📣 Xabar yuborish | Matn, rasm, video, fayl, forward; yuborish natijasi |
| 📢 Kanalga post | Kanal yoki guruhga post tayyorlash va yuborish |
| 👥 Foydalanuvchilar | Qidirish, profil, bloklash, blokdan chiqarish, Premium boshqaruvi |
| 🔒 Majburiy kanallar | Kanal, guruh, tashqi havola va bot qo‘shish/o‘chirish/tartiblash |
| ⭐ Premium/VIP | Tariflar, muddatlar, foydalanuvchilar va VIP holati |
| 💳 To‘lov tizimlari | Karta, chek, tasdiqlash va sabab bilan rad etish |
| 📢 Reklama | Reklama matni, tugmasi va ko‘rsatish joyi |
| ⚙️ Bot matnlari | Start xabari, tugmalar va menyu matnlarini tahrirlash |
| 🧩 Qo‘shimcha | Kengaytirilgan qidiruv, kino so‘rovi, treyler, kunlik tavsiya |
| 🌐 Web katalog | WebApp katalogi va ko‘rinish sozlamalari |
| 👨‍💼 Adminlar | Admin qo‘shish/o‘chirish va alohida ruxsatlar |
| 🔗 Referal | Taklif havolasi va referal statistikasi |
| 🖥 Web Panel | Panelga kirish va sessiyalar |

Har bir ichki bo‘limda **🔙 Orqaga** va **🏠 Asosiy menyu** tugmalari bo‘lishi shart. Har bir admin amali server tomonda ruxsat bilan tekshiriladi; faqat tugmani yashirish yetarli emas.

## 4. Kino, serial va variantlar

Admin quyidagi usullarda kontent qo‘shishi mumkin:

- **Bitta kino:** bitta kod va bitta asosiy video.
- **Bitta kodga variantlar:** 480p, 720p, 1080p yoki o‘zbekcha/ruscha. Har bir variant uchun alohida narx va kirish turi.
- **Ko‘p kino:** har bir kontent alohida kod bilan.
- **Serial:** bitta kodga bir nechta qism; foydalanuvchi kod yuborganda qismlar ro‘yxati ko‘rsatiladi. Har bir qismning sifat/til variantlari bo‘lishi mumkin.

Kontent kiritish maydonlari: kod, video yoki manba kanal posti, nom, yil, janr, poster, tavsif, kirish turi (bepul/Premium/VIP/pullik), narx va ixtiyoriy kanal posti.

Video serverga yuklab olinmaydi. Telegram manba posti uchun `source_chat_id` va `source_message_id` saqlanadi; yuborishda `copy_message` ishlatiladi. Manba post maxfiyligi va botning manbaga kirish huquqi tekshiriladi.

## 5. Majburiy obuna

To‘rtta tur qo‘llab-quvvatlanadi:

1. Ommaviy yoki shaxsiy Telegram kanal/guruh — Telegram API orqali a’zolik tekshiriladi.
2. Shaxsiy yoki join-request havolasi — foydalanuvchiga havola beriladi; haqiqiy a’zolik Telegram API ruxsat bergan holatlarda tekshiriladi.
3. Tashqi havola (Instagram, sayt va boshqalar) — faqat tugma; Telegram API orqali obuna deb tekshirilmaydi.
4. Boshqa Telegram bot — foydalanuvchini botga yo‘naltiruvchi tugma.

Foydalanuvchi **✅ Tekshirish** tugmasini bosganda Telegram manbalari qayta tekshiriladi. Yangi majburiy manba eski foydalanuvchilarga ham keyingi murojaatdan tatbiq etiladi.

## 6. Premium va to‘lovlar

- Admin istalgan kun soni va narx bilan tarif yaratadi.
- Foydalanuvchi tarif tanlaydi, bot karta ma’lumotlarini ko‘rsatadi.
- Foydalanuvchi chek rasmini yuboradi.
- Admin chekni tasdiqlaydi yoki rad etish sababini kiritadi.
- Tasdiqlanganda Premium muddati avtomatik uzaytiriladi.
- Oddiy Premium va VIP alohida huquq/muddat sifatida yuritiladi.
- To‘lov holatlari: pending, approved, rejected.
- Bir chekni ikki marta tasdiqlashga yo‘l qo‘yilmaydi.

## 7. PostgreSQL ma’lumotlar bazasi

Asosiy jadvallar: users, admins, movies, movie_parts, movie_variants, genres, subscription_sources, tariffs, payments, premium_subscriptions, cards, advertisements, broadcast_jobs, movie_requests, views, referrals, bot_settings, web_sessions.

Barcha jadvallarda kerakli foreign key, unique constraint, indekslar va vaqt belgilari bo‘lishi kerak. Baza sxemasi migratsiyalar bilan yangilanadi. Ishlab turgan foydalanuvchi va kino ma’lumotlari migratsiya vaqtida yo‘qotilmasligi shart.

## 8. Ishlab chiqish bosqichlari

1. **Asosiy tizim:** PostgreSQL sxemasi, menyular, admin ruxsatlari, /start va majburiy obuna.
2. **Kino tizimi:** kino/serial qo‘shish, variantlar, qismlar, tahrirlash/o‘chirish, kod va nom bo‘yicha qidiruv.
3. **Obuna va Premium:** obunaning 4 turi, tariflar, chek, tasdiqlash/rad etish, muddatlar.
4. **Admin funksiyalari:** statistika, foydalanuvchilar, broadcast/forward, kanal postlari va reklama.
5. **Qo‘shimcha bo‘limlar:** referal, WebApp katalog, Web Panel, kunlik tavsiya va kino so‘rovlari.
6. **Sinov:** navigatsiya, ruxsatlar, DB yozuvlari, xatolar, restartdan keyingi barqarorlik va migratsiya sinovlari.

## 9. Ishga tushirish va konfiguratsiya

Maxfiy qiymatlar faqat environment variables orqali beriladi:
- `BOT_TOKEN`
- `OWNER_ID`
- `DATABASE_URL`
- `TIMEZONE`
- zarur bo‘lsa WebApp va backup sozlamalari.

Railway/Render worker jarayoni uchun `requirements.txt` va start komandasi aniq bo‘lishi kerak. PostgreSQL — yagona asosiy baza; ishlab turgan muhitda SQLite'ga jim qaytish yoki ma’lumotlarni vaqtinchalik faylga yozish mumkin emas.

## 10. Qabul qilish mezonlari

Loyiha faqat quyidagilar bajarilganda tayyor hisoblanadi:
- Bot restartdan keyin ma’lumotlarni yo‘qotmaydi.
- Har bir menyu va callback xatosiz ishlaydi.
- Admin ruxsatlari har bir amal oldidan tekshiriladi.
- Majburiy obuna barcha foydalanuvchilarga tatbiq qilinadi.
- Kino kodi bitta kontentning barcha qismlari va variantlarini topadi.
- Telegram manba videosi `copy_message` orqali yuboriladi.
- Premium/VIP muddati va chek holatlari to‘g‘ri ishlaydi.
- WebApp, Web Panel va qo‘shimcha funksiyalar alohida sinovdan o‘tadi.
- Hech bir bosqich sinovdan o‘tmagan bo‘lsa, u bajarildi deb e’lon qilinmaydi.

## Hozirgi kod bazasi haqida

Dastlabki kod Aiogram 3 va SQLite asosida bo‘lib, ushbu arxitekturaning faqat bir qismini qamrab oladi. PostgreSQL, Telegram manba posti bo‘yicha `chat_id/message_id`, to‘liq variantlar, to‘liq admin huquqlari, WebApp va Web Panel hali ishlab chiqilishi va sinovdan o‘tkazilishi kerak. README'dagi ushbu talabnoma bajarilgan funksiyalar ro‘yxati emas, balki yakuniy maqsad va qabul mezonlaridir.
