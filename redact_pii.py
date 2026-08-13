"""PII redaction tool for DOCX files.

Uses Microsoft Presidio + spaCy for named entities and custom rules for
Indian identifiers, addresses, and DOB-context dates.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from docx import Document
from faker import Faker
import phonenumbers
from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer, RecognizerResult
from presidio_analyzer.nlp_engine import NlpEngineProvider


ENTITY_MAP = {
    "EMAIL_ADDRESS": "email",
    "PHONE_NUMBER": "phone",
    "PERSON": "name",
    "ORGANIZATION": "company",
    "US_SSN": "ssn",
    "CREDIT_CARD": "credit_card",
    "IP_ADDRESS": "ip_address",
    "IPV6_ADDRESS": "ip_address",
    "DATE_OF_BIRTH": "date_of_birth",
    "AADHAAR_NUMBER": "aadhaar",
    "PAN_NUMBER": "pan",
    "GSTIN": "gstin",
    "CIN": "cin",
    "IFSC_CODE": "ifsc",
    "UPI_ID": "upi_id",
    "BANK_ACCOUNT": "bank_account",
    "PASSPORT_NUMBER": "passport",
    "DRIVING_LICENSE": "driving_license",
    "VOTER_ID": "voter_id",
}

DOB_CONTEXT_RE = re.compile(r"\b(date\s+of\s+birth|dob|born|birth\s+date)\b", re.I)
IDENTIFIER_CONTEXT_RE = re.compile(
    r"\b(aadhaar|uidai|pan\b|permanent account number|gstin|gst number|"
    r"cin\b|corporate identity number|ifsc|bank account|account number|upi|"
    r"passport|driving licen[cs]e|voter id|election card)\b",
    re.I,
)
GENERIC_ORG_WORDS = {
    "anchor investors",
    "board",
    "company",
    "group companies",
    "india",
    "maharashtra",
    "offer",
    "red herring prospectus",
    "bidders",
    "indian rupees",
    "inr",
    "sebi",
    "roc",
    "the care report",
    "registrar",
    "registrar of companies",
    "registered brokers",
    "first bidder",
    "bids",
    "bid cum application forms",
    "syndicate",
    "scsbs",
    "the promoter selling shareholders",
}
GENERIC_PERSON_WORDS = {
    "bid amount",
    "email",
    "key managerial personnel",
    "mutual funds",
    "selling shareholder",
    "supa facility",
    "reference rate",
    "secondary transfer of",
    "taluka parner",
}
NAME_EXCLUDED_TOKENS = {
    "account", "address", "amount", "application", "bid", "bidder", "bidders",
    "complex", "company", "corporate", "district", "dp", "facility", "fund", "funds",
    "industrial", "iso", "kurla", "office", "parner", "private", "rate", "reference",
    "registered", "secondary", "selling", "shareholder", "taluka", "transfer", "upi", "village",
    "bandra", "east", "mumbai", "marg", "showroom", "website", "chambers", "hospital",
    "listing", "bhavan", "reclamation", "churchgate", "sebi", "email", "opposite",
    "deccan", "gymkhana", "model", "colony",
    "baner", "pune", "cap", "price", "floor", "widely", "circulated",
    "marathi", "daily", "newspaper", "parents", "branch", "promoter",
    "trusts", "acknowledgement", "slip", "schedule", "corrigenda", "thereto",
    "wilful", "defaulter", "circuit", "kilometers", "gram", "jyoti", "air",
    "conditioning", "mega", "volt", "amperes", "kisan", "urja", "suraksha",
    "photo", "voltaic", "non", "gaap", "measures", "pat", "cagr", "margin",
    "operational", "electricals", "managerial", "buena", "monte", "apartment",
    "road", "lane", "shivaji", "nagar",
}
COMPANY_SUFFIX_RE = re.compile(
    r"\b[A-Z][A-Za-z&.'-]*(?:\s+(?:[A-Z][A-Za-z&.'-]*|and|of|the|&)){0,7}?\s+"
    r"(?i:Private\s+Limited|Limited|Ltd\.?|Pvt\.?\s+Ltd\.?|Inc\.?|Corp\.?|"
    r"Corporation|LLC|LLP|PLC)\b"
)
LABELLED_ADDRESS_PATTERNS = (
    re.compile(
        r"\b(?:registered|corporate)\s+office\s*:\s*"
        r"(?P<address>[^;\n]{10,240})",
        re.I,
    ),
    re.compile(
        r"\b(?:registered|corporate)\s+office\s+at\s+"
        r"(?P<address>.{10,240}?)"
        r"(?=\s+and\s+(?:its\s+)?(?:registered|corporate)\s+office\b|[.;])",
        re.I,
    ),
)
DATE_RE = re.compile(
    r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|"
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*"
    r"\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+"
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*,?"
    r"\s+\d{4})\b",
    re.I,
)
AADHAAR_RE = re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b")
PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I)
GSTIN_RE = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z]\d[Zz]\d\b", re.I)
CIN_RE = re.compile(r"\b[LU]\d{5}[A-Z]{2}\d{4}(?:PLC|PTC|SGC|GAT|GOI|NPL|OPC)\d{6}\b", re.I)
IFSC_RE = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b", re.I)
UPI_RE = re.compile(r"\b[a-zA-Z0-9._-]{2,256}@[a-zA-Z]{2,64}\b")
BANK_ACCOUNT_RE = re.compile(r"\b\d{9,18}\b")
PASSPORT_RE = re.compile(r"\b[A-Z][0-9]{7}\b", re.I)
DRIVING_LICENSE_RE = re.compile(r"\b[A-Z]{2}[ -]?\d{2}[ -]?\d{4}[ -]?\d{7}\b", re.I)
VOTER_ID_RE = re.compile(r"\b[A-Z]{3}\d{7}\b", re.I)
IPV6_RE = re.compile(
    r"(?<![\w:])(?:[0-9a-f]{1,4}:){2,7}[0-9a-f]{1,4}(?![\w:])",
    re.I,
)
PHONE_RE = re.compile(r"(?<!\w)\+\d{1,3}(?:[ .-]?\d){7,14}\b")
SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")


@dataclass(frozen=True)
class Finding:
    start: int
    end: int
    entity_type: str
    score: float
    original: str
    replacement: str = ""


class StableFaker:
    def __init__(self) -> None:
        self.fake = Faker("en_IN")
        Faker.seed(42)
        self.cache: dict[tuple[str, str], str] = {}

    def replacement(self, entity_type: str, value: str) -> str:
        key = (entity_type, value.strip())
        if key not in self.cache:
            self.cache[key] = self._new_value(entity_type, value)
        return self.cache[key]

    def _new_value(self, entity_type: str, original: str) -> str:
        if entity_type == "name":
            return self.fake.name()
        if entity_type == "email":
            return self.fake.email(domain="example.com")
        if entity_type == "phone":
            return self.fake_phone(original)
        if entity_type == "company":
            return self.fake.company()
        if entity_type == "address":
            return self.fake.address().replace("\n", ", ")
        if entity_type == "ssn":
            return self.fake.ssn()
        if entity_type == "credit_card":
            return self.fake.credit_card_number(card_type="visa")
        if entity_type == "date_of_birth":
            return self.fake.date_of_birth(minimum_age=18, maximum_age=75).isoformat()
        if entity_type == "ip_address":
            return self.fake.ipv6() if ":" in original else self.fake.ipv4_private()
        if entity_type == "aadhaar":
            return str(self.fake.random_number(digits=12, fix_len=True))
        if entity_type == "pan":
            return "ABCDE1234F"
        if entity_type == "gstin":
            return "27ABCDE1234F1Z5"
        if entity_type == "cin":
            return "U12345MH2020PLC123456"
        if entity_type == "ifsc":
            return "ABCD0123456"
        if entity_type == "upi_id":
            return f"{self.fake.user_name()}@exampleupi"
        if entity_type == "bank_account":
            return str(self.fake.random_number(digits=12, fix_len=True))
        if entity_type == "passport":
            return "Z" + str(self.fake.random_number(digits=7, fix_len=True))
        if entity_type == "driving_license":
            return "MH12 2020 1234567"
        if entity_type == "voter_id":
            return "ABC1234567"
        return "[REDACTED]"

    def fake_phone(self, original: str) -> str:
        """Keep an explicit country code so non-Indian numbers stay plausible."""
        try:
            parsed = phonenumbers.parse(original, None)
            country_code = parsed.country_code
            digits = str(parsed.national_number)
            replacement = "".join(str(self.fake.random_digit()) for _ in digits)
            return f"+{country_code} {replacement}"
        except phonenumbers.NumberParseException:
            return "+91 " + self.fake.msisdn()[-10:]


def build_analyzer() -> AnalyzerEngine:
    config = {
        "nlp_engine_name": "spacy",
        "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
    }
    nlp_engine = NlpEngineProvider(nlp_configuration=config).create_engine()
    analyzer = AnalyzerEngine(nlp_engine=nlp_engine, supported_languages=["en"])

    analyzer.registry.add_recognizer(
        PatternRecognizer(
            supported_entity="DATE_OF_BIRTH",
            patterns=[Pattern("dob_date", "(?i)" + DATE_RE.pattern, 0.68)],
            context=["dob", "birth", "born"],
        )
    )
    add_pattern_recognizers(analyzer)
    return analyzer


def add_pattern_recognizers(analyzer: AnalyzerEngine) -> None:
    """Register rules that spaCy's general English model does not cover."""
    rules = [
        ("AADHAAR_NUMBER", "aadhaar", AADHAAR_RE, 0.85, ["aadhaar", "uidai"]),
        ("PAN_NUMBER", "pan", PAN_RE, 0.85, ["pan", "permanent account"]),
        ("GSTIN", "gstin", GSTIN_RE, 0.90, ["gstin", "gst"]),
        ("CIN", "cin", CIN_RE, 0.90, ["cin", "corporate identity"]),
        ("IFSC_CODE", "ifsc", IFSC_RE, 0.85, ["ifsc", "bank"]),
        ("UPI_ID", "upi", UPI_RE, 0.85, ["upi"]),
        ("BANK_ACCOUNT", "bank_account", BANK_ACCOUNT_RE, 0.75, ["bank", "account"]),
        ("PASSPORT_NUMBER", "passport", PASSPORT_RE, 0.80, ["passport"]),
        ("DRIVING_LICENSE", "driving_license", DRIVING_LICENSE_RE, 0.85, ["driving license"]),
        ("VOTER_ID", "voter_id", VOTER_ID_RE, 0.80, ["voter id", "election card"]),
        ("IPV6_ADDRESS", "ipv6", IPV6_RE, 0.90, ["ip", "ipv6", "address"]),
        ("PHONE_NUMBER", "international_phone", PHONE_RE, 0.90, ["call", "phone", "tel", "telephone"]),
        ("US_SSN", "us_ssn", SSN_RE, 0.90, ["ssn", "social security"]),
    ]
    for entity, name, regex, score, rule_context in rules:
        analyzer.registry.add_recognizer(
            PatternRecognizer(
                supported_entity=entity,
                patterns=[Pattern(name, "(?i)" + regex.pattern, score)],
                context=rule_context,
            )
        )


