from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any

from django.conf import settings

from crm.models import MLModel


ARTIFACTS_DIRNAME = "artifacts"


def get_artifacts_dir() -> Path:
    artifacts_dir = Path(settings.BASE_DIR) / ARTIFACTS_DIRNAME
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    return artifacts_dir


def build_artifact_path(model_name: str, version: str) -> Path:
    safe_name = model_name.replace(" ", "_")
    return get_artifacts_dir() / f"{safe_name}_{version}.pkl"


def save_artifact(bundle: dict[str, Any], *, model_name: str, version: str) -> str:
    artifact_path = build_artifact_path(model_name, version)
    with artifact_path.open("wb") as fh:
        pickle.dump(bundle, fh)
    return str(artifact_path)


def load_artifact(*, model_name: str, version: str) -> dict[str, Any]:
    artifact_path = build_artifact_path(model_name, version)
    if not artifact_path.exists():
        raise FileNotFoundError(
            f"Model artifact not found: {artifact_path}. Run train_churn_model first for this MLModel."
        )
    with artifact_path.open("rb") as fh:
        return pickle.load(fh)


def next_model_version(model_name: str) -> str:
    versions = MLModel.objects.filter(name=model_name).values_list("version", flat=True)
    numeric_versions = []
    for version in versions:
        if version.startswith("v") and version[1:].isdigit():
            numeric_versions.append(int(version[1:]))
    return f"v{max(numeric_versions, default=0) + 1}"


def activate_model(*, model_name: str, task_type: str, version: str) -> MLModel:
    MLModel.objects.filter(task_type=task_type).update(is_active=False)
    model = MLModel.objects.create(name=model_name, task_type=task_type, version=version, is_active=True)
    return model


def get_active_model(task_type: str = MLModel.TASK_CHURN) -> MLModel:
    model = (
        MLModel.objects.filter(task_type=task_type, is_active=True)
        .order_by("-created_at", "-id")
        .first()
    )
    if not model:
        raise MLModel.DoesNotExist(f"Active MLModel for task_type={task_type!r} was not found.")
    return model
