"""List or replay payment events that ended up in the dead-letter table.

    python manage.py replay_payment_events            # list unresolved
    python manage.py replay_payment_events --id 12    # process one again
"""

from django.core.management.base import BaseCommand, CommandError

from apps.events.models import DeadLetterEvent
from apps.payments.click_events import CONSUMER, replay
from integrations.kafka.runner import PermanentError


class Command(BaseCommand):
    help = "List or replay dead-lettered payment.click events."

    def add_arguments(self, parser):
        parser.add_argument("--id", type=int)

    def handle(self, *args, **opts):
        unresolved = DeadLetterEvent.objects.filter(consumer=CONSUMER, resolved_at__isnull=True).order_by("id")
        if opts["id"] is None:
            for record in unresolved:
                self.stdout.write(f"{record.pk}\t{record.created_at:%Y-%m-%d %H:%M}\t{record.error}")
            return
        record = unresolved.filter(pk=opts["id"]).first()
        if record is None:
            raise CommandError("No unresolved payment event with this id.")
        try:
            outcome = replay(record)
        except PermanentError as exc:
            raise CommandError(f"{exc.code}: {exc}") from exc
        self.stdout.write(self.style.SUCCESS(f"Processed: {outcome}"))
