from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .dataset import build_training_dataset
from .schema import (
    CHURN_CATEGORICAL_FEATURES,
    CHURN_FEATURE_COLUMNS,
    CHURN_MODEL_FEATURE_COLUMNS,
    CHURN_NUMERIC_FEATURES,
    CHURN_TARGET_COLUMN,
)


DEFAULT_MODEL_NAME = "churn_logreg"
ProgressCallback = Callable[[str], None]


@dataclass(frozen=True)
class TimeSplit:
    train_frame: Any
    valid_frame: Any
    train_dates: list[str]
    valid_dates: list[str]


def _import_training_stack():
    try:
        from sklearn.compose import ColumnTransformer
        from sklearn.impute import SimpleImputer
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import OneHotEncoder, StandardScaler
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "scikit-learn is required for churn training. Install project ML dependencies first."
        ) from exc

    return {
        "ColumnTransformer": ColumnTransformer,
        "SimpleImputer": SimpleImputer,
        "LogisticRegression": LogisticRegression,
        "Pipeline": Pipeline,
        "OneHotEncoder": OneHotEncoder,
        "StandardScaler": StandardScaler,
        "roc_auc_score": roc_auc_score,
        "precision_score": precision_score,
        "recall_score": recall_score,
        "f1_score": f1_score,
    }


def time_based_split(dataset, *, validation_fraction: float = 0.2) -> TimeSplit:
    if dataset.empty:
        raise ValueError("Training dataset is empty.")
    if "as_of_date" not in dataset.columns:
        raise ValueError("Training dataset must include as_of_date.")

    unique_dates = sorted(dataset["as_of_date"].astype(str).unique().tolist())
    if len(unique_dates) < 2:
        raise ValueError("Time-based split requires at least two distinct observation dates.")

    valid_dates_count = max(1, int(round(len(unique_dates) * validation_fraction)))
    valid_dates_count = min(valid_dates_count, len(unique_dates) - 1)
    train_dates = unique_dates[:-valid_dates_count]
    valid_dates = unique_dates[-valid_dates_count:]

    train_frame = dataset[dataset["as_of_date"].astype(str).isin(train_dates)].copy()
    valid_frame = dataset[dataset["as_of_date"].astype(str).isin(valid_dates)].copy()
    if train_frame.empty or valid_frame.empty:
        raise ValueError("Time-based split produced an empty train or validation frame.")

    return TimeSplit(
        train_frame=train_frame,
        valid_frame=valid_frame,
        train_dates=train_dates,
        valid_dates=valid_dates,
    )


def build_logistic_pipeline():
    stack = _import_training_stack()
    numeric_transformer = stack["Pipeline"](
        steps=[
            ("imputer", stack["SimpleImputer"](strategy="constant", fill_value=-1)),
            ("scaler", stack["StandardScaler"]()),
        ]
    )
    categorical_transformer = stack["Pipeline"](
        steps=[
            ("imputer", stack["SimpleImputer"](strategy="constant", fill_value="unknown")),
            ("onehot", stack["OneHotEncoder"](handle_unknown="ignore")),
        ]
    )
    preprocessor = stack["ColumnTransformer"](
        transformers=[
            ("num", numeric_transformer, list(CHURN_NUMERIC_FEATURES)),
            ("cat", categorical_transformer, list(CHURN_CATEGORICAL_FEATURES)),
        ]
    )
    return stack["Pipeline"](
        steps=[
            ("preprocessor", preprocessor),
            (
                "model",
                stack["LogisticRegression"](
                    max_iter=1000,
                    class_weight="balanced",
                    solver="liblinear",
                    random_state=42,
                ),
            ),
        ]
    )


def _compute_metrics(y_true, probabilities, predictions) -> dict[str, float]:
    stack = _import_training_stack()
    return {
        "roc_auc": float(round(stack["roc_auc_score"](y_true, probabilities), 6)),
        "precision": float(round(stack["precision_score"](y_true, predictions, zero_division=0), 6)),
        "recall": float(round(stack["recall_score"](y_true, predictions, zero_division=0), 6)),
        "f1": float(round(stack["f1_score"](y_true, predictions, zero_division=0), 6)),
    }


def train_churn_logistic_regression(
    *,
    start=None,
    end=None,
    step_days: int = 7,
    horizon_days: int = 30,
    validation_fraction: float = 0.2,
    progress: ProgressCallback | None = None,
) -> dict[str, Any]:
    if progress:
        progress("Building training dataset…")
    dataset = build_training_dataset(
        start=start,
        end=end,
        step_days=step_days,
        horizon_days=horizon_days,
        progress=progress,
    )
    if progress:
        progress(f"Dataset ready: rows={len(dataset)}. Preparing time-based split…")
    split = time_based_split(dataset, validation_fraction=validation_fraction)
    if progress:
        progress(
            f"Split ready: train_rows={len(split.train_frame)}, valid_rows={len(split.valid_frame)}, "
            f"train_dates={len(split.train_dates)}, valid_dates={len(split.valid_dates)}."
        )

    X_train = split.train_frame[list(CHURN_MODEL_FEATURE_COLUMNS)]
    y_train = split.train_frame[CHURN_TARGET_COLUMN]
    X_valid = split.valid_frame[list(CHURN_MODEL_FEATURE_COLUMNS)]
    y_valid = split.valid_frame[CHURN_TARGET_COLUMN]

    if len(set(y_train.tolist())) < 2 or len(set(y_valid.tolist())) < 2:
        raise ValueError("Both train and validation splits must contain positive and negative classes.")

    if progress:
        progress("Fitting logistic regression pipeline…")
    pipeline = build_logistic_pipeline()
    pipeline.fit(X_train, y_train)

    if progress:
        progress("Evaluating validation metrics…")
    valid_probabilities = pipeline.predict_proba(X_valid)[:, 1]
    valid_predictions = (valid_probabilities >= 0.5).astype(int)
    metrics = _compute_metrics(y_valid, valid_probabilities, valid_predictions)

    preprocessor = pipeline.named_steps["preprocessor"]
    feature_names_out = preprocessor.get_feature_names_out().tolist()
    if progress:
        progress(
            "Training finished: "
            f"roc_auc={metrics['roc_auc']}, precision={metrics['precision']}, "
            f"recall={metrics['recall']}, f1={metrics['f1']}."
        )

    return {
        "pipeline": pipeline,
        "model_type": "logistic_regression",
        "task_type": "churn",
        "metrics": metrics,
        "dataset_rows": int(len(dataset)),
        "train_rows": int(len(split.train_frame)),
        "valid_rows": int(len(split.valid_frame)),
        "train_dates": split.train_dates,
        "valid_dates": split.valid_dates,
        "feature_columns": list(CHURN_MODEL_FEATURE_COLUMNS),
        "numeric_features": list(CHURN_NUMERIC_FEATURES),
        "categorical_features": list(CHURN_CATEGORICAL_FEATURES),
        "transformed_feature_names": feature_names_out,
        "horizon_days": horizon_days,
        "step_days": step_days,
    }
