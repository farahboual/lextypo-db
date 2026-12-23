"""Self-contained CLI demo of LexTypo-DB (no server required)."""

from pathlib import Path
from lextypo_db.colex import compute_colexifications, find_cognate_candidates
from lextypo_db.ingest import ingest_cldf_directory
from lextypo_db.models import create_db_engine, get_session_factory

SAMPLE_CLDF = Path(__file__).resolve().parent / "data" / "sample_cldf"


def main():
    engine = create_db_engine("sqlite:///:memory:")
    SessionLocal = get_session_factory(engine)

    with SessionLocal() as session:
        report = ingest_cldf_directory(SAMPLE_CLDF, session)
        print(f"Loaded {report.languages_loaded} languages, {report.concepts_loaded} concepts, {report.forms_loaded} forms.\n")

        print("=== Top Colexifications ===")
        for pair in compute_colexifications(session, min_languages=2):
            langs = ", ".join(f"{a.language_name} (/{a.ipa}/)" for a in pair.attestations)
            print(f"- {pair.concept_a_name} <-> {pair.concept_b_name} [{pair.language_count} langs]: {langs}")

        print("\n=== Cognate Candidates for 'HAND' (IPA similarity >= 0.5) ===")
        for cog in find_cognate_candidates(session, "HAND", min_similarity=0.5)[:5]:
            print(f"- {cog.language_a} (/{cog.ipa_a}/) <-> {cog.language_b} (/{cog.ipa_b}/): {cog.similarity * 100:.0f}%")


if __name__ == "__main__":
    main()
