"""Every number in the app is calculated here with Pandas. The dashboard, the PDF, the
insights and the Copilot all use these same functions, so they always agree."""
import calendar

import numpy as np
import pandas as pd

DIMENSIONS = {"category": "Category", "product": "Product", "region": "Region",
              "salesperson": "Salesperson", "customer": "Customer"}
MONTHS = list(calendar.month_abbr)[1:]


def num(x, digits=2):
    if x is None or pd.isna(x) or np.isinf(x):
        return None
    return round(float(x), digits)


def apply_filters(df: pd.DataFrame, f: dict | None) -> pd.DataFrame:
    f = f or {}
    keep = pd.Series(True, index=df.index)
    if "date" in df:
        d = df["date"]
        if f.get("year"):
            keep &= d.dt.year == int(f["year"])
        if f.get("quarter"):
            keep &= d.dt.quarter == int(f["quarter"])
        if f.get("month"):
            keep &= d.dt.month == int(f["month"])
        if f.get("date_from"):
            keep &= d >= pd.Timestamp(f["date_from"])
        if f.get("date_to"):
            keep &= d < pd.Timestamp(f["date_to"]) + pd.Timedelta(days=1)
    for dim in DIMENSIONS:
        if f.get(dim) and dim in df:
            values = f[dim] if isinstance(f[dim], list) else [f[dim]]
            keep &= df[dim].isin(values)
    return df[keep]


def orders_count(df: pd.DataFrame) -> int:
    """Unique order IDs. Without that column, each row counts as one order."""
    return int(df["order_id"].nunique()) if "order_id" in df else len(df)


def metric(df: pd.DataFrame, name: str) -> float | None:
    if name == "orders":
        return orders_count(df)
    if name in ("customers", "products"):
        col = name[:-1]
        return int(df.loc[df[col] != "Unknown", col].nunique()) if col in df else None
    if name == "average_order_value":
        n = orders_count(df)
        return num(df["revenue"].sum() / n) if n else None
    if name == "profit_margin":
        if "profit" not in df:
            return None
        both = df.dropna(subset=["profit", "revenue"])  # compare like with like
        rev = both["revenue"].sum()
        return num(both["profit"].sum() / rev * 100) if rev else None
    if name not in df or df[name].isna().all():
        return None
    return num(df[name].sum())


def last_month_is_partial(df: pd.DataFrame) -> bool:
    """True when the latest month stops well before its end."""
    last = df["date"].max() if "date" in df else pd.NaT
    return pd.notna(last) and last.day < last.days_in_month - 4


def previous_filters(df: pd.DataFrame, f: dict) -> tuple[dict, str] | None:
    """The same filters, one period earlier. None if the data doesn't go back that far."""
    if "date" not in df or df["date"].isna().all():
        return None
    first = df["date"].min()
    rest = {k: v for k, v in f.items() if k in DIMENSIONS}
    if f.get("date_from") and f.get("date_to"):
        a, b = pd.Timestamp(f["date_from"]), pd.Timestamp(f["date_to"])
        days = (b - a).days + 1
        prev = {"date_from": a - pd.Timedelta(days=days), "date_to": a - pd.Timedelta(days=1)}
        return ({**rest, **prev}, "vs previous period") if prev["date_from"] >= first else None
    if f.get("year"):
        y = int(f["year"])
        prev = {**f, "year": y - 1}
        start_month = int(f.get("month") or (int(f["quarter"]) * 3 - 2 if f.get("quarter") else 1))
        if first > pd.Timestamp(y - 1, start_month, 1) + pd.Timedelta(days=15):
            return None
        last = df["date"].max()
        if last.year == y and last < pd.Timestamp(y, 12, 25):  # year still running: same months only
            prev["date_to"] = (last - pd.DateOffset(years=1)).normalize()
        return prev, "vs last year"
    return None


KPIS = [("revenue", "Total Revenue", "money"), ("profit", "Total Profit", "money"),
        ("profit_margin", "Profit Margin", "percent"), ("orders", "Total Orders", "count"),
        ("average_order_value", "Avg. Order Value", "money"), ("quantity", "Total Quantity", "count"),
        ("customers", "Total Customers", "count"), ("products", "Total Products", "count")]


def kpis(df: pd.DataFrame, f: dict) -> list[dict]:
    now = apply_filters(df, f)
    prev = previous_filters(df, f)
    before = apply_filters(df, prev[0]) if prev else None
    out = []
    for key, label, kind in KPIS:
        value = metric(now, key)
        if value is None:
            continue
        if key == "orders" and "order_id" not in df:
            label = "Sales Entries"
        item = {"key": key, "label": label, "kind": kind, "value": value, "change": None, "change_label": None}
        if before is not None and len(before):
            old = metric(before, key)
            if old is not None and kind == "percent":
                item.update(change=num(value - old, 1), change_unit="pts", change_label=prev[1])
            elif old and old > 0:
                item.update(change=num((value - old) / old * 100, 1), change_unit="%", change_label=prev[1])
        out.append(item)
    return out


