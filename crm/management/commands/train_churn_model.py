from __future__ import annotations

from datetime import date

from django.core.management.base import BaseCommand, CommandError

from crm.models import MLModel
from ml.churn.persistence import activate_model, next_model_version, save_artifact
from ml.churn.train import DEFAULT_MODEL_NAME, train_churn_logistic_regression


class Command(BaseCommand):
    help = "Train baseline churn model using logistic regression and register it in MLModel."

    def add_arguments(self, parser):
        parser.add_argument("--start", type=str, default=None)
        parser.add_argument("--end", type=str, default=None)
        parser.add_argument("--step-days", type=int, default=7)
        parser.add_argument("--horizon-days", type=int, default=30)
        parser.add_argument("--validation-fraction", type=float, default=0.2)
        parser.add_argument("--model-name", type=str, default=DEFAULT_MODEL_NAME)

    def handle(self, *args, **options):
        start = self._parse_date(options["start"], "start")
        end = self._parse_date(options["end"], "end")
        model_name = options["model_name"]

        self.stdout.write(
            f"[1/3] Training churn model `{model_name}` "
            f"(step_days={options['step_days']}, horizon_days={options['horizon_days']})…"
        )
        try:
            bundle = train_churn_logistic_regression(
                start=start,
                end=end,
                step_days=options["step_days"],
                horizon_days=options["horizon_days"],
                validation_fraction=options["validation_fraction"],
                progress=self.stdout.write,
            )
        except RuntimeError as exc:
            raise CommandError(str(exc)) from exc
        except ValueError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write("[2/3] Saving artifact and registering MLModel version…")
        version = next_model_version(model_name)
        artifact_path = save_artifact(bundle, model_name=model_name, version=version)
        model_record = activate_model(
            model_name=model_name,
            task_type=MLModel.TASK_CHURN,
            version=version,
        )

        metrics = bundle["metrics"]
        self.stdout.write("[3/3] Training pipeline complete.")
        self.stdout.write(
            self.style.SUCCESS(
                "Trained churn model: "
                f"name={model_record.name}, version={model_record.version}, "
                f"rows={bundle['dataset_rows']}, train={bundle['train_rows']}, valid={bundle['valid_rows']}, "
                f"roc_auc={metrics['roc_auc']}, precision={metrics['precision']}, "
                f"recall={metrics['recall']}, f1={metrics['f1']}, artifact={artifact_path}"
            )
        )

    def _parse_date(self, value: str | None, option_name: str) -> date | None:
        if not value:
            return None
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise CommandError(f"--{option_name} must be in YYYY-MM-DD format.") from exc
