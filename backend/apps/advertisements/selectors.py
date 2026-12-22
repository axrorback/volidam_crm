from django.db.models import Q
from django.utils import timezone

from .models import Advertisement

A = Advertisement.Audience


def active_banners_for(user, app: str):
    now = timezone.now()
    qs = Advertisement.objects.filter(is_active=True, starts_at__lte=now, ends_at__gt=now)
    if app == "courier":
        q = Q(audience__in=[A.ALL_COURIERS, A.EVERYONE])
        if user is not None:
            q |= Q(audience=A.SELECTED_COURIERS, selected_users=user)
    else:
        q = Q(audience__in=[A.ALL_CUSTOMERS, A.EVERYONE])
        if user is not None:
            q |= Q(audience=A.SELECTED_CUSTOMERS, selected_users=user)
    return qs.filter(q).distinct()[:10]
