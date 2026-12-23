from __future__ import annotations

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.common import realtime
from apps.common.exceptions import Conflict, Forbidden, NotFound, ServiceError

from .models import Conversation, Message

MAX_OPEN_PER_USER = 5


def is_staff(user) -> bool:
    return user.role in Role.staff_roles()


def get_conversation_for(user, conversation_id) -> Conversation:
    qs = Conversation.objects.select_related("requester", "assigned_operator", "order")
    conv = qs.filter(pk=conversation_id).first()
    if conv is None or (not is_staff(user) and conv.requester_id != user.pk):
        raise NotFound("Conversation not found.")
    return conv


def message_payload(m: Message) -> dict:
    return {
        "id": m.id, "conversation_id": str(m.conversation_id), "sender_id": str(m.sender_id) if m.sender_id else None,
        "sender_role": m.sender_role, "sender_name": m.sender.full_name if m.sender_id else "Volidam",
        "kind": m.kind, "body": m.body, "has_attachment": bool(m.attachment), "client_id": m.client_id,
        "created_at": m.created_at.isoformat(),
    }


def conversation_summary(c: Conversation) -> dict:
    return {
        "id": str(c.id), "subject": c.subject, "topic": c.topic, "status": c.status,
        "requester": {"id": str(c.requester_id), "full_name": c.requester.full_name, "phone": c.requester.phone, "role": c.requester_role},
        "assigned_operator": {"id": str(c.assigned_operator_id), "full_name": c.assigned_operator.full_name} if c.assigned_operator_id else None,
        "order_id": str(c.order_id) if c.order_id else None,
        "order_number": c.order.order_number if c.order_id else None,
        "last_message_at": c.last_message_at.isoformat() if c.last_message_at else None,
        "last_message_preview": c.last_message_preview, "operator_unread": c.operator_unread,
        "requester_unread": c.requester_unread, "created_at": c.created_at.isoformat(),
    }


def _broadcast(conv: Conversation, event: str, payload: dict) -> None:
    realtime.send_on_commit(realtime.support_group(conv.id), event, payload)
    conv.refresh_from_db()
    realtime.send_on_commit(realtime.SUPPORT_OPERATORS_GROUP, "support.conversation", conversation_summary(conv))


def start_conversation(user, *, subject: str, body: str, topic: str = "OTHER", order_id=None) -> Conversation:
    if user.role not in (Role.CUSTOMER, Role.COURIER):
        raise Forbidden("Only customers and couriers can open support chats.")
    order = None
    if order_id:
        from apps.orders.models import Order

        owner = {"customer": user} if user.role == Role.CUSTOMER else {"courier": user}
        order = Order.objects.filter(pk=order_id, **owner).first()
        if order is None:
            raise NotFound("Order not found.")
    if Conversation.objects.filter(requester=user, status__in=[Conversation.Status.OPEN, Conversation.Status.ASSIGNED]).count() >= MAX_OPEN_PER_USER:
        raise ServiceError("You have too many open support chats.", "TOO_MANY_OPEN_CHATS")
    with transaction.atomic():
        conv = Conversation.objects.create(requester=user, requester_role=user.role, subject=subject[:200], topic=topic, order=order)
        post_message(conv, user, body=body)
    return conv


