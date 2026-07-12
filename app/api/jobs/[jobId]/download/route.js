import { readFile } from "node:fs/promises";
import path from "node:path";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const FILES = {
  json: {
    name: "file_summary_report.json",
    type: "application/json; charset=utf-8",
  },
  french: {
    name: "file_summary_report_fr.json",
    type: "application/json; charset=utf-8",
  },
  original: {
    name: "file_summary_report_original.json",
    type: "application/json; charset=utf-8",
  },
  csv: {
    name: "file_summary_report.csv",
    type: "text/csv; charset=utf-8",
  },
};

export async function GET(request, context) {
  const { jobId } = await context.params;
  const fileKey = new URL(request.url).searchParams.get("file") || "json";
  const file = FILES[fileKey];

  if (!file || !/^[A-Za-z0-9_.-]+$/.test(jobId)) {
    return new Response("Introuvable", { status: 404 });
  }

  const outputDir = path.resolve(/*turbopackIgnore: true*/ process.cwd(), ".uploads", jobId, "output");
  const filePath = path.resolve(outputDir, file.name);

  if (!filePath.startsWith(`${outputDir}${path.sep}`)) {
    return new Response("Introuvable", { status: 404 });
  }

  try {
    const data = await readFile(filePath);
    return new Response(data, {
      headers: {
        "Content-Type": file.type,
        "Content-Disposition": `attachment; filename="${file.name}"`,
      },
    });
  } catch {
    return new Response("Introuvable", { status: 404 });
  }
}
