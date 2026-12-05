import re
import statistics

from rapidfuzz import fuzz

from ..layout import Page, align_rows, is_number, x_clusters
from ..models import ChargeLine, Extraction, Extended, HistoryEntry, LatePayment, Level1, OcrToken, TaxLine
from ..normalize import parse_amount, parse_date, parse_month
from .common import TARIFF_RE, Recorder, amount_right, amount_token, net_metering_evidence

_HIST_MONTH = re.compile(r"^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s\-']*\d{2,4}$", re.I)
_MONTH_WORD = re.compile(r"^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*$", re.I)
_YEAR = re.compile(r"^'?\d{2}$")

_LEGACY_CHARGES = (
    (r"COST\s*OF\s*ELECTRICITY", "energy"),
    (r"METER\s*RENT", "meter_rent"),
    (r"SERVICE\s*RENT", "meter_rent"),
    (r"FUEL\s*PRICE\s*ADJ", "fpa"),
    (r"F\.?\s*C\.?\s*SURCHARGE", "surcharge"),
    (r"QUARTERLY\s*TARIFF|\bQTA\b", "quarterly_adjustment"),
    (r"FIXED\s*CHARGES", "fixed"),
)
_LEGACY_TAXES = (
    (r"^ELECTRICITY\s*DUTY", "electricity_duty"),
    (r"^GST$|^GST\b(?!.*FPA)", "gst"),
    (r"^INCOME\s*TAX", "income_tax"),
    (r"^EXTRA\s*TAX", "other_tax"),
    (r"^FURTHER\s*TAX", "other_tax"),
    (r"^RS\s*TAX", "other_tax"),
    (r"GST\s*ON\s*FPA", "gst"),
    (r"EXTRA\s*TAX\s*ON\s*FPA", "other_tax"),
    (r"FURTHER\s*TAX\s*ON\s*FPA", "other_tax"),
    (r"INCOME\s*TAX\s*ON\s*FPA", "income_tax"),
    (r"ED\s*ON\s*FPA", "electricity_duty"),
    (r"RS\s*TAX\s*ON\s*FPA", "other_tax"),
    (r"TV\s*FEE|PTV", "other_tax"),
)


def _num_below(page: Page, label: OcrToken, max_dy: float | None = None) -> OcrToken | None:
    return page.below(label, amount_token, max_dy=max_dy or label.h * 4, min_overlap=0.05, slack=label.h * 2)


def _header_fields(page: Page, rec: Recorder) -> None:
    def is_date(t: OcrToken) -> bool:
        return parse_date(t.text) is not None

    def is_month(t: OcrToken) -> bool:
        return parse_month(t.text) is not None and parse_date(t.text) is None

    kw = dict(min_overlap=0.05)
    for label in page.find(r"BILL\s*MONTH"):
        tok = page.below(label, is_month, max_dy=label.h * 4, slack=label.h * 2, **kw)
        if tok:
            rec.set("bill_month", tok.text, parse_month(tok.text))
            break
    for field, pattern in (("reading_date", r"READ\w*\s*DATE"), ("issue_date", r"ISSUE\s*DATE")):
        for label in page.find(pattern):
            if tok := page.below(label, is_date, max_dy=label.h * 5, slack=label.h * 2, **kw):
                rec.set(field, tok.text, parse_date(tok.text))
                break
    for label in page.find(r"DUE\s*DATE"):
        if re.search(r"PAYABLE|AFTER|WITHIN", label.text, re.I):
            continue
        if tok := page.below(label, is_date, max_dy=label.h * 4, slack=label.h * 3, **kw):
            rec.set("due_date", tok.text, parse_date(tok.text))
            break

    for label in page.find(r"^TARIFF$|^TARIFF\b(?!\s*CAT)"):
        tok = page.below(label, lambda t: bool(TARIFF_RE.search(t.text)), max_dy=label.h * 5, slack=label.h * 4, **kw)
        tok = tok or page.right_of(label, lambda t: bool(TARIFF_RE.search(t.text)), max_dx=label.h * 12)
        if tok:
            rec.set("tariff", tok.text, TARIFF_RE.search(tok.text).group(1).replace(" ", ""))
            break
    if rec.ex.level1.tariff is None:
        tok = next((t for t in page.tokens if TARIFF_RE.fullmatch(t.text.strip())), None)
        if tok:
            rec.set("tariff", tok.text, tok.text.strip())

    for label in page.find(r"SAN\.?\s*LOAD|S\.\s*LOAD|SANC"):
        if tok := page.below(label, amount_token, max_dy=label.h * 4, slack=label.h * 2, **kw):
            rec.set("sanctioned_load_kw", tok.text, parse_amount(tok.text))
            break


