# Volidam backend

Django 6 · Django REST Framework · Channels · Celery · PostgreSQL/PostGIS · Redis · Kafka (outbox) · Python 3.14 managed with [uv](https://docs.astral.sh/uv/).

## Local development

Prerequisites: Python 3.14 + uv, PostgreSQL with PostGIS, Redis, GDAL/GEOS/PROJ system libraries (`apt install gdal-bin libgdal-dev` / `brew install gdal`).

```bash
cd backend
uv sync                                   # creates .venv from uv.lock
createdb volidam && psql volidam -c "CREATE EXTENSION postgis;"
# optional backend/.env (read automatically) — defaults:
#   DATABASE_URL=postgis://volidam:volidam@localhost:5432/volidam
#   REDIS_URL=redis://localhost:6379/0
#   KAFKA_ENABLED=false  (outbox events handled in-process)
#   SMS_BACKEND=ConsoleSMSProvider (logs that an SMS was sent, never the code)
#   PUSH_BACKEND=LoggingPushProvider (reports pushes as NOT delivered)
uv run python manage.py migrate
uv run python manage.py create_staff --phone +998900000000 --name "Dev Admin" --role SUPERADMIN
uv run python manage.py seed_demo          # optional demo catalogue, admin and courier
uv run python manage.py runserver          # HTTP + WebSocket (Daphne via channels[daphne])
uv run celery -A config worker -l INFO     # separate terminal
uv run celery -A config beat -l INFO       # separate terminal
```

For OTP during development set `OTP_TEST_NUMBERS=+998900000001:123456` in `backend/.env`.

API docs: http://localhost:8000/api/docs/ · Django admin: http://localhost:8000/django-admin/

## Tests and lint

```bash
uv run pytest -n auto    # needs PostgreSQL+PostGIS; uses in-memory channel layer and cache
uv run ruff check .
```

## Layout

```
config/            settings (base/dev/prod/test), urls, asgi, celery
integrations/      click_api (payment adapter), kafka (config, payment.click schema, consumer loop)
apps/<name>/       models, services (business logic), selectors, serializers, views, urls, tasks
apps/events/       outbox, relay, consumer registry, run_kafka_consumer command
apps/tracking/     WebSocket consumers and routing
tests/             pytest suite (auth, catalog/cart, orders, payments, Telegram, dispatch, delivery, notifications/events, support, admin, websockets)
tools/             doc generators
```

Settings are 12-factor: everything comes from environment variables, listed in the root `.env.example`. Production uses `config.settings.prod` (set in the Docker image).

More: [../docs](../docs) — architecture, API reference, authentication, payments, dispatch, delivery verification, events, WebSockets, deployment, security.
