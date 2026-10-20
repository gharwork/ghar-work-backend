from dataclasses import dataclass
from typing import Optional, Set

from apps.common.constants import BookingStatus, JobListingStatus, RoleEnum
from apps.common.exceptions import InvalidStateTransitionError


@dataclass(frozen=True)
class TransitionRule:
    from_status: str
    to_status: str
    action: str
    allowed_actors: Set[str]
    listing_after: str
    customer_cancelled_delta: int = 0
    worker_cancelled_delta: int = 0
    completed_delta: int = 0
    set_confirmed_at: bool = False
    set_cancel_requested_at: bool = False
    clear_cancel_requested_at: bool = False
    set_completed_at: bool = False


# All allowed state transitions in the booking state machine
ALLOWED_TRANSITIONS = {
    # 1. PENDING_CONFIRMATION -> IN_PROGRESS: worker confirms
    (BookingStatus.PENDING_CONFIRMATION, "worker_confirm"): TransitionRule(
        from_status=BookingStatus.PENDING_CONFIRMATION,
        to_status=BookingStatus.IN_PROGRESS,
        action="worker_confirm",
        allowed_actors={RoleEnum.WORKER},
        listing_after=JobListingStatus.ASSIGNED,
        set_confirmed_at=True,
    ),
    # 2. PENDING_CONFIRMATION -> CANCELLED: worker declines
    (BookingStatus.PENDING_CONFIRMATION, "worker_decline"): TransitionRule(
        from_status=BookingStatus.PENDING_CONFIRMATION,
        to_status=BookingStatus.CANCELLED,
        action="worker_decline",
        allowed_actors={RoleEnum.WORKER},
        listing_after=JobListingStatus.OPEN,
    ),
    # 3. PENDING_CONFIRMATION -> CANCELLED: customer drops worker
    (BookingStatus.PENDING_CONFIRMATION, "customer_drop_worker"): TransitionRule(
        from_status=BookingStatus.PENDING_CONFIRMATION,
        to_status=BookingStatus.CANCELLED,
        action="customer_drop_worker",
        allowed_actors={RoleEnum.CUSTOMER},
        listing_after=JobListingStatus.OPEN,
    ),
    # 4. PENDING_CONFIRMATION -> CANCELLED: customer cancels job
    (BookingStatus.PENDING_CONFIRMATION, "customer_cancel_job"): TransitionRule(
        from_status=BookingStatus.PENDING_CONFIRMATION,
        to_status=BookingStatus.CANCELLED,
        action="customer_cancel_job",
        allowed_actors={RoleEnum.CUSTOMER},
        listing_after=JobListingStatus.CANCELLED,
        customer_cancelled_delta=1,
    ),
    # 5. IN_PROGRESS -> CANCELLED: customer cancels job
    (BookingStatus.IN_PROGRESS, "customer_cancel_job"): TransitionRule(
        from_status=BookingStatus.IN_PROGRESS,
        to_status=BookingStatus.CANCELLED,
        action="customer_cancel_job",
        allowed_actors={RoleEnum.CUSTOMER},
        listing_after=JobListingStatus.CANCELLED,
        customer_cancelled_delta=1,
    ),
    # 6. IN_PROGRESS -> CANCELLED: customer drops worker
    (BookingStatus.IN_PROGRESS, "customer_drop_worker"): TransitionRule(
        from_status=BookingStatus.IN_PROGRESS,
        to_status=BookingStatus.CANCELLED,
        action="customer_drop_worker",
        allowed_actors={RoleEnum.CUSTOMER},
        listing_after=JobListingStatus.OPEN,
    ),
    # 7. IN_PROGRESS -> CANCEL_REQUESTED: worker requests cancel
    (BookingStatus.IN_PROGRESS, "worker_request_cancel"): TransitionRule(
        from_status=BookingStatus.IN_PROGRESS,
        to_status=BookingStatus.CANCEL_REQUESTED,
        action="worker_request_cancel",
        allowed_actors={RoleEnum.WORKER},
        listing_after=JobListingStatus.ASSIGNED,
        set_cancel_requested_at=True,
    ),
    # 8. CANCEL_REQUESTED -> CANCELLED: customer confirms
    (BookingStatus.CANCEL_REQUESTED, "customer_confirm_cancel"): TransitionRule(
        from_status=BookingStatus.CANCEL_REQUESTED,
        to_status=BookingStatus.CANCELLED,
        action="customer_confirm_cancel",
        allowed_actors={RoleEnum.CUSTOMER},
        listing_after=JobListingStatus.OPEN,
        worker_cancelled_delta=1,
    ),
    # 9. CANCEL_REQUESTED -> IN_PROGRESS: customer rejects request
    (BookingStatus.CANCEL_REQUESTED, "customer_reject_cancel"): TransitionRule(
        from_status=BookingStatus.CANCEL_REQUESTED,
        to_status=BookingStatus.IN_PROGRESS,
        action="customer_reject_cancel",
        allowed_actors={RoleEnum.CUSTOMER},
        listing_after=JobListingStatus.ASSIGNED,
        clear_cancel_requested_at=True,
    ),
    # 10. CANCEL_REQUESTED -> CANCELLED: admin confirms cancel request
    (BookingStatus.CANCEL_REQUESTED, "admin_confirm_cancel"): TransitionRule(
        from_status=BookingStatus.CANCEL_REQUESTED,
        to_status=BookingStatus.CANCELLED,
        action="admin_confirm_cancel",
        allowed_actors={RoleEnum.ADMIN},
        listing_after=JobListingStatus.OPEN,
        worker_cancelled_delta=1,
    ),
    # 11. CANCEL_REQUESTED -> IN_PROGRESS: admin rejects cancel request
    (BookingStatus.CANCEL_REQUESTED, "admin_reject_cancel"): TransitionRule(
        from_status=BookingStatus.CANCEL_REQUESTED,
        to_status=BookingStatus.IN_PROGRESS,
        action="admin_reject_cancel",
        allowed_actors={RoleEnum.ADMIN},
        listing_after=JobListingStatus.ASSIGNED,
        clear_cancel_requested_at=True,
    ),
    # 12. IN_PROGRESS -> DONE: either side marks done
    (BookingStatus.IN_PROGRESS, "mark_done"): TransitionRule(
        from_status=BookingStatus.IN_PROGRESS,
        to_status=BookingStatus.DONE,
        action="mark_done",
        allowed_actors={RoleEnum.CUSTOMER, RoleEnum.WORKER},
        listing_after=JobListingStatus.CLOSED,
        completed_delta=1,
        set_completed_at=True,
    ),
    # 13. CANCEL_REQUESTED -> DONE: either side marks done
    (BookingStatus.CANCEL_REQUESTED, "mark_done"): TransitionRule(
        from_status=BookingStatus.CANCEL_REQUESTED,
        to_status=BookingStatus.DONE,
        action="mark_done",
        allowed_actors={RoleEnum.CUSTOMER, RoleEnum.WORKER},
        listing_after=JobListingStatus.CLOSED,
        completed_delta=1,
        set_completed_at=True,
    ),
}


