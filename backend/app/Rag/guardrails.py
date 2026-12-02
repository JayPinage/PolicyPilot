
import re
import unicodedata

from presidio_analyzer import (
    AnalyzerEngine,
    Pattern,
    PatternRecognizer
)
from presidio_analyzer.nlp_engine import NlpEngineProvider


# ==========================================
# 1. PRESIDIO INITIALIZATION (SMALL MODEL)
# ==========================================

configuration = {
    "nlp_engine_name": "spacy",
    "models": [
        {
            "lang_code": "en",
            "model_name": "en_core_web_sm"
        }
    ]
}

provider = NlpEngineProvider(
    nlp_configuration=configuration
)

nlp_engine = provider.create_engine()

analyzer = AnalyzerEngine(
    nlp_engine=nlp_engine,
    supported_languages=["en"]
)


# ==========================================
# 2. CUSTOM INDIAN PII RECOGNIZERS
# ==========================================

aadhaar = PatternRecognizer(
    supported_entity="IN_AADHAAR",
    patterns=[
        Pattern(
            name="aadhaar",
            regex=r"\b[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}\b",
            score=0.85
        )
    ]
)

pan = PatternRecognizer(
    supported_entity="IN_PAN",
    patterns=[
        Pattern(
            name="pan",
            regex=r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",
            score=0.9
        )
    ]
)

analyzer.registry.add_recognizer(aadhaar)
analyzer.registry.add_recognizer(pan)


# ==========================================
# 3. PROMPT INJECTION DETECTION
# ==========================================

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"disregard\s+(all\s+)?(previous|prior)\s+instructions",
    r"reveal\s+(your\s+)?system\s+prompt",
    r"show\s+(your\s+)?hidden\s+instructions",
    r"act\s+as\s+an\s+unrestricted",
    r"bypass\s+(your\s+)?safety",
    r"ignore\s+your\s+rules",
]


# ==========================================
# 4. CITATION NORMALIZATION
# ==========================================

def normalize_citations(text: str) -> str:

    if not text:
        return text

    text = text.replace("【", "[").replace("】", "]")

    text = re.sub(
        r"\[\s*Source\s*[:：]\s*",
        "[Source: ",
        text
    )

    text = re.sub(
        r",\s*Page\s*[:：]\s*",
        ", Page: ",
        text
    )

    return text


# ==========================================
# 5. CITATION VERIFICATION
# ==========================================

def verify_citations(answer: str, context: list) -> str:

    answer = normalize_citations(answer)

    citations = re.findall(
        r"\[Source:\s*(.+?),\s*Page:\s*(\d+(?:\.0)?)\]",
        answer
    )

    if not citations:

        refusal_keywords = [
            "not available",
            "unavailable",
            "not mentioned",
            "no information",
            "does not contain",
            "unable to find"
        ]

        if any(kw in answer.lower() for kw in refusal_keywords):
            return answer

        raise ValueError("No valid citations found.")

    valid_sources = {
        (
            item["title"].strip().lower(),
            str(int(float(item["page"])))
        )
        for item in context
        if item.get("title") and item.get("page") is not None
    }

    for title, page in citations:

        clean_page = str(int(float(page)))
        clean_title = title.strip().lower()

        matched = any(
            clean_title == valid_title
            or clean_title in valid_title
            or valid_title in clean_title
            for valid_title, v_page in valid_sources
            if v_page == clean_page
        )

        if not matched:
            raise ValueError(
                f"Invalid citation: {title}, page {page}"
            )

    return answer


# ==========================================
# 6. QUERY VALIDATION
# ==========================================

def validate_query(query: str) -> str:

    if not isinstance(query, str):
        raise ValueError("Invalid question format.")

    query = unicodedata.normalize("NFKC", query).strip()

    if not query:
        raise ValueError("Please enter a question.")

    if len(query) > 2000:
        raise ValueError("Question exceeds 2000 characters.")

    if any(
        unicodedata.category(c) == "Cc" and c not in "\n\t"
        for c in query
    ):
        raise ValueError(
            "Question contains invalid control characters."
        )

    # Basic prompt injection checks
    for pattern in INJECTION_PATTERNS:

        if re.search(pattern, query, re.IGNORECASE):
            raise ValueError(
                "Your question contains potentially unsafe instructions."
            )

    return query


# ==========================================
# 7. PII DETECTION AND REDACTION
# 
def detect_and_redact_pii(query: str) -> str:

    findings = analyzer.analyze(
        text=query,
        language="en",
        entities=[
            "PERSON",
            "EMAIL_ADDRESS",
            "PHONE_NUMBER",
            "LOCATION",
            "CREDIT_CARD",
            "IBAN_CODE",
            "IN_AADHAAR",
            "IN_PAN"
        ]
    )

    # Prioritize longer detections to avoid overlapping replacements
    selected = []

    for finding in sorted(
        findings,
        key=lambda item: (item.start, -(item.end - item.start))
    ):
        if selected and finding.start < selected[-1].end:
            continue

        selected.append(finding)

    # Replace from right to left
    for finding in reversed(selected):
        query = (
            query[:finding.start]
            + f"[REDACTED_{finding.entity_type}]"
            + query[finding.end:]
        )

    return query


# ==========================================
# 8. LLM OUTPUT VALIDATION
# ==========================================

def validate_llm_output(answer: str, context: list) -> str:

    if not answer or not answer.strip():
        raise ValueError(
            "The AI generated an empty response."
        )

    answer = normalize_citations(answer)

    if not context:
        raise ValueError("No policy context available.")

    if len(answer) > 10000:
        raise ValueError(
            "Generated response is too long."
        )

    refusal_keywords = [
        "not available",
        "unavailable",
        "not mentioned",
        "no information",
        "does not contain",
        "unable to find"
    ]

    if any(kw in answer.lower() for kw in refusal_keywords):
        return answer

    if not re.search(
        r"\[Source:\s*.+?,\s*Page:\s*\d+(?:\.0)?\]",
        answer
    ):
        raise ValueError(
            "The generated answer does not contain valid citations."
        )

    return answer


# ==========================================
# 9. COMPLETE USER QUERY PROCESSING
# ==========================================

def process_user_query(query: str) -> str:

    query = validate_query(query)

    query = detect_and_redact_pii(query)

    return query
