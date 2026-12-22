from celery import shared_task

from .services import execute_click_refund


@shared_task(bind=True, max_retries=5, default_retry_delay=60)
def process_click_refund(self, payment_id: str):
    try:
        execute_click_refund(payment_id)
    except Exception as exc:  # network errors: retry with backoff
        raise self.retry(exc=exc, countdown=min(3600, 60 * 2 ** self.request.retries)) from exc
