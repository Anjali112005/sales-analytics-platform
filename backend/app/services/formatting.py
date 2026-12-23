"""Money and number formats, including Indian digit grouping (₹12,34,567)."""

SYMBOL = {"INR": "₹", "USD": "$"}


def group(n: float, currency: str, digits: int = 0) -> str:
    s = f"{abs(n):.{digits}f}"
    whole, _, frac = s.partition(".")
    if currency == "INR" and len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while head:
            parts.insert(0, head[-2:])
            head = head[:-2]
        whole = ",".join(parts + [tail])
    else:
        whole = f"{int(whole):,}"
    return ("-" if n < 0 and float(s) else "") + whole + (f".{frac}" if frac else "")


def money(n, currency="INR") -> str:
    if n is None:
        return "–"
    text = group(n, currency, 0 if abs(n) >= 1000 else 2)
    return f"-{SYMBOL[currency]}{text[1:]}" if text.startswith("-") else SYMBOL[currency] + text


def show(n, kind: str, currency="INR") -> str:
    if n is None:
        return "–"
    if kind == "money":
        return money(n, currency)
    if kind == "percent":
        return f"{n:.1f}%"
    return group(n, currency, 0 if float(n).is_integer() else 1)


def short(n, currency="INR") -> str:
    """Axis labels: ₹1.2L, ₹3.4Cr, $5K"""
    steps = [(1e7, "Cr"), (1e5, "L"), (1e3, "K")] if currency == "INR" else [(1e9, "B"), (1e6, "M"), (1e3, "K")]
    sign = "-" if n < 0 else ""
    for size, unit in steps:
        if abs(n) >= size:
            return f"{sign}{SYMBOL[currency]}{abs(n) / size:.1f}".rstrip("0").rstrip(".") + unit
    return f"{sign}{SYMBOL[currency]}{abs(n):.0f}"
