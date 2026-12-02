from datetime import timedelta
import json

from django.conf import settings
from django.db.models import F
from django.utils import timezone
from pywebpush import webpush, WebPushException
from requests import RequestException, Session

from apps.job_listings.models import JobPushDelivery
from .alerts import visible_alerts


def configured():
    return all((settings.WEB_PUSH_PUBLIC_KEY, settings.WEB_PUSH_PRIVATE_KEY, settings.WEB_PUSH_SUBJECT))


class PushSession(Session):
    def request(self, *args, **kwargs):
        kwargs["allow_redirects"] = False
        return super().request(*args, **kwargs)


def dispatch(job_id=None, limit=30):
    if not configured():
        return 0
    queue = JobPushDelivery.objects.filter(next_attempt__lte=timezone.now())
    if job_id is not None:
        queue = queue.filter(alert__job_id=job_id)
    delivered = 0
    with PushSession() as session:
        for row in queue.select_related("device__user__role", "alert__service").order_by("id")[:limit]:
            claimed = JobPushDelivery.objects.filter(pk=row.pk, next_attempt__lte=timezone.now()).update(
                next_attempt=timezone.now() + timedelta(minutes=2), attempts=F("attempts") + 1)
            if not claimed:
                continue
            device = row.device
            if not visible_alerts(device.user).filter(pk=row.alert_id, read=False).exists():
                row.delete()
                continue
            try:
                response = webpush(
                    subscription_info={"endpoint": device.endpoint, "keys": {"p256dh": device.p256dh, "auth": device.auth}},
                    data=json.dumps({"job": row.alert.job_id, "alert": row.alert_id,
                                     **({"worker": row.alert.service.worker_profile_id} if row.alert.service_id else {})}),
                    vapid_private_key=settings.WEB_PUSH_PRIVATE_KEY,
                    vapid_claims={"sub": settings.WEB_PUSH_SUBJECT}, ttl=3600,
                    timeout=4, requests_session=session,
                )
                if not 200 <= response.status_code < 300:
                    raise WebPushException("Push rejected", response=response)
            except (WebPushException, RequestException, ValueError) as error:
                status = getattr(getattr(error, "response", None), "status_code", None)
                if status in (404, 410):
                    device.delete()
                else:
                    row.next_attempt = timezone.now() + timedelta(minutes=min(60, 2 ** min(row.attempts, 6)))
                    row.save(update_fields=["next_attempt"])
                continue
            row.delete()
            delivered += 1
    return delivered
