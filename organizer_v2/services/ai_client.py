import base64
import json
import os
import re

import requests

from ..core.config import AI_API_KEY, AI_BASE_URL, AI_MODEL, AI_TIMEOUT_SECONDS, IMAGE_FILES


def extract_json_object(text):
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        pass
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        try:
            return json.loads(fenced.group(1))
        except Exception:
            pass
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except Exception:
            return None
    return None


def image_data_url(file_path, mime_type):
    with open(file_path, "rb") as f:
        encoded = base64.b64encode(f.read()).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def build_prompt(file_name, file_path, text):
    source_rule = (
        "Use the attached image as the primary source. Do not assume OCR text exists."
        if not text
        else "Use the extracted document text as the primary source."
    )
    return f"""
Analyze this uploaded document and return one file-level summary.

Return only valid JSON with this exact shape:
{{
  "summary": "short summary of what this document is about",
  "tags": ["tag1", "tag2", "tag3"],
  "language": "French/English/Arabic/Other/Mixed",
  "document_type": "invoice/contract/report/letter/spreadsheet/presentation/order/statuts/image/other",
  "main_document_date": "the primary date of the document as a whole, or empty string if unclear",
  "all_detected_dates": ["every date detected anywhere in the document"],
  "message_dates": ["dates belonging to individual letters/messages"],
  "sender_names": ["clearly identified senders or signers"],
  "receiver_names": ["clearly identified recipients"],
  "messages": [
    {{
      "message_date": "date of this individual message, or empty string",
      "sender_name": "sender of this individual message, or empty string",
      "receiver_name": "recipient of this individual message, or empty string",
      "subject": "subject of this individual message, or empty string",
      "reference": "reference number, or empty string",
      "summary": "short summary of this individual message"
    }}
  ],
  "entities": ["person, company, place, account number, reference, or other important named item"],
  "needs_review": false
}}

Rules:
- {source_rule}
- Use the file name as a clue, but do not invent facts.
- Preserve names, dates, amounts, references, account numbers, legal forms, IDs, RCCM values, tax numbers, and place names exactly as written.
- Keep the summary short and clear.
- Tags should be useful for search later.
- A file may contain multiple letters, notices, invoices, or authorizations. Return each separately in messages.
- Identify senders and recipients only when the document clearly supports the relationship.
- A person declaring "I, the undersigned" is usually a sender. A person receiving authorization is not necessarily the letter recipient.
- Preserve sender, recipient, subject, date, and reference values exactly as written.
- If the document is unclear, partially hidden, handwritten, or too low-resolution, set needs_review true.
- No markdown.

File name:
{file_name}

File location:
{file_path}

Extracted text, if any:
{text[:8000]}
"""


def call_ai(messages, max_tokens=1800):
    if not AI_API_KEY:
        raise RuntimeError("AI_API_KEY or GROQ_API_KEY is not set.")

    response = requests.post(
        f"{AI_BASE_URL.rstrip('/')}/chat/completions",
        headers={
            "Authorization": f"Bearer {AI_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": AI_MODEL,
            "messages": messages,
            "temperature": 0,
            "max_tokens": max_tokens,
        },
        timeout=AI_TIMEOUT_SECONDS,
    )
    if not response.ok:
        detail = response.text.strip()
        raise RuntimeError(
            f"AI request failed with HTTP {response.status_code}: "
            f"{detail[:1000] or response.reason}"
        )
    return response.json()["choices"][0]["message"]["content"].strip()


def summarize_document(file_path, metadata, text):
    prompt = build_prompt(metadata["file_name"], file_path, text)
    content = [{"type": "text", "text": prompt}]

    if metadata["file_extension"] in IMAGE_FILES and not text.strip():
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": image_data_url(file_path, metadata["mime_type"])},
            }
        )

    response_text = call_ai(
        [
            {
                "role": "system",
                "content": "You extract document facts from text or images and return only valid JSON.",
            },
            {"role": "user", "content": content},
        ]
    )
    data = extract_json_object(response_text)
    if not data:
        raise RuntimeError(f"AI returned invalid JSON: {response_text[:500]}")
    return normalize_ai_result(data)


def normalize_list(value):
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def normalize_messages(value):
    if not isinstance(value, list):
        return []
    messages = []
    for item in value:
        if not isinstance(item, dict):
            continue
        message = {
            "message_date": str(item.get("message_date", "")).strip(),
            "sender_name": str(item.get("sender_name", "")).strip(),
            "receiver_name": str(item.get("receiver_name", "")).strip(),
            "subject": str(item.get("subject", "")).strip(),
            "reference": str(item.get("reference", "")).strip(),
            "summary": str(item.get("summary", "")).strip(),
        }
        if any(message.values()):
            messages.append(message)
    return messages


def unique_values(values):
    result = []
    seen = set()
    for value in values:
        cleaned = str(value or "").strip()
        key = cleaned.casefold()
        if cleaned and key not in seen:
            result.append(cleaned)
            seen.add(key)
    return result


def normalize_ai_result(data):
    messages = normalize_messages(data.get("messages"))
    message_dates = unique_values(
        normalize_list(data.get("message_dates"))
        + [message["message_date"] for message in messages]
    )
    sender_names = unique_values(
        normalize_list(data.get("sender_names"))
        + [message["sender_name"] for message in messages]
    )
    receiver_names = unique_values(
        normalize_list(data.get("receiver_names"))
        + [message["receiver_name"] for message in messages]
    )
    return {
        "summary": str(data.get("summary", "")).strip(),
        "tags": normalize_list(data.get("tags")),
        "language": str(data.get("language", "unknown")).strip() or "unknown",
        "document_type": str(data.get("document_type", "unknown")).strip() or "unknown",
        "main_document_date": str(data.get("main_document_date", "")).strip(),
        "all_detected_dates": normalize_list(data.get("all_detected_dates")),
        "message_date": message_dates[0] if message_dates else "",
        "sender_name": sender_names[0] if sender_names else "",
        "receiver_name": receiver_names[0] if receiver_names else "",
        "message_dates": message_dates,
        "sender_names": sender_names,
        "receiver_names": receiver_names,
        "messages": messages,
        "entities": normalize_list(data.get("entities")),
        "needs_review": bool(data.get("needs_review", False)),
    }
