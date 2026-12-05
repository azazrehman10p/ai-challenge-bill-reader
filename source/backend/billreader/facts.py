from statistics import mean
from typing import Any

from .models import Extraction, HistoryEntry
from .normalize import month_name

SUMMER = (6, 7, 8)
WINTER = (12, 1, 2)


def _r(x: float | None, nd: int = 2) -> float | None:
    if x is None:
        return None
    v = round(x, nd)
    return int(v) if float(v).is_integer() else v


def _pct(part: float, whole: float) -> float | None:
    return _r(part / whole * 100, 2) if whole else None


def _fact(value: Any, method: str) -> dict[str, Any]:
    return {"value": value, "method": method}


def _months(history: list[HistoryEntry]) -> list[HistoryEntry]:
    return sorted([h for h in history if h.month], key=lambda h: h.month)


def build_facts(ex: Extraction) -> dict[str, Any]:
    l1, ext = ex.level1, ex.extended
    facts: dict[str, Any] = {}

    if l1.current_bill is not None and l1.total_taxes is not None:
        facts["tax_share_of_current_bill_pct"] = _fact(
            _pct(l1.total_taxes, l1.current_bill), "total_taxes / current_bill x 100"
        )
    if l1.current_bill and l1.units_consumed:
        facts["effective_rate_per_unit"] = _fact(
            _r(l1.current_bill / l1.units_consumed), "current_bill / units_consumed (PKR per unit)"
        )
    fpa = [c for c in l1.charges if c.type == "fpa"]
    if fpa:
        facts["fpa_total"] = _fact(_r(sum(c.amount for c in fpa)), "sum of FPA/FCA charge lines")
    if ext.fpa_month:
        facts["fpa_reference_month"] = _fact(month_name(ext.fpa_month), "month printed next to the FPA/FCA line")
    if l1.payable_within_due_date is not None and l1.payable_after_due_date is not None:
        facts["late_payment_increase_max"] = _fact(
            _r(l1.payable_after_due_date - l1.payable_within_due_date),
            "payable_after_due_date - payable_within_due_date",
        )
    if ext.late_payment:
        within = l1.payable_within_due_date
        facts["late_payment_tiers"] = _fact(
            [
                {**lp.model_dump(), "increase_over_due_amount": _r(lp.payable - within) if lp.payable is not None and within is not None else None}
                for lp in ext.late_payment
            ],
            "label, printed surcharge and payable amount per tier; increase = tier payable - payable_within_due_date",
        )
    facts["connection_type"] = _fact(
        "net-metered (solar)" if ext.net_metering else "standard",
        "; ".join(ext.net_metering_evidence)
        if ext.net_metering_evidence
        else "no net-metering markers (export/import readings, 'Net Metering' text, negative units) found on the bill",
    )

    hist = _months(ext.history)
    if hist:
        facts.update(_history_facts(hist, l1.bill_month, l1.units_consumed, l1.current_bill))
    return facts


