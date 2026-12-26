"""Colexification and semantic-shift analysis engine."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from sqlalchemy.orm import Session, joinedload

from lextypo_db.models import LexicalForm


@dataclass
class ColexificationEvidence:
    """A single language attestation where two concepts share the same form."""

    language_id: str
    language_name: str
    family: str | None
    ipa: str
    form: str
    source: str


@dataclass
class ColexificationPair:
    """Aggregated colexification link between two concepts across languages."""

    concept_a_id: str
    concept_a_name: str
    concept_a_field: str | None
    concept_b_id: str
    concept_b_name: str
    concept_b_field: str | None
    language_count: int
    family_count: int
    distinct_forms: int
    attestations: list[ColexificationEvidence]


def compute_colexifications(
    session: Session,
    family: str | None = None,
    min_languages: int = 1,
) -> list[ColexificationPair]:
    """Compute concept pairs that share identical normalized IPA forms within a language."""
    query = session.query(LexicalForm).options(
        joinedload(LexicalForm.language),
        joinedload(LexicalForm.concept),
    )
    forms = query.all()

    # Group by (language_id, ipa) -> list[LexicalForm]
    by_lang_ipa: dict[tuple[str, str], list[LexicalForm]] = defaultdict(list)
    for lf in forms:
        if family and (lf.language.family or "").lower() != family.lower():
            continue
        by_lang_ipa[(lf.language_id, lf.ipa)].append(lf)

    pair_evidence: dict[tuple[str, str], dict[str, ColexificationEvidence]] = defaultdict(dict)
    concept_names: dict[str, str] = {}
    concept_fields: dict[str, str | None] = {}

    for (_lang_id, _ipa), group in by_lang_ipa.items():
        # Deduplicate concepts in the same (language, ipa) bucket
        unique_by_concept: dict[str, LexicalForm] = {}
        for lf in group:
            concept_names[lf.concept_id] = lf.concept.name
            concept_fields[lf.concept_id] = lf.concept.semantic_field
            unique_by_concept.setdefault(lf.concept_id, lf)

        if len(unique_by_concept) < 2:
            continue

        for cid_a, cid_b in combinations(sorted(unique_by_concept.keys()), 2):
            lf_a = unique_by_concept[cid_a]
            pair_evidence[(cid_a, cid_b)][lf_a.language_id] = ColexificationEvidence(
                language_id=lf_a.language_id,
                language_name=lf_a.language.name,
                family=lf_a.language.family,
                ipa=lf_a.ipa,
                form=lf_a.form,
                source=lf_a.source,
            )

    results: list[ColexificationPair] = []
    for (cid_a, cid_b), lang_map in pair_evidence.items():
        if len(lang_map) < min_languages:
            continue
        attestations = sorted(lang_map.values(), key=lambda x: x.language_name)
        families = {a.family for a in attestations if a.family}
        distinct_ipa = {a.ipa for a in attestations}
        results.append(
            ColexificationPair(
                concept_a_id=cid_a,
                concept_a_name=concept_names[cid_a],
                concept_a_field=concept_fields.get(cid_a),
                concept_b_id=cid_b,
                concept_b_name=concept_names[cid_b],
                concept_b_field=concept_fields.get(cid_b),
                language_count=len(attestations),
                family_count=len(families),
                distinct_forms=len(distinct_ipa),
                attestations=attestations,
            )
        )

    results.sort(key=lambda p: (-p.language_count, p.concept_a_name, p.concept_b_name))
    return results


def _levenshtein(a: str, b: str) -> int:
    """Compute Levenshtein edit distance between two strings."""
    if len(a) < len(b):
        return _levenshtein(b, a)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        curr = [i + 1]
        for j, cb in enumerate(b):
            curr.append(min(prev[j + 1] + 1, curr[j] + 1, prev[j] + (ca != cb)))
        prev = curr
    return prev[-1]


def ipa_similarity(ipa_a: str, ipa_b: str) -> float:
    """Return normalized Levenshtein similarity in [0.0, 1.0] between two IPA strings."""
    max_len = max(len(ipa_a), len(ipa_b))
    if max_len == 0:
        return 1.0
    return round(1.0 - (_levenshtein(ipa_a, ipa_b) / max_len), 3)


@dataclass
class CognatePair:
    """A pair of attested forms for the same concept with high phonetic similarity."""

    language_a: str
    ipa_a: str
    form_a: str
    language_b: str
    ipa_b: str
    form_b: str
    similarity: float


def find_cognate_candidates(
    session: Session,
    concept_id: str,
    min_similarity: float = 0.5,
) -> list[CognatePair]:
    """Find phonetically similar forms for a given concept across languages."""
    forms = (
        session.query(LexicalForm)
        .options(joinedload(LexicalForm.language))
        .filter(LexicalForm.concept_id == concept_id)
        .all()
    )
    candidates: list[CognatePair] = []
    for lf_a, lf_b in combinations(forms, 2):
        if lf_a.language_id == lf_b.language_id:
            continue
        sim = ipa_similarity(lf_a.ipa, lf_b.ipa)
        if sim >= min_similarity:
            candidates.append(
                CognatePair(
                    language_a=lf_a.language.name,
                    ipa_a=lf_a.ipa,
                    form_a=lf_a.form,
                    language_b=lf_b.language.name,
                    ipa_b=lf_b.ipa,
                    form_b=lf_b.form,
                    similarity=sim,
                )
            )
    candidates.sort(key=lambda c: -c.similarity)
    return candidates
