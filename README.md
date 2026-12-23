# Volidam

Suv buyurtma qilish va yetkazib berish platformasi: ikkita Telegram bot, mijoz va kuryer uchun Mini App hamda admin panel.

| Papka | Nima bor |
|---|---|
| [`backend/`](backend) | Django API, Celery, WebSocket, to'lov consumer'i |
| [`bots/`](bots) | Mijoz va kuryer botlari (aiogram) |
| [`frontend/`](frontend) | Mijoz va kuryer Mini App'lari (React, TypeScript) |
| [`admin/`](admin) | Admin va operator paneli (React, TypeScript) |
| [`e2e/`](e2e) | Konteynerlar ustidan to'liq oqim testi |
| [`docs/`](docs) | Texnik hujjatlar (inglizcha) |

- Tuzilish va qarorlar: [ARCHITECTURE.md](ARCHITECTURE.md)
- Nima tayyor, nima qoldi: [PROJECT_STATUS.md](PROJECT_STATUS.md)

## Serverda ishga tushirish

```bash
scripts/make_env.sh      # .env yaratadi va maxfiy kalitlarni o'zi hosil qiladi
nano .env                # skript ko'rsatgan qatorlarni to'ldiring
docker compose build
docker compose run --rm payment-consumer python manage.py check_kafka
docker compose up -d
docker compose exec backend python manage.py create_staff --phone +998XXXXXXXXX --name "Ism Familiya" --role SUPERADMIN
```

Batafsil: [docs/deployment.md](docs/deployment.md). Kafka Compose ichida yo'q, unga serverdagi Tailscale orqali ulaniladi.

## Lokal ishlash

```bash
cd backend  && uv sync && uv run python manage.py migrate && uv run python manage.py seed_demo && uv run python manage.py runserver
cd frontend && npm ci && npm run dev      # http://localhost:5174
cd admin    && npm ci && npm run dev      # http://localhost:5173
```

Mini App faqat Telegram ichida ishlaydi, chunki kirish Telegram imzolagan ma'lumot bilan bo'ladi. Botlar uchun [bots/README.md](bots/README.md) ga qarang.

## Testlar

```bash
cd backend  && uv run pytest -n auto
cd bots     && uv run pytest
cd frontend && npm test
cd admin    && npm test
e2e/run.sh                                 # konteynerlarni yig'adi, ikki buyurtmani oxirigacha olib boradi
```
