from django.db.models import Q

from apps.bookings.models import Booking
from apps.profiles.models import CustomerProfile, WorkerProfile
from . import services
from .models import Conversation

MAX_THREADS = 200
ACTIVE = ("PENDING_CONFIRMATION", "IN_PROGRESS", "CANCEL_REQUESTED")


def full_name(profile, fallback):
    return f"{profile.first_name} {profile.last_name}".strip() if profile else fallback


def booking_record(booking, user, last_activity=None):
    peer = booking.worker_profile if booking.customer_profile.user_id == user.pk else booking.customer_profile
    return {"id": f"booking_{booking.pk}", "kind": "booking", "path": f"bookings/{booking.pk}", "bookingId": booking.pk,
            "threadId": None, "peerParticipantId": services.participant(peer.user_id),
            "name": full_name(peer, ""), "job": booking.job_listing.title,
            "service": booking.job_listing.service_category.service_name,
            "price": str(booking.price_snapshot), "status": booking.status,
            "canSend": booking.status in services.LIVE, "lastActivity": last_activity or booking.created_at}


def hire_summary(booking):
    if booking is None:
        return None
    return {"id": booking.pk, "status": booking.status, "price": str(booking.price_snapshot),
            "title": booking.job_listing.title, "active": booking.status in ACTIVE}


def context_of(thread):
    if thread.job_listing_id:
        job = thread.job_listing
        return {"type": "job", "id": job.pk, "title": job.title, "service": job.service_category.service_name,
                "categoryId": job.service_category_id, "price": None if job.budget is None else str(job.budget)}
    if thread.worker_service_id:
        offer = thread.worker_service
        return {"type": "service", "id": offer.pk, "title": offer.category.service_name, "service": offer.category.service_name,
                "categoryId": offer.category_id, "price": str(offer.price)}
    return None


def thread_record(thread, user, peer_profile, bookings):
    booking = bookings[-1] if bookings else None
    mine = thread.customer_id == user.pk
    peer_id = thread.worker_id if mine else thread.customer_id
    context = context_of(thread)
    return {"id": thread.public_id, "kind": "direct", "path": f"threads/{thread.pk}", "bookingId": None,
            "threadId": thread.pk, "peerParticipantId": services.participant(peer_id),
            "peerProfileId": getattr(peer_profile, "pk", None), "peerVerified": bool(getattr(peer_profile, "is_verified_worker", False)),
            "name": full_name(peer_profile, "GharWork member"),
            "job": context["title"] if context else "", "service": context["service"] if context else "",
            "price": (booking and str(booking.price_snapshot)) or (context and context["price"]) or "",
            "status": "BLOCKED" if thread.blocked_by_id else "ACTIVE", "canSend": thread.blocked_by_id is None,
            "blockedByMe": thread.blocked_by_id == user.pk, "context": context, "hire": hire_summary(booking), "bookingIds": [b.pk for b in bookings],
            "lastActivity": thread.last_activity or thread.created_at}


def pair_bookings(customers, workers):
    return Booking.objects.select_related("job_listing", "customer_profile", "worker_profile").filter(
        customer_profile__user_id__in=customers, worker_profile__user_id__in=workers).order_by("pk")


def visible_direct_threads(user):
    return (Conversation.objects.filter(booking__isnull=True)
            .filter(Q(customer=user) | Q(worker=user))
            .filter(Q(started_by=user) | Q(has_messages=True)))


def direct_threads(user):
    threads = list(visible_direct_threads(user).select_related("job_listing__service_category", "worker_service__category")
                   .order_by("-last_activity", "-pk")[:MAX_THREADS])
    customers = {t.customer_id for t in threads}
    workers = {t.worker_id for t in threads}
    customer_profiles = {p.user_id: p for p in CustomerProfile.objects.filter(user_id__in=customers)}
    worker_profiles = {p.user_id: p for p in WorkerProfile.objects.filter(user_id__in=workers)}
    hires = {}
    for booking in pair_bookings(customers, workers):
        hires.setdefault((booking.customer_profile.user_id, booking.worker_profile.user_id), []).append(booking)
    records = []
    for thread in threads:
        mine = thread.customer_id == user.pk
        peer = worker_profiles.get(thread.worker_id) if mine else customer_profiles.get(thread.customer_id)
        records.append(thread_record(thread, user, peer, hires.get((thread.customer_id, thread.worker_id), [])))
    return records, {(t.customer_id, t.worker_id) for t in threads}


def legacy_bookings(user, after, direct_pairs):
    bookings = list(Booking.objects.select_related("customer_profile", "worker_profile", "job_listing__service_category")
                    .filter(Q(customer_profile__user=user) | Q(worker_profile__user=user))
                    .filter(status__in=services.READABLE, pk__gt=after).order_by("pk")[:101])
    page = bookings[:100]
    opened = dict(Conversation.objects.filter(booking_id__in=[b.pk for b in page]).values_list("booking_id", "last_activity"))
    records = [booking_record(b, user, opened.get(b.pk)) for b in page
               if b.pk in opened or (b.customer_profile.user_id, b.worker_profile.user_id) not in direct_pairs]
    return records, bookings[99].pk if len(bookings) > 100 else None


def conversations(user, after):
    threads, pairs = direct_threads(user) if after == 0 else ([], set())
    if after:
        pairs = set(visible_direct_threads(user).values_list("customer_id", "worker_id"))
    bookings, following = legacy_bookings(user, after, pairs)
    return threads + bookings, following


def single_thread(thread, user):
    mine = thread.customer_id == user.pk
    peer = (WorkerProfile.objects.filter(user_id=thread.worker_id) if mine else CustomerProfile.objects.filter(user_id=thread.customer_id)).first()
    return thread_record(thread, user, peer, list(pair_bookings([thread.customer_id], [thread.worker_id])))
