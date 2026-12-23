import pandas as pd
import pytest

from app.services import ai_service, analytics_engine as engine
from app.services.formatting import money, short
from app.services.query_engine import Filter, Query, run
from app.services.question_rules import parse


@pytest.fixture
def df():
    rows = [("2025-11-10", "A1", "Laptop", "Electronics", "Pune", 1, 1000, 100), ("2025-12-10", "A2", "Pen", "Office", "Delhi", 5, 500, 50),
            ("2026-11-05", "A3", "Laptop", "Electronics", "Pune", 2, 2000, 300), ("2026-11-06", "A3", "Pen", "Office", "Pune", 10, 1000, 200),
            ("2026-12-01", "A4", "Laptop", "Electronics", "Delhi", 1, 1000, 100), ("2026-12-02", "A5", "Pen", "Office", "Delhi", 10, 1000, 250)]
    d = pd.DataFrame(rows, columns=["date", "order_id", "product", "category", "region", "quantity", "revenue", "profit"])
    d["date"] = pd.to_datetime(d["date"])
    return d


def test_kpis(df):
    k = {i["key"]: i["value"] for i in engine.kpis(df, {})}
    assert (k["revenue"], k["profit"], k["orders"], k["quantity"]) == (6500, 1000, 5, 29)
    assert k["average_order_value"] == 1300 and k["profit_margin"] == 15.38
    assert "customers" not in k  # no such column, so no card


def test_growth_needs_enough_history(df):
    assert engine.kpis(df, {"year": 2026})[0]["change"] is None  # 2025 starts in November
    k = engine.kpis(df, {"year": 2026, "month": 11})[0]
    assert k["change"] == 200.0 and k["change_label"] == "vs last year"


def test_filters_apply_everywhere(df):
    d = engine.dashboard(df, {"region": ["Pune"]})
    assert d["kpis"][0]["value"] == 4000 == sum(c["value"] for c in d["categories"]) == sum(m["revenue"] for m in d["monthly"])
    assert engine.dashboard(df, {"region": ["Nowhere"]})["empty"]


@pytest.mark.parametrize("question,expect", [
    ("Which product generated the highest revenue?", "Laptop has the highest revenue, with ₹4,000"),
    ("What is the total profit?", "total profit is ₹1,000"),
    ("Which region performed best?", "Pune has the highest revenue"),
    ("Compare this month and last month", "went down by 33.3%: ₹3,000 in November 2026, then ₹2,000 in December 2026"),
    ("What caused the revenue decline?", "The biggest fall by category was Electronics (-₹1,000)"),
    ("lowest selling product", "Pen has the lowest revenue"),
    ("profit margin of laptop", "profit margin for Laptop is 12.5%"),
    ("revenue in Delhi in December 2026", "for Delhi in December 2026 is ₹2,000"),
    ("how many units of pen were sold", "quantity sold for Pen is 25"),
    ("best month", "Nov 2026 had the highest revenue"),
    ("compare 2025 and 2026", "went up by 400.0%: ₹1,000 in 1 Jan 2025 – 2 Dec 2025"),
    ("compare revenue of pune and delhi", "Pune has the highest revenue")])
def test_copilot(df, question, expect):
    a = run(df, parse(question, df))
    assert a["ok"] and expect in a["text"], a["text"]


def test_top_five(df):
    q = parse("Show the top five products", df)
    assert q.limit == 5 and q.group_by == "product" and len(run(df, q)["table"]["rows"]) == 2


def test_follow_up_keeps_the_last_question(df):
    first = parse("which product has the highest profit in Pune", df)
    q = parse("and in Delhi?", df, first)
    assert (q.metric, q.group_by, q.filters[0].value) == ("profit", "product", "Delhi")


def test_copilot_says_when_it_cannot_answer(df):
    assert not run(df, parse("what is the weather today", df))["ok"]
    a = run(df, Query(metric="customers"))
    assert not a["ok"] and "Customer" in a["text"]
    a = run(df, Query(filters=[Filter(field="region", value="Mars")]))
    assert not a["ok"] and "Pune" in a["text"]


def test_invented_numbers_are_dropped():
    facts = [{"text": "Revenue is ₹4,82,000, up 18.0%."}]
    keep = "Revenue reached ₹4,82,000, a rise of 18%."
    assert ai_service.only_true_numbers([keep, "Expect 25% growth.", "Restock early."], facts) == [keep, "Restock early."]


def test_gemini_is_only_used_for_words(df, monkeypatch):
    seen = {}

    def fake(prompt, schema):
        seen["prompt"] = prompt
        return schema(summary="Total revenue is ₹6,500 from 5 orders.", insights=["Laptop leads.", "Sales will hit 99999."], suggestions=[])
    monkeypatch.setattr(ai_service, "ask_gemini", fake)
    r = ai_service.insights(df, {}, "INR")
    assert r["source"] == "gemini" and r["insights"] == ["Laptop leads."]
    assert "A3" not in seen["prompt"]  # no order rows are sent


def test_money():
    assert money(1234567) == "₹12,34,567" and money(-5000) == "-₹5,000" and money(1234567, "USD") == "$1,234,567"
    assert short(120000) == "₹1.2L" and short(25000000) == "₹2.5Cr" and short(100) == "₹100"


def test_unfinished_month_is_compared_fairly(df):
    extra = df.iloc[[2]].assign(date=pd.Timestamp("2026-11-01"), revenue=1500.0)
    a = run(pd.concat([df, extra]), parse("compare this month and last month", df))
    # 1-2 December against 1-2 November, not against the whole of November
    assert "1,500 in 1 Nov 2026 – 2 Nov 2026, then \u20b92,000 in 1 Dec 2026 – 2 Dec 2026" in a["text"]
