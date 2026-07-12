import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime
from decimal import Decimal
from time import perf_counter

from ..infrastructure import database
from .ai_client import summarize_document
from .collection import collect_file_asset
from ..core.config import (
    ANALYSIS_VERSION,
    ENABLE_POSTGRES,
    FILE_PROCESSING_CONCURRENCY,
    SUPPORTED_FILES,
)
from ..core.metadata import get_file_metadata
from .reports import write_outputs
from .storage import upload_to_gcs


def unsupported_item(file_path, metadata, reason):
    return {
        **metadata,
        "gcs_source_uri": "",
        "gcs_result_uri": "",
        "source_url": "",
        "result_url": "",
        "gcs_access_mode": "local",
        "extraction_method": "",
        "source_reused": False,
        "duplicate_reused": False,
        "analysis_version": ANALYSIS_VERSION,
        "processing_seconds": 0,
        "storage_seconds": 0,
        "extraction_seconds": 0,
        "ai_seconds": 0,
        "characters_extracted": 0,
        "summary": reason,
        "tags": ["needs_review"],
        "language": "unknown",
        "document_type": "unknown",
        "main_document_date": "",
        "all_detected_dates": [],
        "message_date": "",
        "sender_name": "",
        "receiver_name": "",
        "message_dates": [],
        "sender_names": [],
        "receiver_names": [],
        "messages": [],
        "entities": [],
        "needs_review": True,
        "raw_ai": {},
    }


def build_item(file_path, job_id):
    started = perf_counter()
    metadata = get_file_metadata(file_path)
    collected = collect_file_asset(file_path, metadata, job_id)

    ai_started = perf_counter()
    ai_result = summarize_document(file_path, metadata, collected["extracted_text"])
    ai_seconds = perf_counter() - ai_started
    item = {
        **metadata,
        "gcs_source_uri": collected["gcs_source_uri"],
        "gcs_result_uri": "",
        "source_url": collected["source_url"],
        "result_url": "",
        "gcs_access_mode": collected["gcs_access_mode"],
        "extraction_method": collected["extraction_method"],
        "source_reused": collected["source_reused"],
        "duplicate_reused": False,
        "analysis_version": ANALYSIS_VERSION,
        "processing_seconds": round(perf_counter() - started, 3),
        "storage_seconds": collected["storage_seconds"],
        "extraction_seconds": collected["extraction_seconds"],
        "ai_seconds": round(ai_seconds, 3),
        "characters_extracted": collected["characters_extracted"],
        **ai_result,
        "raw_ai": ai_result,
    }
    return item


