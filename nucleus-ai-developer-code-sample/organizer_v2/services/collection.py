from time import perf_counter

from ..core.config import OCR_FILES
from .ocr import extract_text_with_google_ocr
from .storage import upload_to_gcs
from .text_extractors import extract_text_without_ocr


def collect_file_asset(file_path, metadata, job_id):
    """Step 1: collect/store the uploaded file before AI analysis."""
    storage_started = perf_counter()
    source_upload = upload_to_gcs(
        file_path,
        object_name=f"documents/{metadata['file_hash']}/original",
        skip_existing=True,
    )
    storage_seconds = perf_counter() - storage_started

    extraction_started = perf_counter()
    if metadata["file_extension"] in OCR_FILES:
        extracted_text = extract_text_with_google_ocr(file_path, metadata["mime_type"])
        extraction_method = "google_document_ai"
    else:
        extracted_text = extract_text_without_ocr(file_path, metadata["file_extension"])
        extraction_method = "local_text_extraction"
    extraction_seconds = perf_counter() - extraction_started

    return {
        "gcs_source_uri": source_upload["gcs_uri"],
        "source_url": source_upload["access_url"],
        "gcs_access_mode": source_upload["access_mode"],
        "characters_extracted": len(extracted_text or ""),
        "extracted_text": extracted_text,
        "extraction_method": extraction_method,
        "source_reused": source_upload["reused"],
        "storage_seconds": round(storage_seconds, 3),
        "extraction_seconds": round(extraction_seconds, 3),
    }
