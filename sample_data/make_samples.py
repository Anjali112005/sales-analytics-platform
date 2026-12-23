"""Creates the sample files, with invented data. Run: python sample_data/make_samples.py"""
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

from openpyxl import Workbook

random.seed(7)
HERE = Path(__file__).parent
PRODUCTS = {"Laptop": ("Electronics", 52000, .16), "Mobile Phone": ("Electronics", 18500, .14),
            "Headphones": ("Electronics", 2400, .32), "Office Chair": ("Furniture", 7800, .28),
            "Study Table": ("Furniture", 9500, .25), "Bookshelf": ("Furniture", 5600, .22),
            "Cotton Shirt": ("Clothing", 1200, .42), "Jeans": ("Clothing", 1900, .38),
            "Running Shoes": ("Clothing", 3200, .35), "Printer Paper": ("Office Supplies", 320, .12),
            "Desk Lamp": ("Office Supplies", 1450, .30), "Notebook Set": ("Stationery", 480, .40)}
REGIONS = ["Hyderabad", "Bengaluru", "Chennai", "Vijayawada", "Pune"]
PEOPLE = ["Ravi Teja", "Sneha Rao", "Arjun Nair", "Meena Iyer"]
CUSTOMERS = [f"Customer {i:03d}" for i in range(1, 241)]
SEASON = [.8, .85, 1, .95, 1, 1.05, .8, 1.05, 1.15, 1.6, 1.35, 1.1]


def sales(n, start, end):
    days, rows = (end - start).days, []
    while len(rows) < n:
        d = start + timedelta(days=random.randint(0, days))
        if random.random() > SEASON[d.month - 1] / 1.6 * (1 if d.year == end.year else .82):
            continue
        p = random.choices(list(PRODUCTS), weights=[5, 9, 12, 6, 4, 4, 14, 10, 9, 12, 7, 8])[0]
        cat, price, margin = PRODUCTS[p]
        qty = random.choice([1, 1, 1, 2, 2, 3]) if price > 5000 else random.randint(1, 8)
        price = round(price * random.uniform(.93, 1.07), -1)
        rev = qty * price
        rows.append([d, p, cat, random.choices(REGIONS, [30, 27, 19, 13, 11])[0], random.choice(CUSTOMERS),
                     random.choice(PEOPLE), qty, price, rev, round(rev * (margin + random.uniform(-.05, .05)))])
    return sorted(rows, key=lambda r: r[0])


def indian(n):
    s = str(int(n))
    if len(s) <= 3:
        return s
    head, tail, parts = s[:-3], s[-3:], []
    while head:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ",".join(parts + [tail])


# 1. Clean two-year workbook
wb = Workbook()
ws = wb.active
ws.title = "Sales"
ws.append(["Order Date", "Order ID", "Product Name", "Category", "Region", "Customer Name", "Sales Person", "Quantity", "Unit Price", "Sales Amount", "Profit"])
for i, r in enumerate(sales(2400, datetime(2025, 1, 1), datetime(2026, 12, 20)), 1001):
    ws.append([r[0], f"ORD-{i}", *r[1:]])
    ws.cell(ws.max_row, 1).number_format = "dd-mm-yyyy"
wb.create_sheet("Notes").append(["Invented sample data", "for testing"])
wb.save(HERE / "1_clean_retail_sales.xlsx")

# 2. Messy workbook: title rows, ₹ text, spelling variants, repeats, gaps, a total line
wb = Workbook()
ws = wb.active
ws.title = "Dec Register"
ws.append(["SRI BALAJI TRADERS (sample)"])
ws.merge_cells("A1:H1")
ws.append(["Sales register, Apr to Dec 2026"])
ws.append([])
ws.append(["Bill No", "Bill Dt", "Item", "Item Group", "City", "Qty Sold", "Rate (₹)", "Total Amt"])
total, rows = 0, []
for i, r in enumerate(sales(420, datetime(2026, 4, 1), datetime(2026, 12, 20)), 1):
    name, city = r[1], r[3]
    if random.random() < .12:
        name = random.choice([name.upper(), name.lower(), name + " "])
    if random.random() < .08:
        city = random.choice([city.upper(), city.lower(), ""])
    amt = "" if random.random() < .03 else f"₹{indian(r[8])}"
    day = random.choice([r[0].strftime("%d-%m-%Y"), r[0].strftime("%d/%m/%Y"), r[0].strftime("%d %b %Y")])
    rows.append([f"B{i:04d}", "not known" if random.random() < .01 else day, name, r[2], city, f"{r[6]} pcs" if random.random() < .1 else r[6], r[7], amt])
    total += r[8]
rows += random.sample(rows, 9)
for r in rows:
    ws.append(r)
ws.append(["Grand Total", "", "", "", "", "", "", f"₹{indian(total)}"])
wb.save(HERE / "2_messy_register.xlsx")

# 3. Small CSV with month-first dates, dollars, and no order ID, category or profit
with open(HERE / "3_us_store.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Transaction Date", "Item", "Units", "Total Sales ($)", "Store Location"])
    for r in sales(300, datetime(2026, 7, 1), datetime(2026, 12, 15)):
        w.writerow([r[0].strftime("%m/%d/%Y"), r[1], r[6], f"${r[8] / 80:,.2f}", random.choice(["Austin", "Boston", "Denver"])])
print("Created 3 files in", HERE)