def _meter(page: Page, rec: Recorder) -> None:
    ext = rec.ex.extended
    prev_lbl = page.first(r"PREVIOUS(\s*READING)?$|^PREVIOUS\s*READING")
    pres_lbl = page.first(r"PRESENT(\s*READING)?$|^PRESENT\s*READING")
    units_lbl = next((t for t in page.find(r"^UNITS$") if not prev_lbl or abs(t.cy - prev_lbl.cy) < prev_lbl.h * 2), None)
    mf_lbl = next((t for t in page.find(r"^MF\b") if not prev_lbl or abs(t.cy - prev_lbl.cy) < prev_lbl.h * 2), None)

    headers = [lb for lb in (prev_lbl, pres_lbl, units_lbl, mf_lbl) if lb is not None]

    def column(label: OcrToken | None) -> list[OcrToken]:
        if label is None:
            return []
        out, cur = [], label

        def under(t: OcrToken) -> bool:
            return amount_token(t) and min(headers, key=lambda hd: abs(hd.cx - t.cx)) is label

        while (tok := page.below(cur, under, max_dy=label.h * 3, min_overlap=0.05, slack=label.h * 2)) is not None:
            out.append(tok)
            cur = tok
            if len(out) >= 5:
                break
        return out

    prev, pres, units, mfs = column(prev_lbl), column(pres_lbl), column(units_lbl), column(mf_lbl)
    if prev:
        rec.set("previous_reading", prev[0].text, parse_amount(prev[0].text))
    if pres:
        rec.set("current_reading", pres[0].text, parse_amount(pres[0].text))
    if units:
        rec.set("units_consumed", units[0].text, parse_amount(units[0].text))
    if mfs:
        ext.multiplier = parse_amount(mfs[0].text)
    for i in range(1, min(len(prev), len(pres))):
        ext.extra_readings.append(
            {
                "previous": parse_amount(prev[i].text),
                "present": parse_amount(pres[i].text),
                "units": parse_amount(units[i].text) if i < len(units) else None,
            }
        )


_BREAKDOWN = (
    (r"Total\s*Electricity\s*Ch", "total electricity charges"),
    (r"^Subsid", "subsidies"),
    (r"Net\s*Electricity", "net electricity charges"),
    (r"^Taxes", "taxes"),
    (r"^Current\s*B[il1I|]{2,3}", "current bill"),
    (r"^Grand\s*Total", "grand total"),
)
_FUZZY_LABEL = 80
_ADJUSTMENTS = (r"^Arrears", r"^Install", r"^Adjust")
_AGED = re.compile(r"^(-?[\d,]+)\s*/\s*\d{1,3}$")


def _arrears_token(t: OcrToken) -> bool:
    return amount_token(t) or (t.conf >= 0.75 and bool(_AGED.match(t.text.strip())))


def _breakdown_labels(page: Page) -> list[OcrToken | None]:
    found = [page.first(rx) for rx, _ in _BREAKDOWN]
    header = page.first(r"CHARGES\s*BREAKDOWN")
    if all(found) or header is None:
        return found
    region = page.within(0, header.box[3], header.box[2] + header.h * 4, header.box[3] + header.h * 14)
    pool = [t for t in region.tokens if not is_number(t) and all(t is not f for f in found)]
    scored = sorted(
        ((fuzz.partial_ratio(phrase, t.text.lower()), i, t) for i, (_, phrase) in enumerate(_BREAKDOWN) if found[i] is None for t in pool),
        key=lambda s: s[0],
        reverse=True,
    )
    for score, i, token in scored:
        if score < _FUZZY_LABEL:
            break
        if found[i] is None and all(token is not f for f in found):
            found[i] = token
    return found


