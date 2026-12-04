import re
import statistics
from collections.abc import Callable, Iterable

from rapidfuzz import fuzz

from .models import OcrToken

Pattern = str | re.Pattern[str]
NUMBER = re.compile(r"^[-(]?(?:Rs\.?\s*)?-?\d[\d,]*(?:\.\d+)?\)?\s*(?:CR)?$", re.I)


def _rx(p: Pattern) -> re.Pattern[str]:
    return p if isinstance(p, re.Pattern) else re.compile(p, re.I)


def _v_overlap(a: OcrToken, b: OcrToken) -> float:
    top, bottom = max(a.box[1], b.box[1]), min(a.box[3], b.box[3])
    return max(0.0, bottom - top) / max(1.0, min(a.h, b.h))


def _h_overlap(a: OcrToken, b: OcrToken) -> float:
    left, right = max(a.box[0], b.box[0]), min(a.box[2], b.box[2])
    return max(0.0, right - left) / max(1.0, min(a.box[2] - a.box[0], b.box[2] - b.box[0]))


class Page:
    def __init__(self, tokens: Iterable[OcrToken], width: int, height: int):
        self.tokens = sorted(tokens, key=lambda t: (t.cy, t.cx))
        self.width = width
        self.height = height

    def within(self, x0: float = 0, y0: float = 0, x1: float | None = None, y1: float | None = None) -> "Page":
        x1 = self.width if x1 is None else x1
        y1 = self.height if y1 is None else y1
        return Page([t for t in self.tokens if x0 <= t.cx <= x1 and y0 <= t.cy <= y1], self.width, self.height)

    def find(self, pattern: Pattern, fuzzy: int = 0) -> list[OcrToken]:
        rx = _rx(pattern)
        hits = [t for t in self.tokens if rx.search(t.text)]
        if not hits and fuzzy and isinstance(pattern, str) and pattern.isascii() and pattern.replace(" ", "").isalpha():
            hits = [t for t in self.tokens if fuzz.partial_ratio(pattern.lower(), t.text.lower()) >= fuzzy]
        return hits

    def first(self, pattern: Pattern, fuzzy: int = 0) -> OcrToken | None:
        hits = self.find(pattern, fuzzy)
        return hits[0] if hits else None

    def right_of(
        self,
        anchor: OcrToken,
        accept: Callable[[OcrToken], bool] = lambda t: True,
        max_dx: float | None = None,
        loose: bool = False,
    ) -> OcrToken | None:
        limit = max_dx if max_dx is not None else self.width

        def same_row(t: OcrToken) -> bool:
            return abs(t.cy - anchor.cy) <= anchor.h * 1.1 if loose else _v_overlap(anchor, t) >= 0.4

        cands = [
            t
            for t in self.tokens
            if t is not anchor
            and t.box[0] >= anchor.box[2] - anchor.h * 0.5
            and t.box[0] - anchor.box[2] <= limit
            and same_row(t)
            and accept(t)
        ]
        if loose:
            return min(cands, key=lambda t: abs(t.cy - anchor.cy), default=None)
        return min(cands, key=lambda t: t.box[0], default=None)

    def row_values(self, anchor: OcrToken, accept: Callable[[OcrToken], bool], max_dx: float | None = None) -> list[OcrToken]:
        limit = max_dx if max_dx is not None else self.width
        return sorted(
            (
                t
                for t in self.tokens
                if t is not anchor
                and t.box[0] >= anchor.box[2] - anchor.h * 0.5
                and t.box[0] - anchor.box[2] <= limit
                and _v_overlap(anchor, t) >= 0.4
                and accept(t)
            ),
            key=lambda t: t.box[0],
        )

    def column_values(
        self, labels: list[OcrToken | None], accept: Callable[[OcrToken], bool], max_dx: float
    ) -> list[OcrToken | None]:
        present = [lb for lb in labels if lb is not None]
        if not present:
            return [None] * len(labels)
        h = statistics.median(lb.h for lb in present)
        x0 = max(lb.box[2] for lb in present)
        top, bottom = min(lb.box[1] for lb in present) - 2 * h, max(lb.box[3] for lb in present) + 2 * h
        cands = [t for t in self.tokens if accept(t) and t.box[0] >= x0 - h and t.box[2] <= x0 + max_dx and top <= t.cy <= bottom]
        if not cands:
            return [None] * len(labels)
        edge = max((t.box[2] for t in cands), key=lambda r: sum(abs(u.box[2] - r) < h for u in cands))
        return align_rows(labels, [t for t in cands if abs(t.box[2] - edge) < h], h * 0.7)

    def below(
        self,
        anchor: OcrToken,
        accept: Callable[[OcrToken], bool] = lambda t: True,
        max_dy: float | None = None,
        min_overlap: float = 0.2,
        slack: float = 0.0,
    ) -> OcrToken | None:
        limit = max_dy if max_dy is not None else anchor.h * 4
        widened = OcrToken(
            text=anchor.text,
            box=(anchor.box[0] - slack, anchor.box[1], anchor.box[2] + slack, anchor.box[3]),
            conf=anchor.conf,
        )
        cands = [
            t
            for t in self.tokens
            if t is not anchor
            and t.cy > anchor.box[3] - anchor.h * 0.2
            and t.box[1] - anchor.box[3] <= limit
            and _h_overlap(widened, t) >= min_overlap
            and accept(t)
        ]
        if not cands:
            return None
        top = min(t.box[1] for t in cands)
        return min((t for t in cands if t.box[1] < top + anchor.h * 0.6), key=lambda t: abs(t.cx - anchor.cx))

    def rows(self) -> list[list[OcrToken]]:
        rows: list[list[OcrToken]] = []
        for t in self.tokens:
            for row in rows:
                if _v_overlap(row[-1], t) >= 0.5 or _v_overlap(row[0], t) >= 0.5:
                    row.append(t)
                    break
            else:
                rows.append([t])
        return [sorted(r, key=lambda t: t.box[0]) for r in rows]

    def text(self) -> str:
        return "\n".join("  ".join(t.text for t in row) for row in self.rows())


def is_number(t: OcrToken) -> bool:
    return bool(NUMBER.match(t.text.replace(" ", "")))


def align_rows(labels: list[OcrToken | None], cands: list[OcrToken], tol: float) -> list[OcrToken | None]:
    present = [lb for lb in labels if lb is not None]

    def cost(d: float) -> float:
        return sum(min([abs(t.cy - lb.cy - d) for t in cands] + [tol]) for lb in present) + 0.25 * abs(d)

    offsets = [t.cy - lb.cy for lb in present for t in cands if abs(t.cy - lb.cy) < tol * 3] or [0.0]
    d = min(offsets, key=cost)
    out, used = [], set()
    for lb in labels:
        pool = [] if lb is None else [t for t in cands if id(t) not in used and abs(t.cy - lb.cy - d) < tol]
        best = min(pool, key=lambda t: abs(t.cy - lb.cy - d), default=None)
        if best is not None:
            used.add(id(best))
        out.append(best)
    return out


def x_clusters(tokens: Iterable[OcrToken]) -> list[list[OcrToken]]:
    groups: list[list[OcrToken]] = []
    for t in sorted(tokens, key=lambda t: t.box[0]):
        if groups and t.box[0] <= max(u.box[2] for u in groups[-1]):
            groups[-1].append(t)
        else:
            groups.append([t])
    return groups
