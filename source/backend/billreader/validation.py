import re
from dataclasses import dataclass, field

from .errors import NotABillError, UnreadableImageError
from .models import OcrToken
from .normalize import AMOUNT_RE, parse_date

_PROVIDERS = {
    "KE": re.compile(r"k-?electric|\bKE\s*(NTN|GST)|MUCT|\bKMC\b|STAR\s*Customer|\bKE\b", re.I),
    "LESCO": re.compile(r"LESCO|LAHORE\s*ELECTRIC", re.I),
    "IESCO": re.compile(r"IESCO|ISLAMABAD\s*ELECTRIC", re.I),
    "MEPCO": re.compile(r"MEPCO|MULTAN\s*ELECTRIC", re.I),
    "FESCO": re.compile(r"FESCO|FAISALABAD\s*ELECTRIC", re.I),
    "GEPCO": re.compile(r"GEPCO|GUJRANWALA\s*ELECTRIC", re.I),
    "PESCO": re.compile(r"PESCO|PESHAWAR\s*ELECTRIC", re.I),
    "HESCO": re.compile(r"HESCO|HYDERABAD\s*ELECTRIC", re.I),
    "SEPCO": re.compile(r"SEPCO|SUKKUR\s*ELECTRIC", re.I),
    "QESCO": re.compile(r"QESCO|QUETTA\s*ELECTRIC", re.I),
    "TESCO": re.compile(r"TESCO|TRIBAL\s*(AREAS\s*)?ELECTRIC", re.I),
    "HAZECO": re.compile(r"HAZECO|HAZARA\s*ELECTRIC", re.I),
}
_OTHER_DISCO = re.compile(
    r"MEPCO|FESCO|GEPCO|PESCO|HESCO|SEPCO|QESCO|TESCO|HAZECO|ELECTRIC\s*SUPPLY\s*COMPANY|ELECTRICITY\s*CONSUMER\s*BILL",
    re.I,
)
_VOCAB = {
    "units": r"\bunits?\b|kwh",
    "reading": r"(previous|present|current)\s*reading|reading\s*date",
    "due_date": r"due\s*date",
    "bill_month": r"bill(ing)?\s*month",
    "tariff": r"tariff",
    "load": r"sanc(tioned)?\.?\s*load|\bs\.?\s*load|san\s*load",
    "payable": r"payable|amount\s*due",
    "gst": r"\bgst\b|sales\s*tax",
    "duty": r"electricity\s*duty",
    "fpa": r"\bfpa\b|\bfca\b|fuel\s*price",
    "arrears": r"arrears?|previous\s*dues",
    "meter": r"\bmeter\b|\bMF\b",
    "surcharge": r"surcharge|\bLPS\b",
    "charges": r"electricity\s*charges|fixed\s*charges|cost\s*of\s*electricity",
}
_VOCAB_RX = {k: re.compile(v, re.I) for k, v in _VOCAB.items()}
_NEGATIVE = re.compile(r"SNGPL|SSGC|sui\s*(northern|southern)|MMBTU|\bhm3\b|PTCL|water\s*board|\bWASA\b", re.I)

MIN_TOKENS = 25
MIN_MEAN_CONF = 0.55
PASS_SCORE = 8


@dataclass
class ValidationResult:
    valid: bool
    score: int
    provider: str | None
    signals: dict[str, object] = field(default_factory=dict)


def detect_provider(text: str) -> str | None:
    counts = {p: len(rx.findall(text)) for p, rx in _PROVIDERS.items()}
    best = max(counts, key=counts.get)
    return best if counts[best] else None


def assess(tokens: list[OcrToken]) -> ValidationResult:
    text = "\n".join(t.text for t in tokens)
    provider = detect_provider(text)
    groups = sorted(k for k, rx in _VOCAB_RX.items() if rx.search(text))
    dates = sum(1 for t in tokens if parse_date(t.text))
    amounts = sum(1 for t in tokens if AMOUNT_RE.fullmatch(t.text.replace(",", "").replace(" ", "")))
    negatives = sorted({m.group(0) for m in _NEGATIVE.finditer(text)})
    disco = bool(_OTHER_DISCO.search(text))

    score = (3 if provider else 2 if disco else 0) + len(groups) + (dates >= 2) + (amounts >= 5) - 4 * len(negatives)
    valid = score >= PASS_SCORE and len(groups) >= 4
    return ValidationResult(
        valid=valid,
        score=score,
        provider=provider,
        signals={"groups": groups, "dates": dates, "amounts": amounts, "negatives": negatives, "disco": disco},
    )


def ensure_bill(tokens: list[OcrToken]) -> ValidationResult:
    if len(tokens) < MIN_TOKENS or sum(t.conf for t in tokens) / max(1, len(tokens)) < MIN_MEAN_CONF:
        if len(tokens) >= 8 and not assess(tokens).valid:
            raise NotABillError()
        raise UnreadableImageError(
            "The image could not be read clearly. Please upload a sharper, well-lit photo or screenshot of the bill."
        )
    result = assess(tokens)
    if not result.valid:
        raise NotABillError()
    return result
