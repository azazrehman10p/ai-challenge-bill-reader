import re

from ..layout import Page, is_number
from ..models import Extraction, OcrToken
from ..normalize import parse_amount

TARIFF_RE = re.compile(r"\b([A-E]-?\d[A-Za-z]?\s*-?\s*(?:\(\d{2}\)|R\b)\s*T?)", re.I)
NET_METERING_RE = re.compile(r"net\s*-?\s*meter|\bexport\b|\bimport\b|\bsolar\b", re.I)


MIN_VALUE_CONF = 0.75


def amount_token(t: OcrToken) -> bool:
    return is_number(t) and "%" not in t.text and t.conf >= MIN_VALUE_CONF


class Recorder:
    def __init__(self, ex: Extraction):
        self.ex = ex

    def set(self, field: str, raw: str | None, value) -> None:
        if value is None or raw is None:
            return
        setattr(self.ex.level1, field, value)
        self.ex.raw[field] = raw.strip()


def inline_or(page: Page, label: OcrToken, accept, parse, direction: str = "right", **kw) -> tuple[str | None, object]:
    tail = re.split(r"[:：]", label.text, maxsplit=1)
    if len(tail) == 2 and (value := parse(tail[1])) is not None:
        return tail[1].strip(), value
    finder = page.right_of if direction == "right" else page.below
    tok = finder(label, accept, **kw)
    if tok is None:
        return None, None
    return tok.text, parse(tok.text)


def find_label_value(page: Page, pattern: str, accept, parse, direction: str = "right", **kw):
    for label in page.find(pattern):
        raw, value = inline_or(page, label, accept, parse, direction, **kw)
        if value is not None:
            return raw, value
    return None, None


def amount_right(page: Page, pattern: str, max_dx: float | None = None) -> tuple[str | None, float | None]:
    raw, value = find_label_value(page, pattern, amount_token, parse_amount, "right", max_dx=max_dx)
    if value is None:
        for label in page.find(pattern):
            if tok := page.right_of(label, amount_token, max_dx=max_dx, loose=True):
                return tok.text, parse_amount(tok.text)
    return raw, value


def net_metering_evidence(page: Page) -> list[str]:
    return [t.text for t in page.tokens if NET_METERING_RE.search(t.text)][:5]
