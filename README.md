# Document Organizer

Document Organizer is a Next.js and FastAPI application that uploads, analyzes,
stores, and searches business documents. Processing runs in background workers
through Redis, while originals are stored privately in Google Cloud Storage and
metadata is stored in PostgreSQL / Cloud SQL.

## Main Features

- Multi-file uploads from the Next.js interface.
- FastAPI REST API with Swagger documentation.
- Redis queue and concurrent background processing.
- Google Document AI OCR for PDFs and images.
- Local text extraction for Office and text files.
- AI summaries, tags, types, dates, senders, recipients, messages, and entities.
- SHA-256 duplicate detection and result reuse.
- Private Google Cloud Storage originals.
- PostgreSQL / Cloud SQL metadata storage.
- Search filters, sorting, pagination, and Redis caching.
- Private in-browser previews for PDFs, images, Office files, text, and CSV.
- JSON, CSV, and original-file downloads.

## Architecture

```text
Browser
  -> Next.js
  -> FastAPI
  -> Redis queue
  -> Worker
     -> Google Document AI
     -> AI provider
     -> Google Cloud Storage
     -> Cloud SQL
```

Submission does not call the processor directly. `fastapi_app.py` queues the
job through `job_queue.py`; `worker.py` receives it and calls
`processor.py::process_files()`.

## Python Package

Install the backend in editable mode:

```powershell
python -m pip install -e .
```

`pyproject.toml` is the single source of truth for Python dependencies; a
separate `requirements.txt` is not required.

Install it with test dependencies:

```powershell
python -m pip install -e ".[test]"
```

Package commands:

```powershell
organizer-api
organizer-worker --name worker-1
organizer-process --output-dir output --postgres file1.pdf file2.docx
```

The package can also be run without installed command aliases:

```powershell
python -m organizer_v2.api
python -m organizer_v2.commands.worker --name worker-1
```

## Local Setup

1. Copy `.env.local.example` to `.env.local` and configure the AI and Google
   Cloud values.
2. Start Docker Desktop.
3. Start Redis, FastAPI, and workers:

```powershell
.\start_queued_stack.ps1 -Workers 2
```

4. Start Next.js in another PowerShell window:

```powershell
npm install
npm run dev
```

Open:

- Application: `http://localhost:3000`
- Document library: `http://localhost:3000/documents`
- Swagger: `http://127.0.0.1:8000/docs`

## Nginx and Cloudflare Tunnel

The public request path is Cloudflare Tunnel to Nginx on port `8080`. Nginx
routes the frontend and `/api/` to Next.js on port `3000`, and routes `/v1/`
and `/health` directly to FastAPI on port `8000`. Redis remains private.

For a temporary public HTTPS URL, start the application and tunnel in separate
PowerShell windows:

```powershell
.\start_queued_stack.ps1
```

```powershell
npm run dev
```

Start Nginx from its installation directory, replacing the project path if
needed:

```powershell
nginx -p "C:\Users\User\Downloads\New folder (12)\deployment\" -c nginx.conf
```

Then start the tunnel:

```powershell
npm run tunnel
```

The second command prints a random `https://...trycloudflare.com` URL. The URL
changes whenever the tunnel restarts and is intended for testing.

For a stable custom hostname, authenticate and create a named tunnel:

```powershell
cloudflared tunnel login
cloudflared tunnel create document-organizer
cloudflared tunnel route dns document-organizer docs.example.com
```

Create `%USERPROFILE%\.cloudflared\config.yml`, using the tunnel ID and
credentials file printed by `cloudflared tunnel create`:

```yaml
tunnel: YOUR_TUNNEL_ID
credentials-file: C:\Users\User\.cloudflared\YOUR_TUNNEL_ID.json

ingress:
  - hostname: docs.example.com
    service: http://127.0.0.1:8080
  - service: http_status:404
```

Then run:

```powershell
cloudflared tunnel run document-organizer
```

## Tests

The tests do not call Google Cloud or the AI provider.

```powershell
python -m pytest
npm run build
```

They cover file metadata and hashing, safe upload filenames, output reports,
expected API routes, and Swagger workflow documentation.

## Storage Layout

```text
documents/<sha256>/original
jobs/<YYYY-MM-DD>/<job-id>/result.json
```

Cloud Storage objects should remain private. Downloads pass through FastAPI,
which looks up the document in Cloud SQL and streams the original object.
Previews use the same private path: PDFs and images stream inline, while Office
and text formats are converted to a readable text view.

## Important Modules

- `organizer_v2/api/`: REST endpoints and Swagger documentation.
- `organizer_v2/commands/`: API, worker, and direct-processing entry points.
- `organizer_v2/core/`: configuration and file metadata utilities.
- `organizer_v2/infrastructure/`: Cloud SQL, Redis queue, and search cache.
- `organizer_v2/services/`: OCR, AI analysis, storage, reports, and processing workflow.

## Deployment

Deploy the application components in the same Google Cloud region as Cloud SQL
to reduce latency. Keep Redis, FastAPI, and Cloud SQL on private networking,
store secrets in Secret Manager, and place the public application behind HTTPS.
The sample reverse-proxy configuration is in `deployment/nginx.organizer.conf`.
