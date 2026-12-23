from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..database import get_db
from ..security import owned_dataset, rate_limit
from ..services import ai_service, query_engine
from ..services.dataset_service import clean_frame
from .analytics import Filters

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.post("/insights/{dataset_id}")
def insights(filters: Filters, ds: dict = Depends(owned_dataset)):
    rate_limit(f"ai:{ds['user_id']}", 40)
    return ai_service.insights(clean_frame(ds), filters.used(), ds.get("currency", "INR"))


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=400)


def _public(m):
    return {"id": str(m["_id"]), "question": m["question"], "answer": m["answer"], "source": m["source"],
            "created_at": m["created_at"]}


@router.post("/copilot/{dataset_id}")
def ask(body: Question, ds: dict = Depends(owned_dataset)):
    rate_limit(f"ai:{ds['user_id']}", 40)
    db, df = get_db(), clean_frame(ds)
    history = list(db.chat_history.find({"dataset_id": ds["_id"]}).sort("created_at", -1).limit(4))[::-1]
    query, source = ai_service.understand(body.question, df, history)
    answer = query_engine.run(df, query, ds.get("currency", "INR"))
    msg = {"dataset_id": ds["_id"], "user_id": ds["user_id"], "question": body.question, "source": source,
           "query": query.model_dump(mode="json"), "answer": answer, "created_at": datetime.now(timezone.utc)}
    msg["_id"] = db.chat_history.insert_one(msg).inserted_id
    return _public(msg)


@router.get("/copilot/{dataset_id}/history")
def history(ds: dict = Depends(owned_dataset)):
    rows = get_db().chat_history.find({"dataset_id": ds["_id"]}).sort("created_at", -1).limit(100)
    return [_public(m) for m in rows][::-1]


@router.delete("/copilot/{dataset_id}/history", status_code=204)
def clear(ds: dict = Depends(owned_dataset)):
    get_db().chat_history.delete_many({"dataset_id": ds["_id"]})
