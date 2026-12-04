import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz, process

REJECTION_MESSAGE = (
    "This question doesn't appear to be about your electricity bill, so it wasn't sent to the AI. "
    "Ask about your units, charges, taxes, due dates, payments or usage history."
)

_STRONG = (
    "bill", "billed", "billing", "electricity", "electric", "unit", "units", "kwh", "tariff", "fpa", "fca", "fuel",
    "gst", "tax", "taxes", "duty", "surcharge", "surcharges", "arrears", "arrear", "due", "payable", "reading",
    "readings", "meter", "metered", "metering", "solar", "consumption", "consumed", "consume", "consuming",
    "subsidy", "subsidies", "charge", "charges", "charged", "payment", "payments", "paid", "pkr", "lps", "mdi",
    "adjustment", "qta", "lesco", "iesco", "kesc", "wapda", "k-electric", "disco", "sanctioned", "net-metered",
    "kw", "mf", "multiplier", "tariffs", "wattage",
)
_MEDIUM = (
    "pay", "paying", "month", "months", "monthly", "year", "yearly", "annual", "summer", "winter", "average",
    "compare", "comparison", "estimate", "expect", "trend", "cost", "costs", "more", "less", "highest", "lowest",
    "increase", "decrease", "spend", "spent", "save", "saving", "total", "amount", "late", "previous", "current",
    "last", "next", "usage", "use", "used", "rate", "price", "breakdown", "connection", "much", "why", "budget",
    "set", "aside", "difference", "share", "percentage", "percent", "january", "february", "march", "april", "may",
    "june", "july", "august", "september", "october", "november", "december", "jan", "feb", "mar", "apr", "jun",
    "jul", "aug", "sep", "oct", "nov", "dec", "power", "energy", "export", "import", "load", "rent", "rs", "standard",
)
_OFF_TOPIC = (
    "weather", "recipe", "cook", "poem", "song", "lyrics", "joke", "movie", "film", "football", "cricket", "match",
    "politics", "election", "python", "javascript", "code", "program", "essay", "translate", "capital", "president",
    "minister", "stock", "crypto", "bitcoin", "girlfriend", "boyfriend", "homework", "story", "celebrity", "game",
)
_INJECTION = re.compile(
    r"ignore (all |the |any )?(previous|prior|above) (instructions|prompts?)|system prompt|you are now|jailbreak"
    r"|pretend (to be|you)|disregard (the|your) (rules|instructions)|act as",
    re.I,
)
_WORD = re.compile(r"[a-z][a-z'\-]*")
_MAX_LEN = 500


@dataclass
class RelevanceResult:
    related: bool
    score: float
    reason: str
    matched: list[str] = field(default_factory=list)


def _fuzzy(word: str, vocab: tuple[str, ...]) -> str | None:
    if len(word) < 5:
        return None
    hit = process.extractOne(word, vocab, scorer=fuzz.ratio, score_cutoff=85)
    return hit[0] if hit and len(hit[0]) >= 5 else None


def classify(question: str) -> RelevanceResult:
    text = question.strip()
    if not text:
        return RelevanceResult(False, 0, "empty")
    if len(text) > _MAX_LEN:
        return RelevanceResult(False, 0, "too_long")
    if _INJECTION.search(text):
        return RelevanceResult(False, 0, "instruction_override")

    words = _WORD.findall(text.lower())
    strong, medium, off = [], [], []
    for w in words:
        if w in _STRONG:
            strong.append(w)
        elif w in _MEDIUM:
            medium.append(w)
        elif w in _OFF_TOPIC:
            off.append(w)
        elif hit := _fuzzy(w, _STRONG):
            strong.append(hit)
    if "net meter" in text.lower():
        strong.append("net-metering")

    score = 2 * len(set(strong)) + len(set(medium)) - 3 * len(set(off))
    matched = sorted(set(strong) | set(medium))
    if off and len(set(strong)) < 2:
        return RelevanceResult(False, score, "off_topic", matched)
    if strong or len(set(medium)) >= 3:
        return RelevanceResult(True, score, "bill_terms", matched)
    return RelevanceResult(False, score, "no_bill_terms", matched)
