"""Tests for CLDF ingestion, Unicode normalization, and colexification computation."""

from pathlib import Path
from lextypo_db.colex import compute_colexifications
from lextypo_db.ingest import (
    ingest_cldf_directory,
    normalize_text,
    validate_glottocode,
    validate_iso639p3,
)
from lextypo_db.models import create_db_engine, get_session_factory

SAMPLE_CLDF = Path(__file__).resolve().parents[1] / "data" / "sample_cldf"


def test_unicode_nfc_normalization():
    # NFD 'a' + combining acute accent -> NFC 'á'
    nfd = "a\u0301"
    nfc = "\u00e1"
    assert normalize_text(f"  {nfd} ") == nfc


def test_identifier_validators():
    assert validate_glottocode("tahi1242") is True
    assert validate_glottocode("invalid") is False
    assert validate_iso639p3("tah") is True
    assert validate_iso639p3("ta") is False


def test_ingest_and_colexification():
    engine = create_db_engine("sqlite:///:memory:")
    SessionLocal = get_session_factory(engine)
    with SessionLocal() as session:
        report = ingest_cldf_directory(SAMPLE_CLDF, session)
        assert report.languages_loaded == 7
        assert report.concepts_loaded == 12
        assert report.forms_loaded == 78
        assert report.warnings == []

        pairs = compute_colexifications(session, min_languages=2)
        pair_keys = {(p.concept_a_id, p.concept_b_id): p for p in pairs}

        assert ("ARM", "HAND") in pair_keys
        assert pair_keys[("ARM", "HAND")].language_count == 5

        assert ("TREE", "WOOD") in pair_keys
        assert pair_keys[("TREE", "WOOD")].language_count == 5

        # Family filter
        ie_pairs = compute_colexifications(session, family="Indo-European")
        assert len(ie_pairs) == 1
        assert (ie_pairs[0].concept_a_id, ie_pairs[0].concept_b_id) == ("FIREWOOD", "WOOD")
