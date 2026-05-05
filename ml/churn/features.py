from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from django.db.models import Count, Q, Sum
from django.utils import timezone

from crm.models import Attendance, Booking, Client, Interaction, Membership, Payment

from .schema import CHURN_FEATURE_COLUMNS


ATTENDANCE_ACTIVITY_CODES = (Attendance.STATUS_COUNTED, Attendance.STATUS_COMPLETED)
BOOKING_ACTIVE_CODES = (Booking.STATUS_BOOKED, Booking.STATUS_WAITLIST, Booking.STATUS_PLANNED)
BOOKING_CANCELED_CODES = (Booking.STATUS_CANCELED,)
PAYMENT_SUCCESS_CODES = (Payment.STATUS_PAID, Payment.STATUS_PENDING)
INTERACTION_RETENTION_CODE = "retention"

CLIENT_STATUS_ACTIVE = "active"
CLIENT_STATUS_PROSPECT = "prospect"
CLIENT_STATUS_FROZEN = "freeze"
CLIENT_STATUS_EXPIRED = "expired"


def _normalize_as_of_date(as_of_date: date | datetime) -> date:
    if isinstance(as_of_date, datetime):
        localized = timezone.localtime(as_of_date) if timezone.is_aware(as_of_date) else timezone.make_aware(as_of_date)
        return localized.date()
    return as_of_date


def _start_of_day(day: date) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.min))


def _end_of_day(day: date) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.max))


def _window_bounds(as_of_date: date, days_back: int) -> tuple[datetime, datetime]:
    return _start_of_day(as_of_date - timedelta(days=days_back - 1)), _end_of_day(as_of_date)


def _safe_days_since(left: date, right: date | None) -> int:
    if not right:
        return -1
    return max((left - right).days, 0)


def _safe_ratio(numerator: int | float, denominator: int | float) -> float:
    if not denominator:
        return 0.0
    return float(numerator) / float(denominator)


def client_known_since_date(client: Client) -> date:
    return client.joined_on or client.created_at.date()


def _attendance_count(client_id: int, *, start: datetime, end: datetime) -> int:
    return Attendance.objects.filter(
        client_id=client_id,
        visited_at__gte=start,
        visited_at__lte=end,
        status_ref__code__in=ATTENDANCE_ACTIVITY_CODES,
    ).count()


def _attendance_count_previous_30(client_id: int, as_of_date: date) -> int:
    start = _start_of_day(as_of_date - timedelta(days=59))
    end = _end_of_day(as_of_date - timedelta(days=30))
    return _attendance_count(client_id, start=start, end=end)


def _booking_stats_90d(client_id: int, as_of_date: date) -> dict[str, int]:
    start, end = _window_bounds(as_of_date, 90)
    queryset = Booking.objects.filter(
        client_id=client_id,
        booked_at__gte=start,
        booked_at__lte=end,
    )
    return {
        "total": queryset.count(),
        "canceled": queryset.filter(status_ref__code__in=BOOKING_CANCELED_CODES).count(),
    }


def _attendance_stats_90d(client_id: int, as_of_date: date) -> dict[str, int]:
    start, end = _window_bounds(as_of_date, 90)
    queryset = Attendance.objects.filter(
        client_id=client_id,
        visited_at__gte=start,
        visited_at__lte=end,
    )
    return {
        "total": queryset.count(),
        "no_show": queryset.filter(status_ref__code=Attendance.STATUS_NO_SHOW).count(),
    }


def _latest_membership_snapshot(client_id: int, as_of_end: datetime) -> Membership | None:
    memberships = Membership.objects.filter(client_id=client_id, created_at__lte=as_of_end).order_by(
        "-starts_on", "-created_at", "-id"
    )
    return memberships.first()


def _active_membership_on_date(client_id: int, as_of_date: date, as_of_end: datetime) -> Membership | None:
    memberships = Membership.objects.filter(
        client_id=client_id,
        created_at__lte=as_of_end,
        starts_on__lte=as_of_date,
        ends_on__gte=as_of_date,
    ).order_by("-ends_on", "-created_at", "-id")
    return memberships.first()


def _active_freeze_now(client_id: int, as_of_date: date, as_of_end: datetime) -> bool:
    return Membership.objects.filter(
        client_id=client_id,
        created_at__lte=as_of_end,
        freezes__starts_on__lte=as_of_date,
        freezes__ends_on__gte=as_of_date,
    ).exists()


def _derive_client_status(client_id: int, as_of_date: date, as_of_end: datetime) -> str:
    memberships = Membership.objects.filter(client_id=client_id, created_at__lte=as_of_end)
    if not memberships.exists():
        return CLIENT_STATUS_PROSPECT
    if _active_freeze_now(client_id, as_of_date, as_of_end):
        return CLIENT_STATUS_FROZEN
    if memberships.filter(starts_on__lte=as_of_date, ends_on__gte=as_of_date).exists():
        return CLIENT_STATUS_ACTIVE
    latest_membership = memberships.order_by("-ends_on", "-created_at", "-id").first()
    if latest_membership and latest_membership.ends_on < as_of_date:
        return CLIENT_STATUS_EXPIRED
    return CLIENT_STATUS_PROSPECT


