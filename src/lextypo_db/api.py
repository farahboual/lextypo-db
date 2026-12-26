"""FastAPI backend for LexTypo-DB."""

from contextlib import asynccontextmanager
import csv
import io
import json
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

from fastapi import Depends, FastAPI, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from lextypo_db.colex import compute_colexifications, find_cognate_candidates
from lextypo_db.ingest import ingest_cldf_directory, normalize_text
from lextypo_db.models import Concept, Language, LexicalForm, create_db_engine, get_session_factory
from lextypo_db.parser import parse_fieldnotes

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
    concept_a_field: Optional[str] = None
    concept_b_id: str
    concept_b_name: str
    concept_b_field: Optional[str] = None
    language_count: int
    family_count: int
    distinct_forms: int
    attestations: list[ColexEvidenceOut]


class FieldnoteRequest(BaseModel):
    text: str


class ParsedCandidateOut(BaseModel):
    language_name: str
    concept_name: str
    form: str
    ipa: str
    source: str
    confidence: float


class ApproveFormIn(BaseModel):
    language_name: str
    concept_name: str
    form: str
    ipa: str
    source: str


class CognatePairOut(BaseModel):
    language_a: str
    ipa_a: str
    form_a: str
    language_b: str
    ipa_b: str
    form_b: str
    similarity: float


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
            concept_a_field=p.concept_a_field,
            concept_b_id=p.concept_b_id,
            concept_b_name=p.concept_b_name,
            concept_b_field=p.concept_b_field,
            language_count=p.language_count,
            family_count=p.family_count,
            distinct_forms=p.distinct_forms,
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


@app.get("/cognates", response_model=list[CognatePairOut])
def get_cognates(
    concept: str = Query(..., description="Concept ID (e.g. HAND)"),
    min_similarity: float = Query(default=0.5, ge=0.0, le=1.0),
    db: Session = Depends(get_db),
):
    """Find phonetically similar cognate candidates for a concept across languages."""
    pairs = find_cognate_candidates(db, concept_id=concept.upper(), min_similarity=min_similarity)
    return [
        CognatePairOut(
            language_a=c.language_a,
            ipa_a=c.ipa_a,
            form_a=c.form_a,
            language_b=c.language_b,
            ipa_b=c.ipa_b,
            form_b=c.form_b,
            similarity=c.similarity,
        )
        for c in pairs
    ]


@app.get("/export/colexifications")
def export_colexifications(
    format: str = Query(default="csv", pattern="^(csv|jsonld|graphml)$"),
    family: Optional[str] = None,
    min_languages: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
):
    """Export colexification network in CSV, JSON-LD (FAIR), or GraphML format."""
    pairs = compute_colexifications(db, family=family, min_languages=min_languages)

    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["concept_a", "concept_b", "language_count", "family_count", "languages"])
        for p in pairs:
            langs = "; ".join(f"{a.language_name} ({a.ipa})" for a in p.attestations)
            writer.writerow([p.concept_a_name, p.concept_b_name, p.language_count, p.family_count, langs])
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=colexifications.csv"},
        )

    if format == "jsonld":
        payload = {
            "@context": {"@vocab": "https://schema.org/", "cldf": "http://cldf.clld.org/v1.0/terms.rdf#"},
            "@type": "Dataset",
            "name": "LexTypo-DB Colexifications",
            "distribution": [
                {
                    "conceptA": p.concept_a_name,
                    "conceptB": p.concept_b_name,
                    "languageCount": p.language_count,
                    "familyCount": p.family_count,
                }
                for p in pairs
            ],
        }
        return Response(
            content=json.dumps(payload, ensure_ascii=False, indent=2),
            media_type="application/ld+json",
            headers={"Content-Disposition": "attachment; filename=colexifications.jsonld"},
        )

    # GraphML
    nodes = {}
    edges_xml = []
    for p in pairs:
        nodes[p.concept_a_id] = p.concept_a_name
        nodes[p.concept_b_id] = p.concept_b_name
        edges_xml.append(
            f'    <edge source="{escape(p.concept_a_id)}" target="{escape(p.concept_b_id)}">'
            f'<data key="weight">{p.language_count}</data></edge>'
        )
    nodes_xml = [
        f'    <node id="{escape(nid)}"><data key="label">{escape(name)}</data></node>'
        for nid, name in sorted(nodes.items())
    ]
    graphml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">\n'
        '  <key id="label" for="node" attr.name="label" attr.type="string"/>\n'
        '  <key id="weight" for="edge" attr.name="weight" attr.type="int"/>\n'
        '  <graph id="colexifications" edgedefault="undirected">\n'
        + "\n".join(nodes_xml + edges_xml)
        + "\n  </graph>\n</graphml>\n"
    )
    return Response(
        content=graphml,
        media_type="application/xml",
        headers={"Content-Disposition": "attachment; filename=colexifications.graphml"},
    )


@app.get("/examples")
def list_examples():
    """Return parallel grammar examples with Leipzig Glossing word-level alignment."""
    examples_file = DEFAULT_CLDF_DIR / "examples.csv"
    if not examples_file.exists():
        return []
    results = []
    with examples_file.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            words = row["Analyzed_Word"].split()
            glosses = row["Gloss"].split()
            results.append(
                {
                    "id": row["ID"],
                    "language_id": row["Language_ID"],
                    "primary_text": row["Primary_Text"],
                    "words": words,
                    "glosses": glosses,
                    "aligned": len(words) == len(glosses),
                    "translation": row["Translated_Text"],
                    "source": row["Source"],
                }
            )
    return results


@app.post("/parse-fieldnotes", response_model=list[ParsedCandidateOut])
def parse_fieldnotes_endpoint(payload: FieldnoteRequest):
    """Extract structured CLDF form candidates from raw fieldnotes for human review."""
    candidates = parse_fieldnotes(payload.text)
    return [
        ParsedCandidateOut(
            language_name=c.language_name,
            concept_name=c.concept_name,
            form=c.form,
            ipa=c.ipa,
            source=c.source,
            confidence=c.confidence,
        )
        for c in candidates
    ]


@app.post("/forms/approve")
def approve_forms(items: list[ApproveFormIn], db: Session = Depends(get_db)):
    """Persist human-reviewed lexical forms into the database."""
    added = 0
    for item in items:
        lang_name = normalize_text(item.language_name)
        concept_name = normalize_text(item.concept_name)

        lang = db.query(Language).filter(Language.name.ilike(lang_name)).first()
        if not lang:
            lang_id = lang_name.lower().replace(" ", "_")
            lang = Language(id=lang_id, name=lang_name)
            db.add(lang)
            db.flush()

        concept = db.query(Concept).filter(Concept.name.ilike(concept_name)).first()
        if not concept:
            concept_id = concept_name.upper().replace(" ", "_")
            concept = Concept(id=concept_id, name=concept_name)
            db.add(concept)
            db.flush()

        form_id = f"hitl_{db.query(LexicalForm).count() + 1}_{lang.id}_{concept.id}"
        db.add(
            LexicalForm(
                id=form_id,
                language_id=lang.id,
                concept_id=concept.id,
                form=normalize_text(item.form),
                ipa=normalize_text(item.ipa),
                source=normalize_text(item.source),
            )
        )
        added += 1

    db.commit()
    return {"added": added}
