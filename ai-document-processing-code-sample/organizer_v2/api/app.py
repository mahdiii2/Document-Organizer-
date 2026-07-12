import html
import mimetypes
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import FastAPI, File, Form, HTTPException, Path as ApiPath, Query, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from ..core.config import JOB_ROOT, MAX_UPLOAD_MB, SUPPORTED_FILES
from ..infrastructure import database
from ..infrastructure.job_queue import create_job, get_job, ping
from ..infrastructure.search_cache import get_cached_search, set_cached_search
from ..services.text_extractors import extract_text_without_ocr


DOCUMENT_RESPONSE_EXAMPLE = {
    "id": 42,
    "file_name": "Acme-Invoice-2026-0042.pdf",
    "file_extension": ".pdf",
    "location": "C:\\uploads\\Acme-Invoice-2026-0042.pdf",
    "gcs_source_uri": "gs://document-bucket/documents/8f14e45f/original",
    "gcs_result_uri": "gs://document-bucket/jobs/2026-06-15/job-123/result.json",
    "source_url": "",
    "result_url": "",
    "gcs_access_mode": "private",
    "extraction_method": "google_document_ai",
    "source_reused": False,
    "duplicate_reused": False,
    "analysis_version": "correspondence-v1",
    "file_created_at": "2026-06-15T09:30:00",
    "file_modified_at": "2026-06-15T09:30:00",
    "size_kb": 184.7,
    "file_hash": "8f14e45fceea167a5a36dedd4bea2543f8f14e45fceea167a5a36dedd4bea2543",
    "characters_extracted": 2841,
    "summary": "Invoice from Acme Supplies for office equipment totaling USD 1,275.00.",
    "tags": ["invoice", "accounts-payable", "office-equipment"],
    "language": "English",
    "document_type": "Invoice",
    "main_document_date": "2026-06-12",
    "all_detected_dates": ["2026-06-12", "2026-07-12"],
    "message_date": "",
    "sender_name": "Acme Supplies Ltd.",
    "receiver_name": "Example Company",
    "message_dates": [],
    "sender_names": ["Acme Supplies Ltd."],
    "receiver_names": ["Example Company"],
    "messages": [],
    "entities": ["INV-2026-0042", "USD 1,275.00"],
    "needs_review": False,
    "db_created_at": "2026-06-15T09:31:18",
    "db_updated_at": "2026-06-15T09:31:18",
}

VALIDATION_ERROR_EXAMPLE = {
    "detail": [
        {
            "type": "string_pattern_mismatch",
            "loc": ["path", "file_hash"],
            "msg": "String should match pattern '^[0-9a-fA-F]{64}$'",
            "input": "zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz",
            "ctx": {"pattern": "^[0-9a-fA-F]{64}$"},
        }
    ]
}

SEARCH_VALIDATION_ERROR_EXAMPLE = {
    "detail": [
        {
            "type": "greater_than_equal",
            "loc": ["query", "limit"],
            "msg": "Input should be greater than or equal to 1",
            "input": "0",
            "ctx": {"ge": 1},
        }
    ]
}

UPLOAD_VALIDATION_ERROR_EXAMPLE = {
    "detail": [
        {
            "type": "missing",
            "loc": ["body", "files"],
            "msg": "Field required",
            "input": None,
        }
    ]
}

JOB_ID_VALIDATION_ERROR_EXAMPLE = {
    "detail": [
        {
            "type": "uuid_parsing",
            "loc": ["path", "job_id"],
            "msg": (
                "Input should be a valid UUID, invalid character: "
                "expected an optional prefix of `urn:uuid:` followed by "
                "[0-9a-fA-F-], found `n` at 2"
            ),
            "input": "not-a-job-id",
        }
    ]
}

JOB_SUBMITTED_EXAMPLE = {
    "job_id": "7d71e07e-63cf-48a6-88f1-9da8b92da780",
    "status": "queued",
    "status_url": "/v1/jobs/7d71e07e-63cf-48a6-88f1-9da8b92da780",
}

