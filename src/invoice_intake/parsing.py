from __future__ import annotations

import re
from datetime import datetime

DATE_PATTERNS = [
    "%Y-%m-%d",
    "%m/%d/%Y",
    "%m/%d/%y",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%m-%d-%Y",
    "%B %d, %Y",
    "%b %d, %Y",
    "%d %B %Y",
    "%d %b %Y",
    "%b %d %Y",
    "%B %d %Y",
]

MONTH_NAME_DATE_RE = re.compile(
    r"\b(?:Jan|January|Feb|February|Mar|March|Apr|April|May|Jun|June|Jul|July|"
    r"Aug|August|Sep|Sept|September|Oct|October|Nov|November|Dec|December)"
    r"\s+\d{1,2},?\s+\d{4}\b",
    re.IGNORECASE,
)
NUMERIC_DATE_RE = re.compile(r"\b\d{1,4}[/-]\d{1,2}[/-]\d{2,4}\b")


def clean_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def collapse_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def normalize_date(value: str | None) -> str | None:
    if value is None:
        return None

    candidate = collapse_spaces(value.replace(",", ", "))
    candidate = collapse_spaces(candidate)
    candidate = candidate.replace("Sept ", "Sep ")

    for pattern in DATE_PATTERNS:
        try:
            return datetime.strptime(candidate, pattern).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def find_date_in_text(value: str) -> str | None:
    month_match = MONTH_NAME_DATE_RE.search(value)
    if month_match:
        normalized = normalize_date(month_match.group(0))
        if normalized:
            return normalized

    numeric_match = NUMERIC_DATE_RE.search(value)
    if numeric_match:
        return normalize_date(numeric_match.group(0))
    return None


def normalize_amount(value: str | None) -> float | None:
    if value is None:
        return None
    stripped = re.sub(r"[^0-9.\-]", "", value)
    if not stripped:
        return None
    try:
        return round(float(stripped), 2)
    except ValueError:
        return None


def detect_currency(text: str) -> str | None:
    upper = text.upper()
    if "GBP" in upper or "£" in text:
        return "GBP"
    if "EUR" in upper or "€" in text:
        return "EUR"
    if "USD" in upper or "$" in text:
        return "USD"
    return None
