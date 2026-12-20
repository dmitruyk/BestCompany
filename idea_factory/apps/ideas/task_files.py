"""Create, list, and soft-delete company task files."""
from __future__ import annotations

from django.core.files.uploadedfile import UploadedFile

from apps.ideas.company_history import record_history
from apps.ideas.file_storage import (
    build_storage_key,
    extract_text_preview,
    read_bytes,
    save_bytes,
    validate_agent_file,
    validate_user_upload,
)
from apps.ideas.models import (
    Company,
    CompanyAgent,
    CompanyHistoryEntry,
    CompanyStoredFile,
    CompanyTask,
)

MAX_FILES_PER_TASK = 20


def task_file_context(task: CompanyTask, max_files: int = 8) -> str:
    files = list(task.stored_files.all()[:max_files])
    if not files:
        return ""
    lines = ["Files attached to this task:"]
    for stored in files:
        preview = (stored.extracted_text or "").strip()
        lines.append(
            f"- {stored.original_filename} ({stored.get_source_display()}, "
            f"{stored.file_size} bytes, key={stored.storage_key})"
        )
        if preview:
            lines.append(preview[:1500])
    return "\n".join(lines)


def save_user_task_file(
    *,
    company: Company,
    task: CompanyTask,
    uploaded: UploadedFile,
    user,
) -> tuple[CompanyStoredFile | None, str | None]:
    err = validate_user_upload(uploaded)
    if err:
        return None, err
    if task.stored_files.count() >= MAX_FILES_PER_TASK:
        return None, f"This task already has {MAX_FILES_PER_TASK} files."
    data = uploaded.read()
    key = build_storage_key(
        company, filename=uploaded.name, task=task, source="user"
    )
    backend = save_bytes(key, data, uploaded.content_type or "")
    stored = CompanyStoredFile.objects.create(
        company=company,
        task=task,
        source=CompanyStoredFile.Source.USER,
        uploaded_by_user=user if getattr(user, "is_authenticated", False) else None,
        original_filename=uploaded.name[:255],
        content_type=(uploaded.content_type or "")[:120],
        storage_key=key,
        storage_backend=backend,
        file_size=len(data),
        extracted_text=extract_text_preview(uploaded.name, data),
    )
    record_history(
        company,
        CompanyHistoryEntry.EntryType.FILE_UPLOADED,
        stored.original_filename,
        summary=f"Uploaded to task {task.title}",
        related_task=task,
        metadata={"storage_key": key, "backend": backend},
    )
    return stored, None


def save_agent_task_file(
    *,
    company: Company,
    task: CompanyTask,
    agent: CompanyAgent | None,
    filename: str,
    content: str,
    content_type: str = "text/markdown",
) -> tuple[CompanyStoredFile | None, str | None]:
    name = (filename or "notes.md").strip() or "notes.md"
    if "." not in name:
        name = f"{name}.md"
    err = validate_agent_file(name, content)
    if err:
        return None, err
    if task.stored_files.count() >= MAX_FILES_PER_TASK:
        return None, f"This task already has {MAX_FILES_PER_TASK} files."
    data = (content or "").encode("utf-8")
    key = build_storage_key(company, filename=name, task=task, source="agent")
    backend = save_bytes(key, data, content_type)
    stored = CompanyStoredFile.objects.create(
        company=company,
        task=task,
        source=CompanyStoredFile.Source.AGENT,
        created_by_agent=agent,
        original_filename=name[:255],
        content_type=(content_type or "text/markdown")[:120],
        storage_key=key,
        storage_backend=backend,
        file_size=len(data),
        extracted_text=(content or "")[:8000],
    )
    record_history(
        company,
        CompanyHistoryEntry.EntryType.FILE_UPLOADED,
        stored.original_filename,
        summary=f"Agent created file for task {task.title}",
        related_task=task,
        metadata={"storage_key": key, "backend": backend, "source": "agent"},
    )
    return stored, None


def download_stored_file(stored: CompanyStoredFile) -> bytes:
    return read_bytes(stored.storage_key, stored.storage_backend)


def soft_delete_stored_file(stored: CompanyStoredFile, user) -> None:
    stored.soft_delete(user)
    record_history(
        stored.company,
        CompanyHistoryEntry.EntryType.FILE_DELETED,
        stored.original_filename,
        summary="File soft-deleted; still visible to admins.",
        related_task=stored.task,
        metadata={"storage_key": stored.storage_key},
    )
