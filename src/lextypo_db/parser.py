"""Fieldnote-to-CLDF parser with human-in-the-loop review support."""

import re
from dataclasses import dataclass
from lextypo_db.ingest import normalize_text

# Matches lines like: "Tahitian: rima 'hand, arm' /ɾima/ [Fieldnotes2026]"
FIELDNOTE_RE = re.compile(
    r"^\s*(?P<lang>[A-Za-zÀ-ÿĀ-žʻ'\-\s]+?)\s*:\s*"
    r"(?P<form>[^\s'/\"\[<]+)\s+"
    r"['\"](?P<concepts>[^'\"]+)['\"]"
    r"(?:\s*/(?P<ipa>[^/]+)/)?"
    r"(?:\s*\[(?P<source>[^\]]+)\])?",
    re.UNICODE,
)


@dataclass
class ParsedFormCandidate:
    """A candidate lexical form extracted from raw fieldnotes for human review."""

    language_name: str
    concept_name: str
    form: str
    ipa: str
    source: str
    confidence: float


def parse_fieldnotes(text: str) -> list[ParsedFormCandidate]:
    """Extract structured CLDF form candidates from raw dictionary/fieldnote lines."""
    candidates: list[ParsedFormCandidate] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = FIELDNOTE_RE.match(line)
        if not match:
            continue

        lang = normalize_text(match.group("lang"))
        form = normalize_text(match.group("form"))
        ipa = normalize_text(match.group("ipa") or form)
        source = normalize_text(match.group("source") or "Fieldnotes")
        concepts = [normalize_text(c) for c in match.group("concepts").split(",") if c.strip()]

        confidence = 0.95 if match.group("ipa") else 0.80
        for concept in concepts:
            candidates.append(
                ParsedFormCandidate(
                    language_name=lang,
                    concept_name=concept,
                    form=form,
                    ipa=ipa,
                    source=source,
                    confidence=confidence,
                )
            )
    return candidates
