"""FastAPI backend for LexTypo-DB."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from lextypo_db.colex import compute_colexifications
from lextypo_db.ingest import ingest_cldf_directory
from lextypo_db.models import Concept, Language, LexicalForm, create_db_engine, get_session_factory

DEFAULT_CLDF_DIR = Path(__file__).resolve().parents[2] / "data" / "sample_cldf"
STATIC_DIR = Path(__file__).resolve().parent / "static"

engine = create_db_engine("sqlite:///lextypo.db")
SessionLocal = get_session_factory(engine)


def get_db():
    """Yield a SQLAlchemy session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Load sample CLDF data on startup if the database is empty."""
    db = SessionLocal()
    try:
        if db.query(Language).count() == 0 and DEFAULT_CLDF_DIR.exists():
            ingest_cldf_directory(DEFAULT_CLDF_DIR, db, clear_existing=False)
    finally:
        db.close()
    yield


app = FastAPI(
    title="LexTypo-DB",
    description="FAIR comparative lexical database and colexification explorer.",
    version="0.1.0",
    lifespan=lifespan,
)


class LanguageOut(BaseModel):
    id: str
    name: str
    glottocode: Optional[str] = None
    iso639p3: Optional[str] = None
    family: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class ConceptOut(BaseModel):
    id: str
    name: str
    concepticon_id: Optional[str] = None
    semantic_field: Optional[str] = None


class FormOut(BaseModel):
    id: str
    language_id: str
    language_name: str
    family: Optional[str] = None
    concept_id: str
    concept_name: str
    form: str
    ipa: str
    source: str


class ColexEvidenceOut(BaseModel):
    language_id: str
    language_name: str
    family: Optional[str] = None
    ipa: str
    form: str
    source: str


class ColexPairOut(BaseModel):
    concept_a_id: str
    concept_a_name: str
    concept_b_id: str
    concept_b_name: str
    language_count: int
    family_count: int
    attestations: list[ColexEvidenceOut]


@app.get("/", include_in_schema=False)
def serve_ui():
    """Serve the interactive web explorer."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health():
    """Healthcheck endpoint."""
    return {"status": "ok"}


@app.get("/stats")
def stats(db: Session = Depends(get_db)):
    """Return database summary counts."""
    return {
        "languages": db.query(Language).count(),
        "concepts": db.query(Concept).count(),
        "forms": db.query(LexicalForm).count(),
    }


@app.get("/languages", response_model=list[LanguageOut])
def list_languages(family: Optional[str] = None, db: Session = Depends(get_db)):
    """List documented languages, optionally filtered by family."""
    q = db.query(Language)
    if family:
        q = q.filter(Language.family.ilike(family))
    return [
        LanguageOut(
            id=l.id,
            name=l.name,
            glottocode=l.glottocode,
            iso639p3=l.iso639p3,
            family=l.family,
            latitude=l.latitude,
            longitude=l.longitude,
        )
        for l in q.order_by(Language.name).all()
    ]


@app.get("/concepts", response_model=list[ConceptOut])
def list_concepts(semantic_field: Optional[str] = None, db: Session = Depends(get_db)):
    """List comparative concepts."""
    q = db.query(Concept)
    if semantic_field:
        q = q.filter(Concept.semantic_field.ilike(semantic_field))
    return [
        ConceptOut(
            id=c.id,
            name=c.name,
            concepticon_id=c.concepticon_id,
            semantic_field=c.semantic_field,
        )
        for c in q.order_by(Concept.name).all()
    ]


@app.get("/forms", response_model=list[FormOut])
def list_forms(
    concept: Optional[str] = Query(default=None, description="Filter by concept ID or name"),
    language: Optional[str] = Query(default=None, description="Filter by language ID or name"),
    db: Session = Depends(get_db),
):
    """Search attested lexical forms with provenance."""
    q = db.query(LexicalForm).options(
        joinedload(LexicalForm.language),
        joinedload(LexicalForm.concept),
    )
    forms = q.all()
    results = []
    for lf in forms:
        if concept and concept.lower() not in (lf.concept.id.lower(), lf.concept.name.lower()):
            continue
        if language and language.lower() not in (lf.language.id.lower(), lf.language.name.lower()):
            continue
        results.append(
            FormOut(
                id=lf.id,
                language_id=lf.language_id,
                language_name=lf.language.name,
                family=lf.language.family,
                concept_id=lf.concept_id,
                concept_name=lf.concept.name,
                form=lf.form,
                ipa=lf.ipa,
                source=lf.source,
            )
        )
    return results


@app.get("/colexifications", response_model=list[ColexPairOut])
def get_colexifications(
    family: Optional[str] = None,
    min_languages: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
):
    """Compute and return colexification pairs across languages."""
    pairs = compute_colexifications(db, family=family, min_languages=min_languages)
    return [
        ColexPairOut(
            concept_a_id=p.concept_a_id,
            concept_a_name=p.concept_a_name,
            concept_b_id=p.concept_b_id,
            concept_b_name=p.concept_b_name,
            language_count=p.language_count,
            family_count=p.family_count,
            attestations=[
                ColexEvidenceOut(
                    language_id=a.language_id,
                    language_name=a.language_name,
                    family=a.family,
                    ipa=a.ipa,
                    form=a.form,
                    source=a.source,
                )
                for a in p.attestations
            ],
        )
        for p in pairs
    ]
