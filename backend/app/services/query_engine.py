"""The Copilot's calculator.

A question becomes a small `Query` object (by Gemini, or by the rules in
question_rules.py). This file checks it and runs it with Pandas. The AI never writes
code and never supplies a number, so a wrong guess can give the wrong question,
but never an invented figure."""
from datetime import date
from typing import Literal

import pandas as pd
from pydantic import BaseModel, Field

from . import analytics_engine as engine
from .formatting import show

Metric = Literal["revenue", "profit", "profit_margin", "orders", "average_order_value", "quantity",
                 "customers", "products"]
Group = Literal["category", "product", "region", "salesperson", "customer", "month", "quarter", "year"]


class Filter(BaseModel):
    field: Literal["category", "product", "region", "salesperson", "customer"]
    value: str


class Query(BaseModel):
    """One question about the sales data."""
    intent: Literal["aggregate", "compare", "explain_change", "unsupported"] = "aggregate"
    metric: Metric = "revenue"
    group_by: Group | None = None
    filters: list[Filter] = Field(default_factory=list)
    date_from: date | None = Field(None, description="First day of the period asked about")
    date_to: date | None = Field(None, description="Last day of the period asked about")
    compare_from: date | None = Field(None, description="First day of the earlier period, for compare")
    compare_to: date | None = Field(None, description="Last day of the earlier period, for compare")
    ascending: bool = Field(False, description="True for lowest, worst, bottom")
    limit: int = Field(10, ge=1, le=50)
    reason: str = Field("", description="For unsupported: what is missing, in one short sentence")


KIND = {k: kind for k, _, kind in engine.KPIS}
LABEL = {"revenue": "revenue", "profit": "profit", "profit_margin": "profit margin", "orders": "orders",
         "average_order_value": "average order value", "quantity": "quantity sold", "customers": "customers",
         "products": "products"}
NEEDS = {"profit": "Profit (or Cost)", "profit_margin": "Profit (or Cost)", "quantity": "Quantity",
         "customers": "Customer", "products": "Product"}


def _answer(text, **extra) -> dict:
    return {"text": text, "table": None, "chart": None, "value": None, "how": None, "ok": True, **extra}


def _unavailable(text) -> dict:
    return {**_answer(text), "ok": False}


def period_text(a, b) -> str:
    a, b = pd.Timestamp(a), pd.Timestamp(b)
    if a.day == 1 and b == a + pd.offsets.MonthEnd(0):
        return a.strftime("%B %Y")
    if (a.month, a.day, b.month, b.day) == (1, 1, 12, 31) and a.year == b.year:
        return str(a.year)
    return f"{a.day} {a:%b %Y} – {b.day} {b:%b %Y}"


def _resolve(df, filters):
    """Matches typed names to real values: 'hyd' finds 'Hyderabad'."""
    out = {}
    for f in filters:
        if f.field not in df:
            return None, f"Your file has no {engine.DIMENSIONS[f.field]} column, so I can't filter by it."
        values = [str(v) for v in df[f.field].dropna().unique()]
        want = f.value.strip().casefold()
        hit = [v for v in values if v.casefold() == want] or [v for v in values if want and want in v.casefold()]
        if not hit:
            some = ", ".join(sorted(values)[:6])
            return None, f"I couldn't find \"{f.value}\" under {engine.DIMENSIONS[f.field]}. Your file has: {some}" + \
                         ("…" if len(values) > 6 else ".")
        out.setdefault(f.field, [])
        out[f.field] += [v for v in hit if v not in out[f.field]]
    return out, None


def _between(df, a, b):
    if not a and not b:
        return df
    keep = df["date"].notna()
    if a:
        keep &= df["date"] >= pd.Timestamp(a)
    if b:
        keep &= df["date"] < pd.Timestamp(b) + pd.Timedelta(days=1)
    return df[keep]