JOB_STATUS_EXAMPLE = {
    "job_id": "7d71e07e-63cf-48a6-88f1-9da8b92da780",
    "status": "completed",
    "created_at": "2026-06-15T09:30:02",
    "updated_at": "2026-06-15T09:31:18",
    "result": {
        "version": "v2",
        "processed_at": "2026-06-15T09:31:18",
        "count": 1,
        "errors": [],
        "report": [DOCUMENT_RESPONSE_EXAMPLE],
        "timing": {"job_seconds": 76.214, "file_concurrency": 3},
    },
}


class HealthResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "ok",
                "redis": True,
                "service": "document-organizer-api",
            }
        }
    )

    status: Literal["ok", "degraded"]
    redis: bool
    service: str


class JobSubmittedResponse(BaseModel):
    model_config = ConfigDict(json_schema_extra={"example": JOB_SUBMITTED_EXAMPLE})

    job_id: UUID
    status: Literal["queued"]
    status_url: str


class ApiErrorResponse(BaseModel):
    detail: str


class ValidationIssue(BaseModel):
    type: str
    loc: list[str | int]
    msg: str
    input: Any | None = None
    ctx: dict[str, Any] | None = None


class ValidationErrorResponse(BaseModel):
    detail: list[ValidationIssue]


class DocumentEntity(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: str | None = None
    value: str | None = None


class DocumentMessage(BaseModel):
    message_date: str
    sender_name: str
    receiver_name: str
    subject: str
    reference: str
    summary: str


class AIAnalysisResult(BaseModel):
    summary: str = ""
    tags: list[str] = Field(default_factory=list)
    language: str = "unknown"
    document_type: str = "unknown"
    main_document_date: str = ""
    all_detected_dates: list[str] = Field(default_factory=list)
    message_date: str = ""
    sender_name: str = ""
    receiver_name: str = ""
    message_dates: list[str] = Field(default_factory=list)
    sender_names: list[str] = Field(default_factory=list)
    receiver_names: list[str] = Field(default_factory=list)
    messages: list[DocumentMessage] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)
    needs_review: bool = False


class ProcessingError(BaseModel):
    scope: str | None = None
    file_name: str | None = None
    error: str


class ProcessingTiming(BaseModel):
    job_seconds: float
    file_concurrency: int


class ProcessingOutputs(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    json_path: str = Field(alias="json")
    json_fr: str
    json_original: str
    csv: str


class DocumentBase(BaseModel):
    file_name: str
    file_extension: str | None = None
    location: str | None = None
    gcs_source_uri: str | None = None
    gcs_result_uri: str | None = None
    source_url: str | None = None
    result_url: str | None = None
    gcs_access_mode: str | None = None
    extraction_method: str | None = None
    source_reused: bool | None = False
    duplicate_reused: bool | None = False
    analysis_version: str | None = None
    file_created_at: datetime | None = None
    file_modified_at: datetime | None = None
    size_kb: float | None = None
    file_hash: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    characters_extracted: int | None = None
    summary: str | None = None
    tags: list[str] | None = None
    language: str | None = None
    document_type: str | None = None
    main_document_date: str | None = None
    all_detected_dates: list[str] | None = None
    message_date: str | None = None
    sender_name: str | None = None
    receiver_name: str | None = None
    message_dates: list[str] | None = None
    sender_names: list[str] | None = None
    receiver_names: list[str] | None = None
    messages: list[DocumentMessage] | None = None
    entities: list[str | DocumentEntity] | None = None
    needs_review: bool | None = False
    is_deleted: bool = False


class ProcessedDocument(DocumentBase):
    mime_type: str | None = None
    original_path: str | None = None
    folder_path: str | None = None
    folder: str | None = None
    last_modified: str | None = None
    processing_seconds: float | None = None
    storage_seconds: float | None = None
    extraction_seconds: float | None = None
    ai_seconds: float | None = None
    raw_ai: AIAnalysisResult | None = None


class JobResultResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"example": JOB_STATUS_EXAMPLE["result"]}
    )

    version: str
    processed_at: str
    count: int
    errors: list[ProcessingError]
    outputs: ProcessingOutputs | None = None
    report: list[ProcessedDocument]
    timing: ProcessingTiming | None = None


