from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field, field_validator
from pymongo.errors import DuplicateKeyError

from ..database import get_db
from ..security import create_token, current_user, hash_password, rate_limit, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Register(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def tidy(cls, v):
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Enter your name")
        return v


class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


def _public(u):
    return {"id": str(u["_id"]), "name": u["name"], "email": u["email"]}


def _ip(request: Request) -> str:
    return request.client.host if request.client else "?"


@router.post("/register", status_code=201)
def register(body: Register, request: Request):
    rate_limit(f"register:{_ip(request)}", 10)
    user = {"name": body.name, "email": body.email.lower(), "password_hash": hash_password(body.password),
            "created_at": datetime.now(timezone.utc)}
    try:
        user["_id"] = get_db().users.insert_one(user).inserted_id
    except DuplicateKeyError:
        raise HTTPException(409, "An account with this email already exists")
    return {"token": create_token(user["_id"]), "user": _public(user)}


@router.post("/login")
def login(body: Login, request: Request):
    rate_limit(f"login:{_ip(request)}:{body.email.lower()}", 8)
    user = get_db().users.find_one({"email": body.email.lower()})
    if not verify_password(body.password, user["password_hash"] if user else None):
        raise HTTPException(401, "Email or password is incorrect")
    return {"token": create_token(user["_id"]), "user": _public(user)}


@router.get("/me")
def me(user: dict = Depends(current_user)):
    return _public(user)