def _modern_breakdown(page: Page, rec: Recorder) -> None:
    l1, ext = rec.ex.level1, rec.ex.extended
    labels = _breakdown_labels(page)
    total, subsidy, net, taxes, current, grand = page.column_values(labels, amount_token, page.width * 0.25)
    adj = page.column_values([page.first(p) for p in _ADJUSTMENTS], _arrears_token, page.width * 0.35)[0]

    def value(t: OcrToken | None) -> float | None:
        return parse_amount(t.text) if t else None

    fpa_raw, fpa = None, None
    for label in page.find(r"Total\s*FPA"):
        tail = label.text.split(":", 1)
        if len(tail) == 2 and (v := parse_amount(tail[1])) is not None:
            fpa_raw, fpa = tail[1].strip(), v
        elif tok := page.right_of(label, amount_token):
            fpa_raw, fpa = tok.text, parse_amount(tok.text)
        break

    if value(total):
        l1.charges.append(ChargeLine(type="energy", amount=value(total), label="Total Electricity Charges", raw=total.text))
    if value(subsidy):
        l1.charges.append(ChargeLine(type="subsidy", amount=-abs(value(subsidy)), label="Subsidies", raw=subsidy.text))
    if fpa:
        l1.charges.append(ChargeLine(type="fpa", amount=fpa, label="Total FPA", raw=fpa_raw))
        ext.total_fpa = fpa
    for field, tok in (("total_charges", net), ("total_taxes", taxes), ("current_bill", current)):
        if tok:
            rec.set(field, tok.text, value(tok))
    if adj:
        rec.set("arrears", adj.text, parse_amount(_AGED.sub(r"\1", adj.text.strip())))
    ext.grand_total = value(grand)


def _legacy_breakdown(page: Page, rec: Recorder) -> None:
    l1, ext = rec.ex.level1, rec.ex.extended
    lesco_hdr = page.first(r"(LESCO|IESCO|[A-Z]{3,5}CO)\s*CHARGES")
    govt_hdr = page.first(r"GOVT\.?\s*CHARGES")
    total_hdr = page.first(r"^TOTAL\s*CHARGES")
    if not (lesco_hdr and govt_hdr):
        return
    right_edge = total_hdr.box[0] if total_hdr else page.width * 0.6
    charges_col = page.within(0, lesco_hdr.box[3], govt_hdr.box[0] - 5, page.height)
    taxes_col = page.within(govt_hdr.box[0] - 5, govt_hdr.box[3], right_edge - 5, page.height)

    def lines(col: Page, table) -> tuple[list[tuple[str, str, float]], tuple[str | None, float | None]]:
        found, total = [], (None, None)
        for t in col.tokens:
            if is_number(t):
                continue
            tok = col.right_of(t, amount_token, max_dx=page.width * 0.25)
            if tok is None:
                continue
            value = parse_amount(tok.text)
            if re.match(r"^TOTAL\b", t.text, re.I):
                if total[0] is None:
                    total = (tok.text, value)
                continue
            for pattern, kind in table:
                if re.search(pattern, t.text, re.I):
                    if value:
                        found.append((kind, t.text, value, tok.text))
                    break
        return found, total

    charges, (raw_tc, tc) = lines(charges_col, _LEGACY_CHARGES)
    for kind, label, value, raw in charges:
        l1.charges.append(ChargeLine(type=kind, amount=value, label=label, raw=raw))
    taxes, (raw_tt, tt) = lines(taxes_col, _LEGACY_TAXES)
    for kind, label, value, raw in taxes:
        l1.taxes.append(TaxLine(type=kind, amount=value, label=label, raw=raw))
    rec.set("total_charges", raw_tc, tc)
    rec.set("total_taxes", raw_tt, tt)

    right = page.within(govt_hdr.box[2], total_hdr.box[3] if total_hdr else govt_hdr.box[3], page.width, page.height)
    for field, pattern in (("current_bill", r"CURRENT\s*BILL"), ("arrears", r"ARREAR")):
        raw, value = amount_right(right, pattern)
        rec.set(field, raw, value)
    raw_fpa, fpa = amount_right(right, r"TOTAL\s*FPA")
    ext.total_fpa = fpa
    for t in page.find(r"FPA\s+[A-Z]{3}[\s\-]*\d{2}"):
        if fm := parse_month(t.text):
            ext.fpa_month = fm
            break


