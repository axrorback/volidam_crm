from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from .models import OTPChallenge, RegistrationChallenge


@shared_task
def cleanup_expired_challenges() -> int:
    cutoff = timezone.now() - timedelta(days=1)
    deleted, _ = OTPChallenge.objects.filter(expires_at__lt=cutoff).delete()
    deleted2, _ = RegistrationChallenge.objects.filter(expires_at__lt=cutoff).delete()
    return deleted + deleted2
