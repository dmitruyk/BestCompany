"""Calendar slice for LLM context (agents and company assistant)."""
from __future__ import annotations

from datetime import date, timedelta

from django.urls import reverse
from django.utils import timezone

from apps.core.public_urls import public_absolute_url
from apps.ideas.models import Company, CompanyCalendarAction

_OPEN_STATUSES = (
    CompanyCalendarAction.ActionStatus.PLANNED,
    CompanyCalendarAction.ActionStatus.IN_PROGRESS,
)


def get_company_start_date(company: Company) -> date:
    """Date when company was created — calendar context starts from this day."""
    created = company.created_at
    if timezone.is_naive(created):
        return created.date()
    return timezone.localtime(created).date()


def _company_pk(company: Company) -> str:
    return str(company.pk)


def _is_open(entry: CompanyCalendarAction) -> bool:
    return entry.status in _OPEN_STATUSES


def _entry_timing(entry: CompanyCalendarAction, today: date) -> dict[str, bool | int | None]:
    """Timing flags for an open calendar entry relative to today."""
    if not _is_open(entry):
        return {"overdue": False, "due_today": False, "days_from_today": None}
    delta = (entry.action_date - today).days
    if delta < 0:
        return {"overdue": True, "due_today": False, "days_from_today": delta}
    if delta == 0:
        return {"overdue": False, "due_today": True, "days_from_today": 0}
    return {"overdue": False, "due_today": False, "days_from_today": delta}


def _calendar_day_url(company: Company, action_date: date) -> str:
    path = reverse(
        "company_calendar_date",
        kwargs={
            "company_pk": _company_pk(company),
            "year": action_date.year,
            "month": action_date.month,
            "day": action_date.day,
        },
    )
    return public_absolute_url(path)


def _format_entry_lines(
    company: Company,
    entry: CompanyCalendarAction,
    today: date,
    *,
    compact: bool,
) -> list[str]:
    timing = _entry_timing(entry, today)
    day_url = _calendar_day_url(company, entry.action_date)
    timing_bits: list[str] = []
    if timing["overdue"]:
        days = abs(int(timing["days_from_today"] or 0))
        timing_bits.append(f"OVERDUE by {days} day{'s' if days != 1 else ''}")
    elif timing["due_today"]:
        timing_bits.append("DUE TODAY")
    elif timing["days_from_today"] is not None and timing["days_from_today"] > 0:
        d = int(timing["days_from_today"])
        timing_bits.append(f"in {d} day{'s' if d != 1 else ''}")

    header = (
        f"- id={entry.pk} | {entry.action_date.isoformat()} | {entry.title} "
        f"[{entry.status} / {entry.get_status_display()}]"
    )
    if timing_bits:
        header += f" | {' | '.join(timing_bits)}"
    lines = [header, f"  Day view: {day_url}"]

    if compact:
        if entry.description:
            desc = entry.description[:100] + ("..." if len(entry.description) > 100 else "")
            lines.append(f"  {desc}")
        if entry.completion_notes and entry.status == CompanyCalendarAction.ActionStatus.DONE:
            notes = entry.completion_notes[:80] + (
                "..." if len(entry.completion_notes) > 80 else ""
            )
            lines.append(f"  Done notes: {notes}")
        return lines

    if entry.description:
        lines.append(f"  Description: {entry.description[:800]}")
    if entry.completion_notes:
        lines.append(f"  Completion notes: {entry.completion_notes[:500]}")
    if entry.google_event_id:
        synced = entry.google_calendar_synced_at
        synced_str = timezone.localtime(synced).isoformat() if synced else "unknown"
        lines.append(f"  Google Calendar: synced (event_id set, last sync {synced_str})")
    else:
        lines.append("  Google Calendar: not linked")

    if entry.action_proposal_id:
        proposal = entry.action_proposal
        if proposal is None:
            lines.append(
                f"  Linked discussion action: proposal id {entry.action_proposal_id} (removed)"
            )
        else:
            disc = proposal.discussion
            disc_path = reverse(
                "director_discussion_detail",
                kwargs={
                    "company_pk": _company_pk(company),
                    "discussion_pk": str(disc.pk),
                },
            )
            by = proposal.proposed_by.name if proposal.proposed_by_id else "Director"
            lines.append(
                f"  From discussion: {disc.topic[:120]} "
                f"[{disc.get_status_display()}]"
            )
            lines.append(
                f"  Proposal: {proposal.action_type} "
                f"[{proposal.get_status_display()}] by {by}"
            )
            lines.append(f"  Discussion link: {public_absolute_url(disc_path)}")
            if proposal.rationale:
                lines.append(f"  Proposal rationale: {proposal.rationale[:400]}")

    lines.append(f"  Created: {entry.created_at.isoformat()}")
    lines.append(f"  Updated: {entry.updated_at.isoformat()}")
    return lines


