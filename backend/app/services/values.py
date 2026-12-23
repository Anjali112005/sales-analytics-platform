"""Turns messy cell values into numbers and dates."""
import re
from datetime import date, datetime, timedelta

import pandas as pd

_PLACEHOLDERS = {"", "-", "--", "na", "n/a", "nan", "null", "none", "nil", "#n/a", "#value!", "#ref!"}


def is_missing(v) -> bool:
    return v is None or (isinstance(v, float) and v != v) or v is pd.NaT or \
        (isinstance(v, str) and v.strip().lower() in _PLACEHOLDERS)


def to_number(v) -> float | None:
    """'₹1,20,000.50' -> 120000.5, '(500)' -> -500, '12 pcs' -> 12"""
    if is_missing(v) or isinstance(v, (bool, datetime, date)):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    negative = s.startswith("(") and s.endswith(")") or s.startswith("-") or s.endswith("-")
    s = re.sub(r"(?i)(₹|\$|€|£|\brs\.?|\binr\b|\busd\b|/-|%|\bpcs\b|\bunits?\b|\bnos\b)", "", s)
    s = s.strip("()- \u00a0").replace(",", "").replace(" ", "")
    if not re.fullmatch(r"\d*\.?\d+|\d+\.", s):
        return None
    return -float(s) if negative else float(s)


_NUMERIC_DATE = re.compile(r"^(\d{1,4})[-/.](\d{1,2})[-/.](\d{2,4})(?:[ T].*)?$")
_TEXT_FORMATS = ("%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y", "%d %b %y", "%b %Y", "%B %Y", "%b %y")


def detect_date_order(values) -> str:
    """01-12-2026 can mean 1 December or 12 January. A part above 12 settles it.
    Returns 'dmy', 'mdy', or 'ambiguous' when no value in the column does."""
    day_first = month_first = numeric = 0
    for v in values:
        m = _NUMERIC_DATE.match(str(v).strip()) if isinstance(v, str) else None
        if not m or len(m[1]) == 4:
            continue
        numeric += 1
        a, b = int(m[1]), int(m[2])
        day_first += a > 12 >= b
        month_first += b > 12 >= a
    if numeric and not day_first and not month_first:
        return "ambiguous"
    return "mdy" if month_first > day_first else "dmy"


def to_date(v, order: str = "dmy") -> datetime | None:
    if is_missing(v) or isinstance(v, bool):
        return None
    if isinstance(v, datetime):
        return v.replace(tzinfo=None)
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    if isinstance(v, (int, float)):  # Excel stores dates as day numbers
        return datetime(1899, 12, 30) + timedelta(days=int(v)) if 20000 <= v <= 80000 else None
    s = str(v).strip()
    m = _NUMERIC_DATE.match(s)
    try:
        if m:
            a, b, c = int(m[1]), int(m[2]), int(m[3])
            if len(m[1]) == 4:
                y, mo, d = a, b, c
            else:
                y = c + 2000 if c < 100 else c
                d, mo = (b, a) if order == "mdy" else (a, b)
                if mo > 12 >= d:
                    d, mo = mo, d
            return datetime(y, mo, d) if 1970 <= y <= 2100 else None
    except ValueError:
        return None
    clean = re.sub(r"[-/,.\s]+", " ", s).strip()
    for f in _TEXT_FORMATS:
        try:
            return datetime.strptime(clean, f)
        except ValueError:
            pass
    return None
