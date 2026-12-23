"""Matches the user's column names to the fields the analytics engine understands.

Score = how well the NAME matches known words, checked against what the VALUES look
like. A column called "Date" that holds no dates is not accepted as a date."""
import hashlib
import re
from difflib import SequenceMatcher

import pandas as pd

from .values import detect_date_order, is_missing, to_date, to_number

FIELDS = {
    "date": ("Date", "date", ["date", "order date", "transaction date", "invoice date", "sale date", "sales date",
                              "bill date", "purchase date", "txn date", "voucher date", "order dt", "month", "day"]),
    "order_id": ("Order ID", "id", ["order id", "order no", "order number", "invoice no", "invoice number", "invoice id",
                                    "invoice", "bill no", "bill number", "transaction id", "txn id", "receipt no",
                                    "voucher no", "order"]),
    "product": ("Product", "text", ["product", "product name", "item", "item name", "product title", "sku name",
                                    "description", "particulars", "article", "model", "goods"]),
    "category": ("Category", "text", ["category", "product category", "item category", "segment", "product type", "type",
                                      "department", "product line", "item group", "group"]),
    "region": ("Region", "text", ["region", "location", "city", "state", "area", "zone", "territory", "branch", "store",
                                  "store location", "market", "country", "place", "outlet"]),
    "customer": ("Customer", "text", ["customer", "customer name", "client", "client name", "buyer", "buyer name",
                                      "customer id", "party name", "party", "account name", "cust name"]),
    "salesperson": ("Salesperson", "text", ["salesperson", "sales person", "sales rep", "sales representative",
                                            "salesman", "agent", "executive", "sales executive", "employee", "sold by",
                                            "handled by"]),
    "quantity": ("Quantity", "number", ["quantity", "qty", "units", "units sold", "quantity sold", "no of units",
                                        "qty sold", "pieces", "pcs", "order quantity", "count"]),
    "unit_price": ("Unit Price", "number", ["unit price", "price", "rate", "selling price", "price per unit", "mrp",
                                            "unit rate", "price each", "sale price"]),
    "revenue": ("Revenue", "number", ["revenue", "sales", "sales amount", "total sales", "amount", "total amount",
                                      "net sales", "total revenue", "sale amount", "total", "net amount", "sales value",
                                      "order value", "invoice amount", "bill amount", "turnover", "total price",
                                      "gross sales", "grand total"]),
    "unit_cost": ("Unit Cost", "number", ["unit cost", "cost price", "cost per unit", "purchase price", "buying price"]),
    "cost": ("Total Cost", "number", ["cost", "total cost", "cogs", "cost amount", "cost of goods sold", "expense"]),
    "profit": ("Profit", "number", ["profit", "total profit", "net profit", "gross profit", "profit amount", "margin amount"]),
}
AUTO_ACCEPT = 0.72


def normalise(name: str) -> str:
    name = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(name))
    name = re.sub(r"\(.*?\)|₹|\$|\b(inr|usd|rs)\b", " ", name, flags=re.I)
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def signature(columns) -> str:
    """The same headers in any order count as the same file format."""
    return hashlib.sha256("|".join(sorted(normalise(c) for c in columns)).encode()).hexdigest()


def profile_column(series: pd.Series) -> dict:
    """Works out the type from up to 500 filled values."""
    filled = [v for v in series if not is_missing(v)]
    sample = filled[:: max(1, len(filled) // 500)][:500]
    n = len(sample) or 1
    order = detect_date_order(sample)
    numbers = sum(to_number(v) is not None for v in sample) / n
    text_dates = sum(not isinstance(v, (int, float)) and to_date(v, order) is not None for v in sample) / n
    unique = len({str(v).strip().lower() for v in filled}) / (len(filled) or 1)
    n_unique = len({str(v).strip().lower() for v in filled})
    if not filled:
        kind = "Empty"
    elif text_dates >= 0.7:
        kind = "Date"
    elif {str(v).strip().lower() for v in sample} <= {"yes", "no", "true", "false", "y", "n"}:
        kind = "Yes/No"
    elif numbers >= 0.8:
        kind = "Number"
    elif unique > 0.9 and len(filled) > 20:
        kind = "Identifier"
    elif n_unique <= 50:
        kind = "Category"
    else:
        kind = "Text"
    return {"type": kind, "missing": int(len(series) - len(filled)), "unique": n_unique,
            "_numbers": numbers, "_dates": text_dates, "_unique": unique,
            "_serials": sum(isinstance(v, (int, float)) and to_date(v) is not None for v in sample) / n}


def _name_score(name: str, words: list[str]) -> float:
    n = normalise(name)
    if not n:
        return 0.0
    best = 0.0
    for i, w in enumerate(words):
        if n == w:
            return 1.0 - i * 0.002  # earlier words are stronger
        nt, wt = set(n.split()), set(w.split())
        if wt <= nt:
            s = 0.62 + 0.28 * len(wt) / len(nt)
        else:
            s = 0.86 * SequenceMatcher(None, n, w).ratio()
        best = max(best, s)
    return best


def _fits(kind: str, p: dict) -> float:
    if p["type"] == "Empty":
        return 0.0
    if kind == "date":
        return 1.0 if p["_dates"] >= 0.5 else (0.9 if p["_serials"] >= 0.8 else 0.0)
    if kind == "number":
        return 1.0 if p["_numbers"] >= 0.6 else 0.0
    if kind == "id":
        return 0.5 if p["type"] == "Date" else 1.0
    return 0.0 if p["type"] == "Date" else (0.55 if p["type"] == "Number" else 1.0)


def detect_columns(df: pd.DataFrame) -> tuple[dict, dict, list]:
    """Returns ({field: column}, {field: confidence}, column profiles)."""
    profiles = {c: profile_column(df[c]) for c in df.columns}
    scores = []
    for field, (_, kind, words) in FIELDS.items():
        for col in df.columns:
            s = _name_score(col, words) * _fits(kind, profiles[col])
            if s >= AUTO_ACCEPT:
                scores.append((s, field, col))
    mapping, confidence, used = {}, {}, set()
    for s, field, col in sorted(scores, key=lambda x: -x[0]):  # best match first
        if field not in mapping and col not in used:
            mapping[field], confidence[field] = col, round(s, 2)
            used.add(col)
    columns = [{"name": c, **{k: v for k, v in p.items() if not k.startswith("_")},
                "sample": [str(v)[:40] for v in df[c].dropna().head(3)]} for c, p in profiles.items()]
    return mapping, confidence, columns
