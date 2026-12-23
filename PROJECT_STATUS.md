# Loyiha holati

Yangilangan: 2026-12-23

## Bosqichlar

| # | Bosqich | Holat |
|---|---|---|
| 1 | Poydevor | Tayyor |
| 2 | Akkauntlar va Telegram | Tayyor. Haqiqiy bot tokeni bilan hali sinalmagan |
| 3 | Katalog va buyurtma | Tayyor |
| 4 | Click to'lovi | Adapter va consumer tayyor API kontraktiga moslandi. Haqiqiy sinov to'lovi kutilmoqda |
| 5 | Mijoz bildirishnomalari | Tayyor |
| 6 | Kuryer ish jarayoni | Tayyor: bot va web ilova |
| 7 | Admin panel | Tayyor |
| 8 | Go servislar | Boshlanmagan. Taqsimlash va joylashuv hozir Django ichida ishlaydi |
| 9 | Mini App va PWA | Mini App tayyor. PWA boshlanmagan |
| 10 | Production | Compose, backup va integratsion test bor. Serverga o'rnatish, yuklama testi va monitoring qolgan |

## Tayyor

- Eski `axrorback/volidam` dagi backend va admin panel asos qilib olindi. Undagi to'g'ridan-to'g'ri Click integratsiyasi olib tashlandi. React Native ilovalari ko'chirilmadi.
- Click adapter interfeysi, `payment.click` consumer'i, buzuq eventlar jurnali va ularni qayta ishlash buyrug'i.
- Mijoz boti: ro'yxatdan o'tish (OTP), buyurtma holati, bildirishnomalar, baholash.
- Mini App: katalog, qidiruv, savat, xaritadan yoki GPS orqali manzil, naqd va Click, kuryer xaritada, bekor qilish, baholash, oxirgi buyurtmani takrorlash.
- Kuryer boti: smena, taklifni qabul qilish, jonli joylashuv, olingan naqd pulni va mijoz haqida izohni kiritish.
- Kuryer web ilovasi (`/courier/`): smena, taklif va sanoq, xarita, bosqichma-bosqich yetkazish, natijalar, xabarlar. Xabarlar WSS va bot orqali keladi.
- Admin panel: baholar sahifasi, yordam telefoni, «Naqd va qarzlar» sahifasi.
- Qarz va ortiqcha pul: kuryer olgan summa buyurtmadan farq qilsa, farq mijoz hisobiga yoziladi va keyingi naqd buyurtmada ko'rinadi.
- Yetkazishda rasm va joylashuv tekshiruvi standart holatda o'chiq. Ikkalasini Sozlamalarda yoqish mumkin.

## Test natijalari

| To'plam | Natija |
|---|---|
| Backend | 193 ta test o'tdi, 1 tasi (Kafka broker talab qiladigani) lokal ishlamadi |
| Botlar | 43 ta test o'tdi |
| Mini App (mijoz va kuryer) | 40 ta test o'tdi |
| Admin panel | 14 ta test o'tdi |
| To'liq oqim | Naqd buyurtma yetkazildi va baholandi. Click eventi consumer o'chiq paytda ikki marta yuborildi, yongach bir marta qo'llandi |

Sinalmagan: haqiqiy Telegram, haqiqiy Click, sizning Kafka brokeringiz, Eskiz SMS.

## Sizdan kerak

1. Click orqali kichik summada bitta sinov to'lovi. Shundan keyin `CLICK_GATEWAY` yoqiladi.
2. Kafka SASL yoki TLS talab qilsa, uning parametrlari (`.env` ga yoziladi).
3. Ikkita bot tokeni, uchta domen uchun DNS yozuvlari va Eskiz hisobi (`.env` ga yoziladi).

## Keyingi qadamlar

1. Kichik summada haqiqiy Click to'lovini sinash va Click'ni yoqish.
2. Serverga o'rnatish, Tailscale orqali `check_kafka` ni tekshirish.
3. Mini App'ni PWA qilish (9-bosqich).
