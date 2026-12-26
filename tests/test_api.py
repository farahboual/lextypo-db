"""Tests for FastAPI endpoints."""

from pathlib import Path
from fastapi.testclient import TestClient

from lextypo_db.api import app, get_db
from lextypo_db.ingest import ingest_cldf_directory
from lextypo_db.models import create_db_engine, get_session_factory

SAMPLE_CLDF = Path(__file__).resolve().parents[1] / "data" / "sample_cldf"


def _make_test_client():
    engine = create_db_engine("sqlite:///:memory:")
    SessionLocal = get_session_factory(engine)
    with SessionLocal() as session:
        ingest_cldf_directory(SAMPLE_CLDF, session)

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def test_api_endpoints():
    client = _make_test_client()

    assert client.get("/health").status_code == 200
    stats = client.get("/stats").json()
    assert stats["languages"] == 7
    assert stats["concepts"] == 12
    assert stats["forms"] == 78

    langs = client.get("/languages?family=Austronesian").json()
    assert len(langs) == 5

    colex = client.get("/colexifications?min_languages=3").json()
    assert len(colex) >= 4
    assert colex[0]["language_count"] >= 3

    forms = client.get("/forms?concept=HAND&language=tahitian").json()
    assert len(forms) == 1
    assert forms[0]["ipa"] == "ɾima"

    cognates = client.get("/cognates?concept=HAND&min_similarity=0.5").json()
    assert len(cognates) >= 1
    assert cognates[0]["similarity"] >= 0.5

    assert client.get("/export/colexifications?format=csv").status_code == 200
    assert client.get("/export/colexifications?format=jsonld").status_code == 200
    assert client.get("/export/colexifications?format=graphml").status_code == 200

    examples = client.get("/examples").json()
    assert len(examples) >= 4
    assert examples[0]["aligned"] is True

    parsed = client.post(
        "/parse-fieldnotes",
        json={"text": "Tahitian: rima 'hand, arm' /ɾima/ [Fieldnotes2026]"},
    ).json()
    assert len(parsed) == 2
    assert parsed[0]["ipa"] == "ɾima"

    approved = client.post("/forms/approve", json=parsed).json()
    assert approved["added"] == 2
