from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

from .baseline import build_review_flags, extract_invoice_baseline
from .schema import InvoiceExtraction

load_dotenv()

OPENAI_DEFAULT_MODEL = "gpt-4o-mini"
OLLAMA_DEFAULT_MODEL = "qwen2.5:3b"

SYSTEM_PROMPT = """You extract accounts payable invoice fields from pasted invoice text.

Rules:
- Return null when a field is missing or unclear.
- Normalize dates to YYYY-MM-DD.
- Normalize currency to a three-letter ISO code when clear.
- Convert money to numbers without currency symbols.
- Keep line_item_summary to at most three concise entries.
- line_item_summary must be a list of short strings, not objects.
- payment_terms is only for terms like Net 15, Due on receipt, or within 30 days.
- If the invoice gives an explicit due date but no separate terms, set payment_terms to null.
- Add review_flags only for meaningful human follow-up, such as OCR ambiguity, contradictory totals, or missing critical fields.
- Do not invent values or infer a due date from payment terms alone.
"""

OLLAMA_TEMPLATE = {
    "vendor_name": None,
    "invoice_number": None,
    "invoice_date": None,
    "due_date": None,
    "currency": None,
    "subtotal": None,
    "tax": None,
    "total": None,
    "purchase_order": None,
    "payment_terms": None,
    "remit_email": None,
    "line_item_summary": [],
    "review_flags": [],
}


def extract_invoice_llm(text: str, provider: str, model: str | None = None) -> InvoiceExtraction:
    if provider == "openai":
        return extract_invoice_openai(text, model or OPENAI_DEFAULT_MODEL)
    if provider == "ollama":
        return extract_invoice_ollama(text, model or OLLAMA_DEFAULT_MODEL)
    raise ValueError(f"Unsupported provider: {provider}")


def extract_invoice_openai(text: str, model: str = OPENAI_DEFAULT_MODEL) -> InvoiceExtraction:
    client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
    response = client.responses.parse(
        model=model,
        input=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        text_format=InvoiceExtraction,
    )
    extraction = _merge_with_baseline(text, response.output_parsed)
    base_flags = build_review_flags(extraction)
    extraction.review_flags = base_flags + [flag for flag in extraction.review_flags if flag not in base_flags]
    return extraction


def extract_invoice_ollama(text: str, model: str = OLLAMA_DEFAULT_MODEL) -> InvoiceExtraction:
    payload = {
        "model": model,
        "stream": False,
        "format": "json",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    "Return one JSON object with exactly these keys and no additional keys.\n"
                    "Keep missing fields as null.\n"
                    f"{json.dumps(OLLAMA_TEMPLATE, indent=2)}\n\n"
                    "Invoice text:\n"
                    f"{text}"
                ),
            },
        ],
        "options": {"temperature": 0},
    }
    request = urllib.request.Request(
        "http://127.0.0.1:11434/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError("Could not reach Ollama. Start it with `ollama serve`.") from exc

    content = body.get("message", {}).get("content", "")
    parsed = _parse_first_json_object(content)
    parsed["line_item_summary"] = _normalize_line_items(parsed.get("line_item_summary"))
    if _looks_like_due_date_phrase(parsed.get("payment_terms")) and parsed.get("due_date"):
        parsed["payment_terms"] = None
    parsed["payment_terms"] = _validate_payment_terms(parsed.get("payment_terms"), text)
    extraction = _merge_with_baseline(text, InvoiceExtraction.model_validate(parsed))
    base_flags = build_review_flags(extraction)
    extraction.review_flags = base_flags + [flag for flag in extraction.review_flags if flag not in base_flags]
    return extraction


def _parse_first_json_object(content: str) -> dict[str, Any]:
    content = content.strip()
    if content.startswith("```"):
        lines = [line for line in content.splitlines() if not line.startswith("```")]
        content = "\n".join(lines).strip()

    decoder = json.JSONDecoder()
    for index, char in enumerate(content):
        if char != "{":
            continue
        try:
            parsed, _ = decoder.raw_decode(content[index:])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue
    raise ValueError("Model response did not contain a valid JSON object.")


def _normalize_line_items(raw_items: Any) -> list[str]:
    if not isinstance(raw_items, list):
        return []

    normalized: list[str] = []
    for item in raw_items:
        if isinstance(item, str):
            cleaned = item.strip()
        elif isinstance(item, dict):
            cleaned = str(item.get("description") or item.get("item") or "").strip()
        else:
            cleaned = str(item).strip()
        if cleaned:
            normalized.append(cleaned)
        if len(normalized) == 3:
            break
    return normalized


def _looks_like_due_date_phrase(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    lowered = value.lower()
    return lowered.startswith("pay by") or lowered.startswith("due by") or lowered.startswith("payment due")


def _validate_payment_terms(value: Any, text: str) -> str | None:
    if not isinstance(value, str):
        return None
    compact_text = " ".join(text.lower().split())
    compact_value = " ".join(value.lower().split())
    return value if compact_value in compact_text else None


def _merge_with_baseline(text: str, extraction: InvoiceExtraction) -> InvoiceExtraction:
    baseline = extract_invoice_baseline(text)
    merged = extraction.model_copy(deep=True)

    fallback_fields = [
        "vendor_name",
        "invoice_number",
        "invoice_date",
        "due_date",
        "currency",
        "subtotal",
        "tax",
        "total",
        "purchase_order",
        "payment_terms",
        "remit_email",
    ]
    for field in fallback_fields:
        current = getattr(merged, field)
        fallback = getattr(baseline, field)
        if current in (None, "", []):
            setattr(merged, field, fallback)

    if (
        merged.vendor_name
        and baseline.vendor_name
        and baseline.vendor_name.lower().startswith(merged.vendor_name.lower())
    ):
        merged.vendor_name = baseline.vendor_name

    if (
        merged.invoice_number
        and baseline.invoice_number
        and baseline.invoice_number.lower() in merged.invoice_number.lower()
    ):
        merged.invoice_number = baseline.invoice_number

    if merged.due_date and baseline.due_date is None and baseline.payment_terms:
        merged.due_date = None

    if (
        merged.subtotal is not None
        and merged.tax is not None
        and merged.total is not None
        and abs((merged.subtotal + merged.tax) - merged.total) > 0.01
        and baseline.subtotal is None
    ):
        merged.subtotal = None

    if not merged.line_item_summary:
        merged.line_item_summary = baseline.line_item_summary
    merged.line_item_summary = [
        item
        for item in merged.line_item_summary
        if not re.search(r"^(subtotal|tax|sales tax|total)\b", item, re.IGNORECASE)
    ][:3]

    return merged