class JobStatusResponse(BaseModel):
    model_config = ConfigDict(json_schema_extra={"example": JOB_STATUS_EXAMPLE})

    job_id: UUID
    status: Literal["queued", "processing", "completed", "failed"]
    created_at: str | None = None
    updated_at: str | None = None
    result: JobResultResponse | None = None
    error: str | None = None


class DocumentResponse(DocumentBase):
    model_config = ConfigDict(
        json_schema_extra={"example": DOCUMENT_RESPONSE_EXAMPLE},
    )

    id: int | None = None
    db_created_at: datetime | None = None
    db_updated_at: datetime | None = None
    deleted_at: datetime | None = None


class DocumentSearchResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "documents": [DOCUMENT_RESPONSE_EXAMPLE],
                "total": 1,
                "document_types": ["Invoice"],
                "languages": ["English"],
                "file_extensions": [".pdf"],
                "tags": ["accounts-payable", "invoice", "office-equipment"],
                "senders": ["Acme Supplies Ltd."],
                "recipients": ["Example Company"],
                "cached": False,
            }
        }
    )

    documents: list[DocumentResponse]
    total: int
    document_types: list[str]
    languages: list[str]
    file_extensions: list[str]
    tags: list[str]
    senders: list[str]
    recipients: list[str]
    cached: bool


class DocumentUpdateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "summary": "Invoice for office equipment totaling USD 1,275.00.",
                "tags": ["invoice", "accounts-payable"],
                "language": "English",
                "document_type": "Invoice",
                "main_document_date": "2026-06-12",
                "sender_names": ["Acme Supplies Ltd."],
                "receiver_names": ["Example Company"],
                "needs_review": False,
            }
        }
    )

    summary: str | None = Field(default=None, max_length=5000)
    tags: list[str] | None = None
    language: str | None = Field(default=None, max_length=100)
    document_type: str | None = Field(default=None, max_length=150)
    main_document_date: str | None = Field(default=None, max_length=100)
    sender_names: list[str] | None = None
    receiver_names: list[str] | None = None
    needs_review: bool | None = None


class DocumentDeletedResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "file_hash": DOCUMENT_RESPONSE_EXAMPLE["file_hash"],
                "status": "deleted",
                "deleted_at": "2026-06-15T10:45:12",
            }
        }
    )

    file_hash: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    status: Literal["deleted"]
    is_deleted: Literal[True]
    deleted_at: str


app = FastAPI(
    title="Document Organizer API",
    version="2.0.0",
    description="""
REST API for queued document analysis, private file storage, and document search.

### Processing workflow

1. `api/app.py` receives and validates uploaded files.
2. `infrastructure/job_queue.py` stores the job in Redis.
3. `commands/worker.py` takes the job from the Redis queue.
4. `services/processor.py` coordinates collection, extraction, AI analysis, storage, and database writes.
5. `services/ocr.py` uses Google Document AI for PDFs and images.
6. `services/text_extractors.py` extracts text from Office and text files.
7. `services/ai_client.py` generates summaries, tags, dates, senders, recipients, and entities.
8. `services/storage.py` stores private originals and job results in Google Cloud Storage.
9. `infrastructure/database.py` stores and searches metadata in PostgreSQL / Cloud SQL.

The Next.js application calls these endpoints through its `/api/*` proxy routes.
""",
    openapi_tags=[
        {
            "name": "System",
            "description": "Service and Redis health checks implemented by `api/app.py` and `infrastructure/job_queue.py`.",
        },
        {
            "name": "Processing jobs",
            "description": "Upload, queue, worker, and processing operations.",
        },
        {
            "name": "Documents",
            "description": "Cloud SQL search and private Google Cloud Storage downloads.",
        },
    ],
)


