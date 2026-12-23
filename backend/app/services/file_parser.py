"""Reads .xlsx, .xls and .csv safely, and finds the real header row."""
import csv
import io
import re
import zipfile

import openpyxl
import pandas as pd
import xlrd


class FileError(ValueError):
    """A problem the user can fix. The message is shown to them."""


MAX_UNZIPPED = 300 * 1024 * 1024


def check_type(filename: str, data: bytes) -> str:
    """The extension must be allowed AND the bytes must match it."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ("xlsx", "xls", "csv"):
        raise FileError("Only .xlsx, .xls and .csv files are supported")
    if not data:
        raise FileError("This file is empty")
    if ext == "xlsx":
        if not data.startswith(b"PK"):
            raise FileError("This is not a valid .xlsx file")
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                    raise FileError("This workbook is too large once opened")
        except zipfile.BadZipFile:
            raise FileError("This .xlsx file is damaged")
    if ext == "xls" and not data.startswith(b"\xd0\xcf\x11\xe0"):
        raise FileError("This is not a valid .xls file. Save it again as .xlsx")
    if ext == "csv" and b"\x00" in data[:4096]:
        raise FileError("This is not a valid text CSV. Save it as 'CSV UTF-8'")
    return ext


def _csv_rows(data: bytes) -> list[list]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    head = "\n".join(text.splitlines()[:30])
    delimiter = max(",;\t|", key=head.count)
    return [row for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)]


def read_sheets(ext: str, data: bytes, only: str | None = None) -> dict[str, list[list]]:
    try:
        if ext == "csv":
            return {"CSV": _csv_rows(data)}
        if ext == "xls":
            book = xlrd.open_workbook(file_contents=data)
            out = {}
            for sh in book.sheets():
                if only and sh.name != only:
                    continue
                rows = []
                for r in range(sh.nrows):
                    row = []
                    for c in sh.row(r):
                        if c.ctype == xlrd.XL_CELL_DATE:
                            row.append(xlrd.xldate_as_datetime(c.value, book.datemode))
                        else:
                            row.append(c.value)
                    rows.append(row)
                out[sh.name] = rows
            return out
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        out = {}
        for ws in wb.worksheets:
            if only and ws.title != only:
                continue
            ws.reset_dimensions()  # some tools save a wrong sheet size
            out[ws.title] = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
        return out
    except FileError:
        raise
    except Exception:
        raise FileError("This file could not be opened. It may be damaged or password protected")


def _blank(v) -> bool:
    return v is None or (isinstance(v, float) and v != v) or str(v).strip() == ""


def find_header(rows: list[list]) -> int:
    """Skips title lines above the table: the header is the first row that is about
    as wide as the table and made of text labels."""
    top = rows[:20]
    width = max((sum(not _blank(v) for v in r) for r in top), default=0)
    for i, row in enumerate(top):
        cells = [v for v in row if not _blank(v)]
        labels = [v for v in cells if isinstance(v, str) and not re.fullmatch(r"[\d\s.,/₹$:-]+", v)]
        if len(cells) >= max(2, width * 0.6) and len(labels) >= len(cells) * 0.7:
            return i
    return 0


def to_frame(rows: list[list], max_rows: int) -> tuple[pd.DataFrame, int]:
    """Returns the table as untouched values, and the 1-based header row number."""
    rows = [r for r in rows]
    if not any(not _blank(v) for r in rows for v in r):
        raise FileError("This sheet is empty")
    h = find_header(rows)
    width = max(len(r) for r in rows[h:h + 200])
    names, seen = [], {}
    for i in range(width):
        raw = rows[h][i] if i < len(rows[h]) else None
        name = f"Column {i + 1}" if _blank(raw) else re.sub(r"\s+", " ", str(raw)).strip()[:80]
        seen[name] = seen.get(name, 0) + 1
        names.append(name if seen[name] == 1 else f"{name} ({seen[name]})")
    body = []
    for r in rows[h + 1:]:
        vals = [None if _blank(v) else (v.strip() if isinstance(v, str) else v) for v in r[:width]]
        if any(v is not None for v in vals):
            body.append(vals + [None] * (width - len(vals)))
    if not body:
        raise FileError("No data rows were found under the header")
    if len(body) > max_rows:
        raise FileError(f"This sheet has {len(body):,} rows. The limit is {max_rows:,}")
    df = pd.DataFrame(body, columns=names, dtype=object)
    unnamed_empty = [c for c in df.columns if re.fullmatch(r"Column \d+", c) and df[c].isna().all()]
    return df.drop(columns=unnamed_empty), h + 1
