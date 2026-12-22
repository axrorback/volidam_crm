"""Push providers. FirebasePushProvider uses the official firebase-admin SDK."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from django.conf import settings
from django.utils.module_loading import import_string

logger = logging.getLogger(__name__)


@dataclass
class PushMessage:
    token: str
    title: str
    body: str
    data: dict
    image_url: str | None = None


@dataclass
class PushResult:
    token: str
    success: bool
    error: str = ""
    message_id: str = ""
    invalid_token: bool = False


class BasePushProvider:
    def send_many(self, messages: list[PushMessage]) -> list[PushResult]:  # pragma: no cover - interface
        raise NotImplementedError


class LoggingPushProvider(BasePushProvider):
    """Used when Firebase is not configured. Reports failure honestly: it
    does NOT pretend that a push was delivered."""

    def send_many(self, messages):
        logger.warning("Push provider not configured; %d message(s) not delivered", len(messages))
        return [PushResult(m.token, False, "push_not_configured") for m in messages]


class InMemoryPushProvider(BasePushProvider):
    sent: list[PushMessage] = []
    invalid_tokens: set[str] = set()

    def send_many(self, messages):
        results = []
        for m in messages:
            if m.token in self.invalid_tokens:
                results.append(PushResult(m.token, False, "UNREGISTERED", invalid_token=True))
            else:
                InMemoryPushProvider.sent.append(m)
                results.append(PushResult(m.token, True, message_id=f"mem-{len(self.sent)}"))
        return results


class FirebasePushProvider(BasePushProvider):
    _app = None

    @classmethod
    def _get_app(cls):
        if cls._app is None:
            import firebase_admin
            from firebase_admin import credentials

            cred = credentials.Certificate(settings.FIREBASE_CREDENTIALS_FILE)
            cls._app = firebase_admin.initialize_app(cred, name="volidam")
        return cls._app

    def send_many(self, messages):
        from firebase_admin import exceptions as fb_exc
        from firebase_admin import messaging

        results: list[PushResult] = []
        for i in range(0, len(messages), 500):  # FCM batch limit
            chunk = messages[i : i + 500]
            fcm_messages = [
                messaging.Message(
                    token=m.token,
                    notification=messaging.Notification(title=m.title, body=m.body, image=m.image_url),
                    data={k: str(v) for k, v in m.data.items()},
                    android=messaging.AndroidConfig(priority="high"),
                    apns=messaging.APNSConfig(payload=messaging.APNSPayload(aps=messaging.Aps(sound="default"))),
                )
                for m in chunk
            ]
            try:
                response = messaging.send_each(fcm_messages, app=self._get_app())
            except fb_exc.FirebaseError as exc:
                results.extend(PushResult(m.token, False, str(exc)[:200]) for m in chunk)
                continue
            for m, r in zip(chunk, response.responses, strict=False):
                if r.success:
                    results.append(PushResult(m.token, True, message_id=r.message_id))
                else:
                    invalid = isinstance(r.exception, (messaging.UnregisteredError, messaging.SenderIdMismatchError)) or (
                        isinstance(r.exception, fb_exc.InvalidArgumentError)
                    )
                    results.append(PushResult(m.token, False, type(r.exception).__name__, invalid_token=invalid))
        return results


def get_push_provider() -> BasePushProvider:
    return import_string(settings.PUSH_BACKEND)()
