# AI Document Processing Backend - Code Sample

This is a focused Python backend sample from a larger Document Organizer project.
It uploads documents, queues background jobs, extracts text with OCR or local
parsers, calls an LLM for structured metadata, stores private originals, and
searches analyzed document records.

## Why This Sample

This sample is relevant to AI, HealthTech, and insurance document workflows
because it demonstrates:

- FastAPI REST endpoints with typed request/response schemas and Swagger docs.
- Redis-backed background processing through worker jobs.
- OCR and local extraction for PDF, image, Office, CSV, and text files.
- LLM integration for summaries, tags, dates, senders, recipients, and entities.
- Private Google Cloud Storage support with non-public defaults.
- PostgreSQL / Cloud SQL persistence, filtering, pagination, soft delete, and restore.
- Focused tests for API schema behavior, metadata, hashing, and report output.

## Best Files To Review First

- `organizer_v2/api/app.py` - FastAPI routes, upload validation, search, preview, and download endpoints.
- `organizer_v2/services/processor.py` - document processing coordinator and concurrency.
- `organizer_v2/services/ai_client.py` - prompt construction, LLM call, JSON extraction, and normalization.
- `organizer_v2/infrastructure/job_queue.py` - Redis job lifecycle.
- `organizer_v2/infrastructure/database.py` - Cloud SQL persistence and search.
- `tests/` - compact tests showing the expected API and file-processing behavior.

## Run Locally

```powershell
python -m pip install -e ".[test]"
python -m pytest
```

External services such as Redis, Google Document AI, Google Cloud Storage, and
Cloud SQL are configured through environment variables. Secrets and local
environment files are intentionally not included.
