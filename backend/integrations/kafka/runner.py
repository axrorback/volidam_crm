"""At-least-once consumer loop.

Guarantees:
* the offset is committed only after ``handle`` returned, i.e. after the DB commit;
* a permanently bad message goes to ``dead_letter`` and does not block the topic;
* when the database is down nothing is committed: the process exits after a few
  attempts and the restarted container reads the same message again.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from django.db import InterfaceError, OperationalError, close_old_connections

logger = logging.getLogger(__name__)

# Touched on every loop. The container health check restarts a consumer whose file is old.
HEARTBEAT = Path("/tmp/consumer.alive")

TRANSIENT_ERRORS = (OperationalError, InterfaceError, ConnectionError, TimeoutError)


class PermanentError(Exception):
    """Raise from a handler to dead-letter the message without retrying."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


class Message(Protocol):
    def value(self) -> bytes | None: ...
    def topic(self) -> str: ...
    def partition(self) -> int: ...
    def offset(self) -> int: ...
    def error(self): ...


def coordinates(msg: Message) -> dict:
    return {"topic": msg.topic(), "partition": msg.partition(), "offset": msg.offset()}


class ConsumerRunner:
    def __init__(
        self, consumer, *, handle: Callable[[Message], None], dead_letter: Callable[[Message, str, str], None],
        max_attempts: int = 5, sleep: Callable[[float], None] = time.sleep,
        refresh_connections: Callable[[], None] = close_old_connections,
    ):
        self.consumer = consumer
        self.handle = handle
        self.dead_letter = dead_letter
        self.max_attempts = max_attempts
        self.sleep = sleep
        self.refresh_connections = refresh_connections
        self.running = True

    def stop(self, *_) -> None:
        self.running = False

    def run(self, poll_timeout: float = 1.0) -> None:
        try:
            while self.running:
                HEARTBEAT.touch()
                self.poll_once(poll_timeout)
        finally:
            self.consumer.close()

    def poll_once(self, timeout: float = 1.0) -> bool:
        msg = self.consumer.poll(timeout)
        if msg is None:
            return False
        if msg.error():
            logger.error("Kafka error: %s", msg.error())
            return False
        self.process(msg)
        # Synchronous: if this fails the message is redelivered, and handlers are idempotent.
        self.consumer.commit(message=msg, asynchronous=False)
        return True

    def process(self, msg: Message) -> None:
        where = coordinates(msg)
        for attempt in range(1, self.max_attempts + 1):
            self.refresh_connections()  # a dropped DB connection must not fail every attempt
            try:
                self.handle(msg)
                return
            except PermanentError as exc:
                logger.error("Message rejected: %s", exc, extra={**where, "reason": exc.code})
                self.dead_letter(msg, exc.code, str(exc))
                return
            except Exception as exc:
                last = attempt == self.max_attempts
                logger.warning("Message handling failed", extra={**where, "attempt": attempt}, exc_info=last)
                if not last:
                    self.sleep(min(2 ** (attempt - 1), 30))
                elif isinstance(exc, TRANSIENT_ERRORS):
                    raise  # infrastructure problem: keep the message, restart the process
                else:
                    self.dead_letter(msg, "HANDLER_ERROR", repr(exc))