def safe_file_name(value):
    name = Path(value or "upload").name
    cleaned = "".join("_" if char in '<>:"/\\|?*' or ord(char) < 32 else char for char in name)
    return " ".join(cleaned.split()) or "upload"


def unique_file_name(name, used):
    path = Path(name)
    candidate = name
    index = 2
    while candidate.casefold() in used:
        candidate = f"{path.stem}-{index}{path.suffix}"
        index += 1
    used.add(candidate.casefold())
    return candidate


def get_document_blob(file_hash):
    item = database.get_document_by_hash(file_hash)
    if not item or not item.get("gcs_source_uri"):
        raise HTTPException(status_code=404, detail="Document file not found.")

    from google.cloud import storage

    uri = item["gcs_source_uri"]
    bucket_name, object_name = uri.removeprefix("gs://").split("/", 1)
    blob = storage.Client().bucket(bucket_name).blob(object_name)
    if not blob.exists():
        raise HTTPException(status_code=404, detail="Stored object not found.")
    return item, blob


@app.get(
    "/health",
    tags=["System"],
    summary="Check API and Redis health",
    response_model=HealthResponse,
    responses={
        200: {
            "description": "Current API and Redis health.",
            "content": {
                "application/json": {
                    "example": {
                        "status": "ok",
                        "redis": True,
                        "service": "document-organizer-api",
                    }
                }
            },
        }
    },
    description="""
**Backend implementation**

- Route: `organizer_v2/api/app.py` -> `health()`
- Redis check: `organizer_v2/infrastructure/job_queue.py` -> `ping()`

Returns `degraded` when FastAPI is running but Redis cannot be reached.
""",
)
def health():
    try:
        redis_ready = ping()
    except Exception:
        redis_ready = False
    return {
        "status": "ok" if redis_ready else "degraded",
        "redis": redis_ready,
        "service": "document-organizer-api",
    }


@app.post(
    "/v1/jobs",
    status_code=202,
    tags=["Processing jobs"],
    summary="Submit documents for background processing",
    response_model=JobSubmittedResponse,
    responses={
        202: {
            "description": "The files were accepted and queued.",
            "content": {
                "application/json": {"example": JOB_SUBMITTED_EXAMPLE}
            },
        },
        422: {
            "model": ValidationErrorResponse,
            "description": "The multipart request is missing the required files.",
            "content": {
                "application/json": {
                    "example": UPLOAD_VALIDATION_ERROR_EXAMPLE,
                }
            },
        },
        400: {
            "model": ApiErrorResponse,
            "description": "The upload is empty, unsupported, or exceeds the size limit.",
            "content": {
                "application/json": {
                    "example": {"detail": "Unsupported file type: archive.zip"}
                }
            },
        },
    },
    description="""
Validates and saves uploaded files, then places a job in Redis.

**Backend implementation**

- Upload and validation: `organizer_v2/api/app.py` -> `submit_job()`
- Redis submission: `organizer_v2/infrastructure/job_queue.py` -> `create_job()`
- Queue consumer: `organizer_v2/commands/worker.py` -> `process_job()`
- Processing coordinator: `organizer_v2/services/processor.py` -> `process_files()`

The request returns immediately with HTTP `202`. Processing continues in a worker.
""",
)
def submit_job(
    files: list[UploadFile] = File(
        ...,
        description="Documents to validate, save temporarily, and submit to the Redis queue.",
    ),
    save_postgres: bool = Form(
        False,
        description="Store analyzed document metadata in PostgreSQL / Cloud SQL.",
    ),
):
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded.")

    job_id = str(uuid4())
    job_root = os.path.join(JOB_ROOT, job_id)
    source_dir = os.path.join(job_root, "source")
    output_dir = os.path.join(job_root, "output")
    os.makedirs(source_dir, exist_ok=True)
    os.makedirs(output_dir, exist_ok=True)

    used_names = set()
    saved_paths = []
    max_bytes = MAX_UPLOAD_MB * 1024 * 1024

    try:
        for upload in files:
            filename = unique_file_name(safe_file_name(upload.filename), used_names)
            extension = Path(filename).suffix.lower()
            if extension not in SUPPORTED_FILES:
                raise HTTPException(status_code=400, detail=f"Unsupported file type: {filename}")

            target = os.path.join(source_dir, filename)
            size = 0
            with open(target, "wb") as destination:
                while chunk := upload.file.read(1024 * 1024):
                    size += len(chunk)
                    if size > max_bytes:
                        raise HTTPException(
                            status_code=400,
                            detail=f"{filename} exceeds the {MAX_UPLOAD_MB} MB limit.",
                        )
                    destination.write(chunk)
            saved_paths.append(target)

        payload = {
            "file_paths": saved_paths,
            "output_dir": output_dir,
            "postgres_enabled": save_postgres,
            "job_id": job_id,
        }
        create_job(job_id, payload)
    except Exception:
        shutil.rmtree(job_root, ignore_errors=True)
        raise

    return {
        "job_id": job_id,
        "status": "queued",
        "status_url": f"/v1/jobs/{job_id}",
    }


