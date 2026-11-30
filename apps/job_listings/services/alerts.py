from itertools import batched

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.common.utils.geo import haversine_distance
from apps.job_listings.models import JobAlert, JobPushDelivery, PushDevice
from apps.job_listings.services.marketplace_service import JobMarketService
from apps.profiles.models import WorkerProfile


def visible_alerts(user):
    jobs = JobMarketService.open_listings().filter(service_category__worker_profiles__user=user)
    return JobAlert.objects.filter(worker__user=user, worker__user__is_active=True, worker__user__role__role_key="WORKER",
                                   job__in=jobs).select_related("job__service_category")


def publish_job_alerts(job):
    if job.latitude is None or job.longitude is None:
        return
    radius = settings.JOB_ALERT_RADIUS_KM
    band = radius / 110.0
    candidates = WorkerProfile.objects.filter(
        categories=job.service_category, user__is_active=True, user__role__role_key="WORKER",
        latitude__range=(job.latitude - band, job.latitude + band), longitude__isnull=False,
    ).values_list("pk", "latitude", "longitude")
    existing = set(job.alerts.values_list("worker_id", flat=True))
    for batch in batched(candidates.iterator(), 400):
        new = []
        for worker, lat, lon in batch:
            distance = haversine_distance(lat, lon, job.latitude, job.longitude)
            if distance <= radius and worker not in existing:
                new.append(JobAlert(job=job, worker_id=worker, distance_km=round(distance, 1)))
        if not new:
            continue
        JobAlert.objects.bulk_create(new)
        ids = {item.worker_id: item.pk for item in new}
        devices = PushDevice.objects.filter(worker_id__in=ids).values_list("worker_id", "id")
        JobPushDelivery.objects.bulk_create([
            JobPushDelivery(alert_id=ids[worker], device_id=device, next_attempt=timezone.now())
            for worker, device in devices
        ])
    if job.alerts.filter(jobpushdelivery__isnull=False).exists():
        from .push import dispatch
        transaction.on_commit(lambda: dispatch(job_id=job.pk), robust=True)
