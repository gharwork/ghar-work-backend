from decimal import Decimal, InvalidOperation

from django.db.models import Q

from apps.common.exceptions import ValidationDomainError

MAX_RADIUS_KM = 200.0


def parse_decimal(value, field):
    if value in (None, ""):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValidationDomainError(f"{field} must be a number.") from None
    if not number.is_finite() or number < 0:
        raise ValidationDomainError(f"{field} must be zero or more.")
    return number


def parse_coordinates(latitude, longitude):
    if latitude in (None, "") or longitude in (None, ""):
        return None
    try:
        lat, lon = float(latitude), float(longitude)
    except (TypeError, ValueError):
        raise ValidationDomainError("Invalid latitude or longitude.") from None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValidationDomainError("Invalid latitude or longitude.")
    return lat, lon


def parse_radius(value, default=None):
    if value in (None, ""):
        return default
    try:
        radius = float(value)
    except (TypeError, ValueError):
        raise ValidationDomainError("radius_km must be a number.") from None
    if not 0 < radius <= MAX_RADIUS_KM:
        raise ValidationDomainError(f"radius_km must be between 1 and {int(MAX_RADIUS_KM)}.")
    return radius


def category_filter(value, field="category"):
    text = str(value).strip()
    key = Q(**{f"{field}__service_key": text.upper()})
    return key | Q(**{f"{field}__id": int(text)}) if text.isdigit() else key
