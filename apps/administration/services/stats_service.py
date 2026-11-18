from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.utils import timezone

from apps.bookings.models import Booking
from apps.categories.models import ServiceCategory
from apps.common.constants import BookingStatus, JobListingStatus, RoleEnum
from apps.job_listings.models import JobListing
from apps.profiles.models import CustomerProfile, WorkerProfile
from ..models import AuditLog

User = get_user_model()
RECENT_ACTIVITY_LIMIT = 6
NEW_USER_WINDOW_DAYS = 7


def status_counts(model, choices):
    found = dict(model.objects.order_by().values_list("status").annotate(total=Count("id")))
    return {value: found.get(value, 0) for value in choices.values}


class StatsService:
    @staticmethod
    def dashboard():
        since = timezone.now() - timedelta(days=NEW_USER_WINDOW_DAYS)
        users = User.objects.aggregate(
            total=Count("id"),
            active=Count("id", filter=Q(is_active=True)),
            recent=Count("id", filter=Q(created_at__gte=since)),
        )
        by_role = dict(User.objects.order_by().values_list("role__role_key").annotate(total=Count("id")))
        workers = WorkerProfile.objects.aggregate(
            total=Count("id"), verified=Count("id", filter=Q(is_verified_worker=True))
        )
        categories = ServiceCategory.objects.aggregate(
            total=Count("id"), active=Count("id", filter=Q(is_active=True))
        )
        listings = status_counts(JobListing, JobListingStatus)
        bookings = status_counts(Booking, BookingStatus)
        return {
            "users": {
                "total": users["total"],
                "active": users["active"],
                "inactive": users["total"] - users["active"],
                "new_last_7_days": users["recent"],
                "by_role": {
                    **{role: by_role.get(role, 0) for role in RoleEnum.values},
                    "UNASSIGNED": by_role.get(None, 0),
                },
            },
            "workers": {
                "total": workers["total"],
                "verified": workers["verified"],
                "pending_verification": workers["total"] - workers["verified"],
            },
            "customers": {"total": CustomerProfile.objects.count()},
            "job_listings": {"total": sum(listings.values()), "by_status": listings},
            "bookings": {
                "total": sum(bookings.values()),
                "by_status": bookings,
                "open_cancel_requests": bookings[BookingStatus.CANCEL_REQUESTED],
            },
            "categories": categories,
            "recent_activity": list(AuditLog.objects.all()[:RECENT_ACTIVITY_LIMIT]),
        }
