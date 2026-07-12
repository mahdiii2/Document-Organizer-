import path from "node:path";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 300;

const ACCEPTED_EXTENSIONS = new Set([
  ".docx",
  ".xlsx",
  ".txt",
  ".csv",
  ".pdf",
  ".pptx",
  ".jpg",
  ".jpeg",
  ".png",
  ".webp",
  ".tif",
  ".tiff",
]);

const sleep = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

async function parseJsonResponse(response) {
  const text = await response.text();
  try {
    return JSON.parse(text);
  } catch {
    throw new Error(text || `HTTP ${response.status}`);
  }
}

export async function POST(request) {
  try {
    const incoming = await request.formData();
    const uploadFiles = incoming
      .getAll("files")
      .filter((file) => file && typeof file.arrayBuffer === "function");
    const savePostgres = incoming.get("savePostgres") === "true";
    const maxUploadMb = Number(process.env.MAX_UPLOAD_MB || 50);
    const maxBytes = maxUploadMb * 1024 * 1024;

    if (!uploadFiles.length) {
      return Response.json({ error: "Aucun fichier n'a été téléversé." }, { status: 400 });
    }

    for (const file of uploadFiles) {
      const extension = path.extname(file.name || "").toLowerCase();
      if (!ACCEPTED_EXTENSIONS.has(extension)) {
        return Response.json(
          { error: `Type de fichier non pris en charge : ${file.name}` },
          { status: 400 },
        );
      }
      if (file.size > maxBytes) {
        return Response.json(
          { error: `${file.name} dépasse la limite de ${maxUploadMb} Mo.` },
          { status: 400 },
        );
      }
    }

    const fastApiUrl = (process.env.FASTAPI_INTERNAL_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
    const queuedRequest = new FormData();
    for (const file of uploadFiles) {
      queuedRequest.append("files", file, file.name);
    }
    queuedRequest.append("save_postgres", savePostgres ? "true" : "false");

    const submitResponse = await fetch(`${fastApiUrl}/v1/jobs`, {
      method: "POST",
      body: queuedRequest,
      cache: "no-store",
    });
    const submitted = await parseJsonResponse(submitResponse);
    if (!submitResponse.ok) {
      throw new Error(submitted.detail || submitted.error || "FastAPI a refusé la tâche.");
    }

    const jobId = submitted.job_id;
    const timeoutMs = Number(process.env.JOB_WAIT_TIMEOUT_SECONDS || 290) * 1000;
    const pollMs = Number(process.env.JOB_POLL_INTERVAL_MS || 1000);
    const deadline = Date.now() + timeoutMs;

    while (Date.now() < deadline) {
      await sleep(pollMs);
      const statusResponse = await fetch(`${fastApiUrl}/v1/jobs/${jobId}`, {
        cache: "no-store",
      });
      const job = await parseJsonResponse(statusResponse);

      if (!statusResponse.ok) {
        throw new Error(job.detail || job.error || "Impossible de lire l'état de la tâche.");
      }
      if (job.status === "failed") {
        throw new Error(job.error || "Le worker a échoué.");
      }
      if (job.status === "completed") {
        return Response.json({
          jobId,
          ...job.result,
          queueStatus: job.status,
          downloads: {
            json: `/api/jobs/${jobId}/download?file=json`,
            french: `/api/jobs/${jobId}/download?file=french`,
            original: `/api/jobs/${jobId}/download?file=original`,
            csv: `/api/jobs/${jobId}/download?file=csv`,
          },
        });
      }
    }

    return Response.json(
      {
        error: "La tâche continue en arrière-plan mais le délai d'attente de la requête est dépassé.",
        jobId,
        statusUrl: `${fastApiUrl}/v1/jobs/${jobId}`,
      },
      { status: 504 },
    );
  } catch (error) {
    return Response.json(
      {
        error: error.message || "Impossible de traiter les fichiers téléversés.",
      },
      { status: 500 },
    );
  }
}
