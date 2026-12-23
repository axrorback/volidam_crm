# Volidam admin panel

React + Vite + TypeScript dashboard for administrators **and support operators**.

- Administrators (ADMIN / SUPERADMIN) see every section.
- Operators (OPERATOR) see only *Qo'llab-quvvatlash* (live support chat), *Buyurtmalar* (read-only) and *Mijozlar* (read-only).

```bash
npm install
npm run dev        # http://localhost:5173, proxies /api, /ws, /media to http://localhost:8000
npm run typecheck
npm test
npm run build
```

Environment variables (optional, `.env.local`):

| Name | Default | Purpose |
| --- | --- | --- |
| `VITE_API_URL` | `/api/v1` | REST base URL |
| `VITE_WS_URL` | same origin | WebSocket origin, e.g. `wss://api.example.uz` |

Auth: staff log in with phone + password (`POST /api/v1/auth/staff/login/`). The access token is kept in
memory, the refresh token in `sessionStorage`; a single shared refresh request handles concurrent 401s.

See `../docs/admin-development.md` for structure and conventions.
