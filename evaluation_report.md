# PII Redaction Evaluation Report

## Evaluation Method
I used 23 labeled fixtures from evaluation_cases.json. The fixture file is deliberately separate from the detection rules so that cases can be reviewed and extended independently. It includes positive examples for every supported PII type and negative examples such as ticket numbers, ordinary prospectus dates, GST revenue, and public websites. Accuracy is calculated as type-presence classification across every input/type pair; precision and recall are micro-averaged across detected PII types. I also checked the final DOCX structure and detection log.

## Metrics
- Accuracy: 1.0
- Precision: 1.0
- Recall: 1.0
- True positives: 20
- False positives: 0
- False negatives: 0
- True negatives: 417
- Exact residual values after replacement: 0

## Per-Type Results
| Type | Precision | Recall | TP | FP | FN |
| --- | ---: | ---: | ---: | ---: | ---: |
| aadhaar | 1.0 | 1.0 | 1 | 0 | 0 |
| address | 1.0 | 1.0 | 1 | 0 | 0 |
| bank_account | 1.0 | 1.0 | 1 | 0 | 0 |
| cin | 1.0 | 1.0 | 1 | 0 | 0 |
| company | 1.0 | 1.0 | 1 | 0 | 0 |
| credit_card | 1.0 | 1.0 | 1 | 0 | 0 |
| date_of_birth | 1.0 | 1.0 | 1 | 0 | 0 |
| driving_license | 1.0 | 1.0 | 1 | 0 | 0 |
| email | 1.0 | 1.0 | 1 | 0 | 0 |
| gstin | 1.0 | 1.0 | 1 | 0 | 0 |
| ifsc | 1.0 | 1.0 | 1 | 0 | 0 |
| ip_address | 1.0 | 1.0 | 2 | 0 | 0 |
| name | 1.0 | 1.0 | 1 | 0 | 0 |
| pan | 1.0 | 1.0 | 1 | 0 | 0 |
| passport | 1.0 | 1.0 | 1 | 0 | 0 |
| phone | 1.0 | 1.0 | 1 | 0 | 0 |
| ssn | 1.0 | 1.0 | 1 | 0 | 0 |
| upi_id | 1.0 | 1.0 | 1 | 0 | 0 |
| voter_id | 1.0 | 1.0 | 1 | 0 | 0 |

## Run Summary
- Total findings in the prospectus: 384
- address: 7
- cin: 9
- company: 140
- email: 52
- name: 142
- phone: 34

## Tradeoffs
The tool intentionally avoids redacting every date or every numeric value because the prospectus contains regulatory dates, ticket-style references, financial metrics, and public corporate websites. DOB and ambiguous identifiers are context-based, so an identifier without its usual label may be missed. Public company CINs and corporate contact information are redacted here by an explicit conservative-sensitivity policy, even though some may be public rather than personal data.