def build_client_features(client: Client, as_of_date: date | datetime) -> dict[str, Any]:
    normalized_as_of_date = _normalize_as_of_date(as_of_date)
    as_of_end = _end_of_day(normalized_as_of_date)

    attendance_7d = _attendance_count(client.id, start=_window_bounds(normalized_as_of_date, 7)[0], end=as_of_end)
    attendance_30d = _attendance_count(client.id, start=_window_bounds(normalized_as_of_date, 30)[0], end=as_of_end)
    attendance_90d = _attendance_count(client.id, start=_window_bounds(normalized_as_of_date, 90)[0], end=as_of_end)
    previous_attendance_30d = _attendance_count_previous_30(client.id, normalized_as_of_date)

    latest_attendance = (
        Attendance.objects.filter(
            client_id=client.id,
            visited_at__lte=as_of_end,
            status_ref__code__in=ATTENDANCE_ACTIVITY_CODES,
        )
        .order_by("-visited_at")
        .first()
    )
    latest_payment = (
        Payment.objects.filter(
            client_id=client.id,
            paid_at__lte=as_of_end,
            status_ref__code__in=PAYMENT_SUCCESS_CODES,
        )
        .order_by("-paid_at")
        .first()
    )
    payments_90d_start, _ = _window_bounds(normalized_as_of_date, 90)
    payments_90d = Payment.objects.filter(
        client_id=client.id,
        paid_at__gte=payments_90d_start,
        paid_at__lte=as_of_end,
        status_ref__code__in=PAYMENT_SUCCESS_CODES,
    )
    payments_90d_agg = payments_90d.aggregate(total_count=Count("id"), total_amount=Sum("amount"))

    bookings_30d_start, _ = _window_bounds(normalized_as_of_date, 30)
    bookings_30d = Booking.objects.filter(
        client_id=client.id,
        booked_at__gte=bookings_30d_start,
        booked_at__lte=as_of_end,
        status_ref__code__in=BOOKING_ACTIVE_CODES,
    ).count()
    booking_stats_90d = _booking_stats_90d(client.id, normalized_as_of_date)
    attendance_stats_90d = _attendance_stats_90d(client.id, normalized_as_of_date)

    active_membership = _active_membership_on_date(client.id, normalized_as_of_date, as_of_end)
    membership_snapshot = active_membership or _latest_membership_snapshot(client.id, as_of_end)
    memberships_total = Membership.objects.filter(client_id=client.id, created_at__lte=as_of_end).count()

    interactions_30d_start, _ = _window_bounds(normalized_as_of_date, 30)
    interactions_30d_queryset = Interaction.objects.filter(
        client_id=client.id,
        occurred_at__gte=interactions_30d_start,
        occurred_at__lte=as_of_end,
    )

    if previous_attendance_30d == 0:
        attendance_trend = 1.0 if attendance_30d > 0 else 0.0
    else:
        attendance_trend = (attendance_30d - previous_attendance_30d) / previous_attendance_30d

    feature_row = {
        "client_id": client.id,
        "as_of_date": normalized_as_of_date.isoformat(),
        "days_since_joined": _safe_days_since(normalized_as_of_date, client.joined_on),
        "days_since_last_attendance": _safe_days_since(
            normalized_as_of_date,
            latest_attendance.visited_at.date() if latest_attendance else None,
        ),
        "attendances_7d": attendance_7d,
        "attendances_30d": attendance_30d,
        "attendances_90d": attendance_90d,
        "attendance_trend_30_vs_prev_30": float(round(attendance_trend, 6)),
        "bookings_30d": bookings_30d,
        "cancel_rate_90d": float(round(_safe_ratio(booking_stats_90d["canceled"], booking_stats_90d["total"]), 6)),
        "no_show_rate_90d": float(round(_safe_ratio(attendance_stats_90d["no_show"], attendance_stats_90d["total"]), 6)),
        "payments_90d_count": int(payments_90d_agg["total_count"] or 0),
        "payments_90d_sum": float(payments_90d_agg["total_amount"] or 0),
        "days_since_last_payment": _safe_days_since(
            normalized_as_of_date,
            latest_payment.paid_at.date() if latest_payment else None,
        ),
        "memberships_total": memberships_total,
        "days_to_membership_end": (
            (membership_snapshot.ends_on - normalized_as_of_date).days if membership_snapshot else -1
        ),
        "membership_auto_renew": int(bool(membership_snapshot.auto_renew)) if membership_snapshot else 0,
        "active_freeze_now": int(_active_freeze_now(client.id, normalized_as_of_date, as_of_end)),
        "interactions_30d": interactions_30d_queryset.count(),
        "retention_interactions_30d": interactions_30d_queryset.filter(
            kind_ref__code=INTERACTION_RETENTION_CODE
        ).count(),
        "branch": client.branch.name if client.branch_id else "",
        "client_status": _derive_client_status(client.id, normalized_as_of_date, as_of_end),
    }
    return feature_row


def build_feature_frame(as_of_dates: list[date]) -> "pd.DataFrame":
    try:
        import pandas as pd
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "pandas is required for build_feature_frame(). Add it to the environment before training."
        ) from exc

    if not as_of_dates:
        return pd.DataFrame(columns=CHURN_FEATURE_COLUMNS)

    rows: list[dict[str, Any]] = []
    clients = list(Client.objects.select_related("branch").order_by("id"))
    unique_dates = sorted({_normalize_as_of_date(as_of_date) for as_of_date in as_of_dates})
    for snapshot_date in unique_dates:
        for client in clients:
            if client_known_since_date(client) > snapshot_date:
                continue
            rows.append(build_client_features(client, snapshot_date))
    return pd.DataFrame(rows, columns=CHURN_FEATURE_COLUMNS)
