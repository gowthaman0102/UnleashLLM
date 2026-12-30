"""Deterministic dimension scoring and LLM-assisted M:N commitment-to-evidence matching."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import logging
import re
from uuid import UUID

from pydantic import ValidationError

from app.ai.base import LLMGenerationRequest, LLMProvider
from app.ai.exceptions import (
    LLMConfigurationError,
    LLMConnectionError,
    LLMError,
    LLMModelNotFoundError,
)
from app.ai.matching_prompts import (
    MATCHING_JSON_SCHEMA,
    MATCHING_PROMPT_VERSION,
    MATCHING_SCHEMA_VERSION,
    MATCHING_SYSTEM_PROMPT,
    build_matching_user_prompt,
)
from app.ai.matching_schemas import RawMatchingResponse
from app.core.config import settings
from app.models.commitment import Commitment
from app.models.evidence import Evidence
from app.services.accountability_units import compare_units_and_convert

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "shall",
        "will",
        "within",
        "project",
        "environmental",
        "monitoring",
        "report",
        "reported",
        "site",
        "area",
    }
)


def _tokens(text: str | None) -> set[str]:
    if not text:
        return set()
    return {t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS}


def _text_similarity(a: str | None, b: str | None) -> float:
    ta = _tokens(a)
    tb = _tokens(b)
    if not ta or not tb:
        return 0.0
    overlap = len(ta & tb)
    denom = min(len(ta), len(tb))
    return overlap / denom if denom > 0 else 0.0


@dataclass(frozen=True)
class DeterministicMatchSignals:
    """Deterministic compatibility breakdown for one (commitment, evidence) pair."""

    score: Decimal
    matched_dimensions: dict[str, object]
    mismatch_reasons: list[str]
    is_plausible_candidate: bool


@dataclass(frozen=True)
class EvaluatedMatchCandidate:
    """Validated M:N match candidate ready for PostgreSQL persistence."""

    commitment_id: UUID
    evidence_id: UUID
    match_status: str
    match_score: Decimal
    matched_dimensions: dict[str, object]
    mismatch_reasons: list[str]
    explanation: str
    source_citations: list[dict[str, object]]
    ai_snapshot: dict[str, object]
    model_name: str


def compute_deterministic_match_signals(
    commitment: Commitment,
    evidence: Evidence,
) -> DeterministicMatchSignals:
    """Score alignment deterministically across category, entity, location, period, and units."""
    reasons: list[str] = []
    score = Decimal("0.0")

    c_cat = (commitment.category or "").strip().lower()
    e_cat = (evidence.category or "").strip().lower()
    if c_cat and e_cat:
        if c_cat == e_cat:
            category_match: bool | None = True
            score += Decimal("0.35")
        elif c_cat != "other_environmental" and e_cat != "other_environmental":
            category_match = False
            reasons.append(f"category_mismatch:{c_cat}!={e_cat}")
        else:
            category_match = None
    else:
        category_match = None

    entity_sim = _text_similarity(
        commitment.responsible_entity, evidence.responsible_entity
    )
    if commitment.responsible_entity and evidence.responsible_entity:
        if entity_sim >= 0.4:
            entity_match: bool | None = True
            score += Decimal("0.15")
        else:
            entity_match = False
            reasons.append("responsible_entity_mismatch")
    else:
        entity_match = None

    loc_sim = _text_similarity(commitment.location, evidence.location)
    if commitment.location and evidence.location:
        if loc_sim >= 0.35:
            location_match: bool | None = True
            score += Decimal("0.15")
        else:
            location_match = False
            reasons.append("location_mismatch")
    else:
        location_match = None

    unit_compatible: bool | None = None
    if commitment.unit is not None or evidence.unit is not None:
        unit_cmp = compare_units_and_convert(
            commitment.unit, evidence.measured_value, evidence.unit
        )
        unit_compatible = unit_cmp.compatible
        if unit_cmp.compatible:
            score += Decimal("0.15")
        elif commitment.unit and evidence.unit:
            reasons.append(unit_cmp.reason or "incompatible_units")

    c_deadline = commitment.original_deadline
    ev_date = evidence.reporting_period_end or evidence.evidence_date
    period_match: bool | None = None
    if c_deadline is not None and ev_date is not None:
        if ev_date <= c_deadline:
            period_match = True
            score += Decimal("0.10")
        else:
            period_match = False
            reasons.append("evidence_dated_after_deadline")

    c_text = " ".join(
        p
        for p in (
            commitment.statement,
            commitment.normalized_description,
            commitment.expected_outcome,
            commitment.required_activity,
        )
        if p
    )
    e_text = " ".join(
        p
        for p in (
            evidence.title,
            evidence.description,
            evidence.reported_activity,
            evidence.source_quote,
        )
        if p
    )
    text_sim = _text_similarity(c_text, e_text)
    score += Decimal(str(round(min(text_sim, 1.0) * 0.25, 4)))

    if evidence.evidence_tier == "activity_reported":
        reasons.append("self_reported_activity_only")
    if evidence.review_status != "approved":
        reasons.append("evidence_pending_human_verification")

    clamped = min(Decimal("1.0000"), score.quantize(Decimal("0.0001")))
    strong_structural_match = (
        (location_match is True and unit_compatible is True)
        or (entity_match is True and unit_compatible is True)
        or (location_match is True and text_sim >= 0.15)
    )
    is_plausible = category_match is True or text_sim >= 0.25 or strong_structural_match
    if category_match is False and text_sim < 0.35 and not strong_structural_match:
        is_plausible = False

    dimensions = {
        "category_match": category_match,
        "entity_match": entity_match,
        "location_match": location_match,
        "period_match": period_match,
        "unit_compatible": unit_compatible,
        "frequency_applicable": bool(commitment.frequency),
        "text_overlap": round(text_sim, 4),
        "evidence_tier": evidence.evidence_tier,
        "evidence_reviewed": evidence.review_status == "approved",
    }
    return DeterministicMatchSignals(
        score=clamped,
        matched_dimensions=dimensions,
        mismatch_reasons=list(dict.fromkeys(reasons)),
        is_plausible_candidate=is_plausible,
    )


def _enforce_deterministic_match_guardrails(
    proposed_status: str,
    signals: DeterministicMatchSignals,
    commitment: Commitment,
    evidence: Evidence,
) -> tuple[str, list[str]]:
    """Prevent AI from overclaiming 'supports' when deterministic prerequisites fail."""
    status = proposed_status
    reasons = list(signals.mismatch_reasons)

    if status == "supports":
        if evidence.evidence_tier == "activity_reported" and (
            commitment.target_quantity is not None or commitment.expected_outcome
        ):
            status = "partial_support"
        elif signals.matched_dimensions.get("unit_compatible") is False and (
            commitment.target_quantity is not None
            and evidence.measured_value is not None
        ):
            status = "partial_support"
        elif commitment.target_quantity is not None and evidence.measured_value is None:
            status = "insufficient_evidence"
            reasons.append("missing_quantitative_measurement_in_evidence")

    return status, list(dict.fromkeys(reasons))


def _default_heuristic_status(
    signals: DeterministicMatchSignals,
    commitment: Commitment,
    evidence: Evidence,
) -> tuple[str, str]:
    """Fallback deterministic match classification if LLM skips a plausible candidate."""
    if evidence.evidence_tier == "activity_reported":
        return (
            "partial_support",
            "Deterministic screening matched activity-level report; outcome verification pending human review.",
        )
    if commitment.target_quantity is not None and evidence.measured_value is None:
        return (
            "insufficient_evidence",
            "Relevant evidence category/topic identified, but numeric measurement is missing.",
        )
    if signals.matched_dimensions.get("unit_compatible") is False:
        return (
            "partial_support",
            "Topically aligned evidence with differing measurement units requiring human review.",
        )
    return (
        "partial_support" if signals.score < Decimal("0.6500") else "supports",
        "Matched on environmental category and metadata signals; requires human verification.",
    )


def _build_citations(evidence: Evidence) -> list[dict[str, object]]:
    if evidence.source_references:
        return list(evidence.source_references)
    return [
        {
            "document_id": str(evidence.source_document_id)
            if evidence.source_document_id
            else None,
            "page_number": evidence.source_page,
            "source_section_ref": evidence.source_section_ref,
            "quote": evidence.source_quote,
        }
    ]


def evaluate_project_matches(
    *,
    approved_commitments: list[Commitment],
    active_evidence: list[Evidence],
    llm_provider: LLMProvider,
    max_candidates_per_commitment: int = 5,
) -> tuple[list[EvaluatedMatchCandidate], int, str | None, str | None]:
    """Evaluate M:N candidate links for approved commitments against active non-rejected evidence."""
    eligible_evidence = [
        ev for ev in active_evidence if ev.is_active and ev.review_status != "rejected"
    ]
    if not approved_commitments or not eligible_evidence:
        return [], 0, None, None

    results: list[EvaluatedMatchCandidate] = []
    ai_succeeded = 0
    llm_failures = 0
    last_error_code: str | None = None
    last_public_error: str | None = None

    for commitment in approved_commitments:
        scored: list[tuple[Evidence, DeterministicMatchSignals]] = []
        for ev in eligible_evidence:
            sig = compute_deterministic_match_signals(commitment, ev)
            if sig.is_plausible_candidate:
                scored.append((ev, sig))
        scored.sort(key=lambda pair: pair[1].score, reverse=True)
        top_candidates = scored[:max_candidates_per_commitment]
        if not top_candidates:
            continue

        evidence_by_id = {ev.id: (ev, sig) for ev, sig in top_candidates}
        commitment_payload = {
            "commitment_id": str(commitment.id),
            "statement": commitment.statement,
            "normalized_description": commitment.normalized_description,
            "category": commitment.category,
            "responsible_entity": commitment.responsible_entity,
            "target_quantity": str(commitment.target_quantity)
            if commitment.target_quantity is not None
            else None,
            "unit": commitment.unit,
            "original_deadline": commitment.original_deadline.isoformat()
            if commitment.original_deadline
            else None,
            "frequency": commitment.frequency,
            "location": commitment.location,
            "expected_outcome": commitment.expected_outcome,
        }
        cand_payload = [
            {
                "evidence_id": str(ev.id),
                "title": ev.title,
                "evidence_tier": ev.evidence_tier,
                "category": ev.category,
                "reported_activity": ev.reported_activity,
                "measured_value": str(ev.measured_value)
                if ev.measured_value is not None
                else None,
                "unit": ev.unit,
                "evidence_date": ev.evidence_date.isoformat()
                if ev.evidence_date
                else None,
                "reporting_period_start": ev.reporting_period_start.isoformat()
                if ev.reporting_period_start
                else None,
                "reporting_period_end": ev.reporting_period_end.isoformat()
                if ev.reporting_period_end
                else None,
                "responsible_entity": ev.responsible_entity,
                "location": ev.location,
                "source_quote": ev.source_quote,
                "review_status": ev.review_status,
            }
            for ev, _ in top_candidates
        ]

        ai_by_ev: dict[UUID, tuple[str, str, list[str]]] = {}
        used_model = llm_provider.model_name
        try:
            response = llm_provider.generate_structured(
                LLMGenerationRequest(
                    system_prompt=MATCHING_SYSTEM_PROMPT,
                    user_prompt=build_matching_user_prompt(
                        commitment_payload=commitment_payload,
                        candidate_evidences=cand_payload,
                    ),
                    json_schema=MATCHING_JSON_SCHEMA,
                    temperature=0.0,
                    max_input_tokens=settings.llm_max_input_tokens,
                    max_output_tokens=settings.llm_max_output_tokens,
                )
            )
            used_model = response.model
            ai_succeeded += 1
            parsed = RawMatchingResponse.model_validate(response.parsed_json)
            for item in parsed.matches:
                if item.evidence_id in evidence_by_id:
                    ai_by_ev[item.evidence_id] = (
                        item.match_status,
                        item.explanation,
                        item.mismatch_reasons,
                    )
        except (LLMModelNotFoundError, LLMConfigurationError) as exc:
            raise exc
        except LLMConnectionError as exc:
            if ai_succeeded == 0:
                raise exc
            llm_failures += 1
            last_error_code = exc.code
            last_public_error = exc.public_message
            logger.warning(
                "LLM connection lost mid-run on commitment %s: %s",
                commitment.id,
                exc,
            )
        except (LLMError, ValidationError) as exc:
            llm_failures += 1
            last_error_code = (
                exc.code if isinstance(exc, LLMError) else "LLM_SCHEMA_VALIDATION_ERROR"
            )
            last_public_error = (
                exc.public_message
                if isinstance(exc, LLMError)
                else "AI matching output failed validation; deterministic matching applied."
            )
            logger.warning(
                "LLM matching fallback triggered for commitment %s: %s",
                commitment.id,
                exc,
            )

        for ev, sig in top_candidates:
            if ev.id in ai_by_ev:
                proposed_status, ai_expl, ai_reasons = ai_by_ev[ev.id]
            else:
                proposed_status, ai_expl = _default_heuristic_status(
                    sig, commitment, ev
                )
                ai_reasons = []

            final_status, guard_reasons = _enforce_deterministic_match_guardrails(
                proposed_status, sig, commitment, ev
            )
            combined_reasons = list(dict.fromkeys([*guard_reasons, *ai_reasons]))
            results.append(
                EvaluatedMatchCandidate(
                    commitment_id=commitment.id,
                    evidence_id=ev.id,
                    match_status=final_status,
                    match_score=sig.score,
                    matched_dimensions=sig.matched_dimensions,
                    mismatch_reasons=combined_reasons,
                    explanation=ai_expl,
                    source_citations=_build_citations(ev),
                    ai_snapshot={
                        "proposed_status": proposed_status,
                        "final_status": final_status,
                        "explanation": ai_expl,
                        "mismatch_reasons": combined_reasons,
                        "deterministic_score": str(sig.score),
                        "prompt_version": MATCHING_PROMPT_VERSION,
                        "schema_version": MATCHING_SCHEMA_VERSION,
                    },
                    model_name=used_model,
                )
            )

    return results, llm_failures, last_error_code, last_public_error