def _calendar_queryset(company: Company, start: date, end: date):
    return (
        CompanyCalendarAction.objects.filter(
            company=company,
            action_date__gte=start,
            action_date__lte=end,
        )
        .select_related(
            "action_proposal",
            "action_proposal__discussion",
            "action_proposal__proposed_by",
        )
        .order_by("action_date", "title")
    )


def build_calendar_context(company: Company, *, horizon_days: int = 30, max_entries: int = 60) -> str:
    """Build compact calendar context from company start through the near future."""
    start_date = get_company_start_date(company)
    today = timezone.localdate()
    end = today + timedelta(days=horizon_days)
    entries = list(_calendar_queryset(company, start_date, end)[:max_entries])
    if not entries:
        return "No calendar actions on record yet."
    lines = [f"Calendar from {start_date} (company start) through {end}:"]
    for entry in entries:
        lines.extend(_format_entry_lines(company, entry, today, compact=True))
    return "\n".join(lines)


def build_assistant_calendar_context(
    company: Company,
    *,
    horizon_past_days: int = 60,
    horizon_future_days: int = 45,
    max_entries: int = 80,
) -> str:
    """Full calendar context for the company assistant (overdue flags, links, proposal links)."""
    today = timezone.localdate()
    start_date = max(
        get_company_start_date(company),
        today - timedelta(days=horizon_past_days),
    )
    end = today + timedelta(days=horizon_future_days)
    entries = list(_calendar_queryset(company, start_date, end)[:max_entries])

    open_qs = company.calendar_actions.exclude(
        status__in=[
            CompanyCalendarAction.ActionStatus.DONE,
            CompanyCalendarAction.ActionStatus.DEFERRED,
        ]
    )
    overdue_entries = list(
        open_qs.filter(action_date__lt=today).order_by("action_date", "title")
    )
    due_today_entries = list(
        open_qs.filter(action_date=today).order_by("title")
    )
    upcoming_entries = list(
        open_qs.filter(action_date__gt=today, action_date__lte=end).order_by(
            "action_date", "title"
        )[:20]
    )

    cal_path = reverse("company_calendar", kwargs={"company_pk": _company_pk(company)})
    lines = [
        f"Today: {today.isoformat()} ({today.strftime('%A')})",
        f"Calendar month view: {public_absolute_url(cal_path)}",
        "",
        "## Summary",
        f"Open actions (not Done/Deferred): {open_qs.count()}",
        f"Overdue (scheduled before today, still open): {len(overdue_entries)}",
        f"Due today (still open): {len(due_today_entries)}",
        (
            "IMPORTANT: Items with OVERDUE in the list below need status updated "
            "(Done, In Progress, or Deferred) on their day view — do not describe them as upcoming."
        ),
    ]

    if overdue_entries:
        lines.append("")
        lines.append("### Overdue actions")
        for entry in overdue_entries:
            timing = _entry_timing(entry, today)
            days = abs(int(timing["days_from_today"] or 0))
            lines.append(
                f"- {entry.action_date.isoformat()}: {entry.title} "
                f"[{entry.get_status_display()}] — {days} day(s) overdue | "
                f"{_calendar_day_url(company, entry.action_date)}"
            )

    if due_today_entries:
        lines.append("")
        lines.append("### Due today")
        for entry in due_today_entries:
            lines.append(
                f"- {entry.title} [{entry.get_status_display()}] | "
                f"{_calendar_day_url(company, entry.action_date)}"
            )

    if upcoming_entries:
        lines.append("")
        lines.append("### Upcoming open actions (next dates)")
        for entry in upcoming_entries:
            timing = _entry_timing(entry, today)
            d = int(timing["days_from_today"] or 0)
            lines.append(
                f"- {entry.action_date.isoformat()}: {entry.title} "
                f"[{entry.get_status_display()}] — in {d} day(s)"
            )

    if not entries:
        lines.append("")
        lines.append("No calendar entries in the queried date range.")
        return "\n".join(lines)

    lines.append("")
    lines.append(
        f"## All entries ({start_date} through {end}, showing {len(entries)}, full detail)"
    )
    for entry in entries:
        lines.extend(_format_entry_lines(company, entry, today, compact=False))

    if len(entries) >= max_entries:
        lines.append(f"(Truncated at {max_entries} entries — ask about a specific date if needed.)")

    return "\n".join(lines)
