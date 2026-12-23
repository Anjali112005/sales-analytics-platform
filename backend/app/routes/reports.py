import io
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from ..database import get_db, get_fs, oid
from ..security import current_user, owned_dataset, rate_limit
from ..services import ai_service
from ..services import analytics_engine as engine
from ..services.column_detection import FIELDS
from ..services.dataset_service import clean_frame
from ..services.report_service import build_pdf
from .analytics import Board

router = APIRouter(prefix="/api/reports", tags=["reports"])


def _file(data: bytes, kind: str, name: str) -> Response:
    safe = re.sub(r"[^A-Za-z0-9 _-]", "", name).strip() or "report"
    ext = {"application/pdf": "pdf", "text/csv": "csv"}.get(kind, "xlsx")
    return Response(data, media_type=kind, headers={"Content-Disposition": f'attachment; filename="{safe}.{ext}"'})


@router.post("/export/{dataset_id}/pdf")
def export_pdf(body: Board, ds: dict = Depends(owned_dataset)):
    rate_limit(f"pdf:{ds['user_id']}", 10)
    df, cur, f = clean_frame(ds), ds.get("currency", "INR"), body.filters.used()
    data = engine.dashboard(df, f)
    if data["empty"]:
        raise HTTPException(422, "There are no sales for these filters")
    pdf = build_pdf(body.title, ds["name"], data, ai_service.insights(df, f, cur), body.theme, cur)
    get_db().reports.insert_one({
        "user_id": ds["user_id"], "dataset_id": ds["_id"], "dataset_name": ds["name"], "title": body.title, "filters": f,
        "file_id": get_fs().put(pdf, filename="report.pdf"), "size": len(pdf), "created_at": datetime.now(timezone.utc)})
    return _file(pdf, "application/pdf", body.title)


def _safe(v):
    # A cell starting with = + - @ could run as a formula when opened in Excel.
    return "'" + v if isinstance(v, str) and v[:1] in "=+-@\t\r" and v[:1] else v


@router.post("/export/{dataset_id}/{kind}")
def export_data(kind: str, body: Board, ds: dict = Depends(owned_dataset)):
    if kind not in ("csv", "xlsx"):
        raise HTTPException(404, "Unknown format")
    df = engine.apply_filters(clean_frame(ds), body.filters.used()).copy()
    if "date" in df:
        df["date"] = df["date"].dt.strftime("%Y-%m-%d")
    for c in df.columns:
        if FIELDS[c][1] in ("text", "id"):
            df[c] = df[c].map(_safe)
    df = df.rename(columns={k: v[0] for k, v in FIELDS.items()})
    if kind == "csv":
        return _file(df.to_csv(index=False).encode("utf-8-sig"), "text/csv", f"{ds['name']} cleaned")
    buf = io.BytesIO()
    df.to_excel(buf, index=False, sheet_name="Cleaned data")
    return _file(buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"{ds['name']} cleaned")


@router.get("")
def list_reports(user: dict = Depends(current_user)):
    rows = get_db().reports.find({"user_id": user["_id"]}).sort("created_at", -1).limit(50)
    return [{"id": str(r["_id"]), "title": r["title"], "dataset_name": r["dataset_name"], "size": r["size"],
             "created_at": r["created_at"]} for r in rows]


def _owned_report(report_id: str, user: dict = Depends(current_user)):
    r = get_db().reports.find_one({"_id": oid(report_id), "user_id": user["_id"]})
    if not r:
        raise HTTPException(404, "Report not found")
    return r


@router.get("/{report_id}")
def download(r: dict = Depends(_owned_report)):
    return _file(get_fs().get(r["file_id"]).read(), "application/pdf", r["title"])


@router.delete("/{report_id}", status_code=204)
def remove(r: dict = Depends(_owned_report)):
    get_db().reports.delete_one({"_id": r["_id"]})
    get_fs().delete(r["file_id"])