@app.get(
    "/v1/jobs/{job_id}",
    tags=["Processing jobs"],
    summary="Get processing job status",
    response_model=JobStatusResponse,
    response_model_exclude_none=True,
    responses={
        200: {
            "description": "Current job state, including results when completed.",
            "content": {
                "application/json": {"example": JOB_STATUS_EXAMPLE}
            },
        },
        422: {
            "model": ValidationErrorResponse,
            "description": "The job ID is not a valid UUID.",
            "content": {
                "application/json": {
                    "example": JOB_ID_VALIDATION_ERROR_EXAMPLE,
                }
            },
        },
        404: {
            "model": ApiErrorResponse,
            "description": "The job does not exist or has expired.",
            "content": {
                "application/json": {
                    "example": {"detail": "Job not found."}
                }
            },
        },
    },
    description="""
Reads the current job state and completed result from Redis.

**Backend implementation**

- Route: `organizer_v2/api/app.py` -> `job_status()`
- Redis lookup: `organizer_v2/infrastructure/job_queue.py` -> `get_job()`
- Status updates are written by `organizer_v2/commands/worker.py`.
""",
)
def job_status(job_id: UUID):
    job_id = str(job_id)
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    response = {
        "job_id": job_id,
        "status": job["status"],
        "created_at": job.get("created_at"),
        "updated_at": job.get("updated_at"),
    }
    if job["status"] == "completed":
        response["result"] = job["result"]
    if job["status"] == "failed":
        response["error"] = job.get("error") or "Job failed."
    return response


