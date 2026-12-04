import re

import cv2
import numpy as np

from ..layout import Page, is_number
from ..models import ChargeLine, Extraction, Extended, HistoryEntry, LatePayment, Level1, OcrResult, OcrToken, TaxLine
from ..normalize import MONTHS, parse_amount, parse_date, parse_month
from .common import Recorder, amount_token, net_metering_evidence

_MONTH_FUZZY = {"jkul": "jul", "0c": "oct", "oc": "oct", "0ct": "oct", "s3p": "sep", "ju": "jun"}


def _charge_type(label: str) -> str:
    s = label.lower()
    if "fixed" in s:
        return "fixed"
    if "variable" in s or "energy" in s or "cost of electricity" in s or "units" in s:
        return "energy"
    if "quarterly" in s or "qta" in s:
        return "quarterly_adjustment"
    if "fca" in s or "fpa" in s or "fuel" in s:
        return "fpa"
    if "surcharge" in s:
        return "surcharge"
    if "meter rent" in s or "service rent" in s:
        return "meter_rent"
    if "subsidy" in s or "relief" in s or "rebate" in s:
        return "subsidy"
    return "other"


def _tax_type(label: str) -> str:
    s = label.lower()
    if "sales tax" in s or "gst" in s:
        return "gst"
    if "duty" in s:
        return "electricity_duty"
    if "income tax" in s:
        return "income_tax"
    if "muct" in s or "kmc" in s or "municipal" in s:
        return "municipal_tax"
    return "other_tax"


def _month_key(text: str) -> str | None:
    key = text.strip().lower()[:4]
    key = _MONTH_FUZZY.get(key, key)[:3]
    return key if key in MONTHS else None


def _chart_months(page: Page) -> list[OcrToken]:
    header = page.first(r"Usage\s*History")
    if not header:
        return []
    billing = page.first(r"Billing\s*&?\s*Payment")
    bottom = billing.box[1] if billing and billing.cy > header.cy else header.box[3] + header.h * 8
    band = page.within(0, header.box[3], page.width * 0.55, bottom)
    return sorted((t for t in band.tokens if _month_key(t.text)), key=lambda t: t.cx)


def chart_region(page: Page) -> tuple[int, int, int, int] | None:
    header = page.first(r"Usage\s*History")
    months = _chart_months(page)
    if not header or len(months) < 3:
        return None
    spacing = (months[-1].cx - months[0].cx) / (len(months) - 1)
    x0 = max(0, int(months[0].cx - spacing * 0.6))
    x1 = min(page.width, int(months[-1].cx + spacing * 0.6))
    return x0, int(header.box[3]), x1, int(min(t.box[1] for t in months))


def read_chart(img: np.ndarray, page: Page, engine) -> list[OcrToken]:
    region = chart_region(page)
    if region is None:
        return []
    x0, y0, x1, y1 = region
    crop = img[y0:y1, x0:x1]
    if crop.size == 0:
        return []
    scale = 2.0
    crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    rotated = cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE)
    out = []
    for t in engine.read(rotated):
        rx0, ry0, rx1, ry1 = t.box
        ox0, ox1 = x0 + ry0 / scale, x0 + ry1 / scale
        oy1, oy0 = y0 + (crop.shape[0] - rx0) / scale, y0 + (crop.shape[0] - rx1) / scale
        out.append(OcrToken(text=t.text, box=(ox0, oy0, ox1, oy1), conf=t.conf))
    return out


def _month_labels(page: Page) -> list[tuple[float, str]]:
    return [(t.cx, _month_key(t.text)) for t in _chart_months(page)]


def _history(page: Page, ocr: OcrResult, bill_month: str | None, current_units: float | None) -> list[HistoryEntry]:
    labels = _month_labels(page)
    region = chart_region(page)
    if not labels or not bill_month or region is None:
        return []
    mid = (region[1] + region[3]) / 2
    values = [
        t for t in ocr.rotated.get("ke_chart", []) if re.fullmatch(r"\d{1,5}", t.text) and t.cy > mid and t.conf >= 0.8
    ]
    year, month = map(int, bill_month.split("-"))
    entries: list[HistoryEntry] = []
    spacing = (labels[-1][0] - labels[0][0]) / max(1, len(labels) - 1)
    for i, (cx, _) in enumerate(reversed(labels)):
        m = month - i
        y = year + (m - 1) // 12
        m = (m - 1) % 12 + 1
        near = [v for v in values if abs(v.cx - cx) < spacing * 0.45]
        units = float(max(near, key=lambda v: v.conf).text) if near else None
        if i == 0 and current_units is not None:
            units = current_units
        entries.append(HistoryEntry(month=f"{y:04d}-{m:02d}", units=units))
    entries.reverse()

    mm = page.first(r"MM\s*/\s*YY")
    if mm:
        for t in page.within(0, mm.box[3], page.width / 2, mm.box[3] + mm.h * 6).tokens:
            if re.fullmatch(r"\d{2}\s*/\s*\d{2}", t.text) and (ym := parse_month(t.text)):
                row = page.row_values(t, lambda x: is_number(x) and x.cx < page.width * 0.5)
                entry = next((e for e in entries if e.month == ym), None)
                if entry is None:
                    entry = HistoryEntry(month=ym)
                    entries.append(entry)
                if row:
                    entry.bill = parse_amount(row[0].text)
                if len(row) > 1:
                    entry.payment = parse_amount(row[-1].text)
    return sorted(entries, key=lambda e: e.month)


