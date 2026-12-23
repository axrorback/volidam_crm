from __future__ import annotations

from .models import DeliveryProof


def customer_notes(customer_id, *, exclude_order=None, limit: int = 3) -> list[dict]:
    """What couriers wrote about this customer on earlier deliveries, newest first. Never shown to the customer."""
    proofs = DeliveryProof.objects.filter(order__customer_id=customer_id).exclude(courier_note="").select_related("order", "courier")
    if exclude_order:
        proofs = proofs.exclude(order_id=exclude_order)
    return [
        {
            "id": str(p.id), "text": p.courier_note, "courier_name": p.courier.full_name, "order_id": str(p.order_id),
            "order_number": p.order.order_number, "created_at": p.created_at,
        }
        for p in proofs[:limit]
    ]
