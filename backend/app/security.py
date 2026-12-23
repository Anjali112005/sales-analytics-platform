"""Password hashing, JWT tokens, the current user, ownership checks and rate limits."""
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import get_settings
from .database import get_db, oid

_hasher = PasswordHasher()
_bearer = HTTPBearer(auto_error=False)
# Checked when the email is unknown, so both failures take about the same time.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    try:
        return _hasher.verify(hashed or _DUMMY_HASH, password) and hashed is not None
    except (Argon2Error, InvalidHashError):
        return False


def create_token(user_id) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user_id), "iat": now, "exp": now + timedelta(hours=s.jwt_hours)},
                      s.jwt_secret, algorithm="HS256")


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> dict:
    if not cred:
        raise HTTPException(401, "Please sign in")
    try:
        payload = jwt.decode(cred.credentials, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Your session has ended. Please sign in again")
    user = get_db().users.find_one({"_id": oid(payload["sub"])})
    if not user:
        raise HTTPException(401, "Please sign in")
    return user


def owned_dataset(dataset_id: str, user: dict = Depends(current_user)) -> dict:
    """Every dataset route depends on this. Someone else's dataset looks like a 404."""
    ds = get_db().datasets.find_one({"_id": oid(dataset_id), "user_id": user["_id"]})
    if not ds:
        raise HTTPException(404, "Dataset not found")
    return ds


_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(key: str, limit: int, seconds: int = 60) -> None:
    """In-memory sliding window. Enough for one server process."""
    now, q = time.monotonic(), _hits[key]
    while q and now - q[0] > seconds:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, "Too many requests. Please wait a minute and try again")
    q.append(now)
