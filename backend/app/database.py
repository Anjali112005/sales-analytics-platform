"""MongoDB connection. Uploaded files and PDFs live in GridFS, which splits them
into chunks, so MongoDB's 16 MB document limit never applies."""
from functools import lru_cache

import gridfs
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException
from pymongo import ASCENDING, DESCENDING, MongoClient

from .config import get_settings


@lru_cache
def get_db():
    s = get_settings()
    if s.mongodb_uri.startswith("mock://"):
        import mongomock
        from mongomock.gridfs import enable_gridfs_integration

        enable_gridfs_integration()
        db = mongomock.MongoClient(tz_aware=True)[s.mongodb_db]
    else:
        db = MongoClient(s.mongodb_uri, serverSelectionTimeoutMS=8000, tz_aware=True)[s.mongodb_db]
    db.users.create_index("email", unique=True)
    db.datasets.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    db.dashboards.create_index("dataset_id", unique=True)
    db.reports.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    db.chat_history.create_index([("dataset_id", ASCENDING), ("created_at", ASCENDING)])
    db.data_mappings.create_index([("user_id", ASCENDING), ("signature", ASCENDING)], unique=True)
    return db


@lru_cache
def get_fs():
    return gridfs.GridFS(get_db())


def oid(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(404, "Not found")
