from __future__ import annotations

import re

from .parsing import clean_lines, collapse_spaces, detect_currency, find_date_in_text, normalize_amount
from .schema import InvoiceExtraction

MONEY_RE = re.compile(
    r"(?P<prefix>USD|EUR|GBP)?\s*(?P<symbol>[$€£])?\s*(?P<amount>\d[\d,]*\.\d{2})",
    re.IGNORECASE,
)

VENDOR_SKIP_RE = re.compile(
    r"^(invoice|bill|statement|reference|ref|customer|bill to|ship to|subtotal|tax|total|amount payable|"
    r"amount due|questions|support|items|currency|terms)\b",
    re.IGNORECASE,
)

LINE_ITEM_SKIP_RE = re.compile(
    r"\b(subtotal|tax|total|amount payable|amount due|balance due|grand total|vat|terms|invoice|bill)\b",
    re.IGNORECASE,
)


def _extract_field(lines: list[str], patterns: list[re.Pattern[str]]) -> str | None:
    for line in lines:
        for pattern in patterns:
            match = pattern.search(line)
            if match:
                value = match.group("value").strip(" .:-")
                return collapse_spaces(value)
    return None


def _extract_vendor(lines: list[str]) -> str | None:
    for line in lines[:4]:
        if VENDOR_SKIP_RE.search(line):
            continue
        if "@" in line:
            continue
        if len(line) < 3:
            continue
        return collapse_spaces(line)
    return None


def _extract_first_date(lines: list[str]) -> str | None:
    for line in lines:
        date_value = find_date_in_text(line)
        if date_value:
            return date_value
    return None


def _extract_money_from_label(lines: list[str], label_patterns: list[re.Pattern[str]]) -> float | None:
    for line in lines:
        if any(pattern.search(line) for pattern in label_patterns):
            matches = MONEY_RE.findall(line)
            if matches:
                _, _, amount = matches[-1]
                return normalize_amount(amount)
    return None


def _extract_currency(lines: list[str]) -> str | None:
    for line in lines:
        currency = detect_currency(line)
        if currency:
            return currency
    return None


def _extract_line_items(lines: list[str]) -> list[str]:
    results: list[str] = []
    for line in lines:
        if LINE_ITEM_SKIP_RE.search(line):
            continue
        if not MONEY_RE.search(line):
            continue
        stripped = re.sub(r"\s*\.*\s*(USD|EUR|GBP)?\s*[$€£]?\s*\d[\d,]*\.\d{2}\s*$", "", line, flags=re.IGNORECASE)
        stripped = collapse_spaces(stripped)
        if stripped and stripped not in results:
            results.append(stripped)
        if len(results) == 3:
            break
    return results


def extract_invoice_baseline(text: str) -> InvoiceExtraction:
    lines = clean_lines(text)

    invoice_number = _extract_field(
        lines,
        [
            re.compile(r"(?:invoice\s*(?:number|no\.?|#|id)|bill\s*no|inv\s*#|customer invoice|reference number|ref)\s*[:#-]?\s*(?P<value>[A-Za-z0-9\-]+)", re.IGNORECASE),
        ],
    )
    invoice_date = _extract_field(
        lines,
        [
            re.compile(r"(?:invoice\s*(?:date|posted)|statement date|issued|billed on|date)\s*[:#-]?\s*(?P<value>.+)$", re.IGNORECASE),
        ],
    )
    due_date = _extract_field(
        lines,
        [
            re.compile(r"(?:due date|pay by|payment due|please remit no later than)\s*[:#-]?\s*(?P<value>.+)$", re.IGNORECASE),
        ],
    )
    payment_terms = _extract_field(
        lines,
        [
            re.compile(r"(?P<value>within\s+\d+\s+days)\b", re.IGNORECASE),
            re.compile(r"(?:terms)\s*[:#-]?\s*(?P<value>.+)$", re.IGNORECASE),
            re.compile(r"(?P<value>net\s*\d+)\b", re.IGNORECASE),
            re.compile(r"(?P<value>due on receipt)\b", re.IGNORECASE),
        ],
    )
    purchase_order = _extract_field(
        lines,
        [
            re.compile(r"\b(?P<value>PO-[A-Za-z0-9\-]+)\b", re.IGNORECASE),
            re.compile(
                r"\b(?:purchase order|po number|po reference|p\.?o\.?|po)\b\s*[:#-]?\s*(?P<value>[A-Za-z0-9\-]+)",
                re.IGNORECASE,
            ),
        ],
    )
    remit_email = _extract_field(
        lines,
        [
            re.compile(r"(?P<value>[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,})", re.IGNORECASE),
        ],
    )

    normalized_invoice_date = find_date_in_text(invoice_date or "") if invoice_date else None
    normalized_due_date = find_date_in_text(due_date or "") if due_date else None

    extraction = InvoiceExtraction(
        vendor_name=_extract_vendor(lines),
        invoice_number=invoice_number,
        invoice_date=normalized_invoice_date or _extract_first_date(lines),
        due_date=normalized_due_date,
        currency=_extract_currency(lines),
        subtotal=_extract_money_from_label(lines, [re.compile(r"\bsubtotal\b", re.IGNORECASE)]),
        tax=_extract_money_from_label(
            lines,
            [
                re.compile(r"^\s*tax\b", re.IGNORECASE),
                re.compile(r"^\s*vat\b", re.IGNORECASE),
            ],
        ),
        total=_extract_money_from_label(
            lines,
            [
                re.compile(r"\btotal due\b", re.IGNORECASE),
                re.compile(r"\bamount payable\b", re.IGNORECASE),
                re.compile(r"\bamount due\b", re.IGNORECASE),
                re.compile(r"\bbalance due\b", re.IGNORECASE),
                re.compile(r"\bgrand total\b", re.IGNORECASE),
                re.compile(r"^\s*total\b", re.IGNORECASE),
            ],
        ),
        purchase_order=purchase_order,
        payment_terms=payment_terms,
        remit_email=remit_email,
        line_item_summary=_extract_line_items(lines),
        review_flags=[],
    )
    extraction.review_flags = build_review_flags(extraction)
    return extraction


def build_review_flags(extraction: InvoiceExtraction) -> list[str]:
    flags: list[str] = []
    if not extraction.vendor_name:
        flags.append("Vendor name missing or unclear.")
    if not extraction.invoice_number:
        flags.append("Invoice number missing or unclear.")
    if not extraction.invoice_date:
        flags.append("Invoice date missing or unclear.")
    if extraction.total is None:
        flags.append("Total amount missing or unclear.")
    if extraction.due_date is None and extraction.payment_terms is None:
        flags.append("No due date or payment terms found.")
    if (
        extraction.subtotal is not None
        and extraction.tax is not None
        and extraction.total is not None
        and abs((extraction.subtotal + extraction.tax) - extraction.total) > 0.01
    ):
        flags.append("Subtotal, tax, and total do not reconcile.")
    if extraction.invoice_date and extraction.due_date and extraction.due_date < extraction.invoice_date:
        flags.append("Due date is earlier than invoice date.")
    return flags
