import re
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from ..config import get_settings
from ..database import get_db, get_fs
from ..security import current_user, owned_dataset, rate_limit
from ..services import data_cleaning as cleaning
from ..services.column_detection import FIELDS, detect_columns, signature
from ..services.dataset_service import clean_frame, raw_frame, save_clean
from ..services.file_parser import FileError, check_type, read_sheets, to_frame

router = APIRouter(prefix="/api/datasets", tags=["datasets"])


def _public(d):
    return {"id": str(d["_id"]), "name": d["name"], "filename": d["filename"], "sheets": d["sheets"], "sheet": d["sheet"],
            "rows": d["rows"], "columns": d["columns"], "status": d["status"], "currency": d.get("currency", "INR"),
            "created_at": d["created_at"], "cleaning_log": d.get("cleaning_log", []), "clean_rows": d.get("clean_rows")}


@router.post("/upload", status_code=201)
def upload(file: UploadFile = File(...), user: dict = Depends(current_user)):
    rate_limit(f"upload:{user['_id']}", 20)
    s = get_settings()
    data = file.file.read(s.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"This file is over {s.max_upload_mb} MB")
    name = re.sub(r"[^\w .()\-]", "_", (file.filename or "file").replace("\\", "/").split("/")[-1])[-120:]
    try:
        ext = check_type(name, data)
        sheets, problem = {}, None
        for title, rows in read_sheets(ext, data).items():
            try:
                sheets[title] = to_frame(rows, s.max_rows)[0].shape
            except FileError as e:
                problem = e
        if not sheets:
            raise problem or FileError("No data was found in this file")
    except FileError as e:
        raise HTTPException(422, str(e))
    sheet = max(sheets, key=lambda k: sheets[k][0])  # start on the biggest sheet
    doc = {"user_id": user["_id"], "name": name.rsplit(".", 1)[0], "filename": name, "file_type": ext,
           "file_id": get_fs().put(data, filename=name), "sheets": list(sheets), "sheet": sheet,
           "rows": sheets[sheet][0], "columns": sheets[sheet][1], "status": "uploaded",
           "created_at": datetime.now(timezone.utc)}
    doc["_id"] = get_db().datasets.insert_one(doc).inserted_id
    return _public(doc)


@router.get("")
def list_datasets(user: dict = Depends(current_user)):
    return [_public(d) for d in get_db().datasets.find({"user_id": user["_id"]}).sort("created_at", -1).limit(100)]


@router.get("/{dataset_id}")
def get_dataset(ds: dict = Depends(owned_dataset)):
    return _public(ds)


class Rename(BaseModel):
    name: str = Field(min_length=1, max_length=80)


@router.patch("/{dataset_id}")
def rename(body: Rename, ds: dict = Depends(owned_dataset)):
    get_db().datasets.update_one({"_id": ds["_id"]}, {"$set": {"name": body.name.strip() or ds["name"]}})
    return {"ok": True}


@router.delete("/{dataset_id}", status_code=204)
def delete(ds: dict = Depends(owned_dataset)):
    """Removes the dataset and everything made from it."""
    db, fs = get_db(), get_fs()
    for r in db.reports.find({"dataset_id": ds["_id"]}):
        fs.delete(r["file_id"])
    for c in ("reports", "dashboards", "chat_history"):
        db[c].delete_many({"dataset_id": ds["_id"]})
    db.datasets.delete_one({"_id": ds["_id"]})
    for key in ("file_id", "clean_file_id"):
        if ds.get(key):
            fs.delete(ds[key])


@router.get("/{dataset_id}/prepare")
def prepare(sheet: str | None = None, ds: dict = Depends(owned_dataset)):
    """Everything the Prepare page needs: preview, detected columns, quality."""
    sheet = sheet or ds["sheet"]
    df = raw_frame(ds, sheet)
    mapping, confidence, columns = detect_columns(df)
    saved = get_db().data_mappings.find_one({"user_id": ds["user_id"], "signature": signature(df.columns)})
    remembered = bool(saved) and set(saved["mapping"].values()) <= set(df.columns)
    if remembered:
        mapping, confidence = saved["mapping"], {k: 1.0 for k in saved["mapping"]}
    head = df.head(20)
    return {"sheet": sheet, "sheets": ds["sheets"], "rows": len(df), "columns": columns,
            "preview": [["" if v is None else str(v)[:60] for v in r] for r in head.to_numpy()],
            "fields": [{"id": k, "label": v[0], "kind": v[1]} for k, v in FIELDS.items()],
            "mapping": mapping, "confidence": confidence, "remembered": remembered,
            "currency": cleaning.detect_currency(df, mapping), "quality": cleaning.quality_report(df, mapping),
            "options": {**cleaning.DEFAULTS, "drop_duplicates": "order_id" in mapping}}


class Options(BaseModel):
    drop_duplicates: bool = True
    drop_totals: bool = True
    standardise_text: bool = True
    fill_unknown: bool = True


class Mapping(BaseModel):
    sheet: str
    mapping: dict[str, str]
    date_order: Literal["dmy", "mdy"] = "dmy"


class Process(Mapping):
    options: Options = Options()
    currency: Literal["INR", "USD"] = "INR"


def _checked(body: Mapping, ds: dict):
    df = raw_frame(ds, body.sheet)
    m = {k: v for k, v in body.mapping.items() if v}
    if not set(m) <= set(FIELDS) or not set(m.values()) <= set(df.columns):
        raise HTTPException(422, "That column mapping doesn't match this file")
    if len(set(m.values())) != len(m):
        raise HTTPException(422, "Each column can only be used once")
    return df, m


@router.post("/{dataset_id}/quality")
def quality(body: Mapping, ds: dict = Depends(owned_dataset)):
    df, m = _checked(body, ds)
    return cleaning.quality_report(df, m, body.date_order)


@router.post("/{dataset_id}/process")
def process(body: Process, ds: dict = Depends(owned_dataset)):
    df, m = _checked(body, ds)
    if not cleaning.can_analyse(m):
        raise HTTPException(422, "Choose a Revenue column, or both Quantity and Unit Price")
    out, log = cleaning.clean(df, m, body.options.model_dump(), body.date_order)
    if not len(out):
        raise HTTPException(422, "No usable rows were left. Check that the Revenue column contains numbers")
    save_clean(ds, out)
    db = get_db()
    db.data_mappings.update_one({"user_id": ds["user_id"], "signature": signature(df.columns)},
                                {"$set": {"mapping": m, "updated_at": datetime.now(timezone.utc)}}, upsert=True)
    db.datasets.update_one({"_id": ds["_id"]}, {"$set": {
        "status": "ready", "sheet": body.sheet, "rows": len(df), "columns": len(df.columns), "currency": body.currency,
        "clean_rows": len(out), "cleaning_log": log}})
    # Old filters may name values that no longer exist.
    db.dashboards.update_one({"dataset_id": ds["_id"]}, {"$set": {"filters": None}})
    clean_frame(db.datasets.find_one({"_id": ds["_id"]}))
    return {"rows": len(out), "log": log}