@app.get(
    "/v1/documents",
    tags=["Documents"],
    summary="Search and filter analyzed documents",
    response_model=DocumentSearchResponse,
    responses={
        200: {
            "description": "Matching documents, result count, and filter values.",
            "content": {
                "application/json": {
                    "example": {
                        "documents": [DOCUMENT_RESPONSE_EXAMPLE],
                        "total": 1,
                        "document_types": ["Invoice"],
                        "languages": ["English"],
                        "file_extensions": [".pdf"],
                        "tags": ["accounts-payable", "invoice", "office-equipment"],
                        "senders": ["Acme Supplies Ltd."],
                        "recipients": ["Example Company"],
                        "cached": False,
                    }
                }
            },
        },
        422: {
            "model": ValidationErrorResponse,
            "description": "One or more search parameters are invalid.",
            "content": {
                "application/json": {
                    "example": SEARCH_VALIDATION_ERROR_EXAMPLE,
                }
            },
        },
        500: {
            "model": ApiErrorResponse,
            "description": "The document search failed.",
            "content": {
                "application/json": {
                    "example": {"detail": "Database connection failed."}
                }
            },
        },
    },
    description="""
Searches document metadata with pagination, filters, and sorting.

**Backend implementation**

- Route: `organizer_v2/api/app.py` -> `documents()`
- Redis cache: `organizer_v2/infrastructure/search_cache.py`
- Cloud SQL query: `organizer_v2/infrastructure/database.py` -> `search_documents()`

Cached searches are returned from Redis. Uncached searches query Cloud SQL and are then cached.
""",
)
def documents(
    q: str = "",
    document_type: str = "",
    language: str = "",
    sender: str = "",
    recipient: str = "",
    tag: str = "",
    file_extension: str = "",
    date_from: str = "",
    date_to: str = "",
    needs_review: bool | None = None,
    is_deleted: bool = False,
    sort: str = Query(
        "updated_desc",
        pattern="^(updated_desc|updated_asc|document_desc|name_asc)$",
    ),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    parameters = {
        "q": q.strip(),
        "document_type": document_type.strip(),
        "language": language.strip(),
        "sender": sender.strip(),
        "recipient": recipient.strip(),
        "tag": tag.strip(),
        "file_extension": file_extension.strip(),
        "date_from": date_from,
        "date_to": date_to,
        "needs_review": needs_review,
        "is_deleted": is_deleted,
        "sort": sort,
        "limit": limit,
        "offset": offset,
    }
    cached = get_cached_search(parameters)
    if cached is not None:
        cached["cached"] = True
        return cached

    try:
        result = database.search_documents(
            query=parameters["q"],
            document_type=parameters["document_type"],
            language=parameters["language"],
            sender=parameters["sender"],
            recipient=parameters["recipient"],
            tag=parameters["tag"],
            file_extension=parameters["file_extension"],
            date_from=parameters["date_from"],
            date_to=parameters["date_to"],
            needs_review=parameters["needs_review"],
            is_deleted=parameters["is_deleted"],
            sort=parameters["sort"],
            limit=parameters["limit"],
            offset=parameters["offset"],
        )
        encoded = jsonable_encoder(result)
        set_cached_search(parameters, encoded)
        encoded["cached"] = False
        return encoded
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get(
    "/v1/documents/{file_hash}",
    tags=["Documents"],
    summary="Get one document by SHA-256 hash",
    response_model=DocumentResponse,
    responses={
        200: {
            "description": "The stored metadata and analysis for the document.",
            "content": {"application/json": {"example": DOCUMENT_RESPONSE_EXAMPLE}},
        },
        422: {
            "model": ValidationErrorResponse,
            "description": "The document hash is invalid.",
            "content": {
                "application/json": {
                    "example": VALIDATION_ERROR_EXAMPLE,
                }
            },
        },
        404: {
            "model": ApiErrorResponse,
            "description": "The document does not exist or has been deleted.",
            "content": {
                "application/json": {
                    "example": {"detail": "Document not found."}
                }
            },
        },
    },
    description="""
Returns the analyzed metadata for one document.

**Backend implementation**

- Route: `organizer_v2/api/app.py` -> `document()`
- Cloud SQL lookup: `organizer_v2/infrastructure/database.py` -> `get_document_by_hash()`
""",
)
def document(file_hash: str = ApiPath(..., pattern=r"^[0-9a-fA-F]{64}$")):
    item = database.get_document_by_hash(file_hash)
    if not item:
        raise HTTPException(status_code=404, detail="Document not found.")
    return item


@app.patch(
    "/v1/documents/{file_hash}",
    tags=["Documents"],
    summary="Update editable document metadata",
    response_model=DocumentResponse,
    responses={
        200: {
            "description": "The updated document metadata.",
            "content": {
                "application/json": {"example": DOCUMENT_RESPONSE_EXAMPLE}
            },
        },
        404: {
            "model": ApiErrorResponse,
            "description": "The document does not exist or has been deleted.",
            "content": {
                "application/json": {
                    "example": {"detail": "Document not found."}
                }
            },
        },
        422: {
            "model": ValidationErrorResponse,
            "description": "The hash or metadata fields are invalid.",
            "content": {
                "application/json": {
                    "example": VALIDATION_ERROR_EXAMPLE,
                }
            },
        },
    },
)
def update_document(
    changes: DocumentUpdateRequest,
    file_hash: str = ApiPath(..., pattern=r"^[0-9a-fA-F]{64}$"),
):
    values = changes.model_dump(exclude_unset=True)
    for field in ("tags", "sender_names", "receiver_names"):
        if field in values:
            values[field] = [
                value.strip()
                for value in values[field] or []
                if value and value.strip()
            ]
    for field in ("summary", "language", "document_type", "main_document_date"):
        if field in values and values[field] is not None:
            values[field] = values[field].strip()

    item = database.update_document_metadata(file_hash, values)
    if not item:
        raise HTTPException(status_code=404, detail="Document not found.")
    return item


@app.delete(
    "/v1/documents/{file_hash}",
    tags=["Documents"],
    summary="Soft-delete a document",
    response_model=DocumentDeletedResponse,
    responses={
        200: {
            "description": "The document was marked as deleted.",
            "content": {
                "application/json": {
                    "example": {
                        "file_hash": DOCUMENT_RESPONSE_EXAMPLE["file_hash"],
                        "status": "deleted",
                        "deleted_at": "2026-06-15T10:45:12",
                    }
                }
            },
        },
        404: {
            "model": ApiErrorResponse,
            "description": "The document does not exist or is already deleted.",
            "content": {
                "application/json": {
                    "example": {"detail": "Document not found."}
                }
            },
        },
        422: {
            "model": ValidationErrorResponse,
            "description": "The document hash is invalid.",
            "content": {
                "application/json": {
                    "example": VALIDATION_ERROR_EXAMPLE,
                }
            },
        },
    },
)
def delete_document(file_hash: str = ApiPath(..., pattern=r"^[0-9a-fA-F]{64}$")):
    deleted = database.soft_delete_document(file_hash)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {
        "file_hash": deleted["file_hash"],
        "status": "deleted",
        "is_deleted": True,
        "deleted_at": deleted["deleted_at"].isoformat(),
    }


@app.post(
    "/v1/documents/{file_hash}/restore",
    tags=["Documents"],
    summary="Restore a soft-deleted document",
    response_model=DocumentResponse,
    responses={
        200: {"description": "The document was restored to the library."},
        404: {
            "model": ApiErrorResponse,
            "description": "The document does not exist or is not deleted.",
        },
        422: {
            "model": ValidationErrorResponse,
            "description": "The document hash is invalid.",
        },
    },
)
def restore_document(file_hash: str = ApiPath(..., pattern=r"^[0-9a-fA-F]{64}$")):
    restored = database.restore_document(file_hash)
    if not restored:
        raise HTTPException(status_code=404, detail="Deleted document not found.")
    return restored


@app.get(
    "/v1/documents/{file_hash}/preview",
    tags=["Documents"],
    summary="Preview a private original document",
    response_class=Response,
    responses={
        200: {
            "description": "The original PDF/image stream or an HTML text preview.",
            "content": {
                "text/html": {
                    "schema": {"type": "string"},
                    "example": (
                        "<!doctype html><html><body><main>"
                        "<h1>Acme-Invoice-2026-0042.docx</h1>"
                        "<pre>Invoice INV-2026-0042\nTotal: USD 1,275.00</pre>"
                        "</main></body></html>"
                    ),
                },
                "application/pdf": {
                    "schema": {"type": "string", "format": "binary"}
                },
                "image/jpeg": {
                    "schema": {"type": "string", "format": "binary"}
                },
                "image/png": {
                    "schema": {"type": "string", "format": "binary"}
                },
            },
        },
        422: {
            "model": ValidationErrorResponse,
            "description": "The document hash is invalid.",
            "content": {
                "application/json": {
                    "schema": {"type": "object"},
                    "example": VALIDATION_ERROR_EXAMPLE,
                }
            },
        },
        404: {
            "model": ApiErrorResponse,
            "description": "The private document file was not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Document file not found."}
                }
            },
        },
    },
    description="""
Displays a private document without forcing a download.

**Backend implementation**

- Route: `organizer_v2/api/app.py` -> `preview_document()`
- Cloud SQL lookup: `organizer_v2/infrastructure/database.py` -> `get_document_by_hash()`
- Private file access: `google.cloud.storage`
- Office/text preview: `organizer_v2/text_extractors.py`

PDFs and images are streamed inline. DOCX, XLSX, PPTX, TXT, and CSV files are
converted to a readable text preview. The Google Cloud Storage object remains private.
""",
)
def preview_document(file_hash: str = ApiPath(..., pattern=r"^[0-9a-fA-F]{64}$")):
    item, blob = get_document_blob(file_hash)
    extension = Path(item["file_name"]).suffix.lower()
    media_type = mimetypes.guess_type(item["file_name"])[0] or "application/octet-stream"

    if extension == ".pdf" or extension in {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}:
        return StreamingResponse(
            blob.open("rb"),
            media_type=media_type,
            headers={
                "Content-Disposition": (
                    f"inline; filename=document{extension}; "
                    f"filename*=UTF-8''{quote(item['file_name'])}"
                ),
            },
        )

    temporary_path = ""
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=extension) as temporary:
            temporary_path = temporary.name
        blob.download_to_filename(temporary_path)
        extracted_text = extract_text_without_ocr(temporary_path, extension)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.remove(temporary_path)

    if not extracted_text:
        extracted_text = "No readable preview is available for this file."
    escaped_name = html.escape(item["file_name"])
    escaped_text = html.escape(extracted_text)
    return HTMLResponse(
        f"""<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escaped_name}</title>
  <style>
    body {{ margin: 0; padding: 32px; color: #1d2421; background: #f7f9f6;
      font: 16px/1.65 Arial, sans-serif; }}
    main {{ max-width: 900px; margin: 0 auto; }}
    h1 {{ margin: 0 0 24px; font-size: 22px; overflow-wrap: anywhere; }}
    pre {{ margin: 0; white-space: pre-wrap; overflow-wrap: anywhere;
      font: inherit; }}
  </style>
</head>
<body><main><h1>{escaped_name}</h1><pre>{escaped_text}</pre></main></body>
</html>"""
    )


