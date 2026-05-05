from __future__ import annotations

CHURN_CATEGORICAL_FEATURES = (
    "branch",
    "client_status",
)

CHURN_NUMERIC_FEATURES = (
    "days_since_joined",
    "days_since_last_attendance",
    "attendances_7d",
    "attendances_30d",
    "attendances_90d",
    "attendance_trend_30_vs_prev_30",
    "bookings_30d",
    "cancel_rate_90d",
    "no_show_rate_90d",
    "payments_90d_count",
    "payments_90d_sum",
    "days_since_last_payment",
    "memberships_total",
    "days_to_membership_end",
    "membership_auto_renew",
    "active_freeze_now",
    "interactions_30d",
    "retention_interactions_30d",
)

CHURN_ID_COLUMNS = (
    "client_id",
    "as_of_date",
)

CHURN_TARGET_COLUMN = "target_churn_30d"

CHURN_FEATURE_COLUMNS = CHURN_ID_COLUMNS + CHURN_NUMERIC_FEATURES + CHURN_CATEGORICAL_FEATURES
CHURN_MODEL_FEATURE_COLUMNS = CHURN_NUMERIC_FEATURES + CHURN_CATEGORICAL_FEATURES
CHURN_TRAINING_COLUMNS = CHURN_FEATURE_COLUMNS + (CHURN_TARGET_COLUMN,)
