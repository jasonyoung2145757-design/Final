from __future__ import annotations

import argparse
import json
from pathlib import Path

from .baseline import extract_invoice_baseline
from .llm import extract_invoice_llm


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract invoice fields from pasted text or a file.")
    parser.add_argument("--provider", choices=["baseline", "openai", "ollama"], default="baseline")
    parser.add_argument("--model", default=None, help="Optional model override.")
    parser.add_argument("--file", type=Path, help="Path to a text file that contains invoice text.")
    parser.add_argument("--text", help="Raw invoice text to parse.")
    args = parser.parse_args()

    if not args.file and not args.text:
        parser.error("Provide either --file or --text.")

    raw_text = args.text if args.text is not None else args.file.read_text(encoding="utf-8")

    if args.provider == "baseline":
        result = extract_invoice_baseline(raw_text)
    else:
        result = extract_invoice_llm(raw_text, provider=args.provider, model=args.model)

    print(json.dumps(result.model_dump(), indent=2))


if __name__ == "__main__":
    main()
