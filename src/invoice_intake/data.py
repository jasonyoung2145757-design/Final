from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
INVOICE_DIR = DATA_DIR / "invoices"
GROUND_TRUTH_PATH = DATA_DIR / "ground_truth.json"


def load_ground_truth() -> list[dict[str, Any]]:
    return json.loads(GROUND_TRUTH_PATH.read_text(encoding="utf-8"))


def load_invoice_text(invoice_id: str) -> str:
    return (INVOICE_DIR / invoice_id).read_text(encoding="utf-8")


def list_invoice_ids() -> list[str]:
    return sorted(path.name for path in INVOICE_DIR.glob("*.txt"))