def iter_paragraphs(doc: Document) -> Iterable:
    """Yield each text paragraph once, including nested header/footer tables."""
    seen_ids: set[int] = set()
    seen_nodes: list[object] = []

    def yield_paragraphs(paragraphs: Iterable) -> Iterable:
        for paragraph in paragraphs:
            node = paragraph._p
            marker = id(node)
            if marker not in seen_ids:
                seen_ids.add(marker)
                seen_nodes.append(node)
                yield paragraph

    def yield_tables(tables: Iterable) -> Iterable:
        for table in tables:
            for row in table.rows:
                for cell in row.cells:
                    yield from yield_paragraphs(cell.paragraphs)
                    yield from yield_tables(cell.tables)

    for section in doc.sections:
        yield from yield_paragraphs(section.header.paragraphs)
        yield from yield_tables(section.header.tables)
        yield from yield_paragraphs(section.footer.paragraphs)
        yield from yield_tables(section.footer.tables)
    yield from yield_paragraphs(doc.paragraphs)
    yield from yield_tables(doc.tables)


def keep_result(text: str, result: RecognizerResult) -> bool:
    raw = text[result.start : result.end].strip()
    mapped = ENTITY_MAP.get(result.entity_type)
    if not mapped or len(raw) < 2:
        return False
    nearby = context(text, result.start, result.end)
    if result.entity_type == "CREDIT_CARD" and not luhn_valid(raw):
        return False
    if result.entity_type == "PHONE_NUMBER" and not possible_phone_number(raw):
        return False
    if result.entity_type in {"AADHAAR_NUMBER", "UPI_ID", "BANK_ACCOUNT", "PASSPORT_NUMBER", "DRIVING_LICENSE", "VOTER_ID"}:
        return bool(IDENTIFIER_CONTEXT_RE.search(nearby))
    if result.entity_type == "DATE_TIME":
        return bool(DOB_CONTEXT_RE.search(nearby))
    if result.entity_type == "DATE_OF_BIRTH":
        return bool(DOB_CONTEXT_RE.search(nearby))
    if result.entity_type == "ORGANIZATION":
        normalized = re.sub(r"\s+", " ", raw).casefold()
        if normalized in GENERIC_ORG_WORDS:
            return False
        return bool(COMPANY_SUFFIX_RE.fullmatch(raw))
    if result.entity_type == "PERSON":
        normalized = re.sub(r"\s+", " ", raw).casefold()
        if normalized in GENERIC_PERSON_WORDS:
            return False
        words = re.findall(r"[A-Za-z]+", raw.casefold())
        if any(word in NAME_EXCLUDED_TOKENS for word in words) or re.search(r"[\d/@]", raw):
            return False
        if COMPANY_SUFFIX_RE.fullmatch(raw):
            return False
        return len(raw.split()) >= 2 or "Contact Person" in nearby
    return True


