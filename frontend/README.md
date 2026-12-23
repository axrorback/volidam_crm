# Volidam Mini Apps

React + TypeScript + Vite. One build with two apps: the customer's at `/` and the courier's at `/courier/`.
Each is opened from its own bot and signs in with Telegram's `initData`.

```bash
npm ci
npm run dev        # http://localhost:5174 and /courier/, proxies /api, /media and /ws to http://localhost:8000
npm run typecheck && npm run lint && npm test && npm run build
```

| Path | Contents |
|---|---|
| `src/api` | HTTP client with silent re-login, TanStack Query hooks, API types |
| `src/lib` | Telegram bridge, formats, order steps, error texts |
| `src/components` | Shared UI |
| `src/pages` | Customer screens, one file each |
| `src/courier` | Courier app: screens, queries, and the live part (`socket.ts`, `useCourierLive.ts`) |
| `src/test/server.tsx`, `src/courier/fake.tsx` | In-memory backend and WebSocket used by the tests |

Rules that must stay true: an order is shown as paid only when the server says so, checkout always sends an
`Idempotency-Key`, and tokens are kept in memory only. The socket only speeds the courier app up: after every reconnect
it loads the state again over HTTP, and position reports fall back to HTTP.
