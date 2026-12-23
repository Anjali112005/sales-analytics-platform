import pandas as pd
import pytest

from app.services.column_detection import detect_columns
from app.services.data_cleaning import clean, quality_report
from app.services.file_parser import FileError, check_type, to_frame
from app.services.values import detect_date_order, to_date, to_number

DATES, NAMES, NUMS = ["15-01-2026", "16-01-2026"], ["Laptop", "Mobile"], ["₹1,20,000", "500"]


@pytest.mark.parametrize("text,value", [
    ("₹1,20,000.50", 120000.5), ("(500)", -500), ("$1,234", 1234), ("Rs. 99", 99), ("12 pcs", 12), ("-45", -45),
    ("N/A", None), ("abc", None), ("12-34", None), (7, 7), ("", None)])
def test_to_number(text, value):
    assert to_number(text) == value


def test_dates():
    assert detect_date_order(["01-12-2026", "25-12-2026"]) == "dmy"
    assert detect_date_order(["01/12/2026", "12/25/2026"]) == "mdy"
    assert detect_date_order(["01-12-2026", "02-12-2026"]) == "ambiguous"
    assert to_date("01-12-2026", "dmy").month == 12
    assert to_date("01-12-2026", "mdy").month == 1
    assert to_date("31-02-2026") is None
    assert to_date("5 Dec 2026").day == 5
    assert to_date(46000).year == 2025


@pytest.mark.parametrize("header,field,values", [
    ("Order Date", "date", DATES), ("Transaction Date", "date", DATES), ("Bill Dt", "date", DATES),
    ("Sales Amount", "revenue", NUMS), ("Total Sales", "revenue", NUMS), ("Total Amt", "revenue", NUMS),
    ("Net Amount (INR)", "revenue", NUMS), ("Product Name", "product", NAMES), ("Item", "product", NAMES),
    ("Units Sold", "quantity", ["2", "3"]), ("Qty", "quantity", ["2", "3"]), ("Location", "region", ["Pune", "Delhi"]),
    ("City", "region", ["Pune", "Delhi"]), ("Invoice No", "order_id", ["A1", "A2"]), ("Rate", "unit_price", NUMS),
    ("Sales Person", "salesperson", ["Ravi", "Sneha"]), ("Net Profit", "profit", NUMS), ("CustomerName", "customer", ["A", "B"])])
def test_header_is_detected(header, field, values):
    assert detect_columns(pd.DataFrame({header: values}, dtype=object))[0] == {field: header}


def test_name_alone_is_not_enough():
    df = pd.DataFrame({"Date": ["hello", "world"], "Remarks": ["x", "y"]}, dtype=object)
    assert "date" not in detect_columns(df)[0]


def test_title_rows_are_skipped():
    df, header = to_frame([["ABC Traders"], [], ["Date", "Item", "Amount"], ["1-1-2026", "Pen", 5]], 100)
    assert header == 3 and list(df.columns) == ["Date", "Item", "Amount"] and len(df) == 1


def test_cleaning_fixes_and_never_invents():
    df = pd.DataFrame({"Item": ["Pen", "pen ", "PEN", "Pen", "Book", "Grand Total"], "Qty": [2, 1, 1, 2, 3, None],
                       "Rate": [10, 10, 10, 10, None, None], "Amt": ["20", "10", None, "20", None, "₹50"]}, dtype=object)
    m = {"product": "Item", "quantity": "Qty", "unit_price": "Rate", "revenue": "Amt"}
    assert {i["kind"] for i in quality_report(df, m)["issues"]} >= {"totals", "duplicates", "spelling", "missing"}
    out, _ = clean(df, m)
    # total gone, repeat gone, Book has no price so no revenue is made up
    assert out["product"].tolist() == ["Pen"] * 3
    assert out["revenue"].tolist() == [20, 10, 10]


def test_wrong_files_are_refused():
    for name, data in (("a.exe", b"MZ"), ("a.xlsx", b"hello"), ("a.xls", b"hello"), ("a.csv", b"a\x00b"), ("a.csv", b"")):
        with pytest.raises(FileError):
            check_type(name, data)
