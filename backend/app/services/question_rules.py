"""Understands common questions without Gemini. Used when no API key is set, or when
Gemini can't be reached, so the Copilot always works."""
import calendar
import re

import pandas as pd

from .query_engine import Filter, Query

METRICS = [("profit_margin", r"margin"), ("profit", r"profit|earn"),
           ("average_order_value", r"average order|avg\.? order|aov|order value"),
           ("quantity", r"quantity|units|pieces|how many .*sold"),
           ("revenue", r"revenue|sales|turnover|income|amount|selling|sold|sell"),
           ("customers", r"how many (unique )?(customers|clients)|number of customers|customer count|total customers"),
           ("products", r"how many (unique )?products|number of products|total products"),
           ("orders", r"orders?\b|transactions|invoices|bills")]
GROUPS = [("product", r"products?|items?"), ("category", r"categor(y|ies)|segments?"),
          ("region", r"regions?|city|cities|locations?|states?|areas?|branch(es)?|stores?"),
          ("salesperson", r"sales ?persons?|sales ?people|sales reps?|employees?|agents?|executives?|salesm[ae]n"),
          ("customer", r"customers?|clients?|buyers?"),
          ("quarter", r"quarterly|(which|each|every|by|per|best|worst) quarters?"),
          ("year", r"yearly|(each|every|by|per|which) years?"),
          ("month", r"monthly|trend|(which|each|every|by|per|best|worst) months?|over time")]
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
LOW = r"\b(lowest|least|worst|bottom|smallest|weakest|poorest|minimum|slowest)\b"
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m} | \
         {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
MONTH_RE = r"\b(" + "|".join(sorted((m for m in MONTHS if m != "may"), key=len, reverse=True)) + r"|(?<!you )(?<!it )may)\b\.?(?:\s+(20\d\d))?"


def _month(y, m):
    a = pd.Timestamp(y, m, 1)
    return a.date(), (a + pd.offsets.MonthEnd(0)).date()


def _periods(q: str, latest: pd.Timestamp) -> list[tuple]:
    """Every period named in the question. 'This month' means the file's latest month."""
    found = []
    for m in re.finditer(MONTH_RE, q):
        month = MONTHS[m[1]]
        year = int(m[2]) if m[2] else (latest.year if month <= latest.month else latest.year - 1)
        found.append((m.start(), _month(year, month)))
    for m in re.finditer(r"\bq([1-4])\b(?:\s+(20\d\d))?", q):
        y, s = int(m[2] or latest.year), int(m[1]) * 3 - 2
        found.append((m.start(), (_month(y, s)[0], _month(y, s + 2)[1])))
    prev = latest - pd.DateOffset(months=1)
    for words, period in ((r"(this|current|latest) month", _month(latest.year, latest.month)),
                          (r"(last|previous) month", _month(prev.year, prev.month)),
                          (r"(this|current) year", (_month(latest.year, 1)[0], _month(latest.year, 12)[1])),
                          (r"(last|previous) year", (_month(latest.year - 1, 1)[0], _month(latest.year - 1, 12)[1]))):
        m = re.search(words, q)
        if m:
            found.append((m.start(), period))
    if not found:
        for m in re.finditer(r"\b(20\d\d)\b", q):
            found.append((m.start(), (_month(int(m[1]), 1)[0], _month(int(m[1]), 12)[1])))
    return [p for _, p in sorted(found)]


def parse(question: str, df: pd.DataFrame, previous: Query | None = None) -> Query:
    q = re.sub(r"\s+", " ", question.lower()).strip()
    follow_up = previous is not None and previous.intent != "unsupported" and \
        bool(re.match(r"(and|what about|how about|same|now|only|then|for)\b", q))
    metric = next((m for m, p in METRICS if re.search(p, q)), None)
    # Names from the file ("Laptop", "Hyderabad") become filters.
    filters, rest = [], q
    for dim in ("product", "category", "region", "salesperson", "customer"):
        if dim in df:
            values = sorted((str(v) for v in df[dim].dropna().unique()[:3000]), key=len, reverse=True)
            for v in values:
                if len(v) > 2 and v != "Unknown" and re.search(rf"(?<!\w){re.escape(v.lower())}s?(?!\w)", rest):
                    filters.append(Filter(field=dim, value=v))
                    rest = rest.replace(v.lower(), " ")
    group = next((g for g, p in GROUPS if re.search(rf"\b({p})\b", rest)), None)
    if metric in ("customers", "products") and not re.search(r"\b(by|per|each|which)\b", rest):
        group = None
    has_dates = "date" in df and df["date"].notna().any()
    periods = _periods(q, df["date"].max()) if has_dates else []
    if not (metric or group or filters or periods):
        return Query(intent="unsupported", reason="I didn't understand that question.")
    out = previous.model_copy(deep=True) if follow_up else Query()
    if metric:
        out.metric = metric
    if group:
        out.group_by = group
    if filters:
        fields = {f.field for f in filters}
        out.filters = [f for f in out.filters if f.field not in fields] + filters
        if out.group_by in fields and len(filters) == 1:
            out.group_by = None
        # Two names from one column: show them side by side.
        if len(filters) > 1 and len(fields) == 1 and not group:
            out.group_by = filters[0].field
    if re.search(LOW, q):
        out.ascending = True
    elif re.search(r"\b(top|highest|best|most)\b", q):
        out.ascending = False
    n = re.search(r"\b(?:top|bottom|best|worst|first|lowest|highest)\s+(\d{1,2}|" + "|".join(WORDS) + r")\b", q)
    if n:
        out.limit = max(1, min(50, int(WORDS.get(n[1], n[1]))))
    why = re.search(r"\b(why|cause[ds]?|reason|explain)\b", q)
    if why or re.search(r"\b(compare|versus|vs|change[ds]?|growth|grew|increase[ds]?|decrease[ds]?|declin\w+|drop\w*)\b", q):
        if has_dates and not (group and len(periods) < 2 and not why) and not (len(filters) > 1 and len(periods) < 2):
            out.intent, out.group_by = ("explain_change" if why else "compare"), None
    elif not follow_up or group:
        out.intent = "aggregate"
    if len(periods) >= 2 and out.intent != "aggregate":
        late, early = sorted(periods[:2], reverse=True)
        out.date_from, out.date_to, out.compare_from, out.compare_to = *late, *early
    elif periods:
        out.date_from, out.date_to = periods[0]
        out.compare_from = out.compare_to = None
        if out.intent != "aggregate" and (out.date_to - out.date_from).days > 300:
            y = out.date_from.year - 1
            out.compare_from, out.compare_to = _month(y, 1)[0], _month(y, 12)[1]
    return out
