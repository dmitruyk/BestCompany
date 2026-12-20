"""Company analytics report views."""
from __future__ import annotations

import json
import logging
from io import BytesIO

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST
from django.utils.translation import gettext as _

from apps.core.access import get_company_for_user, is_app_admin, user_can_manage_company
from apps.core.assistant_markdown import render_assistant_markdown
from apps.ideas.analytics_reports import (
    create_analytics_report,
    restore_report,
    soft_delete_report,
    spawn_analytics_report_process,
)
from apps.ideas.file_storage import read_bytes
from apps.ideas.models import CompanyAnalyticsReport, CompanyStoredFile
from apps.ideas.task_web_research import web_search_available
from apps.web.company_workspace import build_company_workspace_context

logger = logging.getLogger(__name__)


def _report_for_user(request, company, report_pk):
    manager = (
        CompanyAnalyticsReport.all_objects
        if is_app_admin(request.user)
        else CompanyAnalyticsReport.objects
    )
    return get_object_or_404(manager, pk=report_pk, company=company)


@login_required
@require_http_methods(["GET"])
def company_reports(request: HttpRequest, company_pk: str) -> HttpResponse:
    company = get_company_for_user(request.user, company_pk)
    show_deleted = is_app_admin(request.user) and request.GET.get("deleted") == "1"
    if show_deleted:
        reports = CompanyAnalyticsReport.all_objects.filter(
            company=company, deleted_at__isnull=False
        )
    else:
        reports = company.analytics_reports.all()
    reports = reports.select_related("requested_by_user", "requested_by_agent")[:50]
    ctx = build_company_workspace_context(company, active_tab="reports")
    ctx.update(
        {
            "reports": reports,
            "show_deleted": show_deleted,
            "can_view_deleted": is_app_admin(request.user),
            "can_manage_company": user_can_manage_company(request.user, company),
            "web_search_available": web_search_available(),
        }
    )
    return render(request, "web/company_reports.html", ctx)


@login_required
@require_http_methods(["GET", "POST"])
def company_report_new(request: HttpRequest, company_pk: str) -> HttpResponse:
    company = get_company_for_user(request.user, company_pk)
    if not user_can_manage_company(request.user, company):
        messages.error(request, _("You do not have permission to request reports."))
        return redirect("company_reports", company_pk=company_pk)

    if request.method == "POST":
        previous = None
        previous_id = request.POST.get("previous_report", "").strip()
        if previous_id:
            previous = company.analytics_reports.filter(pk=previous_id).first()
        report, err = create_analytics_report(
            company=company,
            direction=request.POST.get("direction", ""),
            title=request.POST.get("title", ""),
            user=request.user,
            search_web=request.POST.get("search_web") == "on",
            uploaded_files=request.FILES.getlist("files"),
            input_notes=request.POST.get("input_notes", ""),
            previous_report=previous,
        )
        if err:
            messages.error(request, err)
        else:
            spawn_analytics_report_process(str(report.pk))
            messages.success(request, _("Report requested. Research is running."))
            return redirect(
                "company_report_detail",
                company_pk=company_pk,
                report_pk=report.pk,
            )

    ctx = build_company_workspace_context(company, active_tab="reports")
    ctx.update(
        {
            "web_search_available": web_search_available(),
            "previous_report": request.GET.get("rerun", ""),
        }
    )
    return render(request, "web/company_report_new.html", ctx)


@login_required
@require_http_methods(["GET"])
def company_report_detail(
    request: HttpRequest, company_pk: str, report_pk: str
) -> HttpResponse:
    company = get_company_for_user(request.user, company_pk)
    report = _report_for_user(request, company, report_pk)
    files = CompanyStoredFile.all_objects.filter(report=report, company=company)
    if not is_app_admin(request.user):
        files = files.filter(deleted_at__isnull=True)
    ctx = build_company_workspace_context(company, active_tab="reports")
    ctx.update(
        {
            "report": report,
            "files": files,
            "findings": _json_list(report.findings_json),
            "sources": _json_list(report.sources_json),
            "report_html": render_assistant_markdown(report.report_markdown)
            if report.report_markdown
            else "",
            "can_manage_company": user_can_manage_company(request.user, company),
            "can_view_deleted": is_app_admin(request.user),
            "pending": report.status
            in {
                CompanyAnalyticsReport.Status.QUEUED,
                CompanyAnalyticsReport.Status.RESEARCHING,
                CompanyAnalyticsReport.Status.WRITING,
            },
        }
    )
    return render(request, "web/company_report_detail.html", ctx)


