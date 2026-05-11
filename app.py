from __future__ import annotations

import streamlit as st

from invoice_intake.baseline import extract_invoice_baseline
from invoice_intake.data import list_invoice_ids, load_invoice_text
from invoice_intake.llm import OLLAMA_DEFAULT_MODEL, OPENAI_DEFAULT_MODEL, extract_invoice_llm

st.set_page_config(page_title="Invoice Intake Assistant", page_icon=":receipt:", layout="wide")

st.title("Invoice Intake Assistant")
st.caption(
    "A narrow AP workflow: paste invoice text, extract ERP-ready fields, and compare a regex baseline against an LLM."
)

invoice_ids = list_invoice_ids()
selected_invoice = st.selectbox("Load a sample invoice", [""] + invoice_ids)
default_text = load_invoice_text(selected_invoice) if selected_invoice else ""

text = st.text_area("Invoice text", value=default_text, height=350, placeholder="Paste OCR text from an invoice here.")

left, right = st.columns(2)

with left:
    st.subheader("Baseline")
    if st.button("Run baseline", use_container_width=True):
        if not text.strip():
            st.warning("Paste invoice text first.")
        else:
            baseline = extract_invoice_baseline(text)
            st.json(baseline.as_display_dict())

with right:
    st.subheader("LLM")
    provider = st.selectbox("Provider", ["openai", "ollama"], index=1)
    default_model = OLLAMA_DEFAULT_MODEL if provider == "ollama" else OPENAI_DEFAULT_MODEL
    model = st.text_input("Model", value=default_model)
    if st.button("Run LLM extractor", use_container_width=True):
        if not text.strip():
            st.warning("Paste invoice text first.")
        else:
            try:
                llm_result = extract_invoice_llm(text, provider=provider, model=model or None)
                st.json(llm_result.as_display_dict())
            except Exception as exc:
                st.error(str(exc))

st.markdown(
    """
Use this as a draft, not as straight-through automation. A human should still verify totals,
dates, purchase orders, and any field extracted from noisy OCR.
"""
)