def get_transition_rule(current_status: str, action: str, actor_role: Optional[str] = None) -> TransitionRule:
    key = (current_status, action)
    rule = ALLOWED_TRANSITIONS.get(key)
    if not rule:
        raise InvalidStateTransitionError(
            f"Invalid transition: cannot perform action '{action}' on booking with status '{current_status}'."
        )

    if actor_role and actor_role not in rule.allowed_actors:
        raise InvalidStateTransitionError(
            f"Role '{actor_role}' is not authorized to perform action '{action}'. "
            f"Allowed actors: {sorted(rule.allowed_actors)}."
        )

    return rule


def get_available_actions(current_status: str, actor_role: Optional[str]) -> list:
    if not actor_role:
        return []

    actions = []
    if current_status == BookingStatus.PENDING_CONFIRMATION:
        if actor_role == RoleEnum.WORKER:
            actions.extend(["accept", "decline"])
        elif actor_role == RoleEnum.CUSTOMER:
            actions.append("cancel")
    elif current_status == BookingStatus.IN_PROGRESS:
        if actor_role in {RoleEnum.CUSTOMER, RoleEnum.WORKER}:
            actions.extend(["cancel", "complete"])
    elif current_status == BookingStatus.CANCEL_REQUESTED:
        if actor_role in {RoleEnum.CUSTOMER, RoleEnum.ADMIN}:
            actions.append("resolve_cancel_request")
        if actor_role in {RoleEnum.CUSTOMER, RoleEnum.WORKER}:
            actions.append("complete")

    return actions