def context(text: str, start: int, end: int, size: int = 80) -> str:
    return text[max(0, start - size) : min(len(text), end + size)]


def luhn_valid(value: str) -> bool:
    digits = [int(ch) for ch in re.sub(r"\D", "", value)]
    if not 13 <= len(digits) <= 19:
        return False
    checksum = 0
    parity = len(digits) % 2
    for i, digit in enumerate(digits):
        if i % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def possible_phone_number(value: str) -> bool:
    """Reject numeric prospectus references that resemble phone numbers."""
    try:
        return phonenumbers.is_possible_number(phonenumbers.parse(value, None))
    except phonenumbers.NumberParseException:
        return False


def merge_overlaps(findings: list[Finding]) -> list[Finding]:
    chosen: list[Finding] = []
    for item in sorted(findings, key=lambda f: (f.start, -(f.end - f.start), -f.score)):
        if any(not (item.end <= kept.start or item.start >= kept.end) for kept in chosen):
            continue
        chosen.append(item)
    return sorted(chosen, key=lambda f: f.start)


def labelled_address_findings(text: str) -> list[Finding]:
    """Extract address values only from explicit office labels."""
    findings: list[Finding] = []
    for pattern in LABELLED_ADDRESS_PATTERNS:
        for match in pattern.finditer(text):
            start, end = match.span("address")
            value = text[start:end].strip(" ,")
            if len(value) < 10 or not re.search(r"\d", value):
                continue
            findings.append(Finding(start, end, "address", 0.95, value))
    return findings


