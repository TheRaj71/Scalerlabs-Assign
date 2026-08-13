# PII Redaction Tool

This project redacts PII from a Word document and writes a new `.docx` with fake but consistent replacements. The implementation uses Microsoft Presidio with a spaCy NLP model for names, organizations, phones, emails, IPs, SSNs, and credit cards, plus custom recognizers for company suffixes, mailing-address lines, DOB-context dates, and India-specific identifiers.

## Setup

```powershell
py -3 -m venv .venv
.\.venv\Scripts\activate
python -m pip install -r requirements.txt
```

If the spaCy model is not available after installation, run `python -m spacy download en_core_web_sm`.

## Run

```powershell
python redact_pii.py "Red Herring Prospectus.docx"
```

The script creates:

- `Red_Herring_Prospectus_redacted.docx`
- `pii_detection_report.json`
- `evaluation_report.md`
- `evaluation_cases.json`
- `EVALUATION_STRATEGY_AND_METRICS.md`
- `PRESENTATION_SCRIPT.md`
- `extracted_text.txt`

## Web App and Render Deployment

`app.py` provides a Streamlit interface for uploading a `.docx`, downloading the redacted document, and downloading its audit log. Uploaded files and generated files are processed in a short-lived temporary directory and are not written to the repository or persistent storage.

The repository includes `render.yaml`. In Render, create a new Blueprint and select this GitHub repository. Render will use the declared build command and start the Streamlit service on its assigned `PORT`. The service should be treated as a demonstration environment because uploaded documents may contain sensitive information.

When the Streamlit process starts, it launches a background keep-alive thread. The thread requests the deployed health endpoint at a randomized interval between three and fourteen minutes. The endpoint can be changed without modifying code by setting `KEEP_ALIVE_URL` in Render's environment settings.

## Approach

Presidio and spaCy provide the main entity detection. I added custom rules because prospectus documents contain structured contact blocks such as registered offices, corporate offices, telephone lines, and legal company names. The document is India-based, so the rules also cover Aadhaar, PAN, GSTIN, CIN, IFSC, UPI IDs, bank accounts, passport numbers, driving licences, voter IDs, and IPv6 addresses. Replacements are generated with Faker and cached, so the same original value always receives the same fake value during a run.

The redaction process has a second exact-match pass. Once a value is confidently detected, later identical occurrences are replaced with the same fake value even when they appear in a sentence structure that the NLP model does not recognize. The detection log marks those entries with `known_value_repeat`.

## Evaluation

`evaluation_cases.json` is a small labeled fixture dataset used only for testing; it is not a list of values hardcoded for redaction. The script reads it after processing the DOCX, compares expected PII types with detected types, and writes `evaluation_report.md`. See `EVALUATION_STRATEGY_AND_METRICS.md` for the exact metric formulas, scope, limitations, and current results.

## Tradeoffs

The tool does not redact every date, number, or URL because this prospectus contains regulatory dates, financial amounts, clause references, and public corporate websites that are not PII. DOB and ambiguous IDs are context-based and can be missed if their usual label is absent. Company detection is tuned toward legal names and contact-block organizations; this improves precision but can miss short informal company references. The generated evaluation metrics measure the supplied labeled synthetic suite, not an independent production benchmark.
