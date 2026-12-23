"""Builds the PDF report. Charts are drawn with Matplotlib, so the server doesn't need Chrome."""
import io
import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, MaxNLocator
from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, Image, KeepTogether, PageTemplate, Paragraph, Spacer, Table,
                                TableStyle)

from .formatting import money, short, show

THEMES = {t["id"]: t for t in json.loads((Path(__file__).parent.parent / "themes.json").read_text(encoding="utf-8"))}
# DejaVu ships with Matplotlib and has the ₹ sign, which the built-in PDF fonts lack.
_fonts = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
pdfmetrics.registerFont(TTFont("Body", str(_fonts / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("Bold", str(_fonts / "DejaVuSans-Bold.ttf")))
IST = timezone(timedelta(hours=5, minutes=30))
WIDTH = A4[0] - 32 * mm
_plot_lock = threading.Lock()  # Matplotlib isn't thread-safe
OTHER = "#9aa5b1"


def _chart(w_mm, h_mm, draw) -> Image:
    with _plot_lock:
        fig, ax = plt.subplots(figsize=(w_mm / 25.4, h_mm / 25.4), dpi=200)
        try:
            plt.rcParams["font.family"] = "DejaVu Sans"
            for side in ("top", "right", "left"):
                ax.spines[side].set_visible(False)
            ax.spines["bottom"].set_color("#c9d1d9")
            ax.tick_params(length=0, labelsize=6.5, colors="#4d5966")
            draw(ax)
            buf = io.BytesIO()
            fig.savefig(buf, format="png", bbox_inches="tight", pad_inches=0.04, facecolor="white")
        finally:
            plt.close(fig)
    buf.seek(0)
    img = Image(buf)
    scale = min(w_mm * mm / img.imageWidth, h_mm * mm / img.imageHeight)
    img.drawWidth, img.drawHeight = img.imageWidth * scale, img.imageHeight * scale
    return img


def _cut(s, n=24):
    # '$' starts maths mode in Matplotlib, so it is escaped.
    return (s if len(s) <= n else s[: n - 1] + "…").replace("$", r"\$")


def _money_axis(currency):
    return FuncFormatter(lambda v, _: short(v, currency).replace("$", r"\$"))


def _trend(rows, colors, currency):
    def draw(ax):
        x = range(len(rows))
        ax.plot(x, [r["revenue"] for r in rows], color=colors[0], lw=1.6, marker="o" if len(rows) <= 24 else None, ms=3, label="Revenue")
        if rows[0]["profit"] is not None:
            ax.plot(x, [r["profit"] or 0 for r in rows], color=colors[1], lw=1.6, marker="o" if len(rows) <= 24 else None, ms=3, label="Profit")
            ax.legend(frameon=False, fontsize=6.5, loc="upper left", bbox_to_anchor=(0, 1.16), ncol=2)
        step = max(1, len(rows) // 12)
        ax.set_xticks(list(x)[::step], [r["label"] for r in rows][::step])
        ax.set_ylim(bottom=min(0, *(r["profit"] or 0 for r in rows), *(r["revenue"] for r in rows)))
        ax.yaxis.set_major_locator(MaxNLocator(5))
        ax.yaxis.set_major_formatter(_money_axis(currency))
        ax.grid(axis="y", color="#e6eaee", lw=0.6)
    return draw


def _bars(rows, color, currency):
    def draw(ax):
        r = rows[::-1]
        ax.barh([_cut(i["name"]) for i in r], [i["value"] for i in r], color=color, height=0.58)
        top = max(abs(i["value"]) for i in r) or 1
        for n, i in enumerate(r):
            ax.text(max(i["value"], 0) + top * 0.02, n, short(i["value"], currency).replace("$", r"\$"), va="center", fontsize=6.5, color="#2b333b")
        ax.set_xlim(min(0, *(i["value"] for i in r)), top * 1.2)
        ax.set_xticks([])
        ax.spines["bottom"].set_visible(False)
    return draw


def _donut(rows, colors):
    def draw(ax):
        total = sum(r["value"] for r in rows)
        fills = [OTHER if r.get("other") else colors[i % len(colors)] if i < len(colors) else OTHER for i, r in enumerate(rows)]
        wedges, _ = ax.pie([r["value"] for r in rows], colors=fills, startangle=90, counterclock=False,
                           wedgeprops={"width": 0.42, "edgecolor": "white", "linewidth": 1.2})
        ax.legend(wedges, [f"{_cut(r['name'], 18)}  {r['value'] / total * 100:.1f}%" for r in rows], frameon=False,
                  fontsize=6.5, loc="center left", bbox_to_anchor=(1.0, 0.5))
    return draw


def build_pdf(title: str, dataset_name: str, data: dict, insights: dict, theme_id: str, currency: str) -> bytes:
    theme = THEMES.get(theme_id, THEMES["executive-green"])
    v, colors = theme["vars"], theme["palette"]
    # The page is white for printing, so a light header colour or a dark theme needs a darker band.
    band = HexColor(v["primary"] if theme["filters"] == "top" and v["bg"].startswith("#f") else v["header"])
    accent = HexColor("#1d5fb8" if theme.get("dark") else v["primary"])
    ink, muted, line = HexColor("#1b242c"), HexColor("#55616d"), HexColor("#dfe4e9")
    body = ParagraphStyle("b", fontName="Body", fontSize=8.5, leading=12.5, textColor=ink)
    small = ParagraphStyle("s", parent=body, fontSize=7, leading=9.5, textColor=muted)
    h2 = ParagraphStyle("h", parent=body, fontName="Bold", fontSize=11, leading=15, spaceBefore=8, spaceAfter=4)
    h3 = ParagraphStyle("h3", parent=body, fontName="Bold", fontSize=8.5, leading=12, spaceAfter=2)
    p = lambda t, s=body: Paragraph(escape(str(t)), s)
    made = datetime.now(IST).strftime("%d %b %Y, %I:%M %p")

    def page(c, doc):
        w, h = A4
        c.saveState()
        if doc.page == 1:
            c.setFillColor(band)
            c.rect(0, h - 34 * mm, w, 34 * mm, stroke=0, fill=1)
            c.setFillColor(white)
            size = 18
            while pdfmetrics.stringWidth(title, "Bold", size) > WIDTH and size > 9:
                size -= 1
            c.setFont("Bold", size)
            c.drawString(16 * mm, h - 17 * mm, title)
            c.setFont("Body", 8.5)
            c.drawString(16 * mm, h - 25 * mm, f"{dataset_name[:60]}   |   {made} IST")
        c.setFillColor(muted)
        c.setFont("Body", 7)
        c.drawString(16 * mm, 9 * mm, "AI-Powered Sales Analytics and Business Intelligence Platform")
        c.drawRightString(w - 16 * mm, 9 * mm, f"Page {doc.page}")
        c.restoreState()

    names = {"year": "Year", "quarter": "Quarter", "month": "Month", "region": "Region", "category": "Category",
             "product": "Product", "salesperson": "Salesperson", "date_from": "From", "date_to": "To"}
    applied = ", ".join(f"{names[k]}: {', '.join(x) if isinstance(x, list) else x}" for k, x in data["filters"].items() if k in names)
    story = [Spacer(1, 22 * mm), p(f"Filters: {applied or 'none (all data)'}.  Rows used: {data['rows']:,}.", small), Spacer(1, 3 * mm)]

    # KPI cards, four in a row
    num = ParagraphStyle("n", parent=body, fontName="Bold", fontSize=12, leading=16, alignment=TA_CENTER)
    lab = ParagraphStyle("l", parent=small, alignment=TA_CENTER)
    cards = []
    for k in data["kpis"]:
        change = "" if k["change"] is None else f"{'+' if k['change'] > 0 else ''}{k['change']}{'%' if k['change_unit'] == '%' else ' pts'} {k['change_label']}"
        cards.append([p(k["label"], lab), p(show(k["value"], k["kind"], currency), num), p(change or " ", lab)])
    n = 5 if len(cards) == 5 else 4
    rows = [cards[i:i + n] for i in range(0, len(cards), n)]
    rows[-1] += [""] * (n - len(rows[-1]))
    t = Table(rows, colWidths=[WIDTH / n] * n)
    t.setStyle(TableStyle([("BOX", (c, r), (c, r), 0.7, line) for r in range(len(rows)) for c in range(n) if rows[r][c]] +
                          [("LINEABOVE", (c, r), (c, r), 2, accent) for r in range(len(rows)) for c in range(n) if rows[r][c]] +
                          [("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story += [t, p("Key insights", h2), p(insights["summary"]), Spacer(1, 1.5 * mm)]
    points = insights["insights"] or [f["text"] for f in insights["facts"][2:8]]
    story += [Paragraph(escape(x), body, bulletText="•") for x in points]
    if insights["suggestions"]:
        story += [Spacer(1, 1.5 * mm), p("Suggested next steps", h3)]
        story += [Paragraph(escape(x), body, bulletText="•") for x in insights["suggestions"]]

    if data["trend"]:
        has_profit = data["trend"][0]["profit"] is not None
        story.append(KeepTogether([p(f"Revenue{' and profit' if has_profit else ''} by {data['trend_unit']}", h2),
                                   _chart(178, 58, _trend(data["trend"], colors, currency))]))
    blocks = []
    if len(data["categories"]) > 1:
        blocks.append([p("Revenue by category", h3), _chart(84, 46, _donut(data["categories"], colors))])
    for key, name in (("regions", "Revenue by region"), ("products", "Top products by revenue"), ("salespeople", "Top salespeople by revenue")):
        if len(data[key]) > (key != "products"):
            blocks.append([p(name, h3), _chart(84, 46, _bars(data[key], colors[0], currency))])
    if blocks:
        pairs = [blocks[i:i + 2] for i in range(0, len(blocks), 2)]
        for n, pair in enumerate(pairs):
            row = Table([pair + [""] * (2 - len(pair))], colWidths=[WIDTH / 2] * 2)
            row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
            story.append(KeepTogether(([p("Where the revenue comes from", h2)] if n == 0 else []) + [row]))

    months = data["monthly"]
    if months:
        right = ParagraphStyle("r", parent=body, fontSize=7.5, leading=10, alignment=TA_RIGHT)
        left = ParagraphStyle("lft", parent=right, alignment=0)
        cols = [("Month", "label", None), ("Revenue", "revenue", "money")]
        cols += [("Profit", "profit", "money"), ("Margin", "margin", "percent")] if months[0]["profit"] is not None else []
        cols += [("Orders", "orders", "count")]
        cols += [("Quantity", "quantity", "count")] if months[0]["quantity"] is not None else []
        cols += [("Avg. order", "aov", "money")]
        head = ParagraphStyle("hd", parent=right, fontName="Bold", textColor=white)
        headl = ParagraphStyle("hdl", parent=head, alignment=0)
        table = [[p(c[0], headl if i == 0 else head) for i, c in enumerate(cols)]]
        for r in months:
            table.append([p(r["label"], left)] + [p(show(r[c], kind, currency), right) for _, c, kind in cols[1:]])
        t = Table(table, colWidths=[WIDTH / len(cols)] * len(cols), repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), band), ("LINEBELOW", (0, 1), (-1, -1), 0.5, line),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                               ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        story += [KeepTogether([p("Monthly summary", h2), t])] if len(months) <= 24 else [p("Monthly summary", h2), t]
    how = "All figures are calculated from the uploaded file." + \
        (" The insight wording was written by Google Gemini from those figures." if insights["source"] == "gemini" else "")
    story += [Spacer(1, 4 * mm), p(how, small)]
    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=16 * mm,
                          title=title, author="Sales Analytics Platform")
    doc.addPageTemplates(PageTemplate(frames=[Frame(16 * mm, 16 * mm, WIDTH, A4[1] - 30 * mm, 0, 0, 0, 0)], onPage=page))
    doc.build(story)
    return buf.getvalue()
