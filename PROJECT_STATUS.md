# Loyiha holati

Yangilangan: 2026-12-23

## Bosqichlar

| # | Bosqich | Holat |
|---|---|---|
| 1 | Poydevor | Tayyor |
| 2 | Akkauntlar va Telegram | Tayyor. Haqiqiy bot tokeni bilan hali sinalmagan |
| 3 | Katalog va buyurtma | Tayyor |
| 4 | Click to'lovi | Consumer, adapter interfeysi va testlar tayyor. API kontrakti kutilmoqda |
| 5 | Mijoz bildirishnomalari | Tayyor |
| 6 | Kuryer ish jarayoni | Tayyor |
| 7 | Admin panel | Tayyor |
| 8 | Go servislar | Boshlanmagan. Taqsimlash va joylashuv hozir Django ichida ishlaydi |
| 9 | Mini App va PWA | Mini App tayyor. PWA boshlanmagan |
| 10 | Production | Compose, backup va integratsion test bor. Serverga o'rnatish, yuklama testi va monitoring qolgan |

## Tayyor

- Eski `axrorback/volidam` dagi backend va admin panel asos qilib olindi. Undagi to'g'ridan-to'g'ri Click integratsiyasi olib tashlandi. React Native ilovalari ko'chirilmadi.
- Click adapter interfeysi, `payment.click` consumer'i, buzuq eventlar jurnali va ularni qayta ishlash buyrug'i.
- Mijoz boti: ro'yxatdan o'tish (OTP), buyurtma holati, bildirishnomalar, baholash.
- Mini App: katalog, qidiruv, savat, xaritadan yoki GPS orqali manzil, naqd va Click, kuryer xaritada, bekor qilish, baholash, oxirgi buyurtmani takrorlash.
- Kuryer boti: smena, taklifni qabul qilish, jonli joylashuv, naqd pulni qayd etish, rasm bilan yetkazish.
- Admin panel: baholar sahifasi, yordam telefoni, rasm majburiyligi sozlamasi.

## Test natijalari

| To'plam | Natija |
|---|---|
| Backend | 156 ta test o'tdi (lokal Kafka broker bilan) |
| Botlar | 24 ta test o'tdi |
| Mini App | 18 ta test o'tdi |
| Admin panel | 11 ta test o'tdi |
| To'liq oqim | Naqd buyurtma yetkazildi va baholandi. Click eventi consumer o'chiq paytda ikki marta yuborildi, yongach bir marta qo'llandi |

Sinalmagan: haqiqiy Telegram, haqiqiy Click, sizning Kafka brokeringiz, Eskiz SMS.

## Sizdan kerak

1. Click API kontrakti: manzil, autentifikatsiya, javob formati.
2. `payment.click` eventidagi `order_id` nimani bildiradi: Click API'ning o'z ID'simi yoki biz yuborgan qiymatmi? Consumer ikkalasini ham taniydi.
3. Kafka SASL yoki TLS talab qilsa, uning parametrlari (`.env` ga yoziladi).
4. Ikkita bot tokeni, uchta domen va Eskiz hisobi (`.env` ga yoziladi).

## Keyingi qadamlar

1. Kontrakt kelgach `HttpClickGateway` yozish va kichik summada haqiqiy to'lovni sinash.
2. Serverga o'rnatish, Tailscale orqali `check_kafka` ni tekshirish.
3. Mini App'ni PWA qilish (9-bosqich).
