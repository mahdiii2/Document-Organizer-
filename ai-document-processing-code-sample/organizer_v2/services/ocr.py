from google.api_core.client_options import ClientOptions
from google.cloud import documentai

from ..core.config import (
    GOOGLE_DOCUMENT_AI_LOCATION,
    GOOGLE_DOCUMENT_AI_PROCESSOR_ID,
    GOOGLE_PROJECT_ID,
)


def get_document_ai_client():
    endpoint = f"{GOOGLE_DOCUMENT_AI_LOCATION}-documentai.googleapis.com"
    return documentai.DocumentProcessorServiceClient(
        client_options=ClientOptions(api_endpoint=endpoint)
    )


def extract_text_with_google_ocr(file_path, mime_type):
    if not GOOGLE_PROJECT_ID:
        raise RuntimeError("GOOGLE_PROJECT_ID is not configured.")
    if not GOOGLE_DOCUMENT_AI_PROCESSOR_ID:
        raise RuntimeError("GOOGLE_DOCUMENT_AI_PROCESSOR_ID is not configured.")

    client = get_document_ai_client()
    processor_name = client.processor_path(
        GOOGLE_PROJECT_ID,
        GOOGLE_DOCUMENT_AI_LOCATION,
        GOOGLE_DOCUMENT_AI_PROCESSOR_ID,
    )

    with open(file_path, "rb") as source:
        content = source.read()

    request = documentai.ProcessRequest(
        name=processor_name,
        raw_document=documentai.RawDocument(content=content, mime_type=mime_type),
    )
    result = client.process_document(request=request)
    text = (result.document.text or "").strip()
    if not text:
        raise RuntimeError("Google Document AI returned no readable text.")
    return text