def _payable(page: Page, rec: Recorder) -> None:
    l1, ext = rec.ex.level1, rec.ex.extended
    for label in page.find(r"PAYABLE\s*WITHIN"):
        nxt = page.below(label, lambda t: not is_number(t), max_dy=label.h * 2)
        tok = (
            page.right_of(label, amount_token)
            or (page.right_of(nxt, amount_token) if nxt else None)
            or page.right_of(label, amount_token, loose=True)
            or _num_below(page, label)
        )
        if tok and (v := parse_amount(tok.text)) is not None:
            rec.set("payable_within_due_date", tok.text, v)
            break

    late: list[tuple[OcrToken, OcrToken]] = []
    labels = page.find(r"^(Till|Upto|After)\b(?!\s*DUE)")
    if anchor := page.first(r"AFTER\s*DUE"):
        near = page.find(r"^(\S{2,5}\s+)?\d{1,2}[-/]")
        labels += [
            t
            for t in near
            if t.cx > anchor.box[2]
            and abs(t.cy - anchor.cy) < anchor.h * 3
            and not any(abs(u.cy - t.cy) < anchor.h * 3 and u.box[0] < t.box[2] and t.box[0] < u.box[2] for u in labels)
        ]
    for label in labels:
        if tok := page.below(label, amount_token, max_dy=label.h * 3, min_overlap=0.05, slack=label.h):
            late.append((label, tok))
        elif m := re.search(r"(?:Till|Upto|After)\s+\S+\s+([\d,]+)$", label.text, re.I):
            late.append((label, OcrToken(text=m.group(1), box=label.box, conf=label.conf)))
    if late:
        rows: list[list[tuple[OcrToken, OcrToken]]] = []
        for pair in sorted(late, key=lambda p: p[0].cy):
            if rows and pair[0].cy - rows[-1][0][0].cy < rows[-1][0][0].h * 2:
                rows[-1].append(pair)
            else:
                rows.append([pair])
        worded = re.compile(r"^(Till|Upto|After)\b", re.I)
        late = sorted(
            max(rows, key=lambda r: (len({parse_amount(t.text) for _, t in r}), sum(bool(worded.match(lb.text)) for lb, _ in r))),
            key=lambda p: p[0].cx,
        )
    sur_label = min(page.find(r"SURCHARGE"), key=lambda t: abs(t.cy - late[0][0].cy), default=None) if late else None
    surcharges = page.row_values(sur_label, amount_token, max_dx=page.width * 0.4) if sur_label else []
    seen, used = set(), set()
    for label, tok in late:
        value = parse_amount(tok.text)
        if value in seen:
            continue
        seen.add(value)
        column = [s for s in surcharges if id(s) not in used and abs(s.cx - tok.cx) < (tok.box[2] - tok.box[0]) * 1.5]
        surcharge = min(column, key=lambda s: abs(s.cx - tok.cx), default=None)
        if surcharge is not None:
            used.add(id(surcharge))
        ext.late_payment.append(
            LatePayment(label=label.text, payable=value, surcharge=parse_amount(surcharge.text) if surcharge else None)
        )
    if ext.late_payment:
        best = max(ext.late_payment, key=lambda lp: lp.payable or 0)
        rec.set("payable_after_due_date", str(best.payable), best.payable)
        rec.ex.raw["payable_after_due_date"] = next(t.text for _, t in late if parse_amount(t.text) == best.payable)


def _months(region: Page) -> tuple[list[tuple[OcrToken, str]], set[int]]:
    months, years = [], set()
    for t in region.tokens:
        text = t.text.strip()
        if _HIST_MONTH.match(text) and (ym := parse_month(text)):
            months.append((t, ym))
        elif _MONTH_WORD.match(text) and (yr := region.right_of(t, lambda u: bool(_YEAR.match(u.text.strip())), max_dx=t.h * 2)):
            if ym := parse_month(f"{text} {yr.text.strip().lstrip(chr(39))}"):
                box = (t.box[0], min(t.box[1], yr.box[1]), yr.box[2], max(t.box[3], yr.box[3]))
                months.append((OcrToken(text=f"{text} {yr.text}", box=box, conf=min(t.conf, yr.conf)), ym))
                years.add(id(yr))
    return months, years


