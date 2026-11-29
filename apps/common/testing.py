from itertools import count

from apps.accounts.models import User
from apps.categories.models import ServiceCategory
from apps.common.constants import RoleEnum
from apps.profiles.models import CustomerProfile, WorkerProfile, WorkerService
from apps.roles.models import Role

_sequence = count(1)

LAHORE = (31.5204, 74.3587)
KARACHI = (24.8607, 67.0011)


def role(key):
    return Role.objects.get_or_create(role_key=key, defaults={"role_display_name": key.title()})[0]


def category(name="Plumbing"):
    key = name.upper().replace(" ", "_")
    return ServiceCategory.objects.get_or_create(service_key=key, defaults={"service_name": name})[0]


def customer(name="Ayesha", city="Lahore", location=LAHORE, **user_fields):
    number = next(_sequence)
    user = User.objects.create_user(
        phone=f"+92311{number:07d}", first_name=name, last_name="Customer",
        role=role(RoleEnum.CUSTOMER), **user_fields,
    )
    CustomerProfile.objects.create(
        user=user, first_name=name, last_name="Customer", city=city,
        formatted_address=f"Street {number}, {city}", latitude=location[0], longitude=location[1],
    )
    return user


def worker(name="Bilal", city="Lahore", location=LAHORE, verified=True, **profile_fields):
    number = next(_sequence)
    user = User.objects.create_user(
        phone=f"+92312{number:07d}", first_name=name, last_name="Worker", role=role(RoleEnum.WORKER)
    )
    WorkerProfile.objects.create(
        user=user, first_name=name, last_name="Worker", cnic_number=f"35202-{number:07d}-1",
        city=city, latitude=location[0], longitude=location[1], is_verified_worker=verified,
        **profile_fields,
    )
    return user


def offer(worker_user, service_category, price=1500, **fields):
    fields.setdefault("review_status", WorkerService.Review.APPROVED)
    service = WorkerService.objects.create(
        worker_profile=worker_user.worker_profile, category=service_category, price=price, **fields
    )
    if service.is_active:
        worker_user.worker_profile.categories.add(service_category)
    return service