def breakdown(df: pd.DataFrame, dim: str, name: str = "revenue", limit: int | None = None,
              ascending: bool = False) -> list[dict]:
    if dim not in df or not len(df):
        return []
    if name in ("revenue", "profit", "quantity"):
        if name not in df:
            return []
        s = df.groupby(dim, observed=True)[name].sum(min_count=1).dropna()
    else:
        s = pd.Series({k: metric(g, name) for k, g in df.groupby(dim, observed=True)}, dtype="float64").dropna()
    s = s.sort_values(ascending=ascending, kind="stable")
    return [{"name": str(k), "value": num(v)} for k, v in (s.head(limit) if limit else s).items()]


def monthly(df: pd.DataFrame) -> list[dict]:
    """One row per month. Months with no sales in between appear as zero."""
    if "date" not in df:
        return []
    d = df.dropna(subset=["date"])
    if not len(d):
        return []
    periods = d["date"].dt.to_period("M")
    groups = dict(list(d.groupby(periods)))
    many_years = periods.min().year != periods.max().year
    rows = []
    for p in pd.period_range(periods.min(), periods.max(), freq="M"):
        g = groups.get(p, d.iloc[0:0])
        rows.append({"period": str(p), "label": p.strftime("%b %Y" if many_years else "%b"),
                     "revenue": metric(g, "revenue") or 0,
                     "profit": (metric(g, "profit") or 0) if "profit" in d else None,
                     "margin": metric(g, "profit_margin"), "orders": orders_count(g),
                     "quantity": metric(g, "quantity") or 0 if "quantity" in d else None,
                     "aov": metric(g, "average_order_value")})
    return rows


def daily(df: pd.DataFrame) -> list[dict]:
    d = df.dropna(subset=["date"])
    cols = ["revenue"] + (["profit"] if "profit" in d else [])
    g = d.groupby(d["date"].dt.normalize())[cols].sum().asfreq("D", fill_value=0)
    return [{"period": str(k.date()), "label": k.strftime("%d %b"), "revenue": num(r["revenue"]),
             "profit": num(r["profit"]) if "profit" in cols else None} for k, r in g.iterrows()]


def quarterly(df: pd.DataFrame) -> list[dict]:
    if "date" not in df:
        return []
    d = df.dropna(subset=["date"])
    q = d["date"].dt.to_period("Q")
    many = len(d) and q.min().year != q.max().year
    return [{"label": f"Q{p.quarter} {p.year}" if many else f"Q{p.quarter}", "revenue": metric(g, "revenue") or 0,
             "profit": metric(g, "profit") if "profit" in d else None} for p, g in d.groupby(q)]


def heatmap(df: pd.DataFrame) -> dict | None:
    if not {"region", "category"} <= set(df) or not len(df):
        return None
    rows = [r["name"] for r in breakdown(df, "region", limit=8)]
    cols = [c["name"] for c in breakdown(df, "category", limit=7)]
    if len(rows) < 2 or len(cols) < 2:
        return None
    t = df.pivot_table(index="region", columns="category", values="revenue", aggfunc="sum", fill_value=0)
    t = t.reindex(index=rows, columns=cols, fill_value=0)
    return {"rows": rows, "columns": cols, "values": [[num(v) for v in r] for r in t.to_numpy()]}


def filter_options(df: pd.DataFrame) -> dict:
    out = {}
    if "date" in df and df["date"].notna().any():
        d = df["date"].dropna()
        out["year"] = sorted((int(y) for y in d.dt.year.unique()), reverse=True)
        out["quarter"] = sorted(int(q) for q in d.dt.quarter.unique())
        out["month"] = sorted(int(m) for m in d.dt.month.unique())
        out["min_date"], out["max_date"] = str(d.min().date()), str(d.max().date())
    for dim in ("region", "category", "product", "salesperson"):
        if dim in df:
            out[dim] = sorted(df[dim].dropna().unique().tolist(), key=str.casefold)[:500]
    return out


def dashboard(df: pd.DataFrame, f: dict | None = None) -> dict:
    f = {k: v for k, v in (f or {}).items() if v not in (None, "", [])}
    now = apply_filters(df, f)
    if not len(now):
        return {"empty": True, "filters": f, "rows": 0}
    months = monthly(now)
    trend, unit = months, "month"
    if months and len(months) <= 2:
        trend, unit = daily(now), "day"
    cats = breakdown(now, "category")
    # Share of a whole only makes sense when every part is positive.
    cats = [c for c in cats if c["value"] > 0]
    if len(cats) > 6:
        cats = cats[:5] + [{"name": "Others", "value": num(sum(c["value"] for c in cats[5:])), "other": True}]
    return {
        "empty": False, "filters": f, "rows": len(now), "kpis": kpis(df, f), "trend": trend, "trend_unit": unit,
        "categories": cats, "regions": breakdown(now, "region", limit=8),
        "products": breakdown(now, "product", limit=5),
        "salespeople": breakdown(now, "salesperson", limit=5),
        "quarters": quarterly(now), "monthly": months, "heatmap": heatmap(now),
    }
