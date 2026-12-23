# Contributing to LexTypo-DB

Thank you for your interest in contributing to **LexTypo-DB**!

## Architecture Overview
- `src/lextypo_db/models.py`: SQLAlchemy ORM models (`Language`, `Concept`, `LexicalForm`) with provenance fields.
- `src/lextypo_db/ingest.py`: CLDF validation, Glottocode / ISO 639-3 checks, and Unicode NFC normalization.
- `src/lextypo_db/colex.py`: Colexification graph computation and IPA Levenshtein cognate similarity.
- `src/lextypo_db/api.py`: FastAPI REST endpoints, FAIR exports (`CSV`, `JSON-LD`, `GraphML`), and static UI serving.
- `src/lextypo_db/static/index.html`: Zero-build interactive web explorer.

## Development Workflow
1. Create a feature branch from `main`:
   ```bash
   git checkout -b feat/your-feature
   ```
2. Install dev dependencies and run the test suite:
   ```bash
   pip install -e ".[dev]"
   pytest -v
   ```
3. Ensure all new endpoints and data transformations include `pytest` coverage and preserve source provenance.
