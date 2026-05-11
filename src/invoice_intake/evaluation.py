from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .baseline import extract_invoice_baseline
from .data import load_ground_truth, load_invoice_text
from .llm import extract_invoice_llm

EVAL_FIELDS = [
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


def normalize_value(field: str, value: Any) -> Any:
    if value is None:
        return None
    if field in {"subtotal", "tax", "total"}:
        return round(float(value), 2)
    if isinstance(value, str):
        return " ".join(value.lower().split())
    return value


def score_prediction(expected: dict[str, Any], predicted: dict[str, Any]) -> dict[str, Any]:
    matches: dict[str, bool] = {}
    for field in EVAL_FIELDS:
        matches[field] = normalize_value(field, expected.get(field)) == normalize_value(field, predicted.get(field))
    correct = sum(matches.values())
    return {
        "correct_fields": correct,
        "total_fields": len(EVAL_FIELDS),
        "field_accuracy": correct / len(EVAL_FIELDS),
        "matches": matches,
    }


def run_evaluation(provider: str, model: str | None = None) -> dict[str, Any]:
    examples = load_ground_truth()
    results: list[dict[str, Any]] = []

    for example in examples:
        invoice_text = load_invoice_text(example["id"])
        if provider == "baseline":
            extraction = extract_invoice_baseline(invoice_text)
        else:
            extraction = extract_invoice_llm(invoice_text, provider=provider, model=model)

        predicted = extraction.model_dump()
        score = score_prediction(example["expected"], predicted)
        results.append(
            {
                "id": example["id"],
                "expected": example["expected"],
                "predicted": predicted,
                "score": score,
            }
        )

    total_correct = sum(item["score"]["correct_fields"] for item in results)
    total_fields = len(results) * len(EVAL_FIELDS)
    exact_match_count = sum(item["score"]["correct_fields"] == len(EVAL_FIELDS) for item in results)

    return {
        "provider": provider,
        "model": model,
        "examples": len(results),
        "overall_field_accuracy": total_correct / total_fields if total_fields else 0.0,
        "exact_match_rate": exact_match_count / len(results) if results else 0.0,
        "results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run invoice extraction evaluation.")
    parser.add_argument(
        "--provider",
        choices=["baseline", "openai", "ollama"],
        default="baseline",
        help="Which extractor to evaluate.",
    )
    parser.add_argument("--model", default=None, help="Optional model override.")
    parser.add_argument(
        "--save-json",
        default="artifacts/last_eval.json",
        help="Where to save the full evaluation output.",
    )
    args = parser.parse_args()

    result = run_evaluation(provider=args.provider, model=args.model)
    output_path = Path(args.save_json)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    print(f"Provider: {result['provider']}")
    if result["model"]:
        print(f"Model: {result['model']}")
    print(f"Examples: {result['examples']}")
    print(f"Overall field accuracy: {result['overall_field_accuracy']:.1%}")
    print(f"Exact-match rate: {result['exact_match_rate']:.1%}")
    print()
    for item in result["results"]:
        missed = [field for field, matched in item["score"]["matches"].items() if not matched]
        missed_text = ", ".join(missed) if missed else "none"
        print(f"{item['id']}: {item['score']['field_accuracy']:.1%} ({missed_text})")


if __name__ == "__main__":
    main()