@login_required
@require_http_methods(["GET"])
def company_report_status(
    request: HttpRequest, company_pk: str, report_pk: str
) -> JsonResponse:
    company = get_company_for_user(request.user, company_pk)
    report = _report_for_user(request, company, report_pk)
    return JsonResponse(
        {
            "id": str(report.pk),
            "status": report.status,
            "pending": report.status
            in {
                CompanyAnalyticsReport.Status.QUEUED,
                CompanyAnalyticsReport.Status.RESEARCHING,
                CompanyAnalyticsReport.Status.WRITING,
            },
            "error_message": report.error_message,
        }
    )


@login_required
@require_http_methods(["GET"])
def company_report_download(
    request: HttpRequest, company_pk: str, report_pk: str
) -> HttpResponse:
    company = get_company_for_user(request.user, company_pk)
    report = _report_for_user(request, company, report_pk)
    stored = (
        CompanyStoredFile.objects.filter(
            company=company,
            report=report,
            source=CompanyStoredFile.Source.AGENT,
        )
        .order_by("-created_at")
        .first()
    )
    if stored:
        data = read_bytes(stored.storage_key, stored.storage_backend)
        filename = stored.original_filename
        content_type = stored.content_type or "text/markdown"
    elif report.report_markdown:
        data = report.report_markdown.encode("utf-8")
        filename = f"{report.title[:60] or 'report'}.md"
        content_type = "text/markdown"
    else:
        messages.error(request, _("This report is not ready to download."))
        return redirect(
            "company_report_detail", company_pk=company_pk, report_pk=report_pk
        )
    return FileResponse(
        BytesIO(data),
        as_attachment=True,
        filename=filename,
        content_type=content_type,
    )


@login_required
@require_http_methods(["GET"])
def company_report_file_download(
    request: HttpRequest, company_pk: str, report_pk: str, file_pk: str
) -> HttpResponse:
    company = get_company_for_user(request.user, company_pk)
    report = _report_for_user(request, company, report_pk)
    manager = (
        CompanyStoredFile.all_objects
        if is_app_admin(request.user)
        else CompanyStoredFile.objects
    )
    stored = get_object_or_404(manager, pk=file_pk, company=company, report=report)
    data = read_bytes(stored.storage_key, stored.storage_backend)
    return FileResponse(
        BytesIO(data),
        as_attachment=True,
        filename=stored.original_filename,
        content_type=stored.content_type or "application/octet-stream",
    )


@login_required
@require_POST
def company_report_delete(
    request: HttpRequest, company_pk: str, report_pk: str
) -> HttpResponse:
    company = get_company_for_user(request.user, company_pk)
    if not user_can_manage_company(request.user, company):
        messages.error(request, _("You cannot delete this report."))
        return redirect(
            "company_report_detail", company_pk=company_pk, report_pk=report_pk
        )
    report = get_object_or_404(CompanyAnalyticsReport, pk=report_pk, company=company)
    soft_delete_report(report, request.user)
    messages.success(
        request,
        _("Report «%(title)s» deleted.") % {"title": report.title},
    )
    return redirect("company_reports", company_pk=company_pk)


@login_required
@require_POST
def company_report_restore(
    request: HttpRequest, company_pk: str, report_pk: str
) -> HttpResponse:
    company = get_company_for_user(request.user, company_pk)
    if not is_app_admin(request.user):
        messages.error(request, _("Only admins can restore deleted reports."))
        return redirect("company_reports", company_pk=company_pk)
    report = get_object_or_404(
        CompanyAnalyticsReport.all_objects, pk=report_pk, company=company
    )
    restore_report(report)
    messages.success(
        request,
        _("Report «%(title)s» restored.") % {"title": report.title},
    )
    return redirect(
        "company_report_detail", company_pk=company_pk, report_pk=report_pk
    )


def _json_list(raw: str) -> list:
    try:
        data = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []
