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
    concept_b_id: str
    concept_b_name: str
    language_count: int
    family_count: int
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

    for (_lang_id, _ipa), group in by_lang_ipa.items():
        # Deduplicate concepts in the same (language, ipa) bucket
        unique_by_concept: dict[str, LexicalForm] = {}
        for lf in group:
            concept_names[lf.concept_id] = lf.concept.name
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
        results.append(
            ColexificationPair(
                concept_a_id=cid_a,
                concept_a_name=concept_names[cid_a],
                concept_b_id=cid_b,
                concept_b_name=concept_names[cid_b],
                language_count=len(attestations),
                family_count=len(families),
                attestations=attestations,
            )
        )

    results.sort(key=lambda p: (-p.language_count, p.concept_a_name, p.concept_b_name))
    return results
