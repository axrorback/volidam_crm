from celery import shared_task

from .relay import publish_pending


@shared_task(ignore_result=True)
def publish_outbox() -> int:
    return publish_pending()
