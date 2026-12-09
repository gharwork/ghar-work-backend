import re

from django.db import transaction
from django.db.models import Count, Q

from apps.categories.models import ServiceCategory
from apps.common.exceptions import ConflictDomainError, NotFoundDomainError, ValidationDomainError
from ..models import SiteTheme


def derive_key(name):
    return re.sub(r"[^A-Z0-9]+", "_", name.upper()).strip("_")


class CategoryAdminService:
    @staticmethod
    def queryset():
        return ServiceCategory.objects.annotate(
            worker_count=Count("worker_profiles", distinct=True),
            listing_count=Count("job_listings", distinct=True),
        )

    @classmethod
    def list_categories(cls, is_active=None, search=None):
        queryset = cls.queryset()
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active)
        if search:
            term = str(search).strip()
            queryset = queryset.filter(Q(service_name__icontains=term) | Q(service_key__icontains=term))
        return queryset.order_by("service_name")

    @classmethod
    def get(cls, category_id, for_update=False):
        manager = ServiceCategory.objects.select_for_update() if for_update else cls.queryset()
        try:
            return manager.get(id=category_id)
        except ServiceCategory.DoesNotExist:
            raise NotFoundDomainError("Service category not found.")

    @staticmethod
    def ensure_unique(name=None, key=None, exclude_id=None):
        others = ServiceCategory.objects.exclude(id=exclude_id)
        if name and others.filter(service_name__iexact=name).exists():
            raise ConflictDomainError(
                "A category with this name already exists.", {"service_name": ["Already in use."]}
            )
        if key and others.filter(service_key=key).exists():
            raise ConflictDomainError(
                "A category with this key already exists.", {"service_key": ["Already in use."]}
            )

    @classmethod
    @transaction.atomic
    def create(cls, service_name, service_key="", image_url=""):
        name = service_name.strip()
        key = (service_key or "").strip().upper() or derive_key(name)
        if not key:
            raise ValidationDomainError(
                "Category name must contain letters or numbers.", {"service_name": ["Invalid name."]}
            )
        cls.ensure_unique(name=name, key=key)
        category = ServiceCategory.objects.create(service_name=name, service_key=key)
        if image_url:
            cls.update_image(key, image_url)
        return cls.get(category.id)

    @classmethod
    @transaction.atomic
    def update(cls, category_id, service_name=None, is_active=None, image_url=None):
        category = cls.get(category_id, for_update=True)
        changes = {}
        if service_name is not None and service_name.strip() != category.service_name:
            name = service_name.strip()
            cls.ensure_unique(name=name, exclude_id=category.id)
            changes["service_name"] = {"from": category.service_name, "to": name}
            category.service_name = name
        if is_active is not None and is_active != category.is_active:
            changes["is_active"] = {"from": category.is_active, "to": is_active}
            category.is_active = is_active
        fields = [*changes, "updated_at"]
        if image_url is not None:
            image_change = cls.update_image(category.service_key, image_url)
            if image_change is not None:
                changes["image_url"] = image_change
        if changes:
            category.save(update_fields=fields)
        return cls.get(category.id), changes

    @staticmethod
    def update_image(key, image_url):
        theme, _ = SiteTheme.objects.select_for_update().get_or_create(pk=1)
        images = theme.appearance.get("category_images", {})
        previous = images.get(key, "")
        if previous == image_url:
            return None
        if image_url:
            images[key] = image_url
        else:
            images.pop(key, None)
        theme.appearance["category_images"] = images
        theme.save(update_fields=["appearance"])
        return {"from": previous, "to": image_url}
