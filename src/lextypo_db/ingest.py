"""CLDF Wordlist validation, Unicode normalization, and database ingestion."""

import csv
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from sqlalchemy.orm import Session

from lextypo_db.models import Concept, Language, LexicalForm

GLOTTOCODE_RE = re.compile(r"^[a-z]{4}[0-9]{4}$")
ISO639P3_RE = re.compile(r"^[a-z]{3}$")


def normalize_text(value: str) -> str:
    """Normalize linguistic strings to Unicode NFC and strip surrounding whitespace."""
    return unicodedata.normalize("NFC", value.strip())


def validate_glottocode(code: str | None) -> bool:
    """Return True if the Glottocode matches the standard 4-letter + 4-digit format."""
    if not code:
        return True
    return bool(GLOTTOCODE_RE.match(code.strip()))


def validate_iso639p3(code: str | None) -> bool:
    """Return True if the ISO 639-3 code matches the 3-lowercase-letter format."""
    if not code:
        return True
    return bool(ISO639P3_RE.match(code.strip()))


@dataclass
class IngestReport:
    """Summary of a CLDF ingestion run."""

    languages_loaded: int
    concepts_loaded: int
    forms_loaded: int
    warnings: list[str]


def ingest_cldf_directory(cldf_dir: Path, session: Session, clear_existing: bool = True) -> IngestReport:
    """Validate and load a CLDF Wordlist directory into the database."""
    cldf_path = Path(cldf_dir)
    datapackage_file = cldf_path / "datapackage.json"
    if not datapackage_file.exists():
        raise FileNotFoundError(f"Missing CLDF metadata file: {datapackage_file}")

    with datapackage_file.open("r", encoding="utf-8") as f:
        json.load(f)

    languages_file = cldf_path / "languages.csv"
    parameters_file = cldf_path / "parameters.csv"
    forms_file = cldf_path / "forms.csv"

    for required in (languages_file, parameters_file, forms_file):
        if not required.exists():
            raise FileNotFoundError(f"Missing required CLDF table: {required}")

    if clear_existing:
        session.query(LexicalForm).delete()
        session.query(Language).delete()
        session.query(Concept).delete()
        session.commit()

    warnings: list[str] = []
    lang_ids: set[str] = set()
    concept_ids: set[str] = set()

    with languages_file.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            glotto = row.get("Glottocode", "").strip() or None
            iso = row.get("ISO639P3code", "").strip() or None
            if not validate_glottocode(glotto):
                warnings.append(f"Invalid Glottocode '{glotto}' for language '{row['ID']}'")
            if not validate_iso639p3(iso):
                warnings.append(f"Invalid ISO 639-3 '{iso}' for language '{row['ID']}'")

            lang = Language(
                id=row["ID"].strip(),
                name=normalize_text(row["Name"]),
                glottocode=glotto,
                iso639p3=iso,
                family=normalize_text(row.get("Family", "")) or None,
                latitude=float(row["Latitude"]) if row.get("Latitude") else None,
                longitude=float(row["Longitude"]) if row.get("Longitude") else None,
            )
            session.add(lang)
            lang_ids.add(lang.id)

    with parameters_file.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            concept = Concept(
                id=row["ID"].strip(),
                name=normalize_text(row["Name"]),
                concepticon_id=row.get("Concepticon_ID", "").strip() or None,
                semantic_field=normalize_text(row.get("Semantic_Field", "")) or None,
            )
            session.add(concept)
            concept_ids.add(concept.id)

    forms_count = 0
    with forms_file.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            lid = row["Language_ID"].strip()
            cid = row["Parameter_ID"].strip()
            if lid not in lang_ids:
                warnings.append(f"Skipping form '{row['ID']}': unknown Language_ID '{lid}'")
                continue
            if cid not in concept_ids:
                warnings.append(f"Skipping form '{row['ID']}': unknown Parameter_ID '{cid}'")
                continue

            form_text = normalize_text(row["Form"])
            ipa_text = normalize_text(row.get("IPA") or form_text)
            lexical_form = LexicalForm(
                id=row["ID"].strip(),
                language_id=lid,
                concept_id=cid,
                form=form_text,
                ipa=ipa_text,
                source=normalize_text(row.get("Source", "Unknown")),
            )
            session.add(lexical_form)
            forms_count += 1

    session.commit()
    return IngestReport(
        languages_loaded=len(lang_ids),
        concepts_loaded=len(concept_ids),
        forms_loaded=forms_count,
        warnings=warnings,
    )
