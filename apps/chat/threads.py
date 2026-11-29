from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.bookings.services.direct_booking_service import DirectBookingService
from apps.categories.models import ServiceCategory
from apps.job_listings.services.marketplace_service import JobMarketService
from apps.profiles.models import WorkerProfile, WorkerService
from .control import require
from .models import Conversation, Report, Session
from .services import membership, thread_ref
from .signals import invalidate

DAILY_NEW_THREADS = {"CUSTOMER": 40, "WORKER": 20}
MAX_HIRE_PRICE = Decimal("10000000")


def role_of(user):
    return user.role.role_key if user.role else None


def positive_id(value):
    require(type(value) is int and value > 0)
    return value


def within_daily_limit(user):
    since = timezone.now() - timedelta(days=1)
    started = Conversation.objects.filter(started_by=user, created_at__gte=since).count()
    require(started < DAILY_NEW_THREADS[role_of(user)], "chat_thread_limit", 429)


def open_thread(customer, worker, starter, **context):
    thread = Conversation.objects.filter(booking__isnull=True, customer=customer, worker=worker).first()
    if thread is None:
        within_daily_limit(starter)
        try:
            with transaction.atomic():
                return Conversation.objects.create(customer=customer, worker=worker, started_by=starter, last_activity=timezone.now(), **context)
        except IntegrityError:
            thread = Conversation.objects.get(booking__isnull=True, customer=customer, worker=worker)
    require(thread.blocked_by_id is None, "chat_blocked", 403)
    for field, value in context.items():
        setattr(thread, field, value)
    thread.last_activity = timezone.now()
    thread.save(update_fields=[*context, "last_activity"])
    return thread


@transaction.atomic
def start(user, body):
    require(isinstance(body, dict))
    if role_of(user) == "CUSTOMER":
        require(set(body) <= {"worker_profile_id", "service_id"} and "worker_profile_id" in body)
        profile = WorkerProfile.objects.select_related("user").filter(pk=positive_id(body["worker_profile_id"]), user__is_active=True, is_verified_worker=True).first()
        require(profile is not None, "chat_not_found", 404)
        service = None
        if body.get("service_id") is not None:
            service = WorkerService.objects.filter(pk=positive_id(body["service_id"]), worker_profile=profile, is_active=True, category__is_active=True, review_status=WorkerService.Review.APPROVED).first()
            require(service is not None, "chat_not_found", 404)
        return open_thread(user, profile.user, user, worker_service=service, job_listing=None)
    require(set(body) == {"job_listing_id"})
    profile = WorkerProfile.objects.filter(user=user).first()
    require(profile is not None, "chat_profile_required", 403)
    require(profile.is_verified_worker, "chat_verification_required", 403)
    listing = JobMarketService.open_listings().filter(pk=positive_id(body["job_listing_id"]), service_category__in=profile.categories.all()).first()
    require(listing is not None, "chat_job_closed", 404)
    return open_thread(listing.customer_profile.user, user, user, job_listing=listing, worker_service=None)


@transaction.atomic
def set_blocked(user, thread_id, blocked):
    require(type(blocked) is bool)
    thread = membership(user, thread_ref(thread_id), lock=True).conversation
    if blocked:
        if thread.blocked_by_id is None:
            thread.blocked_by = user
            thread.save(update_fields=["blocked_by"])
            invalidate(Session.objects.filter(conversation=thread))
    else:
        require(thread.blocked_by_id in (None, user.pk), "chat_blocked", 403)
        thread.blocked_by = None
        thread.save(update_fields=["blocked_by"])
    return thread


@transaction.atomic
def report(user, thread_id, body):
    require(isinstance(body, dict) and set(body) <= {"reason", "details"})
    reason, details = body.get("reason"), body.get("details", "")
    require(reason in dict(Report.REASONS) and isinstance(details, str) and len(details) <= 500)
    thread = membership(user, thread_ref(thread_id), lock=True).conversation
    since = timezone.now() - timedelta(days=1)
    require(not Report.objects.filter(conversation=thread, reporter=user, created_at__gte=since).exists(), "chat_already_reported", 409)
    reported = thread.worker if thread.customer_id == user.pk else thread.customer
    Report.objects.create(conversation=thread, reporter=user, reported=reported, reason=reason, details=details.strip())
    return set_blocked(user, thread_id, True) if thread.blocked_by_id is None else thread


@transaction.atomic
def hire(user, thread_id, body):
    require(isinstance(body, dict) and set(body) <= {"price", "category", "title"} and "price" in body)
    try:
        price = Decimal(str(body["price"]))
    except (InvalidOperation, ValueError):
        price = None
    require(price is not None and price.is_finite() and Decimal("1") <= price <= MAX_HIRE_PRICE and price == price.quantize(Decimal("0.01")), "chat_hire_price")
    title = body.get("title", "")
    require(isinstance(title, str) and len(title) <= 150)
    thread = membership(user, thread_ref(thread_id), live=True, lock=True).conversation
    require(thread.customer_id == user.pk, "chat_hire_customer_only", 403)
    category = None
    if thread.job_listing_id:
        category = thread.job_listing.service_category
    elif thread.worker_service_id:
        category = thread.worker_service.category
    if body.get("category") is not None:
        category = ServiceCategory.objects.filter(pk=positive_id(body["category"]), is_active=True).first()
        require(category is not None, "chat_hire_category")
    return DirectBookingService.hire(user, thread.worker, price, category=category, listing=thread.job_listing, title=title.strip())
