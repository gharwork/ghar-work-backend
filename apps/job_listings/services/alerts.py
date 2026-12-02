from django.db import transaction
from django.utils import timezone

from apps.common.utils.geo import haversine_distance
from apps.job_listings.models import JobAlert, JobPushDelivery, PushDevice
from apps.job_listings.services.marketplace_service import JobMarketService
from apps.profiles.models import WorkerService

MAX_DISTANCE_KM = 20
LATITUDE_BAND = MAX_DISTANCE_KM / 110


def live_services():
    return WorkerService.objects.filter(
        is_active=True, review_status=WorkerService.Review.APPROVED, category__is_active=True,
        worker_profile__is_verified_worker=True, worker_profile__user__is_active=True,
        worker_profile__user__role__role_key="WORKER",
    )


def visible_alerts(user):
    jobs = JobMarketService.open_listings()
    rows = JobAlert.objects.filter(job__in=jobs).select_related("job__service_category", "service__worker_profile")
    if not user.is_active:
        return rows.none()
    if user.role and user.role.role_key == "CUSTOMER":
        return rows.filter(job__customer_profile__user=user, service__in=live_services())
    if user.role and user.role.role_key == "WORKER":
        categories = live_services().filter(worker_profile__user=user).values("category_id")
        return rows.filter(worker__user=user, job__service_category_id__in=categories)
    return rows.none()


def queue_alerts(recipients):
    if not recipients:
        return False
    recipients.sort(key=lambda entry: entry[1].distance_km)
    JobAlert.objects.bulk_create([alert for _, alert in recipients], batch_size=400)
    by_user = {user_id: alert.pk for user_id, alert in recipients}
    devices = PushDevice.objects.filter(user_id__in=by_user).values_list("user_id", "pk")
    now = timezone.now()
    return bool(JobPushDelivery.objects.bulk_create([
        JobPushDelivery(alert_id=by_user[user_id], device_id=device_id, next_attempt=now)
        for user_id, device_id in devices
    ], batch_size=400))


def dispatch_after_commit(job_id=None):
    from .push import dispatch
    transaction.on_commit(lambda: dispatch(job_id=job_id, limit=8), robust=True)


@transaction.atomic
def publish_job_alerts(job_id):
    job = (JobMarketService.open_listings().select_for_update(of=("self",))
           .filter(pk=job_id, latitude__isnull=False, longitude__isnull=False).first())
    if job is None:
        return
    candidates = live_services().filter(
        category_id=job.service_category_id, worker_profile__longitude__isnull=False,
        worker_profile__latitude__range=(job.latitude - LATITUDE_BAND, job.latitude + LATITUDE_BAND),
    ).exclude(worker_profile_id__in=job.alerts.values("worker_id").filter(worker__isnull=False))
    recipients = []
    for worker, user, lat, lon in candidates.values_list(
        "worker_profile_id", "worker_profile__user_id", "worker_profile__latitude", "worker_profile__longitude",
    ).iterator():
        distance = haversine_distance(lat, lon, job.latitude, job.longitude)
        if distance <= MAX_DISTANCE_KM:
            recipients.append((user, JobAlert(job=job, worker_id=worker, distance_km=round(distance, 1))))
    if queue_alerts(recipients):
        dispatch_after_commit(job_id)


@transaction.atomic
def match_open_job(service, job_id):
    worker = service.worker_profile
    job = (JobMarketService.open_listings().select_for_update(of=("self",))
           .filter(pk=job_id, service_category_id=service.category_id).first())
    if job is None:
        return False
    distance = haversine_distance(worker.latitude, worker.longitude, job.latitude, job.longitude)
    if distance is None or distance > MAX_DISTANCE_KM:
        return False
    distance = round(distance, 1)
    recipients = []
    if not job.alerts.filter(worker=worker).exists():
        recipients.append((worker.user_id, JobAlert(job=job, worker=worker, distance_km=distance)))
    if not job.alerts.filter(service=service).exists():
        recipients.append((job.customer_profile.user_id, JobAlert(job=job, service=service, distance_km=distance)))
    return queue_alerts(recipients)


def publish_service_alerts(service_id):
    service = live_services().select_related("worker_profile").filter(
        pk=service_id, worker_profile__latitude__isnull=False, worker_profile__longitude__isnull=False,
    ).first()
    if service is None:
        return
    lat = service.worker_profile.latitude
    jobs = JobMarketService.open_listings().filter(
        service_category_id=service.category_id,
        latitude__range=(lat - LATITUDE_BAND, lat + LATITUDE_BAND), longitude__isnull=False,
    ).order_by("pk").values_list("pk", flat=True)
    queued = False
    for job_id in jobs.iterator():
        queued |= match_open_job(service, job_id)
    if queued:
        dispatch_after_commit()