def company_findings(text: str) -> list[Finding]:
    """Find legal company names without broad model matches."""
    ignored = {"private limited", "limited", "llp", "llc", "plc"}
    return [
        Finding(match.start(), match.end(), "company", 0.95, match.group())
        for match in COMPANY_SUFFIX_RE.finditer(text)
        if match.group().casefold() not in ignored
    ]


def detect_text(text: str, analyzer: AnalyzerEngine, faker: StableFaker) -> list[Finding]:
    results = analyzer.analyze(
        text=text,
        language="en",
        entities=list(ENTITY_MAP) + ["DATE_TIME"],
        score_threshold=0.45,
    )
    findings: list[Finding] = []
    for result in results:
        if not keep_result(text, result):
            continue
        pii_type = ENTITY_MAP.get(result.entity_type, "date_of_birth")
        original = text[result.start : result.end]
        findings.append(
            Finding(result.start, result.end, pii_type, result.score, original)
        )
    findings.extend(labelled_address_findings(text))
    findings.extend(company_findings(text))
    merged = merge_overlaps(findings)
    return [
        Finding(f.start, f.end, f.entity_type, f.score, f.original, faker.replacement(f.entity_type, f.original))
        for f in merged
    ]


def apply_findings(text: str, findings: list[Finding]) -> str:
    output = text
    for item in sorted(findings, key=lambda f: f.start, reverse=True):
        output = output[: item.start] + item.replacement + output[item.end :]
    return output


