"""Company-scoped file storage on GCS, S3, or local media."""
from __future__ import annotations

import logging
import os
import re
import uuid
from pathlib import Path

from django.conf import settings
from django.utils.text import slugify

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_AGENT_FILE_CHARS = 100_000
GCS_OBJECT_PREFIX = "idea-factory"
ALLOWED_USER_EXTENSIONS = {
    ".pdf",
    ".txt",
    ".md",
    ".csv",
    ".json",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".docx",
    ".xlsx",
}
ALLOWED_AGENT_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".html"}
TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".html"}

_gcs_client = None


def gcs_configured() -> bool:
    return bool(_gcs_bucket_name() and _gcs_credentials_path())


def s3_configured() -> bool:
    return bool(os.environ.get("AWS_STORAGE_BUCKET_NAME", "").strip())


def storage_backend_name() -> str:
    if gcs_configured():
        return "gcs"
    if s3_configured():
        return "s3"
    return "local"


def company_storage_prefix(company) -> str:
    slug = slugify(company.name) or "company"
    return f"companies/{company.pk}/{slug}"


def build_storage_key(
    company,
    *,
    filename: str,
    task=None,
    report=None,
    source: str = "user",
) -> str:
    safe_name = _safe_filename(filename)
    file_id = uuid.uuid4()
    prefix = company_storage_prefix(company)
    if report is not None:
        folder = "agent" if source == "agent" else "user"
        return f"{prefix}/reports/{report.pk}/{folder}/{file_id}_{safe_name}"
    if task is not None:
        folder = "agent" if source == "agent" else "user"
        return f"{prefix}/tasks/{task.pk}/{folder}/{file_id}_{safe_name}"
    return f"{prefix}/files/{file_id}_{safe_name}"


def save_bytes(storage_key: str, data: bytes, content_type: str = "") -> str:
    """Write bytes to GCS, S3, or local media. Returns backend name."""
    _reject_unsafe_key(storage_key)
    backend = storage_backend_name()
    if backend == "gcs":
        blob = _gcs_bucket().blob(_gcs_object_name(storage_key))
        blob.upload_from_string(
            data, content_type=content_type or "application/octet-stream"
        )
        return "gcs"
    if backend == "s3":
        _s3_client().put_object(
            Bucket=_bucket(),
            Key=storage_key,
            Body=data,
            ContentType=content_type or "application/octet-stream",
        )
        return "s3"
    path = _local_path(storage_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return "local"


def read_bytes(storage_key: str, backend: str | None = None) -> bytes:
    _reject_unsafe_key(storage_key)
    backend = backend or storage_backend_name()
    if backend == "gcs":
        blob = _gcs_bucket().blob(_gcs_object_name(storage_key))
        return blob.download_as_bytes()
    if backend == "s3" or (backend not in {"local", "gcs"} and s3_configured()):
        obj = _s3_client().get_object(Bucket=_bucket(), Key=storage_key)
        return obj["Body"].read()
    return _local_path(storage_key).read_bytes()


def extract_text_preview(filename: str, data: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        from apps.ideas.pdf_utils import extract_text_from_pdf_bytes

        return extract_text_from_pdf_bytes(data)[:8000]
    if ext not in TEXT_EXTENSIONS:
        return ""
    try:
        return data.decode("utf-8")[:8000]
    except UnicodeDecodeError:
        return ""


def validate_user_upload(uploaded) -> str | None:
    name = getattr(uploaded, "name", "") or ""
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_USER_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_USER_EXTENSIONS))
        return f"File type not allowed. Use: {allowed}"
    size = getattr(uploaded, "size", 0) or 0
    if size > MAX_UPLOAD_BYTES:
        return "File is larger than 10 MB."
    return None


def validate_agent_file(filename: str, content: str) -> str | None:
    ext = Path(filename).suffix.lower() or ".md"
    if ext not in ALLOWED_AGENT_EXTENSIONS:
        return "Agents may only create text files (.txt, .md, .csv, .json, .html)."
    if len(content or "") > MAX_AGENT_FILE_CHARS:
        return "Agent file is too large."
    return None


def _safe_filename(filename: str) -> str:
    base = os.path.basename(filename or "file")
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._") or "file"
    return cleaned[:180]


def _reject_unsafe_key(storage_key: str) -> None:
    key = (storage_key or "").replace("\\", "/")
    if not key or key.startswith("/") or ".." in key.split("/"):
        raise ValueError("Invalid storage key")


def _bucket() -> str:
    return os.environ.get("AWS_STORAGE_BUCKET_NAME", "").strip()


def _local_path(storage_key: str) -> Path:
    return Path(settings.MEDIA_ROOT) / storage_key


def _gcs_bucket_name() -> str:
    return (
        os.environ.get("GS_BUCKET_NAME", "").strip()
        or os.environ.get("GOOGLE_STORAGE_BUCKET_NAME", "").strip()
    )


def _gcs_credentials_path() -> str:
    raw = (
        os.environ.get("GS_CREDENTIALS_FILE", "").strip()
        or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
    )
    if not raw:
        return ""
    path = Path(raw)
    if not path.is_absolute():
        path = Path(settings.BASE_DIR) / path
    return str(path) if path.is_file() else ""


def _gcs_object_name(storage_key: str) -> str:
    return f"{GCS_OBJECT_PREFIX}/{storage_key.lstrip('/')}"


def _gcs_bucket():
    global _gcs_client
    try:
        from google.cloud import storage
        from google.oauth2 import service_account
    except ImportError as e:
        raise RuntimeError(
            "GCS storage requires google-cloud-storage. "
            "Install it with: pip install google-cloud-storage"
        ) from e
    creds_path = _gcs_credentials_path()
    if not creds_path:
        raise RuntimeError("GCS credentials file is missing.")
    if _gcs_client is None:
        credentials = service_account.Credentials.from_service_account_file(creds_path)
        project = os.environ.get("GS_PROJECT_ID", "").strip() or None
        _gcs_client = storage.Client(project=project, credentials=credentials)
    return _gcs_client.bucket(_gcs_bucket_name())


def _s3_client():
    try:
        import boto3
    except ImportError as e:
        raise RuntimeError(
            "S3 storage requires boto3. Install it with: pip install boto3"
        ) from e
    kwargs = {
        "region_name": os.environ.get("AWS_S3_REGION_NAME", "us-east-1").strip()
        or "us-east-1",
    }
    endpoint = os.environ.get("AWS_S3_ENDPOINT_URL", "").strip()
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    access_key = os.environ.get("AWS_ACCESS_KEY_ID", "").strip()
    secret = os.environ.get("AWS_SECRET_ACCESS_KEY", "").strip()
    if access_key and secret:
        kwargs["aws_access_key_id"] = access_key
        kwargs["aws_secret_access_key"] = secret
    return boto3.client("s3", **kwargs)