def run(df: pd.DataFrame, q: Query, currency: str = "INR") -> dict:
    if q.intent == "unsupported":
        return _unavailable((q.reason.strip() or "I can't answer that from this file.") +
                            " I can answer questions about sales, profit, orders, quantity, products, regions and dates.")
    if engine.metric(df, q.metric) is None:
        return _unavailable(f"Your file doesn't include {LABEL[q.metric]}. It needs a "
                            f"{NEEDS.get(q.metric, LABEL[q.metric])} column.")
    needs_dates = q.date_from or q.date_to or q.intent != "aggregate" or q.group_by in ("month", "quarter", "year")
    if needs_dates and ("date" not in df or df["date"].isna().all()):
        return _unavailable("Your file has no usable dates, so I can't answer questions about time.")
    if q.group_by in engine.DIMENSIONS and q.group_by not in df:
        return _unavailable(f"Your file has no {engine.DIMENSIONS[q.group_by]} column.")
    filters, problem = _resolve(df, q.filters)
    if problem:
        return _unavailable(problem)
    data = engine.apply_filters(df, filters)
    where = "".join(f" for {' and '.join(v)}" for v in filters.values())
    fmt = lambda v: show(v, KIND[q.metric], currency)

    if q.intent in ("compare", "explain_change"):
        return _compare(data, q, where, fmt, currency)

    part = _between(data, q.date_from, q.date_to)
    when = f" in {period_text(q.date_from or data['date'].min(), q.date_to or data['date'].max())}" \
        if q.date_from or q.date_to else ""
    if not len(part):
        return _unavailable(f"There are no sales{where}{when} in your file.")
    name = LABEL[q.metric]
    how = f"{name.capitalize()} from {len(part):,} rows" + (f", grouped by {q.group_by}" if q.group_by else "")
    if not q.group_by:
        v = engine.metric(part, q.metric)
        if q.metric in ("orders", "customers", "products"):
            return _answer(f"There are {fmt(v)} {name}{where}{when}.",
                value={"label": name.capitalize(), "text": fmt(v)}, how=how)
        return _answer(f"The total {name}{where}{when} is {fmt(v)}." if KIND[q.metric] != "percent"
                       and q.metric != "average_order_value" else f"The {name}{where}{when} is {fmt(v)}.",
                       value={"label": name.capitalize(), "text": fmt(v)}, how=how)
    if q.group_by in ("month", "quarter", "year"):
        code = {"month": "M", "quarter": "Q", "year": "Y"}[q.group_by]
        d = part.dropna(subset=["date"])
        rows = [{"name": p.strftime("%b %Y") if code == "M" else (f"Q{p.quarter} {p.year}" if code == "Q" else str(p.year)),
                 "value": engine.metric(g, q.metric)} for p, g in d.groupby(d["date"].dt.to_period(code))]
        rows = [r for r in rows if r["value"] is not None]
        if not rows:
            return _unavailable(f"There isn't enough data to work out {name} by {q.group_by}.")
        best = (min if q.ascending else max)(rows, key=lambda r: r["value"])
        word = "lowest" if q.ascending else "highest"
        text = f"{best['name']} had the {word} {name}{where}, with {fmt(best['value'])}."
        chart = "line" if code == "M" and len(rows) > 2 else "bar"
    else:
        rows = engine.breakdown(part, q.group_by, q.metric, q.limit, q.ascending)
        if not rows:
            return _unavailable(f"There isn't enough data to work out {name} by {q.group_by}.")
        top, word = rows[0], "lowest" if q.ascending else "highest"
        text = f"{top['name']} has the {word} {name}{where}{when}, with {fmt(top['value'])}"
        if q.metric in ("revenue", "profit", "quantity") and not q.ascending:
            total = engine.metric(part, q.metric)
            if total and total > 0:
                text += f" ({top['value'] / total * 100:.1f}% of the total)"
        text += "."
        chart = "bar"
    return _answer(text, how=how, value={"label": rows[0]["name"], "text": fmt(rows[0]["value"])} if q.limit == 1 else None,
                   chart={"type": chart, "rows": rows, "kind": KIND[q.metric]} if len(rows) > 1 else None,
                   table={"columns": [q.group_by.capitalize(), name.capitalize()],
                          "rows": [[r["name"], fmt(r["value"])] for r in rows]} if len(rows) > 1 else None)