def post_message(conv: Conversation, sender: User, *, body: str = "", attachment=None, client_id: str = "") -> Message:
    body = (body or "").strip()
    if not body and attachment is None:
        raise ServiceError("Message is empty.", "EMPTY_MESSAGE")
    staff = is_staff(sender)
    if not staff and conv.requester_id != sender.pk:
        raise NotFound("Conversation not found.")
    if conv.status == Conversation.Status.CLOSED:
        raise Conflict("This conversation is closed.", "CONVERSATION_CLOSED")
    with transaction.atomic():
        conv = Conversation.objects.select_for_update().get(pk=conv.pk)
        if client_id:
            existing = Message.objects.filter(conversation=conv, sender=sender, client_id=client_id[:64]).first()
            if existing:
                return existing
        try:
            with transaction.atomic():
                msg = Message.objects.create(
                    conversation=conv, sender=sender, sender_role=sender.role, body=body[:4000],
                    kind=Message.Kind.IMAGE if attachment else Message.Kind.TEXT, attachment=attachment, client_id=client_id[:64],
                )
        except IntegrityError:
            return Message.objects.get(conversation=conv, sender=sender, client_id=client_id[:64])
        now = timezone.now()
        conv.last_message_at = now
        conv.last_message_preview = (body or "[rasm]")[:200]
        fields = ["last_message_at", "last_message_preview", "updated_at"]
        if staff:
            conv.requester_unread = F("requester_unread") + 1
            fields.append("requester_unread")
            if conv.first_response_at is None:
                conv.first_response_at = now
                fields.append("first_response_at")
            if conv.assigned_operator_id is None:
                conv.assigned_operator = sender
                conv.status = Conversation.Status.ASSIGNED
                fields += ["assigned_operator", "status"]
        else:
            conv.operator_unread = F("operator_unread") + 1
            fields.append("operator_unread")
            if conv.status == Conversation.Status.RESOLVED:
                conv.status = Conversation.Status.ASSIGNED if conv.assigned_operator_id else Conversation.Status.OPEN
                conv.resolved_at = None
                fields += ["status", "resolved_at"]
        conv.save(update_fields=fields)
        _broadcast(conv, "support.message", message_payload(msg))
        if staff:
            from apps.notifications.services import notify_user

            notify_user(
                conv.requester_id, "Qo'llab-quvvatlash xizmati", (body or "Rasm yuborildi")[:200], type_="support.reply",
                data={"conversation_id": str(conv.id), "deep_link": f"volidam://support/{conv.id}"},
            )
    return msg


def system_message(conv: Conversation, text: str) -> Message:
    msg = Message.objects.create(conversation=conv, sender=None, sender_role="SYSTEM", kind=Message.Kind.SYSTEM, body=text)
    _broadcast(conv, "support.message", message_payload(msg))
    return msg


def assign(conv_id, operator: User, target_operator: User | None = None) -> Conversation:
    target = target_operator or operator
    if not is_staff(operator) or not is_staff(target):
        raise Forbidden()
    with transaction.atomic():
        conv = Conversation.objects.select_for_update().get(pk=conv_id)
        if conv.status == Conversation.Status.CLOSED:
            raise Conflict("Conversation is closed.", "CONVERSATION_CLOSED")
        if conv.assigned_operator_id == target.pk:
            return conv
        if target_operator is None and conv.assigned_operator_id and operator.role == Role.OPERATOR:
            raise Conflict("Another operator is already handling this chat.", "ALREADY_ASSIGNED")
        conv.assigned_operator = target
        conv.status = Conversation.Status.ASSIGNED
        conv.save(update_fields=["assigned_operator", "status", "updated_at"])
        system_message(conv, f"{target.full_name or 'Operator'} suhbatga qo'shildi")
    return conv


def set_status(conv_id, operator: User, new_status: str) -> Conversation:
    if new_status not in (Conversation.Status.RESOLVED, Conversation.Status.CLOSED, Conversation.Status.OPEN):
        raise ServiceError("Invalid status.", "INVALID_STATUS")
    with transaction.atomic():
        conv = Conversation.objects.select_for_update().get(pk=conv_id)
        conv.status = new_status
        conv.resolved_at = timezone.now() if new_status in (Conversation.Status.RESOLVED, Conversation.Status.CLOSED) else None
        if new_status == Conversation.Status.OPEN:
            conv.assigned_operator = None
        conv.save(update_fields=["status", "resolved_at", "assigned_operator", "updated_at"])
        label = {"RESOLVED": "Suhbat hal qilindi deb belgilandi", "CLOSED": "Suhbat yopildi", "OPEN": "Suhbat navbatga qaytarildi"}[new_status]
        system_message(conv, label)
    return conv


def mark_read(conv: Conversation, user: User) -> None:
    if is_staff(user):
        Conversation.objects.filter(pk=conv.pk).update(operator_unread=0)
    else:
        Conversation.objects.filter(pk=conv.pk).update(requester_unread=0)
    realtime.send_on_commit(realtime.support_group(conv.id), "support.read", {"conversation_id": str(conv.id), "reader_role": "OPERATOR" if is_staff(user) else "REQUESTER"})


def rate(conv: Conversation, user: User, rating: int) -> Conversation:
    if conv.requester_id != user.pk:
        raise NotFound("Conversation not found.")
    if conv.status not in (Conversation.Status.RESOLVED, Conversation.Status.CLOSED):
        raise Conflict("You can rate a chat after it is resolved.", "NOT_RESOLVED")
    conv.rating = rating
    conv.save(update_fields=["rating", "updated_at"])
    return conv