def _split_stacked(value: OcrToken, label: OcrToken) -> str:
    text = value.text.strip()
    if value.h > label.h * 1.6 and len(text) % 2 == 0 and text.isdigit():
        return text[: len(text) // 2]
    return text


def parse_ke(page: Page, ocr: OcrResult) -> Extraction:
    ex = Extraction(level1=Level1(provider="KE"), extended=Extended())
    rec = Recorder(ex)
    l1, ext = ex.level1, ex.extended

    for t in page.find(r"Bill\s*Month"):
        if m := re.search(r"Bill\s*Month\s*[:：]?\s*([A-Za-z]{3,9}[\s\-]*\d{2,4})", t.text, re.I):
            rec.set("bill_month", m.group(1), parse_month(m.group(1)))
            break
    for t in page.find(r"Issue\s*Date"):
        if m := re.search(r"Issue\s*Date\s*[:：]?\s*(\d{1,2}[\s\-][A-Za-z]{3}[\s\-]\d{2,4})", t.text, re.I):
            rec.set("issue_date", m.group(1), parse_date(m.group(1)))
            break
    for t in page.find(r"Reading\s*Date"):
        if m := re.search(r"Reading\s*Date\s*[:：]?\s*(\d{1,2}[\s\-][A-Za-z]{3}[\s\-]\d{2,4})", t.text, re.I):
            rec.set("reading_date", m.group(1), parse_date(m.group(1)))
            break

    due_header = next((t for t in page.find(r"^Due\s*Date$") if t.cy < page.height * 0.4), None)
    if due_header and (tok := page.below(due_header, lambda t: parse_date(t.text) is not None, max_dy=due_header.h * 3, min_overlap=0.1, slack=due_header.h * 3)):
        rec.set("due_date", tok.text, parse_date(tok.text))
    if l1.due_date is None:
        for t in page.find(r"^Due\s*Date$"):
            if tok := page.below(t, lambda x: parse_date(x.text) is not None, max_dy=t.h * 4, slack=t.h * 2):
                rec.set("due_date", tok.text, parse_date(tok.text))
                break

    if label := page.first(r"Sanc\.?\s*Load"):
        if tok := page.right_of(label, is_number):
            raw = _split_stacked(tok, label)
            rec.set("sanctioned_load_kw", raw, parse_amount(raw))
    if label := page.first(r"^Tariff$"):
        if tok := page.right_of(label, lambda t: bool(re.search(r"[A-E]\d", t.text))):
            rec.set("tariff", tok.text, tok.text.strip())

    prev_lbl, cur_lbl, units_lbl = (
        page.first(r"Previous\s*Reading"), page.first(r"Current\s*Reading"), page.first(r"Units\s*\(?KWh")
    )
    registers = []
    if prev_lbl and cur_lbl:
        for name in page.within(0, prev_lbl.box[3], prev_lbl.box[0], prev_lbl.box[3] + prev_lbl.h * 6).tokens:
            if re.search(r"energy", name.text, re.I):
                vals = page.row_values(name, is_number, max_dx=page.width * 0.45)
                registers.append((name, vals))
    if len(registers) == 1 and len(registers[0][1]) >= 3:
        _, vals = registers[0]
        rec.set("previous_reading", vals[0].text, parse_amount(vals[0].text))
        rec.set("current_reading", vals[1].text, parse_amount(vals[1].text))
    for name, vals in registers if len(registers) > 1 else []:
        ext.extra_readings.append(
            {"previous": parse_amount(vals[0].text) if vals else None,
             "present": parse_amount(vals[1].text) if len(vals) > 1 else None,
             "units": parse_amount(vals[2].text) if len(vals) > 2 else None}
        )
    for t in page.find(r"\d\s*units\s*="):
        if m := re.search(r"([\d,]+(?:\.\d+)?)\s*units", t.text, re.I):
            rec.set("units_consumed", m.group(1), parse_amount(m.group(1)))
            break
    if l1.units_consumed is None and len(registers) == 1 and len(registers[0][1]) >= 3:
        tok = registers[0][1][2]
        rec.set("units_consumed", tok.text, parse_amount(tok.text))

    amount_hdr = page.first(r"^Amount$")
    total_charges_lbl = page.first(r"^Electricity\s*Charges$")
    taxes_lbl = page.first(r"^Taxes\s*and\s*Duties")
    if amount_hdr and total_charges_lbl:
        col = (amount_hdr.box[0] - amount_hdr.h * 4, amount_hdr.box[2] + amount_hdr.h * 2)

        def amount_of(label: OcrToken) -> OcrToken | None:
            return page.right_of(label, lambda t: amount_token(t) and col[0] <= t.cx <= col[1])

        left = page.width * 0.45
        region = page.within(left, amount_hdr.box[3], page.width, total_charges_lbl.box[1])
        for t in region.tokens:
            if t.cx < amount_hdr.box[0] - page.width * 0.25 and not is_number(t) and (tok := amount_of(t)):
                value = parse_amount(tok.text)
                if value:
                    l1.charges.append(ChargeLine(type=_charge_type(t.text), amount=value, label=t.text, raw=tok.text))
                    if _charge_type(t.text) == "fpa" and (fm := parse_month(t.text)):
                        ext.fpa_month = fm
        if tok := amount_of(total_charges_lbl):
            rec.set("total_charges", tok.text, parse_amount(tok.text))
        if taxes_lbl:
            for t in page.within(left, total_charges_lbl.box[3], page.width, taxes_lbl.box[1]).tokens:
                if t.cx < amount_hdr.box[0] - page.width * 0.25 and not is_number(t) and (tok := amount_of(t)):
                    value = parse_amount(tok.text)
                    if value:
                        l1.taxes.append(TaxLine(type=_tax_type(t.text), amount=value, label=t.text, raw=tok.text))
            if tok := amount_of(taxes_lbl):
                rec.set("total_taxes", tok.text, parse_amount(tok.text))

    for field, pattern in (
        ("current_bill", r"Electricity\s*Charges\s*for\s*current|Current\s*Bill\s*Amount"),
        ("arrears", r"^Previous\s*Dues$"),
        ("payable_within_due_date", r"Amount\s*Payable\s*within"),
    ):
        candidates = [t for t in page.find(pattern) if t.cx > page.width * 0.45]
        for label in candidates:
            if tok := page.right_of(label, amount_token):
                rec.set(field, tok.text, parse_amount(tok.text))
                break

    if l1.arrears is None:
        for label in page.find(r"^Previous\s*Dues"):
            if tok := page.below(label, amount_token, max_dy=label.h * 2.5, min_overlap=0.1):
                rec.set("arrears", tok.text, parse_amount(tok.text))
                break

    amount_due = page.first(r"^Amount\s*Due")
    if l1.payable_within_due_date is None and amount_due:
        if tok := page.below(amount_due, amount_token, max_dy=amount_due.h * 2.5, min_overlap=0.1):
            rec.set("payable_within_due_date", tok.text, parse_amount(tok.text))

    lps = []
    for label in page.find(r"Amount\s*Payable\s*(from|after)"):
        if tok := page.right_of(label, amount_token):
            lps.append((label, tok))
    surcharges = []
    for label in page.find(r"Late\s*Payment\s*Surcharge"):
        if tok := page.right_of(label, amount_token):
            surcharges.append(tok)
    for i, (label, tok) in enumerate(lps):
        ext.late_payment.append(
            LatePayment(
                label=label.text,
                payable=parse_amount(tok.text),
                surcharge=parse_amount(surcharges[i].text) if i < len(surcharges) else None,
            )
        )
    if lps:
        best = max(lps, key=lambda p: parse_amount(p[1].text) or 0)
        rec.set("payable_after_due_date", best[1].text, parse_amount(best[1].text))
    elif amount_due:
        box = page.within(0, amount_due.box[3], page.width * 0.3, amount_due.box[3] + amount_due.h * 6)
        late = [tok for t in box.find(r"^(Till|After)\b") if (tok := box.right_of(t, amount_token))]
        if late:
            best = max(late, key=lambda t: parse_amount(t.text) or 0)
            rec.set("payable_after_due_date", best.text, parse_amount(best.text))

    ext.history = _history(page, ocr, l1.bill_month, l1.units_consumed)
    evidence = net_metering_evidence(page)
    ext.net_metering = bool(evidence)
    ext.net_metering_evidence = evidence
    return ex
