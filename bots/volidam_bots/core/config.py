from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class BotConfig:
    token: str = field(repr=False)
    api_secret: str = field(repr=False)
    api_url: str
    redis_url: str = field(repr=False)
    mini_app_url: str = ""

    @classmethod
    def from_env(cls) -> BotConfig:
        missing = [name for name in ("BOT_TOKEN", "API_SECRET", "API_URL", "REDIS_URL") if not os.environ.get(name)]
        if missing:
            raise SystemExit(f"Missing environment variables: {', '.join(missing)}")
        return cls(
            token=os.environ["BOT_TOKEN"], api_secret=os.environ["API_SECRET"], api_url=os.environ["API_URL"].rstrip("/"),
            redis_url=os.environ["REDIS_URL"], mini_app_url=os.environ.get("MINI_APP_URL", "").rstrip("/"),
        )