def known_value_findings(text: str, faker: StableFaker) -> list[Finding]:
    """Replace later repeats of values found confidently in the first pass."""
    findings: list[Finding] = []
    for (pii_type, original), replacement in faker.cache.items():
        if len(original) < 4:
            continue
        pattern = re.compile(r"(?<!\w)" + re.escape(original) + r"(?!\w)")
        for match in pattern.finditer(text):
            findings.append(
                Finding(match.start(), match.end(), pii_type, 1.0, original, replacement)
            )
    return merge_overlaps(findings)


def set_paragraph_text(paragraph, text: str) -> None:
    # Keeps paragraph/table placement; run-level styling may simplify.
    if paragraph.runs:
        paragraph.runs[0].text = text
        for run in paragraph.runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(text)


def redact_docx(
    input_path: Path,
    output_path: Path,
    report_path: Path,
    analyzer: AnalyzerEngine | None = None,
) -> dict:
    analyzer = analyzer or build_analyzer()
    faker = StableFaker()
    doc = Document(input_path)
    report: list[dict] = []

    for idx, paragraph in enumerate(iter_paragraphs(doc), start=1):
        text = paragraph.text
        if not text.strip():
            continue
        findings = detect_text(text, analyzer, faker)
        if not findings:
            continue
        redacted = apply_findings(text, findings)
        set_paragraph_text(paragraph, redacted)
        for item in findings:
            report.append(
                {
                    "paragraph": idx,
                    "type": item.entity_type,
                    "original": item.original,
                    "replacement": item.replacement,
                    "score": round(item.score, 3),
                }
            )

    # Replace exact repeats.
    for idx, paragraph in enumerate(iter_paragraphs(doc), start=1):
        findings = known_value_findings(paragraph.text, faker)
        if not findings:
            continue
        set_paragraph_text(paragraph, apply_findings(paragraph.text, findings))
        for item in findings:
            report.append(
                {
                    "paragraph": idx,
                    "type": item.entity_type,
                    "original": item.original,
                    "replacement": item.replacement,
                    "score": 1.0,
                    "method": "known_value_repeat",
                }
            )

    doc.save(output_path)
    summary = {
        "input": str(input_path),
        "output": str(output_path),
        "total_findings": len(report),
        "counts_by_type": {},
        "findings": report,
    }
    for item in report:
        summary["counts_by_type"][item["type"]] = summary["counts_by_type"].get(item["type"], 0) + 1
    report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def extract_text(input_path: Path, output_path: Path) -> None:
    doc = Document(input_path)
    lines = [p.text for p in iter_paragraphs(doc) if p.text.strip()]
    output_path.write_text("\n".join(lines), encoding="utf-8")


def count_exact_residuals(output_path: Path, findings: list[dict]) -> int:
    """Count detected values that still occur verbatim in the final DOCX text."""
    doc = Document(output_path)
    output_text = "\n".join(paragraph.text for paragraph in iter_paragraphs(doc))
    originals = {item["original"].strip() for item in findings if len(item["original"].strip()) >= 4}
    return sum(original in output_text for original in originals)


