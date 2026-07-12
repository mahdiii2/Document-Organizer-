export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(_request, context) {
  const { fileHash } = await context.params;
  if (!/^[a-f0-9]{64}$/i.test(fileHash)) {
    return new Response("Introuvable", { status: 404 });
  }

  const fastApiUrl = (process.env.FASTAPI_INTERNAL_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
  const response = await fetch(`${fastApiUrl}/v1/documents/${fileHash}/download`, {
    cache: "no-store",
  });
  return new Response(response.body, {
    status: response.status,
    headers: {
      "Content-Type": response.headers.get("content-type") || "application/octet-stream",
      "Content-Disposition": response.headers.get("content-disposition") || "attachment",
    },
  });
}
