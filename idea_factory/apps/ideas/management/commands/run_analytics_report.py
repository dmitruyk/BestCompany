"""Run one queued analytics report in a background process."""
import sys

from django.core.management.base import BaseCommand

from apps.agents.llm_settings import get_llm_settings_for_assistant, llm_env
from apps.ideas.analytics_reports import run_analytics_report
from apps.ideas.models import CompanyAnalyticsReport


class Command(BaseCommand):
    help = "Generate an analytics report (run_analytics_report <report_uuid>)"

    def add_arguments(self, parser):
        parser.add_argument("report_id", type=str)

    def handle(self, *args, **options):
        report_id = options["report_id"]
        try:
            report = CompanyAnalyticsReport.objects.select_related(
                "company", "company__idea_request"
            ).get(pk=report_id)
        except (CompanyAnalyticsReport.DoesNotExist, ValueError):
            self.stderr.write(f"Report {report_id} not found")
            sys.exit(1)

        cfg = get_llm_settings_for_assistant(report.company.idea_request)
        with llm_env(cfg):
            outcome = run_analytics_report(report)
        self.stdout.write(f"Analytics report {report_id}: {outcome}")