def _history_facts(
    hist: list[HistoryEntry], bill_month: str | None, current_units: float | None, current_bill: float | None
) -> dict[str, Any]:
    f: dict[str, Any] = {}
    with_units = [h for h in hist if h.units is not None]
    past = [h for h in with_units if not bill_month or h.month < bill_month]
    if bill_month and current_units is not None and not any(h.month == bill_month for h in with_units):
        series = past + [HistoryEntry(month=bill_month, units=current_units, bill=current_bill)]
    else:
        series = with_units
    last12 = series[-12:]
    f["history_months_shown"] = _fact(
        [f"{month_name(h.month)}: {_r(h.units)} units" + (f", billed {_r(h.bill)}" if h.bill is not None else "")
         + (f", paid {_r(h.payment)}" if h.payment is not None else "") for h in hist],
        "rows of the bill history table as printed",
    )
    if not last12:
        return f
    units = [h.units for h in last12]
    hi = max(last12, key=lambda h: h.units)
    lo = min(last12, key=lambda h: h.units)
    f["highest_units_month"] = _fact(f"{month_name(hi.month)} ({_r(hi.units)} units)", "max units over the last 12 months incl. current")
    f["lowest_units_month"] = _fact(f"{month_name(lo.month)} ({_r(lo.units)} units)", "min units over the last 12 months incl. current")
    f["average_units_last_12"] = _fact(_r(mean(units)), f"mean units over {len(units)} months incl. current month")
    if past:
        prev12 = past[-12:]
        f["average_units_previous_months"] = _fact(
            _r(mean(h.units for h in prev12)), f"mean units over {len(prev12)} history months excl. current"
        )
        if current_units is not None:
            avg = mean(h.units for h in prev12)
            f["current_vs_previous_average"] = _fact(
                {"difference_units": _r(current_units - avg), "difference_pct": _pct(current_units - avg, avg)},
                "current units - average of previous months",
            )

    if bill_month and current_units is not None:
        y, m = bill_month.split("-")
        ly = f"{int(y) - 1}-{m}"
        same = next((h for h in with_units if h.month == ly), None)
        if same:
            f["same_month_last_year"] = _fact(
                {
                    "month": month_name(ly),
                    "units": _r(same.units),
                    "current_units": _r(current_units),
                    "difference_units": _r(current_units - same.units),
                    "difference_pct": _pct(current_units - same.units, same.units),
                },
                "current month units vs the same month one year earlier from history",
            )
        else:
            f["same_month_last_year"] = _fact(None, f"{month_name(ly)} is not shown in the bill history")

    last3 = series[-3:]
    if len(last3) == 3:
        seq = [h.units for h in last3]
        direction = "up" if seq[0] < seq[1] < seq[2] else "down" if seq[0] > seq[1] > seq[2] else "mixed"
        f["last_3_months_trend"] = _fact(
            {"months": [f"{month_name(h.month)}: {_r(h.units)}" for h in last3], "direction": direction,
             "change_first_to_last": _r(seq[2] - seq[0])},
            "last three months of units including current",
        )

    summer = [h for h in last12 if int(h.month[5:]) in SUMMER]
    winter = [h for h in last12 if int(h.month[5:]) in WINTER]
    if summer and winter:
        s_avg, w_avg = mean(h.units for h in summer), mean(h.units for h in winter)
        f["summer_vs_winter"] = _fact(
            {
                "summer_months": [f"{month_name(h.month)}: {_r(h.units)}" for h in summer],
                "winter_months": [f"{month_name(h.month)}: {_r(h.units)}" for h in winter],
                "summer_total": _r(sum(h.units for h in summer)),
                "winter_total": _r(sum(h.units for h in winter)),
                "summer_avg": _r(s_avg),
                "winter_avg": _r(w_avg),
                "avg_difference": _r(s_avg - w_avg),
                "total_difference": _r(sum(h.units for h in summer) - sum(h.units for h in winter)),
            },
            "summer = Jun-Aug, winter = Dec-Feb, from the last 12 months shown",
        )

    paid_info = [h for h in hist if h.bill is not None]
    if any(h.payment is not None for h in paid_info):
        unpaid = [h for h in paid_info if (h.payment or 0) <= 0 < (h.bill or 0)]
        under = [h for h in paid_info if h.payment and h.bill and 0 < h.payment < h.bill - 1]
        f["payment_record"] = _fact(
            {
                "months_with_bill": len(paid_info),
                "months_paid": len(paid_info) - len(unpaid),
                "unpaid_months": [f"{month_name(h.month)} (billed {_r(h.bill)})" for h in unpaid],
                "partially_paid_months": [f"{month_name(h.month)} (billed {_r(h.bill)}, paid {_r(h.payment)})" for h in under],
            },
            "a month counts as unpaid when payment is 0 or blank while the bill is positive",
        )

    bills = [h.bill for h in last12 if h.bill is not None]
    if bills:
        f["monthly_set_aside"] = _fact(
            {"total_billed": _r(sum(bills)), "months": len(bills), "per_month": _r(sum(bills) / len(bills))},
            f"sum of billed amounts over {len(bills)} months / {len(bills)}",
        )

    f["next_month_estimates"] = _fact(_forecast(series, bill_month), "estimates, not printed values")

    if current_units and current_bill:
        rate = current_bill / current_units
        prev = past[-1] if past else None
        est = {
            "interpretation_a": {
                "meaning": "same units as the current bill month",
                "units": _r(current_units),
                "estimated_bill": _r(current_bill),
            }
        }
        if prev:
            est["interpretation_b"] = {
                "meaning": f"same units as the previous month ({month_name(prev.month)})",
                "units": _r(prev.units),
                "estimated_bill_at_current_rate": _r(prev.units * rate),
                "billed_that_month": _r(prev.bill),
            }
        f["bill_if_same_units"] = _fact(
            est, f"units x current effective rate {_r(rate)} PKR/unit (current_bill / units); excludes arrears and changes in tariff, taxes or FPA"
        )
    return f


def _forecast(series: list[HistoryEntry], bill_month: str | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if len(series) >= 3:
        out["three_month_average"] = _r(mean(h.units for h in series[-3:]), 0)
    if len(series) >= 4:
        ys = [h.units for h in series[-12:]]
        n = len(ys)
        xbar, ybar = (n - 1) / 2, mean(ys)
        slope = sum((i - xbar) * (y - ybar) for i, y in enumerate(ys)) / sum((i - xbar) ** 2 for i in range(n))
        out["linear_trend"] = _r(max(0, ybar + slope * (n - xbar)), 0)
        out["twelve_month_average"] = _r(ybar, 0)
    if bill_month:
        y, m = map(int, bill_month.split("-"))
        nxt = f"{y + (m == 12)}-{(m % 12) + 1:02d}"
        last_year = f"{int(nxt[:4]) - 1}{nxt[4:]}"
        same = next((h for h in series if h.month == last_year), None)
        out["next_month"] = month_name(nxt)
        if same:
            out["same_month_last_year_units"] = _r(same.units)
    return out
