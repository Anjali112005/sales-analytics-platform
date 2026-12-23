"""Loads files from GridFS. Prepared tables are kept in a small in-memory cache."""
import gzip
import io
from collections import OrderedDict
from threading import Lock

import pandas as pd
from fastapi import HTTPException

from ..config import get_settings
from ..database import get_db, get_fs
from .analytics_engine import DIMENSIONS
from .file_parser import FileError, read_sheets, to_frame

_cache: OrderedDict[str, pd.DataFrame] = OrderedDict()
_lock = Lock()


def _cached(key: str, make) -> pd.DataFrame:
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    value = make()
    with _lock:
        _cache[key] = value
        while len(_cache) > 8:
            _cache.popitem(last=False)
    return value


def raw_frame(ds: dict, sheet: str) -> pd.DataFrame:
    if sheet not in ds["sheets"]:
        raise HTTPException(404, "That sheet is not in this file")

    def make():
        data = get_fs().get(ds["file_id"]).read()
        try:
            return to_frame(read_sheets(ds["file_type"], data, sheet)[sheet], get_settings().max_rows)[0]
        except FileError as e:
            raise HTTPException(422, str(e))
    return _cached(f"raw:{ds['file_id']}:{sheet}", make)


def save_clean(ds: dict, df: pd.DataFrame) -> None:
    data = gzip.compress(df.to_csv(index=False).encode("utf-8"))
    new_id = get_fs().put(data, filename="clean.csv.gz")
    old = ds.get("clean_file_id")
    get_db().datasets.update_one({"_id": ds["_id"]}, {"$set": {"clean_file_id": new_id}})
    if old:
        get_fs().delete(old)


def clean_frame(ds: dict) -> pd.DataFrame:
    if not ds.get("clean_file_id"):
        raise HTTPException(409, "Finish preparing this dataset first")

    def make():
        text = gzip.decompress(get_fs().get(ds["clean_file_id"]).read())
        head = pd.read_csv(io.BytesIO(text), nrows=0).columns
        kinds = {c: "str" for c in head if c in DIMENSIONS or c == "order_id"}
        # Without keep_default_na=False, a region called "NA" would vanish.
        return pd.read_csv(io.BytesIO(text), dtype=kinds, parse_dates=["date"] if "date" in head else [],
                           keep_default_na=False, na_values=[""])
    return _cached(f"clean:{ds['clean_file_id']}", make)
