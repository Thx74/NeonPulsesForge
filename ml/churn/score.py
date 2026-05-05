from __future__ import annotations

import json
from decimal import Decimal
from typing import Any, Callable

from django.utils import timezone

from crm.models import Client, MLResult

from .features import build_client_features, client_known_since_date
from .persistence import get_active_model, load_artifact
from .schema import CHURN_FEATURE_COLUMNS, CHURN_MODEL_FEATURE_COLUMNS

ProgressCallback = Callable[[str], None]


def _import_pandas():
    try:
        import pandas as pd
    except ModuleNotFoundError as exc:
        raise RuntimeError("pandas is required for churn scoring. Install project ML dependencies first.") from exc
    return pd


def risk_band(score: float) -> str:
    if score >= 0.65:
        return "high"
    if score >= 0.35:
        return "medium"
    return "low"


def _dense_row(values) -> list[float]:
    if hasattr(values, "toarray"):
        return values.toarray()[0].tolist()
    if hasattr(values, "tolist"):
        dense = values.tolist()
        return dense[0] if dense and isinstance(dense[0], list) else dense
    return list(values)


def _json_safe(value):
    if hasattr(value, "item"):
        return value.item()
    return value


def top_logistic_factors(bundle: dict[str, Any], feature_frame, row_index: int, *, limit: int = 5) -> list[dict[str, Any]]:
    pipeline = bundle["pipeline"]
    feature_names = bundle["transformed_feature_names"]
    transformed = pipeline.named_steps["preprocessor"].transform(feature_frame.iloc[[row_index]])
    dense_values = _dense_row(transformed)
    coefficients = pipeline.named_steps["model"].coef_[0].tolist()
    contributions = []
    for feature_name, encoded_value, coefficient in zip(feature_names, dense_values, coefficients):
        contribution = float(encoded_value) * float(coefficient)
        if contribution == 0:
            continue
        contributions.append(
            {
                "feature": feature_name,
                "encoded_value": round(float(encoded_value), 6),
                "coefficient": round(float(coefficient), 6),
                "contribution": round(contribution, 6),
            }
        )
    contributions.sort(key=lambda item: abs(item["contribution"]), reverse=True)
    return contributions[:limit]


def build_scoring_frame(*, clients, as_of_date):
    pd = _import_pandas()
    rows = []
    for client in clients:
        if client_known_since_date(client) > as_of_date:
            continue
        rows.append(build_client_features(client, as_of_date))
    return pd.DataFrame(rows, columns=CHURN_FEATURE_COLUMNS)


def score_clients(*, as_of_date=None, progress: ProgressCallback | None = None) -> dict[str, Any]:
    scoring_date = as_of_date or timezone.localdate()
    if progress:
        progress(f"Loading active churn model for as_of_date={scoring_date.isoformat()}…")
    model_record = get_active_model()
    bundle = load_artifact(model_name=model_record.name, version=model_record.version)

    if progress:
        progress("Building scoring feature frame…")
    clients = list(Client.objects.select_related("branch").order_by("id"))
    feature_frame = build_scoring_frame(clients=clients, as_of_date=scoring_date)
    if feature_frame.empty:
        MLResult.objects.filter(model=model_record).delete()
        if progress:
            progress("No eligible clients found for scoring.")
        return {"model": model_record, "scored_rows": 0, "as_of_date": scoring_date.isoformat()}

    if progress:
        progress(f"Running probability inference for {len(feature_frame)} clients…")
    pipeline = bundle["pipeline"]
    probabilities = pipeline.predict_proba(feature_frame[list(CHURN_MODEL_FEATURE_COLUMNS)])[:, 1]

    if progress:
        progress("Persisting scores into MLResult…")
    MLResult.objects.filter(model=model_record).delete()
    results = []
    for row_index, (_, row) in enumerate(feature_frame.iterrows()):
        probability = float(probabilities[row_index])
        feature_snapshot = {
            column: _json_safe(row[column]) for column in CHURN_FEATURE_COLUMNS if column not in {"client_id"}
        }
        raw_payload = {
            "as_of_date": scoring_date.isoformat(),
            "risk_band": risk_band(probability),
            "top_factors": top_logistic_factors(bundle, feature_frame[list(CHURN_MODEL_FEATURE_COLUMNS)], row_index),
            "features_snapshot": feature_snapshot,
            "model_version": model_record.version,
        }
        results.append(
            MLResult(
                model=model_record,
                client_id=int(row["client_id"]),
                churn_score=Decimal(str(round(probability, 2))),
                segment_label="",
                recommendation_plan=None,
                raw_json=json.dumps(raw_payload, ensure_ascii=False),
            )
        )
    MLResult.objects.bulk_create(results, batch_size=500)
    if progress:
        progress(f"Scoring finished: wrote {len(results)} rows.")

    return {
        "model": model_record,
        "scored_rows": len(results),
        "as_of_date": scoring_date.isoformat(),
    }
