"""Churn modeling package."""

from .dataset import build_training_dataset, generate_observation_dates
from .features import build_client_features, build_feature_frame
from .score import risk_band, score_clients
from .targets import build_churn_target
from .train import train_churn_logistic_regression

__all__ = [
    "build_churn_target",
    "build_client_features",
    "build_feature_frame",
    "generate_observation_dates",
    "build_training_dataset",
    "train_churn_logistic_regression",
    "score_clients",
    "risk_band",
]
