import threading

import cv2
import numpy as np

from .models import OcrResult, OcrToken

_SIZES = {"tiny", "small", "medium"}


class OcrEngine:
    def __init__(self, size: str):
        self.size = size if size in _SIZES else "medium"
        self._engine = None
        self._lock = threading.Lock()

    @property
    def name(self) -> str:
        return f"rapidocr/PP-OCRv6-{self.size}"

    def load(self) -> None:
        if self._engine is None:
            from rapidocr import ModelType, OCRVersion, RapidOCR

            model_type = ModelType(self.size)
            engine = RapidOCR(
                params={
                    "Global.max_side_len": 3000,
                    "Global.use_cls": False,
                    "Global.log_level": "warning",
                    "Det.ocr_version": OCRVersion.PPOCRV6,
                    "Det.model_type": model_type,
                    "Rec.ocr_version": OCRVersion.PPOCRV6,
                    "Rec.model_type": model_type,
                }
            )
            sample = np.full((80, 360, 3), 255, np.uint8)
            cv2.putText(sample, "BILL 2026", (10, 55), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 0), 3)
            engine(sample)
            self._engine = engine

    @property
    def ready(self) -> bool:
        return self._engine is not None

    def read(self, img: np.ndarray) -> list[OcrToken]:
        self.load()
        with self._lock:
            result = self._engine(img)
        if result.boxes is None:
            return []
        tokens = []
        for poly, text, score in zip(result.boxes, result.txts, result.scores):
            if not text.strip():
                continue
            xs, ys = [p[0] for p in poly], [p[1] for p in poly]
            tokens.append(
                OcrToken(text=text.strip(), box=(float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys))), conf=float(score))
            )
        return tokens

    def run(self, img: np.ndarray) -> OcrResult:
        h, w = img.shape[:2]
        return OcrResult(tokens=self.read(img), width=w, height=h, engine=self.name)