def json_safe_value(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def reuse_existing_item(metadata, existing):
    reusable_fields = (
        "gcs_source_uri",
        "source_url",
        "gcs_access_mode",
        "characters_extracted",
        "summary",
        "tags",
        "language",
        "document_type",
        "main_document_date",
        "all_detected_dates",
        "message_date",
        "sender_name",
        "receiver_name",
        "message_dates",
        "sender_names",
        "receiver_names",
        "messages",
        "entities",
        "needs_review",
        "extraction_method",
    )
    item = {**metadata}
    for field in reusable_fields:
        item[field] = json_safe_value(existing.get(field))

    item.update(
        {
            "gcs_result_uri": "",
            "result_url": "",
            "source_reused": True,
            "duplicate_reused": True,
            "analysis_version": ANALYSIS_VERSION,
            "processing_seconds": 0,
            "storage_seconds": 0,
            "extraction_seconds": 0,
            "ai_seconds": 0,
            "raw_ai": {
                field: item.get(field)
                for field in (
                    "summary",
                    "tags",
                    "language",
                    "document_type",
                    "main_document_date",
                    "all_detected_dates",
                    "message_date",
                    "sender_name",
                    "receiver_name",
                    "message_dates",
                    "sender_names",
                    "receiver_names",
                    "messages",
                    "entities",
                    "needs_review",
                )
            },
        }
    )
    return item


def process_files(file_paths, output_dir, postgres_enabled=None, job_id="local"):
    job_started = perf_counter()
    os.makedirs(output_dir, exist_ok=True)
    report_by_index = {}
    errors = []
    use_postgres = ENABLE_POSTGRES if postgres_enabled is None else postgres_enabled

    if use_postgres:
        try:
            database.init_database()
        except Exception as exc:
            use_postgres = False
            errors.append({"scope": "database", "error": str(exc)})

    pending = {}
    for index, file_path in enumerate(file_paths):
        file_name = os.path.basename(file_path)
        try:
            metadata = get_file_metadata(file_path)
            if metadata["file_extension"] not in SUPPORTED_FILES:
                item = unsupported_item(file_path, metadata, "Unsupported file type.")
                report_by_index[index] = item
            elif file_name.startswith("~$"):
                item = unsupported_item(file_path, metadata, "Temporary Office file skipped.")
                report_by_index[index] = item
            else:
                existing = database.get_document_by_hash(metadata["file_hash"]) if use_postgres else None
                can_reuse = existing and existing.get("analysis_version") == ANALYSIS_VERSION
                if can_reuse:
                    report_by_index[index] = reuse_existing_item(metadata, existing)
                else:
                    pending[index] = file_path
        except Exception as exc:
            errors.append({"file_name": file_name, "error": str(exc)})

    if pending:
        with ThreadPoolExecutor(max_workers=min(FILE_PROCESSING_CONCURRENCY, len(pending))) as executor:
            future_to_item = {
                executor.submit(build_item, file_path, job_id): (index, file_path)
                for index, file_path in pending.items()
            }
            for future in as_completed(future_to_item):
                index, file_path = future_to_item[future]
                try:
                    report_by_index[index] = future.result()
                except Exception as exc:
                    errors.append({"file_name": os.path.basename(file_path), "error": str(exc)})

    report = [report_by_index[index] for index in sorted(report_by_index)]
    payload = write_outputs(output_dir, report, errors)

    job_date = datetime.now().strftime("%Y-%m-%d")
    result_upload = upload_to_gcs(
        os.path.join(output_dir, "upload_result.json"),
        object_name=f"jobs/{job_date}/{job_id}/result.json",
    )
    if result_upload["gcs_uri"]:
        for item in report:
            item["gcs_result_uri"] = result_upload["gcs_uri"]
            item["result_url"] = result_upload["access_url"]
            item["gcs_access_mode"] = result_upload["access_mode"]
        payload = write_outputs(output_dir, report, errors)
        upload_to_gcs(
            os.path.join(output_dir, "upload_result.json"),
            object_name=f"jobs/{job_date}/{job_id}/result.json",
        )

    if use_postgres:
        for item in report:
            try:
                database.insert_document(item)
            except Exception as exc:
                errors.append({"file_name": item.get("file_name", ""), "error": f"Database: {exc}"})
        try:
            from fastapi.encoders import jsonable_encoder

            from ..infrastructure.search_cache import set_cached_search

            default_search = {
                "q": "",
                "document_type": "",
                "language": "",
                "sender": "",
                "recipient": "",
                "tag": "",
                "file_extension": "",
                "date_from": "",
                "date_to": "",
                "needs_review": None,
                "sort": "updated_desc",
                "limit": 25,
                "offset": 0,
            }
            set_cached_search(
                default_search,
                jsonable_encoder(database.search_documents(limit=25)),
            )
        except Exception:
            pass

    payload = write_outputs(output_dir, report, errors)
    payload["timing"] = {
        "job_seconds": round(perf_counter() - job_started, 3),
        "file_concurrency": FILE_PROCESSING_CONCURRENCY,
    }
    from .reports import write_json

    write_json(os.path.join(output_dir, "upload_result.json"), payload)
    if result_upload["gcs_uri"]:
        upload_to_gcs(
            os.path.join(output_dir, "upload_result.json"),
            object_name=f"jobs/{job_date}/{job_id}/result.json",
        )
    return payload
