# Volidam arxitekturasi

Django asosiy backend bo'lib qoladi. Botlar, Mini App va admin panel uning mijozlari: ularda biznes mantiq ham, bazaga ulanish ham yo'q.

```mermaid
flowchart LR
  TG((Telegram)) --- CB[customer-bot] & KB[courier-bot]
  U[Mini App] & A[Admin panel] --> CADDY[caddy: TLS, routing]
  CB & KB -->|ichki tarmoq| API
  CADDY --> API[backend: Django, DRF, Channels]
  API --> PG[(PostgreSQL + PostGIS)]
  API --> R[(Redis)]
  W[celery-worker] --> PG & R
  W -->|bildirishnomalar| TG
  BEAT[celery-beat] --> R
  API -->|adapter| CLICK[Tayyor Click API]
  CLICK --> K[(Tashqi Kafka<br/>payment.click)]
  K -->|Tailscale| PC[payment-consumer]
  PC --> PG
```

## Servislar (`docker-compose.yml`)

| Servis | Vazifasi |
|---|---|
| `backend` | REST API va WebSocket. Holatsiz, nusxasini ko'paytirsa bo'ladi |
| `celery-worker` | Kuryer qidirish, bildirishnomalar, muddati o'tgan buyurtmalar |
| `celery-beat` | Davriy vazifalar. Faqat bitta nusxa |
| `payment-consumer` | Faqat `payment.click` topic'ini o'qiydi |
| `customer-bot`, `courier-bot` | aiogram botlari. Har biridan bitta nusxa |
| `frontend`, `admin` | Statik SPA fayllar |
| `caddy` | TLS sertifikatlar, domenlar, xavfsizlik sarlavhalari. Serverda nginx bo'lsa, TLS nginx'da qoladi (`docker-compose.nginx.yml`) |
| `postgres`, `redis` | Doimiy volume bilan |
| `migrate` | Har `up` da migratsiyalarni bajarib, to'xtaydi |

Kafka bu yerda yo'q. U sizning shaxsiy brokeringiz va serverdagi Tailscale orqali ulaniladi.

## Asosiy qarorlar

**Click adapter ortida.** `integrations/click_api/base.py` dagi `ClickPaymentGateway` interfeysini `HttpClickGateway` bajaradi: u sizning tayyor API'ngizdan to'lov havolasini oladi. Buyurtma UUID'si `external_service_id` bo'lib ketadi va eventda `order_account` bo'lib qaytadi. Sinov to'lovi o'tmaguncha Click `.env` da o'chiq turadi.

**To'lovni faqat Kafka tasdiqlaydi.** Redirect yoki Mini App buyurtmani to'langan qila olmaydi. Event va buyurtma bitta tranzaksiyada saqlanadi, offset shundan keyin tasdiqlanadi. Takroriy event ikkinchi marta ta'sir qilmaydi, buzuq event `DeadLetterEvent` ga tushadi va navbatni to'smaydi. Batafsil: [docs/payment-integration.md](docs/payment-integration.md).

**Botlar API mijozi.** Bot har so'rovga `X-Bot-Secret` va `X-Telegram-User` qo'shadi, backend esa bog'langan foydalanuvchining odatdagi ruxsatlarini qo'llaydi. Caddy bu sarlavhalarni tashqi so'rovlardan olib tashlaydi.

**Kuryerni faqat admin yaratadi.** Kuryer boti faqat admin qo'shgan raqamni qabul qiladi. Kuryer telefoni mijozga faqat buyurtma uning qo'lida paytida ko'rinadi.

**Outbox.** Muhim o'zgarish va uning eventi bitta tranzaksiyada yoziladi, bildirishnoma keyin ketadi. Volidamning o'z eventlari hozir ilova ichida ishlanadi; `KAFKA_ENABLED=true` ularni ham Kafka'ga o'tkazadi.

**Kuryer ilovasi va boti bir xil ishlaydi.** Ikkalasi bitta API'dan foydalanadi. Ilovaga xabar WebSocket (`/ws/courier/`) orqali, botga Telegram orqali keladi va ikkalasi ham bazadagi bitta yozuvdan chiqadi. Ulanish uzilsa, ilova qayta ulanib holatni HTTP orqali yangilaydi. Ilova yopiq paytda joylashuvni faqat botdagi jonli joylashuv beradi.

**Hozircha Go servis yo'q.** Kuryer taqsimlash va joylashuv Django ichida ishlaydi (`apps/dispatch`, `apps/tracking`). Rejadagi 8-bosqichda, yuklama o'lchangach, shu ikki modul ajratiladi.

## Kod tuzilishi

```
backend/integrations/   tashqi tizimlar: click_api, kafka
backend/apps/<modul>/   models, services (biznes mantiq), selectors, serializers, views, tasks
bots/volidam_bots/      core (umumiy), customer, courier
frontend/src/           api, lib, components, pages
admin/src/              lib, components, pages
```

| Modul | Mazmuni |
|---|---|
| `accounts`, `authentication`, `telegram_accounts` | Rollar, OTP, JWT, Telegram bog'lash va xabarlar |
| `catalog`, `inventory`, `cart`, `addresses` | Mahsulot, ombor, savat, manzillar |
| `orders`, `payments` | Buyurtma holatlari, naqd va Click to'lovlari |
| `dispatch`, `couriers`, `delivery`, `tracking` | Taklif, smena, isbot, jonli joylashuv |
| `notifications`, `support`, `ratings`, `advertisements` | Xabarlar, yordam chati, baholar, bannerlar |
| `events`, `audit`, `analytics`, `adminpanel` | Outbox, audit jurnali, hisobotlar, admin API |

## Buyurtma holatlari

```mermaid
stateDiagram-v2
  [*] --> PENDING_PAYMENT: Click
  [*] --> CONFIRMED: naqd
  PENDING_PAYMENT --> CONFIRMED: payment.click
  PENDING_PAYMENT --> CANCELLED: muddat tugadi
  CONFIRMED --> READY_FOR_DISPATCH: PREPARING orqali yoki avtomatik
  READY_FOR_DISPATCH --> ACCEPTED: kuryer qabul qildi
  ACCEPTED --> PICKED_UP
  PICKED_UP --> ON_THE_WAY
  ON_THE_WAY --> DELIVERED
  ON_THE_WAY --> FAILED_DELIVERY
```

Narx, chegirma, yetkazish haqi va zaxira har doim serverda hisoblanadi. Buyurtma `Idempotency-Key` bilan yuboriladi, shuning uchun qayta bosish ikkinchi buyurtma yaratmaydi.
