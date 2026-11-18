import ipaddress

from django.db.models import Q

from apps.common.constants import RoleEnum
from ..models import AuditLog


def person_label(person):
    name = " ".join(filter(None, [getattr(person, "first_name", None), getattr(person, "last_name", None)]))
    return name or getattr(person, "email", None) or getattr(person, "phone", None) or f"#{person.pk}"


def client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    candidate = forwarded.split(",")[0].strip() or request.META.get("REMOTE_ADDR", "")
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def is_admin(user):
    role = getattr(user, "role", None)
    return bool(user and user.is_authenticated and role and role.role_key == RoleEnum.ADMIN)


class AuditService:
    @staticmethod
    def record(request, action, target_type, target=None, target_label="", note="", metadata=None):
        label = target_label or (person_label(target) if hasattr(target, "pk") else "")
        return AuditLog.objects.create(
            actor=request.user,
            actor_label=person_label(request.user)[:255],
            action=action,
            target_type=target_type,
            target_id=getattr(target, "pk", target),
            target_label=label[:255],
            note=(note or "").strip()[:500],
            metadata=metadata or {},
            ip_address=client_ip(request),
        )

    @classmethod
    def record_if_admin(cls, request, *arguments, **options):
        if is_admin(request.user):
            return cls.record(request, *arguments, **options)
        return None

    @staticmethod
    def list_logs(action=None, target_type=None, search=None):
        queryset = AuditLog.objects.all()
        if action:
            queryset = queryset.filter(action=str(action).strip().upper())
        if target_type:
            queryset = queryset.filter(target_type=str(target_type).strip().upper())
        if search:
            term = str(search).strip()
            queryset = queryset.filter(
                Q(actor_label__icontains=term) | Q(target_label__icontains=term) | Q(note__icontains=term)
            )
        return queryset
