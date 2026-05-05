from __future__ import annotations

from datetime import date, timedelta
from typing import Callable

from django.db.models import Max
from django.utils import timezone

from crm.models import Attendance, Booking, Client, Interaction, Membership, Payment

from .features import build_client_features, client_known_since_date
from .schema import CHURN_TARGET_COLUMN, CHURN_TRAINING_COLUMNS
from .targets import DEFAULT_CHURN_HORIZON_DAYS, build_churn_target

ProgressCallback = Callable[[str], None]


def _latest_observed_date() -> date:
    candidate_dates: list[date] = []
    client_joined_max = Client.objects.exclude(joined_on__isnull=True).aggregate(max_date=Max("joined_on"))["max_date"]
    if client_joined_max:
        candidate_dates.append(client_joined_max)

    for model, field in (
        (Attendance, "visited_at"),
        (Booking, "booked_at"),
        (Payment, "paid_at"),
        (Membership, "created_at"),
        (Interaction, "occurred_at"),
        (Client, "created_at"),
    ):
        value = model.objects.aggregate(max_date=Max(field))["max_date"]
        if value:
            candidate_dates.append(value.date() if hasattr(value, "date") else value)

    return max(candidate_dates) if candidate_dates else timezone.localdate()


def _earliest_client_date() -> date:
    clients = Client.objects.all()
    if not clients.exists():
        return timezone.localdate()
    return min(client_known_since_date(client) for client in clients.only("joined_on", "created_at"))


def generate_observation_dates(start: date, end: date, step_days: int = 7) -> list[date]:
    if step_days <= 0:
        raise ValueError("step_days must be positive.")
    if end < start:
        return []

    dates: list[date] = []
    current = start
    while current <= end:
        dates.append(current)
        current += timedelta(days=step_days)
    return dates


def build_training_dataset(
    *,
    start: date | None = None,
    end: date | None = None,
    step_days: int = 7,
    horizon_days: int = DEFAULT_CHURN_HORIZON_DAYS,
    progress: ProgressCallback | None = None,
) -> "pd.DataFrame":
    try:
        import pandas as pd
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "pandas is required for build_training_dataset(). Add it to the environment before training."
        ) from exc

    if step_days <= 0:
        raise ValueError("step_days must be positive.")
    if horizon_days <= 0:
        raise ValueError("horizon_days must be positive.")

    inferred_start = _earliest_client_date()
    latest_observed = _latest_observed_date()
    inferred_safe_end = latest_observed - timedelta(days=horizon_days)

    effective_start = start or inferred_start
    effective_end = min(end or inferred_safe_end, inferred_safe_end)
    if effective_end < effective_start:
        if progress:
            progress(
                f"Dataset window is empty: start={effective_start.isoformat()}, end={effective_end.isoformat()}."
            )
        return pd.DataFrame(columns=CHURN_TRAINING_COLUMNS)

    observation_dates = generate_observation_dates(effective_start, effective_end, step_days=step_days)
    clients = list(Client.objects.select_related("branch").order_by("id"))
    total_dates = len(observation_dates)
    total_clients = len(clients)
    if progress:
        progress(
            "Dataset build started: "
            f"dates={total_dates}, clients={total_clients}, "
            f"start={effective_start.isoformat()}, end={effective_end.isoformat()}, "
            f"step_days={step_days}, horizon_days={horizon_days}."
        )

    rows: list[dict] = []
    progress_interval = max(1, total_dates // 10) if total_dates else 1
    processed_rows = 0
    for index, snapshot_date in enumerate(observation_dates, start=1):
        snapshot_rows_before = len(rows)
        for client in clients:
            if client_known_since_date(client) > snapshot_date:
                continue
            feature_row = build_client_features(client, snapshot_date)
            feature_row[CHURN_TARGET_COLUMN] = build_churn_target(
                client.id,
                snapshot_date,
                horizon_days=horizon_days,
            )
            rows.append(feature_row)
        processed_rows = len(rows)
        if progress and (index == 1 or index == total_dates or index % progress_interval == 0):
            progress(
                "Dataset progress: "
                f"date_index={index}/{total_dates}, "
                f"snapshot_date={snapshot_date.isoformat()}, "
                f"snapshot_rows={processed_rows - snapshot_rows_before}, "
                f"total_rows={processed_rows}."
            )

    if progress:
        progress(f"Dataset build finished: total_rows={processed_rows}.")
    return pd.DataFrame(rows, columns=CHURN_TRAINING_COLUMNS)
