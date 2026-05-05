from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from django.utils import timezone

from crm.models import Attendance, Booking, Client, Membership, Payment


DEFAULT_CHURN_HORIZON_DAYS = 30
DEFAULT_RECENT_ACTIVITY_LOOKBACK_DAYS = 30
ACTIVE_ATTENDANCE_CODES = {Attendance.STATUS_COUNTED, Attendance.STATUS_COMPLETED}
ACTIVE_BOOKING_CODES = {Booking.STATUS_BOOKED, Booking.STATUS_WAITLIST, Booking.STATUS_PLANNED}
SUCCESSFUL_PAYMENT_CODES = {Payment.STATUS_PAID, Payment.STATUS_PENDING}


@dataclass(frozen=True)
class ChurnObservationWindow:
    as_of_date: date
    horizon_start: datetime
    horizon_end: datetime
    recent_activity_start: datetime


def _normalize_as_of_date(as_of_date: date | datetime) -> date:
    if isinstance(as_of_date, datetime):
        localized = timezone.localtime(as_of_date) if timezone.is_aware(as_of_date) else timezone.make_aware(as_of_date)
        return localized.date()
    return as_of_date


def _build_observation_window(
    as_of_date: date | datetime,
    *,
    horizon_days: int,
    recent_activity_lookback_days: int,
) -> ChurnObservationWindow:
    normalized_as_of_date = _normalize_as_of_date(as_of_date)
    horizon_start = timezone.make_aware(datetime.combine(normalized_as_of_date + timedelta(days=1), time.min))
    horizon_end = timezone.make_aware(
        datetime.combine(normalized_as_of_date + timedelta(days=horizon_days), time.max)
    )
    recent_activity_start = timezone.make_aware(
        datetime.combine(normalized_as_of_date - timedelta(days=recent_activity_lookback_days), time.min)
    )
    return ChurnObservationWindow(
        as_of_date=normalized_as_of_date,
        horizon_start=horizon_start,
        horizon_end=horizon_end,
        recent_activity_start=recent_activity_start,
    )


def _has_future_attendance(client_id: int, window: ChurnObservationWindow) -> bool:
    return Attendance.objects.filter(
        client_id=client_id,
        visited_at__gte=window.horizon_start,
        visited_at__lte=window.horizon_end,
        status_ref__code__in=ACTIVE_ATTENDANCE_CODES,
    ).exists()


def _has_future_payment(client_id: int, window: ChurnObservationWindow) -> bool:
    return Payment.objects.filter(
        client_id=client_id,
        paid_at__gte=window.horizon_start,
        paid_at__lte=window.horizon_end,
        status_ref__code__in=SUCCESSFUL_PAYMENT_CODES,
    ).exists()


def _has_future_membership_event(client_id: int, window: ChurnObservationWindow) -> bool:
    return Membership.objects.filter(
        client_id=client_id,
        created_at__gte=window.horizon_start,
        created_at__lte=window.horizon_end,
    ).exists()


def _has_recent_activity(client_id: int, window: ChurnObservationWindow) -> bool:
    recent_attendance_exists = Attendance.objects.filter(
        client_id=client_id,
        visited_at__gte=window.recent_activity_start,
        visited_at__lt=window.horizon_start,
        status_ref__code__in=ACTIVE_ATTENDANCE_CODES,
    ).exists()
    if recent_attendance_exists:
        return True
    return Booking.objects.filter(
        client_id=client_id,
        slot__starts_at__gte=window.recent_activity_start,
        slot__starts_at__lt=window.horizon_start,
        status_ref__code__in=ACTIVE_BOOKING_CODES,
    ).exists()


def build_churn_target(
    client_id: int,
    as_of_date: date | datetime,
    horizon_days: int = DEFAULT_CHURN_HORIZON_DAYS,
) -> int:
    """
    Return a binary churn target for a client on a historical observation date.

    Operational definition for churn=1 on `as_of_date`:
    - in the next `horizon_days` there are no counted/completed attendances;
    - in the next `horizon_days` there are no paid/pending payments;
    - in the next `horizon_days` there are no newly created memberships
      (used as a proxy for a new sale or prolongation);
    - in the trailing 30 days before `as_of_date` there is no recent activity
      (counted/completed attendance or active booking).

    This function encodes the project-level business definition in one place so
    the same rule is used later during dataset generation and validation.
    """
    if horizon_days <= 0:
        raise ValueError("horizon_days must be positive.")
    if not Client.objects.filter(id=client_id).exists():
        raise Client.DoesNotExist(f"Client with id={client_id} does not exist.")

    window = _build_observation_window(
        as_of_date,
        horizon_days=horizon_days,
        recent_activity_lookback_days=DEFAULT_RECENT_ACTIVITY_LOOKBACK_DAYS,
    )
    has_future_attendance = _has_future_attendance(client_id, window)
    has_future_payment = _has_future_payment(client_id, window)
    has_future_membership = _has_future_membership_event(client_id, window)
    has_recent_activity = _has_recent_activity(client_id, window)
    is_churn = (
        not has_future_attendance
        and not has_future_payment
        and not has_future_membership
        and not has_recent_activity
    )
    return int(is_churn)
