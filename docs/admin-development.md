# Admin dashboard development

`admin/` — React 19 + Vite + TypeScript, Tailwind CSS 4, TanStack Query, Zustand, React Router 7, Recharts, react-leaflet (OpenStreetMap tiles). UI language: Uzbek (Latin).

```bash
cd admin
npm ci
# optional .env.local: VITE_API_URL (default /api/v1), VITE_WS_URL (default same origin /ws)
npm run dev                    # http://localhost:5173 (proxies /api and /ws to :8000)
npm run build                  # type-check + production bundle in dist/
npm test                       # vitest
npm run lint                   # oxlint
```

In production the SPA is built into the Caddy image and served at `https://<ADMIN_DOMAIN>`, with `/api` and `/ws` proxied to the backend (same origin, so no CORS needed for the dashboard).

## Roles and navigation

| Section | ADMIN / SUPERADMIN | OPERATOR |
|---|---|---|
| Dashboard (KPIs, alerts), Live map | ✓ | — |
| Orders (list, detail, assign, status, cancel) | ✓ | read |
| Support (operator console) | ✓ | ✓ |
| Customers | ✓ | read |
| Couriers, Products, Inventory, Payments, Delivery proofs, Marketing, Analytics, Audit, Settings | ✓ | — |
| Staff management | ADMIN creates operators; SUPERADMIN also manages admins | — |

The backend enforces all of this; the UI only hides what the user cannot use.

## Support operator console

`/support`: queue (filters: mine / unassigned / all, status, search) updated live from `/ws/support/operator/`; conversation view with live messages, typing indicator, read receipts, image attachments; actions assign-to-me, transfer, resolve/close; requester context sidebar (profile, recent orders, linked order). Browser notifications for new messages when permitted.

## Code layout

```
src/
  lib/api.ts        axios instance, envelope unwrap, single-flight refresh, ApiError
  lib/ws.ts         WebSocket hook (reconnect with backoff, 4401 → refresh)
  lib/auth.ts       zustand auth store (access in memory, refresh in sessionStorage)
  lib/query.ts, format.ts
  components/       Layout (role-based nav), ui.tsx kit, DateRange, ProofMap, ProofPhoto, ReviewButtons
  pages/            one file per screen, lazy-loaded
  types.ts          API types
  test/             vitest + Testing Library
```
