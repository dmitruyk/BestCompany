"""Analytics reports, GCS key layout, and company isolation."""
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.agents.safe_fetch import public_https_refusal
from apps.ideas.analytics_reports import create_analytics_report, run_analytics_report
from apps.ideas.file_storage import build_storage_key, storage_backend_name
from apps.ideas.models import Company, CompanyAnalyticsReport, IdeaRequest


def test_safe_fetch_blocks_http_and_localhost() -> None:
    assert public_https_refusal("http://example.com") == "only https URLs are allowed"
    assert public_https_refusal("https://localhost/admin") is not None
    assert public_https_refusal("https://127.0.0.1/") is not None


@pytest.mark.django_db
def test_report_storage_key_includes_company_and_report(company) -> None:
    report = CompanyAnalyticsReport.objects.create(
        company=company,
        title="Pricing",
        direction="Compare CRM pricing",
    )
    key = build_storage_key(
        company, filename="sales.csv", report=report, source="user"
    )
    assert str(company.pk) in key
    assert str(report.pk) in key
    assert "/reports/" in key
    assert storage_backend_name() == "local"


@pytest.mark.django_db
def test_create_report_requires_data_or_search(company, user) -> None:
    report, err = create_analytics_report(
        company=company,
        direction="Market size for bakeries",
        user=user,
        search_web=False,
    )
    assert report is None
    assert err


@pytest.mark.django_db
def test_create_report_saves_upload(company, user, tmp_path, settings) -> None:
    settings.MEDIA_ROOT = tmp_path
    uploaded = SimpleUploadedFile("notes.txt", b"Q1 revenue 12", content_type="text/plain")
    report, err = create_analytics_report(
        company=company,
        direction="Summarize uploaded revenue notes",
        user=user,
        search_web=False,
        uploaded_files=[uploaded],
    )
    assert err is None
    assert report is not None
    assert report.source_mode == CompanyAnalyticsReport.SourceMode.UPLOADED
    stored = report.stored_files.get()
    assert stored.extracted_text.startswith("Q1 revenue")
    assert stored.storage_backend == "local"


@pytest.mark.django_db
def test_run_report_writes_markdown(company, user, tmp_path, settings) -> None:
    settings.MEDIA_ROOT = tmp_path
    report, err = create_analytics_report(
        company=company,
        direction="Bakery demand",
        user=user,
        search_web=False,
        uploaded_files=[
            SimpleUploadedFile("notes.txt", b"Demand rose in May", content_type="text/plain")
        ],
    )
    assert err is None

    class FakeOutput:
        title = "Bakery demand"
        executive_summary = "Demand rose in May."
        findings = ["May demand increased"]
        analysis = "Uploaded notes show a May increase."
        recommendations = ["Track June demand"]
        limitations = "Single uploaded note."
        confidence = 0.6
        sources = []
        report_markdown = "# Bakery demand\n\nDemand rose in May."

        def model_dump(self):
            return {}

    with patch(
        "apps.agents.agents._run_structured_output_direct",
        return_value=(FakeOutput(), {}),
    ), patch(
        "apps.agents.providers.get_model_for_idea",
        return_value=object(),
    ), patch(
        "apps.agents.providers.get_model_id_for_idea",
        return_value="gpt-4o-mini",
    ):
        outcome = run_analytics_report(report)

    report.refresh_from_db()
    assert outcome == "ready"
    assert report.status == CompanyAnalyticsReport.Status.READY
    assert "Demand rose" in report.report_markdown
    assert report.stored_files.filter(source="agent").exists()


@pytest.mark.django_db
def test_user_cannot_open_other_company_report(client, company, user, django_user_model) -> None:
    other = django_user_model.objects.create_user(username="other", password="test-pass-123")
    idea = IdeaRequest.objects.create(
        title="Other idea",
        prompt="Other",
        owner=other,
        status=IdeaRequest.Status.SUCCEEDED,
    )
    other_company = Company.objects.create(
        idea_request=idea,
        name="Other Co",
        owner=other,
        status=Company.Status.ACTIVE,
    )
    report = CompanyAnalyticsReport.objects.create(
        company=other_company,
        title="Secret",
        direction="Private",
        status=CompanyAnalyticsReport.Status.READY,
        report_markdown="secret",
    )
    client.force_login(user)
    detail = client.get(
        reverse(
            "company_report_detail",
            kwargs={"company_pk": other_company.pk, "report_pk": report.pk},
        ),
        HTTP_HOST="localhost",
    )
    download = client.get(
        reverse(
            "company_report_download",
            kwargs={"company_pk": other_company.pk, "report_pk": report.pk},
        ),
        HTTP_HOST="localhost",
    )
    own_list = client.get(
        reverse("company_reports", kwargs={"company_pk": company.pk}),
        HTTP_HOST="localhost",
    )
    assert detail.status_code == 404
    assert download.status_code == 404
    assert own_list.status_code == 200
