"""HTTP client for the Volidam backend."""

from __future__ import annotations

from typing import Any

import httpx


class ApiError(Exception):
    def __init__(self, code: str, status: int = 0, details: Any = None):
        self.code, self.status, self.details = code, status, details
        super().__init__(f"{status} {code}")


class VolidamApi:
    """One connection pool per bot process."""

    def __init__(self, base_url: str, secret: str, transport: httpx.AsyncBaseTransport | None = None):
        self._http = httpx.AsyncClient(
            base_url=base_url, headers={"X-Bot-Secret": secret, "X-Forwarded-Proto": "https"}, timeout=15, transport=transport,
        )

    def for_user(self, telegram_id: int) -> UserApi:
        return UserApi(self, telegram_id)

    async def close(self) -> None:
        await self._http.aclose()

    async def request(self, method: str, path: str, telegram_id: int, **kwargs) -> Any:
        try:
            resp = await self._http.request(method, path, headers={"X-Telegram-User": str(telegram_id)}, **kwargs)
            body = resp.json() if resp.content else {}
        except (httpx.HTTPError, ValueError) as exc:
            raise ApiError("NETWORK_ERROR") from exc
        if resp.is_success:
            return body.get("data")
        error = body.get("error", {}) if isinstance(body, dict) else {}
        raise ApiError(error.get("code", "HTTP_ERROR"), resp.status_code, error.get("details"))


class UserApi:
    """The API as seen by one Telegram user."""

    def __init__(self, api: VolidamApi, telegram_id: int):
        self._api, self.telegram_id = api, telegram_id

    async def get(self, path: str, **params) -> Any:
        return await self._api.request("GET", path, self.telegram_id, params=params)

    async def post(self, path: str, json: dict | None = None) -> Any:
        return await self._api.request("POST", path, self.telegram_id, json=json or {})

    async def upload(self, path: str, data: dict, files: dict) -> Any:
        return await self._api.request("POST", path, self.telegram_id, data=data, files=files)
