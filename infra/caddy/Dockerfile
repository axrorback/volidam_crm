# syntax=docker/dockerfile:1.7
# Builds the admin SPA and bakes it into the Caddy image that fronts the stack.
FROM node:22-alpine AS admin
WORKDIR /admin
COPY admin/package.json admin/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY admin/ ./
RUN npm run build

FROM caddy:2.10-alpine
COPY infra/caddy/Caddyfile /etc/caddy/Caddyfile
COPY --from=admin /admin/dist /srv/admin
