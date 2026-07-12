export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function documentUrl(fileHash) {
  if (!/^[a-f0-9]{64}$/i.test(fileHash)) return null;
  const fastApiUrl = (process.env.FASTAPI_INTERNAL_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
  return `${fastApiUrl}/v1/documents/${fileHash}`;
}

async function proxyJson(response) {
  const payload = await response.json().catch(() => ({
    detail: "Le serveur a renvoyé une réponse invalide.",
  }));
  return Response.json(payload, { status: response.status });
}

export async function PATCH(request, context) {
  const { fileHash } = await context.params;
  const url = documentUrl(fileHash);
  if (!url) return Response.json({ detail: "Document introuvable." }, { status: 404 });

  try {
    const response = await fetch(url, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(await request.json()),
      cache: "no-store",
    });
    return proxyJson(response);
  } catch (error) {
    return Response.json({ detail: error.message }, { status: 500 });
  }
}

export async function DELETE(_request, context) {
  const { fileHash } = await context.params;
  const url = documentUrl(fileHash);
  if (!url) return Response.json({ detail: "Document introuvable." }, { status: 404 });

  try {
    const response = await fetch(url, {
      method: "DELETE",
      cache: "no-store",
    });
    return proxyJson(response);
  } catch (error) {
    return Response.json({ detail: error.message }, { status: 500 });
  }
}

export async function POST(_request, context) {
  const { fileHash } = await context.params;
  const url = documentUrl(fileHash);
  if (!url) return Response.json({ detail: "Document introuvable." }, { status: 404 });

  try {
    const response = await fetch(`${url}/restore`, {
      method: "POST",
      cache: "no-store",
    });
    return proxyJson(response);
  } catch (error) {
    return Response.json({ detail: error.message }, { status: 500 });
  }
}
