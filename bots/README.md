# Volidam bots

Two aiogram 3 processes that share one package. They hold no business logic and
no database access: every action goes to the Django API as the linked user.

```bash
uv sync
BOT_TOKEN=... API_SECRET=... API_URL=http://localhost:8000/api/v1 REDIS_URL=redis://localhost:6379/1 \
  uv run python -m volidam_bots.customer      # or volidam_bots.courier
uv run pytest && uv run ruff check .
```

| Variable | Meaning |
|---|---|
| `BOT_TOKEN` | Token of this bot from @BotFather |
| `API_SECRET` | `CUSTOMER_BOT_API_SECRET` or `COURIER_BOT_API_SECRET` of the backend |
| `API_URL` | Backend base URL, ending in `/api/v1` |
| `REDIS_URL` | Conversation state and live locations |
| `MINI_APP_URL` | HTTPS address of the bot's Mini App (`/` for customers, `/courier/` for couriers) |
