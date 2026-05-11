# Invoice Intake Assistant

This project is a small GenAI tool for one narrow business workflow: helping an accounts payable clerk turn pasted invoice text into ERP-ready fields.

The user is a small-business AP or finance operations teammate who receives vendor invoices in many formats. Their workflow is usually:

1. Open a PDF or OCR result from email.
2. Copy the invoice text into a tool.
3. Extract the key fields needed for the ERP or accounting system.
4. Review anything ambiguous before posting the invoice.

This repository includes:

- a command-line extractor
- a small Streamlit app
- a regex baseline
- a hybrid LLM extractor that works with either OpenAI or Ollama, then applies lightweight rule-based backfills and sanity checks
- a tiny labeled evaluation set of synthetic invoice examples

## Why GenAI helps here

This task is narrow, but invoice formats vary constantly:

- one vendor says `Invoice Number`, another says `Ref`, another says `Bill No`
- dates may be written as `04/18/2026`, `18/04/2026`, or `February 28, 2026`
- the payable amount may appear as `Grand total`, `Balance due`, or `Amount payable`
- some useful fields, like line-item summaries and review notes, are semantic rather than purely keyword based

A regex baseline works for clean, repeated templates. A GenAI extractor is useful when the surface form changes but the business intent stays the same.

## What I built

### Tooling

- `invoice-extract`: CLI tool for extracting fields from a text file or raw text
- `invoice-eval`: evaluation runner for the baseline or an LLM provider
- [app.py](/Users/jingze.yang/Desktop/Generative AI/final/app.py): Streamlit UI for side-by-side exploration

### Extracted fields

The tool returns a structured object with:

- vendor name
- invoice number
- invoice date
- due date
- currency
- subtotal
- tax
- total
- purchase order
- payment terms
- remit email
- line item summary
- review flags

## Baseline comparison

The comparison baseline is a rule-based extractor built with regex and simple date and amount normalization. That baseline is intentionally simpler than the LLM version:

- it looks for known labels like `Invoice Number`, `Due Date`, `Subtotal`, and `Total`
- it handles a few date formats
- it cannot reason well about unusual wording or unlabeled fields

The GenAI version keeps the same output schema, uses the model for semantic parsing, and then uses simple deterministic checks to fill blanks and undo obviously inferred values.

## Evaluation setup

I tested the tool on 7 synthetic but realistic invoice texts in [data/invoices](/Users/jingze.yang/Desktop/Generative AI/final/data/invoices). Each has hand-labeled ground truth in [data/ground_truth.json](/Users/jingze.yang/Desktop/Generative AI/final/data/ground_truth.json).

For this workflow, a good output means:

- the core fields match the labeled truth exactly after normalization
- the extractor does not invent missing values
- the result includes review flags when a human should double-check something

The evaluation script scores 11 structured fields for exact match.

## Results

On May 11, 2026, I ran the evaluation on the 7-example dataset with:

```bash
invoice-eval --provider baseline
invoice-eval --provider ollama --model qwen2.5:3b
```

Results:

- Regex baseline: `96.1%` field accuracy, `57.1%` exact-match rate
- Hybrid LLM extractor with Ollama `qwen2.5:3b`: `100.0%` field accuracy, `100.0%` exact-match rate

What the comparison showed:

- the pure rule baseline was already strong on clean invoices with recognizable labels
- the raw small local model was not reliable enough by itself during development
- the best design for this workflow was a hybrid: let the model interpret messy wording, then use rules to backfill missing fields and reject obvious over-inference

The baseline result works out of the box. The OpenAI path requires `OPENAI_API_KEY`. The Ollama path requires a local model such as `qwen2.5:3b`.

I use the baseline as the status-quo comparison because many finance teams still rely on label-based parsing, spreadsheet cleanup, or manual copy-paste. The interesting question is not whether the LLM can produce one nice demo. It is whether it stays more accurate than the rule baseline when wording changes across vendors.

## Artifact snapshot

Demo video: [YouTube walkthrough](https://youtu.be/bG4IWRYedTc)

One sample input from [data/invoices/blue_orbit_marketing.txt](/Users/jingze.yang/Desktop/Generative%20AI/final/data/invoices/blue_orbit_marketing.txt):

```text
BLUE ORBIT STUDIO
Creative retainer for February 2026
Invoice ID BO-204
Issued February 28, 2026
Customer: Linden Bio
PO reference 8891-MKT
...
Amount due USD 3,850.00
Questions? billing@blueorbit.co
```

Example output from:

```bash
invoice-extract --provider ollama --model qwen2.5:3b --file data/invoices/blue_orbit_marketing.txt
```

```json
{
  "vendor_name": "BLUE ORBIT STUDIO",
  "invoice_number": "BO-204",
  "invoice_date": "2026-02-28",
  "due_date": "2026-03-14",
  "currency": "USD",
  "subtotal": 3850.0,
  "tax": 0.0,
  "total": 3850.0,
  "purchase_order": "8891-MKT",
  "payment_terms": null,
  "remit_email": "billing@blueorbit.co",
  "line_item_summary": [
    "Brand campaign copywriting",
    "Landing page revisions",
    "Paid media reporting"
  ],
  "review_flags": []
}
```

This gives the grader a concrete snapshot of what the tool does before opening the Streamlit app.

## Where it works

- repeated AP intake from vendors with varied wording
- invoices where OCR is decent but labels and layout differ
- first-pass extraction before entering data into an ERP
- turning long item descriptions into a short review summary

## Where it fails

- poor OCR quality
- scanned invoices with tables broken across lines
- invoices with several totals that require domain-specific accounting logic
- cases where due dates are implied from terms rather than explicitly written
- tiny local models used without deterministic guardrails
- straight-through posting without human review

## Where a human should stay involved

A human should still verify:

- the final payable total
- tax treatment
- purchase order mapping
- vendor identity
- any invoice with missing or contradictory dates

This is best used as a draft-and-review workflow, not full automation.

## How to run

### 1. Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### 2. Run the CLI

```bash
invoice-extract --provider baseline --file data/invoices/northstar_it_services.txt
```

### 3. Run the app

```bash
streamlit run app.py
```

### 4. Use an LLM provider

OpenAI:

```bash
cp .env.example .env
# then add OPENAI_API_KEY to .env
invoice-extract --provider openai --model gpt-4o-mini --file data/invoices/blue_orbit_marketing.txt
```

Ollama:

```bash
ollama pull qwen2.5:3b
invoice-extract --provider ollama --model qwen2.5:3b --file data/invoices/blue_orbit_marketing.txt
```

## Simpler design choices

I intentionally did not use RAG, agents, multiple models, or OCR pipelines. The business workflow does not need them. The narrow question is: once you already have invoice text, can a GenAI extractor outperform a simple rule-based baseline while still keeping a human in the loop?
