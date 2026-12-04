import numpy as np

from ..layout import Page
from ..models import Extraction, OcrResult
from ..validation import detect_provider
from .ke import parse_ke, read_chart
from .pitc import parse_pitc


def page_of(ocr: OcrResult) -> Page:
    return Page(ocr.tokens, ocr.width, ocr.height)


def enrich_ocr(ocr: OcrResult, img: np.ndarray, engine) -> OcrResult:
    page = page_of(ocr)
    if detect_provider("\n".join(t.text for t in ocr.tokens)) == "KE":
        ocr.rotated["ke_chart"] = read_chart(img, page, engine)
    return ocr


def parse(ocr: OcrResult, provider: str | None) -> Extraction:
    page = page_of(ocr)
    if provider == "KE":
        return parse_ke(page, ocr)
    return parse_pitc(page, provider)
