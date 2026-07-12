from datetime import datetime
from importlib import import_module

from fastapi.testclient import TestClient

from organizer_v2.api.app import app, safe_file_name, unique_file_name


api_module = import_module("organizer_v2.api.app")


def test_safe_and_unique_file_names():
    used = set()

    assert safe_file_name('../bad:name?.pdf') == "bad_name_.pdf"
    assert unique_file_name("report.pdf", used) == "report.pdf"
    assert unique_file_name("report.pdf", used) == "report-2.pdf"


def test_swagger_documents_processing_modules():
    schema = app.openapi()
    operation = schema["paths"]["/v1/jobs"]["post"]

    assert operation["summary"] == "Submit documents for background processing"
    assert "job_queue.py" in operation["description"]
    assert "worker.py" in operation["description"]
    assert "processor.py" in operation["description"]


def test_expected_api_routes_are_documented():
    paths = app.openapi()["paths"]

    assert "/health" in paths
    assert "/v1/jobs" in paths
    assert "/v1/jobs/{job_id}" in paths
    assert "/v1/documents" in paths
    assert "patch" in paths["/v1/documents/{file_hash}"]
    assert "delete" in paths["/v1/documents/{file_hash}"]
    assert "/v1/documents/{file_hash}/restore" in paths
    assert "/v1/documents/{file_hash}/preview" in paths
    assert "/v1/documents/{file_hash}/download" in paths


def test_swagger_uses_realistic_response_examples():
    schema = app.openapi()

    submitted = schema["paths"]["/v1/jobs"]["post"]["responses"]["202"]
    submitted_example = submitted["content"]["application/json"]["example"]
    assert submitted_example["status"] == "queued"
    assert submitted_example["status_url"].endswith(submitted_example["job_id"])

    documents = schema["paths"]["/v1/documents"]["get"]["responses"]["200"]
    documents_example = documents["content"]["application/json"]["example"]
    assert documents_example["documents"][0]["file_name"] == "Acme-Invoice-2026-0042.pdf"
    assert documents_example["documents"][0]["summary"].startswith("Invoice from")

    preview = schema["paths"]["/v1/documents/{file_hash}/preview"]["get"]["responses"]
    assert "application/json" not in preview["200"]["content"]
    assert preview["200"]["content"]["text/html"]["example"].startswith("<!doctype html>")
    preview_error = preview["422"]["content"]["application/json"]["example"]["detail"][0]
    assert preview_error["type"] == "string_pattern_mismatch"

    download = schema["paths"]["/v1/documents/{file_hash}/download"]["get"]["responses"]
    binary_schema = download["200"]["content"]["application/octet-stream"]["schema"]
    assert binary_schema == {"type": "string", "format": "binary"}

    search_error = schema["paths"]["/v1/documents"]["get"]["responses"]["422"]
    assert search_error["content"]["application/json"]["example"]["detail"][0]["input"] == "0"

    document_parameter = schema["paths"]["/v1/documents/{file_hash}"]["get"]["parameters"][0]
    assert document_parameter["schema"]["pattern"] == "^[0-9a-fA-F]{64}$"

    update_operation = schema["paths"]["/v1/documents/{file_hash}"]["patch"]
    assert update_operation["summary"] == "Update editable document metadata"
    assert update_operation["responses"]["200"]["content"]["application/json"]["schema"]

    delete_operation = schema["paths"]["/v1/documents/{file_hash}"]["delete"]
    assert delete_operation["summary"] == "Soft-delete a document"


def test_every_json_response_has_a_schema():
    schema = app.openapi()

    for methods in schema["paths"].values():
        for operation in methods.values():
            for response in operation.get("responses", {}).values():
                json_content = response.get("content", {}).get("application/json")
                if json_content:
                    assert json_content.get("schema")


def test_document_and_job_schemas_are_fully_typed():
    schemas = app.openapi()["components"]["schemas"]
    document = schemas["DocumentResponse"]
    processed = schemas["ProcessedDocument"]
    job_result = schemas["JobResultResponse"]

    assert document["properties"]["file_hash"]["pattern"] == "^[0-9a-fA-F]{64}$"
    assert "db_updated_at" in document["properties"]
    assert document["properties"]["is_deleted"]["type"] == "boolean"
    assert "gcs_source_uri" in document["properties"]
    assert "messages" in document["properties"]
    assert "raw_ai" in processed["properties"]
    assert job_result["properties"]["report"]["items"]["$ref"].endswith("/ProcessedDocument")
    assert job_result["properties"]["errors"]["items"]["$ref"].endswith("/ProcessingError")


def test_update_document_serializes_database_timestamps(monkeypatch):
    file_hash = "a" * 64
    timestamp = datetime(2026, 6, 15, 11, 33, 10)

    monkeypatch.setattr(
        api_module.database,
        "update_document_metadata",
        lambda _file_hash, changes: {
            "file_name": "invoice.pdf",
            "file_hash": file_hash,
            "summary": changes["summary"],
            "file_created_at": timestamp,
            "file_modified_at": timestamp,
            "db_created_at": timestamp,
            "db_updated_at": timestamp,
        },
    )

    response = TestClient(app).patch(
        f"/v1/documents/{file_hash}",
        json={"summary": "Updated invoice"},
    )

    assert response.status_code == 200
    assert response.json()["summary"] == "Updated invoice"
    assert response.json()["db_updated_at"] == "2026-06-15T11:33:10"


def test_restore_document_returns_active_document(monkeypatch):
    file_hash = "b" * 64
    monkeypatch.setattr(
        api_module.database,
        "restore_document",
        lambda _file_hash: {
            "file_name": "restored.pdf",
            "file_hash": file_hash,
            "is_deleted": False,
        },
    )

    response = TestClient(app).post(f"/v1/documents/{file_hash}/restore")

    assert response.status_code == 200
    assert response.json()["is_deleted"] is False