def _compare(data, q, where, fmt, currency) -> dict:
    d = data.dropna(subset=["date"])
    if not len(d):
        return _unavailable(f"There are no dated sales{where} in your file.")
    if q.date_from and q.date_to:
        a, b = pd.Timestamp(q.date_from), pd.Timestamp(q.date_to)
    else:  # the latest month in the file
        a = d["date"].max().to_period("M").to_timestamp()
        b = a + pd.offsets.MonthEnd(0)
    if q.compare_from and q.compare_to:
        pa, pb = pd.Timestamp(q.compare_from), pd.Timestamp(q.compare_to)
    elif a.day == 1 and b == a + pd.offsets.MonthEnd(0):
        pa, pb = a - pd.DateOffset(months=1), a - pd.Timedelta(days=1)
    else:
        pa, pb = a - (b - a) - pd.Timedelta(days=1), a - pd.Timedelta(days=1)
    # If the file stops partway through the period, compare the same number of days in both.
    last, note = d["date"].max().normalize(), ""
    if a <= last < b - pd.Timedelta(days=4):
        same_days = min(pb, pa + (last - a))
        if len(_between(d, pa, same_days)):
            b, pb = last, same_days
            note = f" Your file stops on {last.day} {last:%b %Y}, so the same dates are compared."
        else:
            note = f" Note: your file stops on {last.day} {last:%b %Y}, so that period isn't complete."
    now, before = _between(d, a, b), _between(d, pa, pb)
    n1, n0 = period_text(a, b), period_text(pa, pb)
    for part, n in ((now, n1), (before, n0)):
        if not len(part):
            return _unavailable(f"There are no sales{where} in {n}, so I can't compare.")
    v1, v0 = engine.metric(now, q.metric), engine.metric(before, q.metric)
    name = LABEL[q.metric]
    if v1 is None or v0 is None:
        return _unavailable(f"There isn't enough data to compare {name}.")
    diff = v1 - v0
    if KIND[q.metric] == "percent":
        change = f"{abs(diff):.1f} points"
    else:
        change = f"{abs(diff) / v0 * 100:.1f}%" if v0 > 0 else fmt(abs(diff))
    moved = "went up" if diff > 0 else "went down" if diff < 0 else "stayed the same"
    text = f"{name.capitalize()}{where} {moved}" + (f" by {change}" if diff else "") + \
           f": {fmt(v0)} in {n0}, then {fmt(v1)} in {n1}." + note
    how = f"{name.capitalize()} from {len(before):,} rows ({n0}) and {len(now):,} rows ({n1})"
    table = {"columns": ["Period", name.capitalize()], "rows": [[n0, fmt(v0)], [n1, fmt(v1)]]}
    chart = {"type": "bar", "kind": KIND[q.metric], "rows": [{"name": n0, "value": v0}, {"name": n1, "value": v1}]}
    if q.intent == "explain_change" and diff and q.metric in ("revenue", "profit", "quantity"):
        moves = []
        for dim in ("category", "region", "product"):
            if dim in d and d[dim].nunique() > 1:
                delta = now.groupby(dim)[q.metric].sum().sub(before.groupby(dim)[q.metric].sum(), fill_value=0)
                delta = delta[delta < 0] if diff < 0 else delta[delta > 0]
                for k, v in delta.sort_values(key=abs, ascending=False).head(2).items():
                    moves.append([engine.DIMENSIONS[dim], str(k), ("+" if v > 0 else "-") + fmt(abs(v))])
        if moves:
            lead = moves[0]
            text += f" The biggest {'fall' if diff < 0 else 'rise'} by {lead[0].lower()} was {lead[1]} ({lead[2]})." \
                    " This shows where the change happened. The file can't prove why it happened."
            table = {"columns": ["Group", "Name", "Change"], "rows": moves}
    return _answer(text, how=how, table=table, chart=chart)
