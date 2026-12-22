# Volidam Mini App

React + TypeScript + Vite. Opened from the customer bot; signs in with Telegram's `initData`.

```bash
npm ci
npm run dev        # http://localhost:5174, proxies /api and /media to http://localhost:8000
npm run typecheck && npm run lint && npm test && npm run build
```

| Path | Contents |
|---|---|
| `src/api` | HTTP client with silent re-login, TanStack Query hooks, API types |
| `src/lib` | Telegram bridge, formats, order steps, error texts |
| `src/components` | Shared UI |
| `src/pages` | One file per screen |
| `src/test/server.tsx` | In-memory backend used by the tests |

Rules that must stay true: an order is shown as paid only when the server says so, checkout always sends an
`Idempotency-Key`, and tokens are kept in memory only.
