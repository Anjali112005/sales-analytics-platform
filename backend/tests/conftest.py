import os

os.environ.update(MONGODB_URI="mock://", JWT_SECRET="t" * 40, GEMINI_API_KEY="")

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))
from app import security  # noqa: E402
from app.main import app  # noqa: E402

SAMPLES = Path(__file__).parents[2] / "sample_data"


@pytest.fixture(autouse=True)
def fresh_limits():
    security._hits.clear()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def signup(client):
    def make(email):
        r = client.post("/api/auth/register", json={"name": "Test User", "email": email, "password": "correct-horse"})
        if r.status_code == 409:
            r = client.post("/api/auth/login", json={"email": email, "password": "correct-horse"})
        return {"Authorization": "Bearer " + r.json()["token"]}
    return make


@pytest.fixture
def ready(client, signup):
    """Uploads and prepares a sample file, accepting what was detected."""
    def make(filename, email="owner@example.com"):
        h = signup(email)
        up = client.post("/api/datasets/upload", headers=h, files={"file": (filename, (SAMPLES / filename).read_bytes())})
        assert up.status_code == 201, up.text
        i = up.json()["id"]
        p = client.get(f"/api/datasets/{i}/prepare", headers=h).json()
        r = client.post(f"/api/datasets/{i}/process", headers=h, json={
            "sheet": p["sheet"], "mapping": p["mapping"], "options": p["options"], "currency": p["currency"],
            "date_order": "mdy" if p["quality"]["date_order"] == "mdy" else "dmy"})
        assert r.status_code == 200, r.text
        return h, i, p, r.json()
    return make
