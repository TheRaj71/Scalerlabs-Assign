# Evaluation Strategy and Metrics

## Purpose

The redaction task has two separate quality goals. Recall asks whether the system finds the PII that should be removed. Precision asks whether it leaves ordinary prospectus content alone. A useful evaluation must measure both, because a system that redacts every number may have high recall but poor precision.

## Test Data Design

The test labels are stored in `evaluation_cases.json`, outside the redaction code. This is intentional. The detection code decides what it finds; the fixture file independently states what each input is expected to contain. Keeping them separate makes the evaluation auditable and makes it easy to add a new case without changing the detector.

The current fixture set has 23 short inputs:

- It covers every mandatory category: names, emails, international phone numbers, company names, mailing addresses, SSNs, credit cards, DOBs, IPv4, and IPv6.
- It covers India-specific additions: Aadhaar, PAN, GSTIN, CIN, IFSC, UPI IDs, bank accounts, passport numbers, driving licences, and voter IDs.
- It includes negative controls: a ticket number, a regular prospectus date, the word `GST` without an identifier, and a public URL. These test precision safeguards.

The original prospectus does not visibly contain every required type, such as SSNs or credit cards. Synthetic labeled fixtures are therefore necessary for those absent categories. They do not replace document-level QA; they supplement it.

## What the Script Measures

For each fixture, the script compares the expected PII types with the types the detector reports. A type is counted once per fixture. For example, if a fixture has two phone numbers, the fixture asks whether the `phone` type was correctly detected; it does not pretend to measure the exact count of phone spans.

This is called type-presence evaluation. It is practical for a small assignment and gives an easy-to-audit per-type table. A larger production evaluation should use span-level labels on a held-out set of real documents.

## Metric Formulas

Definitions:

- True positive (TP): a type expected in a fixture was detected.
- False positive (FP): a type was detected but was not expected.
- False negative (FN): a type was expected but not detected.
- True negative (TN): a type was correctly absent.

Formulas:

```text
Precision = TP / (TP + FP)
Recall    = TP / (TP + FN)
Accuracy  = (TP + TN) / (TP + FP + FN + TN)
```

The reported precision and recall are micro-averages: the TP, FP, and FN counts are added across PII types before computing the formula. Accuracy includes correct absences for each fixture/type pair, so it is reported alongside, not instead of, precision and recall.

## Current Controlled Run

The current labeled fixture run produced:

| Metric | Result |
| --- | ---: |
| Accuracy | 1.000 |
| Precision | 1.000 |
| Recall | 1.000 |
| TP | 20 |
| FP | 0 |
| FN | 0 |
| TN | 417 |

Interpretation: every expected type was found in this controlled fixture suite and none of the tested negative controls was redacted. This is a regression-test result, not a claim that the system is 100% accurate on arbitrary real-world documents.

## Document-Level Checks

After a run, the script writes `pii_detection_report.json`, which records the type, original text, replacement, score, and paragraph index for every change. It also performs an exact-residual scan: every detected original value is searched in the redacted DOCX text. LibreOffice conversion to PDF is used as a document-compatibility check, including PDF page count and non-empty page text. The project keeps the original input unchanged and creates a separate redacted file.

For a production-grade benchmark, the next step would be to manually annotate a random, stratified sample of prospectus paragraphs, including contact pages, management biographies, legal disclosures, tables, headers, and footers. A reviewer would then calculate exact-span precision and recall against that held-out annotation set.

## Known Boundaries

- Text inside images, scans, charts, QR codes, or embedded objects is not processed by this text-based DOCX pipeline.
- Word comments, tracked deletions, footnotes/endnotes, and text boxes need dedicated OOXML handling if they contain PII.
- Context-gated identifiers improve precision but can miss unlabeled values.
- The tool intentionally leaves public websites, normal dates, clause numbers, and financial amounts intact.
- Company identifiers such as CIN are treated as sensitive in this submission by policy, even when they may be publicly available.
- A full visual page-by-page PDF review is still recommended before a real external release, especially for DOCX files containing complex layout.
