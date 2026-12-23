"""Quality checks and cleaning. Nothing is guessed: a missing amount is only filled
when it can be calculated from other columns, never with an average."""
import re

import numpy as np
import pandas as pd

from .column_detection import FIELDS
from .values import detect_date_order, is_missing, to_date, to_number

TEXT = [f for f, v in FIELDS.items() if v[1] == "text"]
NUMBERS = [f for f, v in FIELDS.items() if v[1] == "number"]
DEFAULTS = {"drop_duplicates": True, "drop_totals": True, "standardise_text": True,
            "fill_unknown": True, "drop_no_revenue": True}


def detect_currency(df: pd.DataFrame, mapping: dict) -> str:
    text = " ".join(df.columns)
    for f in NUMBERS:
        if f in mapping:
            text += " " + " ".join(str(v) for v in df[mapping[f]].head(50))
    if re.search(r"\$|\bUSD\b", text):
        return "USD"
    return "INR"


def _total_rows(df: pd.DataFrame, mapping: dict) -> pd.Series:
    """'Grand Total' lines would otherwise double the revenue."""
    is_label = lambda v: isinstance(v, str) and bool(re.match(r"(?i)^\s*(grand|sub|net)?[\s-]*totals?\s*:?\s*$", v))
    label = df.map(is_label).any(axis=1)
    keys = [mapping[f] for f in ("date", "order_id", "product") if f in mapping]
    if not keys:
        return label
    # A real sale has most of its key cells filled; a total line does not.
    return label & (df[keys].map(lambda v: is_missing(v) or is_label(v)).sum(axis=1) >= max(1, len(keys) - 1))


def _case_groups(s: pd.Series) -> dict:
    """{'laptop ': 'Laptop'}: each spelling mapped to the most common one."""
    counts = s.dropna().astype(str).value_counts()
    groups: dict[str, list] = {}
    for value in counts.index:
        groups.setdefault(re.sub(r"\s+", " ", value).strip().casefold(), []).append(value)
    out = {}
    for variants in groups.values():
        best = re.sub(r"\s+", " ", variants[0]).strip()
        out.update({v: best for v in variants if v != best})
    return out


def _numbers(df, mapping, field):
    return pd.Series([to_number(v) for v in df[mapping[field]]], index=df.index, dtype="float64")


def quality_report(df: pd.DataFrame, mapping: dict, date_order: str | None = None) -> dict:
    issues = []

    def add(kind, level, text, count, column=None):
        if count:
            issues.append({"kind": kind, "level": level, "text": text, "count": int(count), "column": column})

    totals = _total_rows(df, mapping)
    add("totals", "warning", "Total or subtotal rows mixed in with the sales", totals.sum())
    rows = df[~totals]
    add("duplicates", "warning", "Rows that exactly repeat another row", rows.astype(str).duplicated().sum())
    detected = None
    if "date" in mapping:
        col = rows[mapping["date"]]
        detected = detect_date_order(col)
        order = date_order or ("mdy" if detected == "mdy" else "dmy")
        bad = sum(not is_missing(v) and to_date(v, order) is None for v in col)
        add("bad_dates", "error", "Dates that can't be read", bad, mapping["date"])
        if detected == "ambiguous":
            issues.append({"kind": "date_order", "level": "warning", "count": 1, "column": mapping["date"],
                           "text": "Dates like 01-12 could be day-first or month-first. Check the setting below"})
    for f in NUMBERS:
        if f in mapping:
            col = rows[mapping[f]]
            nums = _numbers(rows, mapping, f)
            add("bad_numbers", "error", "Values that aren't numbers",
                (nums.isna() & ~col.map(is_missing)).sum(), mapping[f])
            ok = nums.dropna()
            if len(ok) >= 20:
                q1, q3 = ok.quantile([0.25, 0.75])
                spread = 3 * (q3 - q1)
                if spread > 0:
                    add("outliers", "info", "Unusually high or low values (kept, only flagged)",
                        ((ok < q1 - spread) | (ok > q3 + spread)).sum(), mapping[f])
    for f in TEXT:
        if f in mapping:
            col = rows[mapping[f]].map(lambda v: None if is_missing(v) else str(v))
            add("spelling", "warning", "Same value typed in different ways, like 'laptop' and 'Laptop'",
                len(_case_groups(col)), mapping[f])
    for f, c in mapping.items():
        add("missing", "info", "Empty cells", rows[c].map(is_missing).sum(), c)
    empty = [c for c in df.columns if df[c].map(is_missing).all()]
    add("empty_columns", "info", "Columns with no data: " + ", ".join(empty[:5]), len(empty))
    cells = max(1, len(rows) * max(1, len(mapping)))
    bad_cells = sum(i["count"] for i in issues if i["kind"] in ("missing", "bad_dates", "bad_numbers"))
    bad_rows = sum(i["count"] for i in issues if i["kind"] in ("duplicates", "totals"))
    score = 100 * (1 - min(1, bad_cells / cells)) * (1 - min(1, bad_rows / max(1, len(df))))
    return {"score": round(score), "issues": issues, "rows": len(df), "columns": len(df.columns),
            "date_order": detected}


