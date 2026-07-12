import csv
import json
import os
from datetime import datetime


CSV_COLUMNS = [
    "file_name",
    "file_extension",
    "location",
    "gcs_source_uri",
    "gcs_result_uri",
    "source_url",
    "result_url",
    "gcs_access_mode",
    "extraction_method",
    "source_reused",
    "duplicate_reused",
    "analysis_version",
    "processing_seconds",
    "storage_seconds",
    "extraction_seconds",
    "ai_seconds",
    "file_created_at",
    "file_modified_at",
    "size_kb",
    "file_hash",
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
]


def write_json(path, payload):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def write_csv(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            formatted = dict(row)
            for key in (
                "tags",
                "all_detected_dates",
                "message_dates",
                "sender_names",
                "receiver_names",
                "messages",
                "entities",
            ):
                formatted[key] = json.dumps(formatted.get(key, []), ensure_ascii=False)
            writer.writerow(formatted)


def write_outputs(output_dir, report, errors):
    json_path = os.path.join(output_dir, "file_summary_report.json")
    csv_path = os.path.join(output_dir, "file_summary_report.csv")
    original_path = os.path.join(output_dir, "file_summary_report_original.json")
    fr_path = os.path.join(output_dir, "file_summary_report_fr.json")
    payload_path = os.path.join(output_dir, "upload_result.json")

    write_json(json_path, report)
    write_json(original_path, report)
    write_json(fr_path, report)
    write_csv(csv_path, report)

    payload = {
        "version": "v2",
        "processed_at": datetime.now().isoformat(timespec="seconds"),
        "count": len(report),
        "errors": errors,
        "outputs": {
            "json": json_path,
            "json_fr": fr_path,
            "json_original": original_path,
            "csv": csv_path,
        },
        "report": report,
    }
    write_json(payload_path, payload)
    return payload
