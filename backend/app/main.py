import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from .config import get_settings
from .routes import ai, analytics, auth, datasets, reports

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("app")
settings = get_settings()

app = FastAPI(title="AI-Powered Sales Analytics and Business Intelligence Platform", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=[o.strip().rstrip("/") for o in settings.cors_origins.split(",") if o.strip()],
                   allow_methods=["*"], allow_headers=["*"], expose_headers=["Content-Disposition"])
for module in (auth, datasets, analytics, ai, reports):
    app.include_router(module.router)


@app.exception_handler(RequestValidationError)
def bad_input(_: Request, e: RequestValidationError):
    """One readable sentence, without repeating what was typed (it may be a password)."""
    first = e.errors()[0]
    field = str(first["loc"][-1]).replace("_", " ").capitalize()
    return JSONResponse({"detail": f"{field}: {first['msg'].removeprefix('Value error, ')}"}, status_code=422)


@app.exception_handler(PyMongoError)
def database_down(_: Request, e: PyMongoError):
    log.error("Database error: %s", type(e).__name__)
    return JSONResponse({"detail": "The database can't be reached. Check MONGODB_URI and Atlas Network Access"}, status_code=503)


@app.get("/api/health")
def health():
    return {"status": "ok", "gemini": bool(settings.gemini_api_key), "demo_database": settings.mongodb_uri.startswith("mock://")}
