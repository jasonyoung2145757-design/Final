from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class InvoiceExtraction(BaseModel):
    vendor_name: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    currency: str | None = None
    subtotal: float | None = None
    tax: float | None = None
    total: float | None = None
    purchase_order: str | None = None
    payment_terms: str | None = None
    remit_email: str | None = None
    line_item_summary: list[str] = Field(default_factory=list)
    review_flags: list[str] = Field(default_factory=list)

    def as_display_dict(self) -> dict[str, Any]:
        return self.model_dump()
