from __future__ import annotations

from datetime import date

from django.core.management.base import BaseCommand, CommandError

from crm.models import MLModel
from ml.churn.score import score_clients


class Command(BaseCommand):
    help = "Score clients with the active churn model and write probabilities into MLResult."

    def add_arguments(self, parser):
        parser.add_argument("--as-of-date", type=str, default=None)

    def handle(self, *args, **options):
        as_of_date = self._parse_date(options["as_of_date"])
        self.stdout.write("[1/2] Starting churn scoring…")
        try:
            result = score_clients(as_of_date=as_of_date, progress=self.stdout.write)
        except RuntimeError as exc:
            raise CommandError(str(exc)) from exc
        except (FileNotFoundError, ValueError, MLModel.DoesNotExist) as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write("[2/2] Scoring pipeline complete.")
        self.stdout.write(
            self.style.SUCCESS(
                "Scored churn probabilities: "
                f"model={result['model'].name}:{result['model'].version}, "
                f"rows={result['scored_rows']}, as_of_date={result['as_of_date']}"
            )
        )

    def _parse_date(self, value: str | None) -> date | None:
        if not value:
            return None
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise CommandError("--as-of-date must be in YYYY-MM-DD format.") from exc