def can_analyse(mapping: dict) -> bool:
    return "revenue" in mapping or {"quantity", "unit_price"} <= mapping.keys()


def clean(df: pd.DataFrame, mapping: dict, options: dict | None = None,
          date_order: str = "dmy") -> tuple[pd.DataFrame, list[dict]]:
    """Returns a table with standard column names, and a log of every change."""
    opt = {**DEFAULTS, **(options or {})}
    log = []

    def note(text, count):
        if count:
            log.append({"text": text, "count": int(count)})

    if opt["drop_totals"]:
        t = _total_rows(df, mapping)
        note("Total rows removed", t.sum())
        df = df[~t]
    if opt["drop_duplicates"]:
        d = df.astype(str).duplicated()
        note("Repeated rows removed", d.sum())
        df = df[~d]
    out = pd.DataFrame(index=df.index)
    if "date" in mapping:
        out["date"] = pd.to_datetime(pd.Series([to_date(v, date_order) for v in df[mapping["date"]]],
                                               index=df.index, dtype="object"))
        note("Rows without a usable date (kept, but left out of time charts)", out["date"].isna().sum())
    if "order_id" in mapping:
        out["order_id"] = [None if is_missing(v) else (str(int(v)) if isinstance(v, float) and v.is_integer()
                                                       else str(v)) for v in df[mapping["order_id"]]]
    for f in TEXT:
        if f in mapping:
            s = pd.Series([None if is_missing(v) else str(v) for v in df[mapping[f]]], index=df.index, dtype="object")
            if opt["standardise_text"]:
                fixes = _case_groups(s)
                note(f"{FIELDS[f][0]} spellings made the same", s.isin(list(fixes)).sum())
                s = s.map(lambda v: fixes.get(v, v))
            if opt["fill_unknown"]:
                note(f"Empty {FIELDS[f][0]} cells set to 'Unknown'", s.isna().sum())
                s = s.where(s.notna(), "Unknown")
            out[f] = s
    for f in NUMBERS:
        if f in mapping:
            out[f] = _numbers(df, mapping, f)
    # Calculate what is missing from what is there.
    if {"quantity", "unit_price"} <= set(out):
        calc = out["quantity"] * out["unit_price"]
        if "revenue" not in out:
            out["revenue"] = calc
            note("Revenue calculated as Quantity × Unit Price", calc.notna().sum())
        else:
            gap = out["revenue"].isna() & calc.notna()
            out["revenue"] = out["revenue"].fillna(calc)
            note("Missing revenue calculated from Quantity × Unit Price", gap.sum())
    if "cost" not in out and {"quantity", "unit_cost"} <= set(out):
        out["cost"] = out["quantity"] * out["unit_cost"]
    if "cost" in out:
        calc = out["revenue"] - out["cost"]
        if "profit" not in out:
            out["profit"] = calc
            note("Profit calculated as Revenue − Cost", calc.notna().sum())
        else:
            gap = out["profit"].isna() & calc.notna()
            out["profit"] = out["profit"].fillna(calc)
            note("Missing profit calculated from Revenue − Cost", gap.sum())
    if opt["drop_no_revenue"]:
        gone = out["revenue"].isna()
        note("Rows without a revenue amount removed", gone.sum())
        out = out[~gone]
    return out.replace({np.inf: np.nan, -np.inf: np.nan}).reset_index(drop=True), log
