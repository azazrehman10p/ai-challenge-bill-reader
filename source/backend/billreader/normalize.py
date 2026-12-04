import re

MONTHS = {
    m: i
    for i, names in enumerate(
        [
            ("jan", "january"),
            ("feb", "february"),
            ("mar", "march"),
            ("apr", "april"),
            ("may",),
            ("jun", "june"),
            ("jul", "july"),
            ("aug", "august"),
            ("sep", "sept", "september"),
            ("oct", "october"),
            ("nov", "november"),
            ("dec", "december"),
        ],
        start=1,
    )
    for m in names
}
_MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"

AMOUNT_RE = re.compile(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?")
_DATE_DMY_TEXT = re.compile(rf"(\d{{1,2}})(?:st|nd|rd|th)?[\s\-/.]*{_MON}[\s\-/.,]*(\d{{4}}|\d{{2}})(?!\d)", re.I)
_DATE_NUMERIC = re.compile(r"(?<!\d)(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4}|\d{2})(?!\d)")
_MONTH_TEXT = re.compile(rf"{_MON}[\s\-/.,']*(\d{{4}}|\d{{2}})(?!\d)", re.I)
_MONTH_NUMERIC = re.compile(r"(?<!\d)(\d{1,2})\s*/\s*(\d{2}|\d{4})(?![\d/])")


def parse_amount(text: str | None) -> float | None:
    if not text:
        return None
    s = text.replace(" ", "").replace("Rs.", "").replace("Rs", "").replace("PKR", "")
    credit = bool(re.search(r"\d\s*CR\b", text, re.I)) or s.endswith("-") and not s.startswith("-")
    m = AMOUNT_RE.search(s)
    if not m:
        return None
    number = m.group(0)
    if re.fullmatch(r"-?\d{1,3}\.\d{3}", number):
        number = number.replace(".", "")
    value = float(number.replace(",", ""))
    return -abs(value) if credit else value


def _year(y: str) -> int:
    n = int(y)
    return n + 2000 if n < 100 else n


def parse_date(text: str | None) -> str | None:
    if not text:
        return None
    m = _DATE_DMY_TEXT.search(text)
    if m:
        return _fmt_date(_year(m.group(3)), MONTHS[m.group(2).lower()[:3]], int(m.group(1)))
    m = _DATE_NUMERIC.search(text)
    if m:
        return _fmt_date(_year(m.group(3)), int(m.group(2)), int(m.group(1)))
    return None


def _fmt_date(year: int, month: int, day: int) -> str | None:
    if 1 <= month <= 12 and 1 <= day <= 31 and 2000 <= year <= 2100:
        return f"{year:04d}-{month:02d}-{day:02d}"
    return None


def parse_month(text: str | None) -> str | None:
    if not text:
        return None
    m = _MONTH_TEXT.search(text)
    if m:
        return f"{_year(m.group(2)):04d}-{MONTHS[m.group(1).lower()[:3]]:02d}"
    m = _MONTH_NUMERIC.search(text)
    if m and 1 <= int(m.group(1)) <= 12:
        return f"{_year(m.group(2)):04d}-{int(m.group(1)):02d}"
    return None


MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def month_name(ym: str) -> str:
    year, month = ym.split("-")
    return f"{MONTH_NAMES[int(month) - 1]} {year}"
