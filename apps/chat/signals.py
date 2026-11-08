from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver
from apps.bookings.models import Booking
from apps.accounts.models import User
from .models import Session, DeviceAccess
from .control import control, ChatError
from .services import LIVE, now


def end_session(session_id):
    try:
        control(f"/sessions/{session_id}", "DELETE")
    except ChatError as error:
        if error.status_code != 404:
            return  # Durable end_pending marker is retried by chat_maintenance.
    Session.objects.filter(pk=session_id).update(end_pending=False)


def invalidate(query):
    ids = list(query.filter(ended_at=None).values_list("pk", flat=True))
    query.filter(pk__in=ids).update(ended_at=now(), end_pending=True)
    for session_id in ids:
        transaction.on_commit(lambda value=session_id: end_session(value))


@receiver(post_save, sender=Booking)
def booking_changed(sender, instance, **kwargs):
    if instance.status not in LIVE:
        invalidate(Session.objects.filter(conversation__booking=instance))


@receiver(post_save, sender=User)
def user_changed(sender, instance, **kwargs):
    if not instance.is_active:
        DeviceAccess.objects.filter(enrollment__user=instance).delete()
        invalidate(Session.objects.filter(conversation__enrollment__user=instance))
