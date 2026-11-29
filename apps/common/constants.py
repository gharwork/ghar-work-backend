from django.db import models


class RoleEnum(models.TextChoices):
    CUSTOMER = "CUSTOMER", "Customer"
    WORKER = "WORKER", "Worker"
    ADMIN = "ADMIN", "Admin"


class JobListingStatus(models.TextChoices):
    PENDING_REVIEW = "PENDING_REVIEW", "Pending review"
    DECLINED = "DECLINED", "Declined"
    OPEN = "OPEN", "Open"
    ASSIGNED = "ASSIGNED", "Assigned"
    CLOSED = "CLOSED", "Closed"
    CANCELLED = "CANCELLED", "Cancelled"


class JobSubmissionStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    ACCEPTED = "ACCEPTED", "Accepted"
    REJECTED = "REJECTED", "Rejected"
    WITHDRAWN = "WITHDRAWN", "Withdrawn"


class BookingStatus(models.TextChoices):
    PENDING_CONFIRMATION = "PENDING_CONFIRMATION", "Pending Confirmation"
    IN_PROGRESS = "IN_PROGRESS", "In Progress"
    CANCEL_REQUESTED = "CANCEL_REQUESTED", "Cancel Requested"
    DONE = "DONE", "Done"
    CANCELLED = "CANCELLED", "Cancelled"


class CompletedBy(models.TextChoices):
    CUSTOMER = "CUSTOMER", "Customer"
    WORKER = "WORKER", "Worker"