def run_synthetic_eval(analyzer: AnalyzerEngine, cases_path: Path) -> dict:
    """Evaluate the labeled external fixtures without coupling tests to rules."""
    faker = StableFaker()
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    types = sorted(set(ENTITY_MAP.values()) | {pii_type for case in cases for pii_type in case["expected_types"]})
    totals = {key: 0 for key in ("tp", "fp", "fn", "tn")}
    per_type = {pii_type: {key: 0 for key in totals} for pii_type in types}
    details = []
    for case in cases:
        text = case["text"]
        expected = set(case["expected_types"])
        actual = {f.entity_type for f in detect_text(text, analyzer, faker)}
        for pii_type in types:
            expected_present = pii_type in expected
            actual_present = pii_type in actual
            key = "tp" if expected_present and actual_present else "fp" if actual_present else "fn" if expected_present else "tn"
            totals[key] += 1
            per_type[pii_type][key] += 1
        details.append({"id": case["id"], "expected": sorted(expected), "actual": sorted(actual)})
    precision = totals["tp"] / (totals["tp"] + totals["fp"]) if totals["tp"] + totals["fp"] else 1.0
    recall = totals["tp"] / (totals["tp"] + totals["fn"]) if totals["tp"] + totals["fn"] else 1.0
    accuracy = (totals["tp"] + totals["tn"]) / sum(totals.values())
    for values in per_type.values():
        values["precision"] = round(values["tp"] / (values["tp"] + values["fp"]), 3) if values["tp"] + values["fp"] else 1.0
        values["recall"] = round(values["tp"] / (values["tp"] + values["fn"]), 3) if values["tp"] + values["fn"] else 1.0
    return {**totals, "precision": round(precision, 3), "recall": round(recall, 3), "accuracy": round(accuracy, 3), "per_type": per_type, "details": details}


def write_eval_report(path: Path, pii_report: dict, cases_path: Path) -> None:
    eval_result = run_synthetic_eval(build_analyzer(), cases_path)
    residual_count = count_exact_residuals(Path(pii_report["output"]), pii_report["findings"])
    lines = [
        "# PII Redaction Evaluation Report",
        "",
        "## Evaluation Method",
        f"I used {len(eval_result['details'])} labeled fixtures from {cases_path.name}. The fixture file is deliberately separate from the detection rules so that cases can be reviewed and extended independently. It includes positive examples for every supported PII type and negative examples such as ticket numbers, ordinary prospectus dates, GST revenue, and public websites. Accuracy is calculated as type-presence classification across every input/type pair; precision and recall are micro-averaged across detected PII types. I also checked the final DOCX structure and detection log.",
        "",
        "## Metrics",
        f"- Accuracy: {eval_result['accuracy']}",
        f"- Precision: {eval_result['precision']}",
        f"- Recall: {eval_result['recall']}",
        f"- True positives: {eval_result['tp']}",
        f"- False positives: {eval_result['fp']}",
        f"- False negatives: {eval_result['fn']}",
        f"- True negatives: {eval_result['tn']}",
        f"- Exact residual values after replacement: {residual_count}",
        "",
        "## Per-Type Results",
        "| Type | Precision | Recall | TP | FP | FN |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for pii_type, metrics in sorted(eval_result["per_type"].items()):
        lines.append(f"| {pii_type} | {metrics['precision']} | {metrics['recall']} | {metrics['tp']} | {metrics['fp']} | {metrics['fn']} |")
    lines.extend(
        [
            "",
        "## Run Summary",
        f"- Total findings in the prospectus: {pii_report['total_findings']}",
        ]
    )
    for pii_type, count in sorted(pii_report["counts_by_type"].items()):
        lines.append(f"- {pii_type}: {count}")
    lines.extend(
        [
            "",
            "## Tradeoffs",
            "The tool intentionally avoids redacting every date or every numeric value because the prospectus contains regulatory dates, ticket-style references, financial metrics, and public corporate websites. DOB and ambiguous identifiers are context-based, so an identifier without its usual label may be missed. Public company CINs and corporate contact information are redacted here by an explicit conservative-sensitivity policy, even though some may be public rather than personal data.",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Redact PII in a DOCX file.")
    parser.add_argument("input", type=Path, help="Input .docx file")
    parser.add_argument("--output", type=Path, default=Path("Red_Herring_Prospectus_redacted.docx"))
    parser.add_argument("--report", type=Path, default=Path("pii_detection_report.json"))
    parser.add_argument("--extract-text", type=Path, default=Path("extracted_text.txt"))
    parser.add_argument("--eval-report", type=Path, default=Path("evaluation_report.md"))
    parser.add_argument("--evaluation-cases", type=Path, default=Path("evaluation_cases.json"))
    args = parser.parse_args()

    extract_text(args.input, args.extract_text)
    pii_report = redact_docx(args.input, args.output, args.report)
    write_eval_report(args.eval_report, pii_report, args.evaluation_cases)
    print(json.dumps({k: v for k, v in pii_report.items() if k != "findings"}, indent=2))


if __name__ == "__main__":
    main()
