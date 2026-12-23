# LexTypo-DB

![LexTypo-DB Demo](docs/demo.gif)

A **FAIR-compliant comparative lexical database and colexification explorer** built for historical and typological linguistics, supporting **CLDF** (*Cross-Linguistic Data Formats*) ingestion, Unicode NFC/IPA normalization, provenance tracking, and interactive exploration.

## Features
- **CLDF Wordlist Ingestion & Validation**: Validates `datapackage.json`, `languages.csv`, `parameters.csv`, and `forms.csv`, checks Glottocode (`abcd1234`) and ISO 639-3 (`abc`) formats, and normalizes all linguistic forms and IPA transcriptions to **Unicode NFC**.
- **Colexification Analysis Engine**: Detects concept pairs sharing identical normalized IPA forms within a language (e.g., *hand ↔ arm*, *tree ↔ wood*, *eye ↔ face*) and aggregates attestations across languages and language families.
- **Provenance & FAIR Metadata**: Every lexical form retains its bibliographic source, and the repository includes `CITATION.cff` and a Frictionless `datapackage.json`.
- **FastAPI + Interactive Web UI**: REST API (`/languages`, `/concepts`, `/forms`, `/colexifications`, `/stats`) and a lightweight browser interface for exploring colexifications.
- **Tested & Containerized**: Automated `pytest` suite, GitHub Actions CI, and `Dockerfile`.

## Quickstart

```bash
pip install -e ".[dev]"
python demo.py
pytest -v
uvicorn lextypo_db.api:app --reload
```

### Sample Demo Output (`python demo.py`)
```text
Loaded 7 languages, 12 concepts, 78 forms.

=== Top Colexifications ===
- arm <-> hand [5 langs]: Fijian (/liŋa/), Hawaiian (/lima/), Māori (/ɾiŋa/), Samoan (/lima/), Tahitian (/ɾima/)
- tree <-> wood [5 langs]: Fijian (/kau/), Hawaiian (/laːʔau/), Māori (/ɾaːkau/), Samoan (/laʔau/), Tahitian (/ɾaːʔau/)
- eye <-> face [5 langs]: Fijian (/mata/), Hawaiian (/maka/), Māori (/kanohi/), Samoan (/mata/), Tahitian (/mata/)
- day <-> sun [4 langs]: Fijian (/siŋa/), Hawaiian (/laː/), Māori (/ɾaː/), Tahitian (/mahana/)

=== Cognate Candidates for 'HAND' (IPA similarity >= 0.5) ===
- Samoan (/lima/) <-> Hawaiian (/lima/): 100%
- Tahitian (/ɾima/) <-> Samoan (/lima/): 75%
- Tahitian (/ɾima/) <-> Hawaiian (/lima/): 75%
```

Then open `http://127.0.0.1:8000` in your browser (or `http://127.0.0.1:8000/docs` for the OpenAPI documentation).

## Docker

```bash
docker build -t lextypo-db .
docker run -p 8000:8000 lextypo-db
```
