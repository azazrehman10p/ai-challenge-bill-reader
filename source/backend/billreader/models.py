from typing import Any, Literal

from pydantic import BaseModel, Field

ChargeType = Literal[
    "energy", "fixed", "fpa", "quarterly_adjustment", "surcharge", "meter_rent", "subsidy", "other"
]
TaxType = Literal["gst", "electricity_duty", "income_tax", "municipal_tax", "other_tax"]

LEVEL1_KEYS = (
    "provider",
    "tariff",
    "sanctioned_load_kw",
    "bill_month",
    "reading_date",
    "issue_date",
    "due_date",
    "previous_reading",
    "current_reading",
    "units_consumed",
    "charges",
    "total_charges",
    "taxes",
    "total_taxes",
    "current_bill",
    "arrears",
    "payable_within_due_date",
    "payable_after_due_date",
)


class OcrToken(BaseModel):
    text: str
    box: tuple[float, float, float, float]
    conf: float

    @property
    def cx(self) -> float:
        return (self.box[0] + self.box[2]) / 2

    @property
    def cy(self) -> float:
        return (self.box[1] + self.box[3]) / 2

    @property
    def h(self) -> float:
        return self.box[3] - self.box[1]


class OcrResult(BaseModel):
    tokens: list[OcrToken]
    width: int
    height: int
    engine: str
    rotated: dict[str, list[OcrToken]] = Field(default_factory=dict)


class ChargeLine(BaseModel):
    type: ChargeType
    amount: float
    label: str = ""
    raw: str = ""


class TaxLine(BaseModel):
    type: TaxType
    amount: float
    label: str = ""
    raw: str = ""


class HistoryEntry(BaseModel):
    month: str
    units: float | None = None
    bill: float | None = None
    payment: float | None = None
    status: str | None = None


class LatePayment(BaseModel):
    label: str
    surcharge: float | None = None
    payable: float | None = None


class Level1(BaseModel):
    provider: str | None = None
    tariff: str | None = None
    sanctioned_load_kw: float | None = None
    bill_month: str | None = None
    reading_date: str | None = None
    issue_date: str | None = None
    due_date: str | None = None
    previous_reading: float | None = None
    current_reading: float | None = None
    units_consumed: float | None = None
    charges: list[ChargeLine] = Field(default_factory=list)
    total_charges: float | None = None
    taxes: list[TaxLine] = Field(default_factory=list)
    total_taxes: float | None = None
    current_bill: float | None = None
    arrears: float | None = None
    payable_within_due_date: float | None = None
    payable_after_due_date: float | None = None

    def to_output(self) -> dict[str, Any]:
        data = self.model_dump()
        data["charges"] = [{"type": c["type"], "amount": _num(c["amount"])} for c in data["charges"]]
        data["taxes"] = [{"type": t["type"], "amount": _num(t["amount"])} for t in data["taxes"]]
        return {k: _num(data[k]) if isinstance(data[k], float) else data[k] for k in LEVEL1_KEYS}


class Extended(BaseModel):
    history: list[HistoryEntry] = Field(default_factory=list)
    late_payment: list[LatePayment] = Field(default_factory=list)
    fpa_month: str | None = None
    multiplier: float | None = None
    total_fpa: float | None = None
    grand_total: float | None = None
    net_metering: bool = False
    net_metering_evidence: list[str] = Field(default_factory=list)
    extra_readings: list[dict[str, float | None]] = Field(default_factory=list)


class Check(BaseModel):
    name: str
    ok: bool | None
    detail: str = ""


class Extraction(BaseModel):
    level1: Level1
    extended: Extended
    raw: dict[str, str] = Field(default_factory=dict)
    checks: list[Check] = Field(default_factory=list)
    llm_fields: list[str] = Field(default_factory=list)
    mode: str = "local"


def _num(value: Any) -> Any:
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value
