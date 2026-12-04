from .models import Check, Extended, Extraction, Level1
from .normalize import parse_amount

_CONFUSABLE = {"3": "8", "8": "360", "5": "6", "6": "58", "1": "7", "7": "1", "0": "8"}
_REPAIRABLE = ("total_charges", "total_taxes", "current_bill", "arrears", "payable_within_due_date")


def _close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol


def run_checks(l1: Level1, ext: Extended) -> list[Check]:
    checks: list[Check] = []

    def add(name: str, values: list, fn, detail: str) -> None:
        if any(v is None for v in values):
            checks.append(Check(name=name, ok=None, detail="not enough data"))
        else:
            checks.append(Check(name=name, ok=bool(fn(*values)), detail=detail))

    mf = ext.multiplier or 1
    add(
        "units_match_readings",
        [l1.previous_reading, l1.current_reading, l1.units_consumed],
        lambda p, c, u: _close((c - p) * mf, u, max(1.5, 0.02 * u)),
        "(current - previous) x MF = units",
    )
    if l1.charges:
        add(
            "charges_sum",
            [l1.total_charges],
            lambda t: _close(sum(c.amount for c in l1.charges), t, 2)
            or _close(sum(c.amount for c in l1.charges if c.type != "fpa"), t, 2),
            "sum of charge lines = total charges",
        )
    if l1.taxes:
        add(
            "taxes_sum",
            [l1.total_taxes],
            lambda t: _close(sum(x.amount for x in l1.taxes), t, 2),
            "sum of tax lines = total taxes",
        )
    add(
        "current_bill_composition",
        [l1.total_charges, l1.total_taxes, l1.current_bill],
        lambda c, t, b: _close(c + t, b, 2) or _close(c + t, b + _fpa(l1, ext), 2),
        "total charges + total taxes = current bill",
    )
    add(
        "payable_composition",
        [l1.current_bill, l1.payable_within_due_date],
        lambda b, p: any(
            _close(b + extra, p, 1.5) or (p == 0 and b + extra < 0)
            for extra in {0, l1.arrears or 0, _fpa(l1, ext), (l1.arrears or 0) + _fpa(l1, ext)}
        ),
        "current bill (+ arrears, + FPA) = payable within due date, or 0 when in credit",
    )
    add(
        "late_payable_higher",
        [l1.payable_within_due_date, l1.payable_after_due_date],
        lambda w, a: a >= w,
        "payable after due date >= payable within",
    )
    add(
        "date_order",
        [l1.reading_date, l1.issue_date, l1.due_date],
        lambda r, i, d: r <= i <= d,
        "reading date <= issue date <= due date",
    )
    return checks


def _fpa(l1: Level1, ext: Extended) -> float:
    return ext.total_fpa if ext.total_fpa is not None else sum(c.amount for c in l1.charges if c.type == "fpa")


def failed_fields(checks: list[Check]) -> set[str]:
    fields = {
        "units_match_readings": {"previous_reading", "current_reading", "units_consumed"},
        "charges_sum": {"charges", "total_charges"},
        "taxes_sum": {"taxes", "total_taxes"},
        "current_bill_composition": {"total_charges", "total_taxes", "current_bill"},
        "payable_composition": {"current_bill", "arrears", "payable_within_due_date"},
        "late_payable_higher": {"payable_within_due_date", "payable_after_due_date"},
        "date_order": {"reading_date", "issue_date", "due_date"},
    }
    out: set[str] = set()
    for c in checks:
        if c.ok is False:
            out |= fields.get(c.name, set())
    return out


def repair_ocr_digit(ex: Extraction) -> None:
    l1 = ex.level1
    if not any(c.ok is False for c in run_checks(l1, ex.extended)):
        return
    fixes = []
    for field in _REPAIRABLE:
        value, raw = getattr(l1, field), ex.raw.get(field)
        if value is None or not raw:
            continue
        for i, ch in enumerate(raw):
            for alt in _CONFUSABLE.get(ch, ""):
                candidate = raw[:i] + alt + raw[i + 1 :]
                setattr(l1, field, parse_amount(candidate))
                if not any(c.ok is False for c in run_checks(l1, ex.extended)):
                    fixes.append((field, raw, candidate))
                setattr(l1, field, value)
    if len(fixes) == 1:
        field, raw, candidate = fixes[0]
        setattr(l1, field, parse_amount(candidate))
        ex.raw[field] = candidate
        ex.raw["_ocr_repair"] = f"{field}: OCR read {raw}; the printed totals only agree with {candidate}"
