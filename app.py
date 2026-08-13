"""Streamlit interface for DOCX PII redaction."""

from __future__ import annotations

import json
import logging
import os
import random
import tempfile
import threading
import time
from pathlib import Path
from urllib.request import Request, urlopen

import streamlit as st

from redact_pii import build_analyzer, redact_docx


MAX_UPLOAD_BYTES = 10 * 1024 * 1024
LOGGER = logging.getLogger(__name__)
KEEP_ALIVE_URL = os.getenv("KEEP_ALIVE_URL", "https://scalerlabs-assign.onrender.com/_stcore/health")


@st.cache_resource(show_spinner="Loading PII detection model...")
def get_analyzer():
    """Load the NLP model once for the running service."""
    return build_analyzer()


def keep_awake() -> None:
    """Ping the deployed service at random intervals."""
    while True:
        try:
            request = Request(KEEP_ALIVE_URL, headers={"User-Agent": "pii-redaction-keep-alive"})
            with urlopen(request, timeout=30) as response:
                LOGGER.info("Keep-alive ping returned %s", response.status)
        except Exception as exc:
            LOGGER.warning("Keep-alive ping failed: %s", exc)
        time.sleep(random.uniform(3, 14) * 60)


@st.cache_resource(show_spinner=False)
def start_keep_awake() -> threading.Thread:
    """Start one background keep-alive thread per app process."""
    thread = threading.Thread(target=keep_awake, name="render-keep-alive", daemon=True)
    thread.start()
    return thread


def process_upload(uploaded_file) -> tuple[bytes, bytes, dict]:
    """Redact one uploaded DOCX inside a short-lived temporary directory."""
    with tempfile.TemporaryDirectory(prefix="pii-redaction-") as temp_dir:
        workspace = Path(temp_dir)
        input_path = workspace / "input.docx"
        output_path = workspace / "redacted.docx"
        report_path = workspace / "redaction_report.json"
        input_path.write_bytes(uploaded_file.getvalue())
        summary = redact_docx(input_path, output_path, report_path, get_analyzer())
        return output_path.read_bytes(), report_path.read_bytes(), summary


st.set_page_config(page_title="PII Redaction Tool", layout="centered")
start_keep_awake()
st.title("PII Redaction Tool")
st.caption("DOCX PII redaction using Presidio, spaCy, and structured identifier rules.")

uploaded_file = st.file_uploader("Upload a Word document", type=["docx"])
st.caption("Files are processed in a temporary directory and are not retained by the application.")

if uploaded_file:
    if uploaded_file.size > MAX_UPLOAD_BYTES:
        st.error("The uploaded file exceeds the 10 MB application limit.")
    elif st.button("Redact document", type="primary"):
        try:
            with st.spinner("Detecting and replacing PII. Large documents may take a minute."):
                redacted_docx, audit_log, summary = process_upload(uploaded_file)
            st.session_state["result"] = (redacted_docx, audit_log, summary, uploaded_file.name)
        except Exception as exc:
            st.error("The document could not be processed. Confirm that it is a valid DOCX file and try again.")
            st.exception(exc)

if "result" in st.session_state:
    redacted_docx, audit_log, summary, input_name = st.session_state["result"]
    st.success(f"Completed: {summary['total_findings']} redaction events.")
    st.dataframe(
        [
            {"PII type": pii_type.replace("_", " ").title(), "Redactions": count}
            for pii_type, count in sorted(summary["counts_by_type"].items())
        ],
        hide_index=True,
        use_container_width=True,
    )
    st.download_button(
        "Download redacted DOCX",
        redacted_docx,
        file_name=f"{Path(input_name).stem}_redacted.docx",
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    st.download_button(
        "Download audit log",
        audit_log,
        file_name=f"{Path(input_name).stem}_redaction_report.json",
        mime="application/json",
    )
    with st.expander("Run summary"):
        st.code(json.dumps({key: value for key, value in summary.items() if key != "findings"}, indent=2))