@app.get(
    "/v1/documents/{file_hash}/download",
    tags=["Documents"],
    summary="Download a private original document",
    response_class=Response,
    responses={
        200: {
            "description": "The original private document as a downloadable file.",
            "headers": {
                "Content-Disposition": {
                    "description": "Attachment filename encoded for browser download.",
                    "schema": {
                        "type": "string",
                        "example": (
                            "attachment; filename=document.pdf; "
                            "filename*=UTF-8''Acme-Invoice-2026-0042.pdf"
                        ),
                    },
                }
            },
            "content": {
                "application/octet-stream": {
                    "schema": {"type": "string", "format": "binary"}
                }
            },
        },
        422: {
            "model": ValidationErrorResponse,
            "description": "The document hash is invalid.",
            "content": {
                "application/json": {
                    "schema": {"type": "object"},
                    "example": VALIDATION_ERROR_EXAMPLE,
                }
            },
        },
        404: {
            "model": ApiErrorResponse,
            "description": "The private document file was not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Document file not found."}
                }
            },
        },
    },
    description="""
Finds the document by SHA-256 hash, opens its private Google Cloud Storage object,
and streams the original file to the client.

**Backend implementation**

- Route and stream: `organizer_v2/api/app.py` -> `download_document()`
- Cloud SQL lookup: `organizer_v2/infrastructure/database.py` -> `get_document_by_hash()`
- File access: `google.cloud.storage`

The browser does not receive direct bucket credentials or a public GCS URL.
""",
)
def download_document(file_hash: str = ApiPath(..., pattern=r"^[0-9a-fA-F]{64}$")):
    item, blob = get_document_blob(file_hash)

    return StreamingResponse(
        blob.open("rb"),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": (
                f"attachment; filename=document{Path(item['file_name']).suffix}; "
                f"filename*=UTF-8''{quote(item['file_name'])}"
            ),
        },
    )
