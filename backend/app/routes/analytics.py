from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from ..database import get_db
from ..security import owned_dataset
from ..services import analytics_engine as engine
from ..services.dataset_service import clean_frame
from ..services.report_service import THEMES

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


class Filters(BaseModel):
    year: int | None = Field(None, ge=1970, le=2100)
    quarter: int | None = Field(None, ge=1, le=4)
    month: int | None = Field(None, ge=1, le=12)
    date_from: date | None = None
    date_to: date | None = None
    region: list[str] | None = None
    category: list[str] | None = None
    product: list[str] | None = None
    salesperson: list[str] | None = None

    def used(self) -> dict:
        return {k: v for k, v in self.model_dump(mode="json").items() if v}


class Board(BaseModel):
    title: str = Field("Sales Performance Dashboard", min_length=1, max_length=80)
    theme: str = "executive-green"
    filters: Filters = Filters()

    @field_validator("theme")
    @classmethod
    def known(cls, v):
        if v not in THEMES:
            raise ValueError("Unknown theme")
        return v


@router.get("/{dataset_id}")
def open_dashboard(ds: dict = Depends(owned_dataset)):
    """The saved title, theme and filters, plus the filter choices."""
    df = clean_frame(ds)
    options = engine.filter_options(df)
    saved = get_db().dashboards.find_one({"dataset_id": ds["_id"]}) or {}
    years = options.get("year", [])
    filters = saved.get("filters")
    if filters is None:  # with several years, start on the latest so growth can be shown
        filters = {"year": years[0]} if len(years) > 1 else {}
    return {"name": ds["name"], "currency": ds.get("currency", "INR"), "options": options,
            "title": saved.get("title", "Sales Performance Dashboard"), "theme": saved.get("theme", "executive-green"),
            "filters": filters}


@router.post("/{dataset_id}/generate")
def generate(filters: Filters, ds: dict = Depends(owned_dataset)):
    return engine.dashboard(clean_frame(ds), filters.used())


@router.put("/{dataset_id}")
def save_dashboard(body: Board, ds: dict = Depends(owned_dataset)):
    get_db().dashboards.update_one({"dataset_id": ds["_id"]}, {"$set": {
        "user_id": ds["user_id"], "title": body.title.strip() or "Sales Performance Dashboard", "theme": body.theme,
        "filters": body.filters.used(), "updated_at": datetime.now(timezone.utc)}}, upsert=True)
    return {"ok": True}