def _column_names(cols: list[list[OcrToken]], headers: list[OcrToken]) -> list[str | None]:
    order = iter(("units", "bill", "payment"))
    names: list[str | None] = []
    for col in cols:
        center = sum(t.cx for t in col) / len(col)
        nearest = min(headers, key=lambda hd: abs(hd.cx - center), default=None)
        names.append("adj" if nearest is not None and re.search("ADJ", nearest.text, re.I) else next(order, None))
    return names


def _history(page: Page) -> list[HistoryEntry]:
    header = page.first(r"BILL\s*HISTORY") or page.first(r"^MONTH$")
    if not header:
        return []
    region = page.within(0, header.box[1] - header.h, page.width, header.box[3] + page.height * 0.2)
    months, years = _months(region)
    if not months:
        return []
    h = statistics.median(m.h for m, _ in months)
    first_row = min(m.cy for m, _ in months)
    headers = [
        t
        for t in region.tokens
        if t.cy < first_row - h * 0.5 and re.search(r"UNIT|NITS|BILL|PAY|ADJ", t.text, re.I) and not re.search("HISTORY", t.text, re.I)
    ]
    month_of = {id(m): ym for m, ym in months}
    blocks = []
    for block in x_clusters(m for m, _ in months):
        rows = sorted(block, key=lambda m: m.cy)
        cut = next((i for i in range(1, len(rows)) if rows[i].cy - rows[i - 1].cy > h * 4), len(rows))
        if cut >= 2:
            blocks.append(rows[:cut])
    if not blocks:
        return []
    top, bottom = min(b[0].cy for b in blocks) - 2 * h, max(b[-1].cy for b in blocks) + 2 * h
    numbers = [t for t in region.tokens if id(t) not in years and amount_token(t) and top <= t.cy <= bottom]

    entries: dict[str, HistoryEntry] = {}
    for i, rows in enumerate(blocks):
        x0 = max(m.box[2] for m in rows)
        x1 = min(m.box[0] for m in blocks[i + 1]) if i + 1 < len(blocks) else page.width
        cols = x_clusters(t for t in numbers if t.box[0] > x0 and t.box[2] < x1)
        names = _column_names(cols, [hd for hd in headers if x0 - h < hd.cx < x1])
        values = {name: align_rows(rows, col, h * 0.7) for name, col in zip(names, cols) if name}
        for j, m in enumerate(rows):
            got = {name: parse_amount(v[j].text) if v[j] else None for name, v in values.items()}
            status = page.right_of(m, lambda t: t.text.strip().upper() in {"EX", "D", "P"}, max_dx=m.h * 6)
            entry = HistoryEntry(
                month=month_of[id(m)],
                units=got.get("units"),
                bill=got.get("bill"),
                payment=got.get("payment"),
                status=status.text.strip().upper() if status else None,
            )
            if (entry.units is not None or entry.bill is not None) and entry.month not in entries:
                entries[entry.month] = entry
    return sorted(entries.values(), key=lambda e: e.month)


def parse_pitc(page: Page, provider: str | None) -> Extraction:
    ex = Extraction(level1=Level1(provider=provider), extended=Extended())
    rec = Recorder(ex)
    _header_fields(page, rec)
    _meter(page, rec)
    if page.first(r"GOVT\.?\s*CHARGES"):
        _legacy_breakdown(page, rec)
    else:
        _modern_breakdown(page, rec)
    _payable(page, rec)
    ex.extended.history = _history(page)
    evidence = net_metering_evidence(page)
    if ex.extended.extra_readings:
        evidence.append(f"{len(ex.extended.extra_readings) + 1} meter registers (import/export) are printed")
    if any((h.units or 0) < 0 for h in ex.extended.history):
        evidence.append("negative units in the bill history (net export)")
    ex.extended.net_metering = bool(evidence)
    ex.extended.net_metering_evidence = evidence
    return ex
