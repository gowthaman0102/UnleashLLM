"""Deterministic validation, normalization, source verification, and deduplication."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re
from uuid import UUID

from app.ai.prompts import COMMITMENT_CATEGORIES, PROMPT_VERSION, SCHEMA_VERSION
from app.ai.schemas import (
    RawExtractedCommitment,
    RawSourceReference,
    ValidatedCommitmentCandidate,
    ValidationResult,
    VerifiedSourceReference,
)
from app.services.commitment_chunking import (
    DocumentChunk,
    PageRecordLike,
    SourceBlockSlice,
    format_source_section_ref,
)

_UNIT_ALIASES: dict[str, str] = {
    "%": "%",
    "pct": "%",
    "percent": "%",
    "percentage": "%",
    "tree": "trees",
    "trees": "trees",
    "sapling": "saplings",
    "saplings": "saplings",
    "ha": "hectares",
    "hectare": "hectares",
    "hectares": "hectares",
    "acre": "acres",
    "acres": "acres",
    "sq m": "m2",
    "sqm": "m2",
    "m2": "m2",
    "m²": "m2",
    "square meter": "m2",
    "square meters": "m2",
    "square metre": "m2",
    "square metres": "m2",
    "sq km": "km2",
    "km2": "km2",
    "m": "m",
    "meter": "m",
    "meters": "m",
    "metre": "m",
    "metres": "m",
    "km": "km",
    "kilometer": "km",
    "kilometers": "km",
    "kilometre": "km",
    "kilometres": "km",
    "l": "liters",
    "liter": "liters",
    "liters": "liters",
    "litre": "liters",
    "litres": "liters",
    "kl": "kL",
    "kiloliter": "kL",
    "kiloliters": "kL",
    "kilolitre": "kL",
    "kilolitres": "kL",
    "kld": "KLD",
    "mld": "MLD",
    "m3": "m3",
    "m³": "m3",
    "cubic meter": "m3",
    "cubic meters": "m3",
    "cubic metre": "m3",
    "cubic metres": "m3",
    "mg/l": "mg/L",
    "mg/nm3": "mg/Nm3",
    "ug/m3": "ug/m3",
    "µg/m3": "ug/m3",
    "ppm": "ppm",
    "db(a)": "dB(A)",
    "dba": "dB(A)",
    "db": "dB",
    "w": "W",
    "kw": "kW",
    "mw": "MW",
    "kwh": "kWh",
    "mwh": "MWh",
    "g": "g",
    "kg": "kg",
    "tonne": "tonnes",
    "tonnes": "tonnes",
    "ton": "tonnes",
    "tons": "tonnes",
    "mt": "tonnes",
    "tpd": "TPD",
    "tpa": "TPA",
    "day": "days",
    "days": "days",
    "month": "months",
    "months": "months",
    "year": "years",
    "years": "years",
}

_CATEGORY_SYNONYMS: dict[str, str] = {
    "afforestation_and_greenbelt": "afforestation_and_greenbelt",
    "afforestation_and_greenbelt_development": "afforestation_and_greenbelt",
    "afforestation": "afforestation_and_greenbelt",
    "greenbelt": "afforestation_and_greenbelt",
    "greenbelt_development": "afforestation_and_greenbelt",
    "tree_planting": "afforestation_and_greenbelt",
    "plantation": "afforestation_and_greenbelt",
    "water_conservation": "water_conservation",
    "water_conservation_and_rainwater_harvesting": "water_conservation",
    "rainwater_harvesting": "water_conservation",
    "air_pollution_control": "air_pollution_control",
    "air_quality": "air_pollution_control",
    "emission_control": "air_pollution_control",
    "emissions_control": "air_pollution_control",
    "water_pollution_prevention": "water_pollution_prevention",
    "effluent_treatment": "water_pollution_prevention",
    "wastewater_management": "water_pollution_prevention",
    "waste_management": "waste_management",
    "solid_waste_management": "waste_management",
    "hazardous_waste_management": "hazardous_waste_management",
    "hazardous_waste": "hazardous_waste_management",
    "biodiversity_and_wildlife": "biodiversity_and_wildlife",
    "biodiversity_and_wildlife_protection": "biodiversity_and_wildlife",
    "biodiversity": "biodiversity_and_wildlife",
    "wildlife_protection": "biodiversity_and_wildlife",
    "soil_conservation": "soil_conservation",
    "soil_erosion_control": "soil_conservation",
    "environmental_monitoring": "environmental_monitoring",
    "monitoring": "environmental_monitoring",
    "renewable_energy": "renewable_energy",
    "renewable_energy_and_energy_efficiency": "renewable_energy",
    "energy_efficiency": "renewable_energy",
    "noise_pollution_control": "noise_pollution_control",
    "noise_control": "noise_pollution_control",
    "community_health_and_safety": "community_health_and_safety",
    "community_health_and_environmental_safety": "community_health_and_safety",
    "rehabilitation_and_resettlement": "rehabilitation_and_resettlement",
    "environmental_compliance_reporting": "environmental_compliance_reporting",
    "compliance_reporting": "environmental_compliance_reporting",
    "other_environmental": "other_environmental",
    "other_environmental_commitments": "other_environmental",
    "other": "other_environmental",
}

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%B %d, %Y",
    "%b %d, %Y",
    "%d %B %Y",
    "%d %b %Y",
)

_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "into",
    "is",
    "must",
    "of",
    "on",
    "or",
    "shall",
    "should",
    "that",
    "the",
    "to",
    "will",
    "with",
}


def normalize_unit(unit: str | None) -> tuple[str | None, bool]:
    """Deterministically normalize physical/monitoring units."""
    if unit is None:
        return None, False
    cleaned = re.sub(r"\s+", " ", unit.strip())
    if not cleaned:
        return None, False
    mapped = _UNIT_ALIASES.get(cleaned.lower())
    if mapped is not None:
        return mapped[:50], mapped != cleaned
    return cleaned[:50], False


def normalize_category(category: str | None) -> str:
    """Normalize known environmental commitment categories while keeping custom valid domains."""
    if not category:
        return "other_environmental"
    slug = re.sub(r"[^a-z0-9]+", "_", category.strip().lower()).strip("_")
    if not slug:
        return "other_environmental"
    if slug in _CATEGORY_SYNONYMS:
        return _CATEGORY_SYNONYMS[slug]
    if slug in COMMITMENT_CATEGORIES:
        return slug
    return slug[:100]


def parse_deadline(
    raw_deadline: str | None,
) -> tuple[date | None, str | None, list[str]]:
    """Parse exact calendar dates without inventing missing day or month fields."""
    if raw_deadline is None:
        return None, None, ["missing_deadline"]
    cleaned = re.sub(r"\s+", " ", raw_deadline.strip())
    if not cleaned:
        return None, None, ["missing_deadline"]
    for fmt in _DATE_FORMATS:
        try:
            parsed = datetime.strptime(cleaned, fmt).date()
            return parsed, cleaned[:255], []
        except ValueError:
            continue
    return None, cleaned[:255], ["non_exact_deadline"]


def _normalize_with_map(text: str) -> tuple[str, list[int]]:
    """Collapse runs of whitespace to single spaces and record original indices."""
    chars: list[str] = []
    index_map: list[int] = []
    in_space = False
    for idx, ch in enumerate(text):
        if ch.isspace():
            if chars and not in_space:
                chars.append(" ")
                index_map.append(idx)
                in_space = True
        else:
            chars.append(ch)
            index_map.append(idx)
            in_space = False
    if chars and chars[-1] == " ":
        chars.pop()
        index_map.pop()
    return "".join(chars), index_map


def locate_quote_offsets(
    page_text: str, quote: str, *, preferred_start: int = 0
) -> tuple[int, int] | None:
    """Locate a quote verbatim or whitespace-normalized inside page_text."""
    if not page_text or not quote:
        return None
    stripped_quote = quote.strip()
    if not stripped_quote:
        return None

    # Enforce minimum length unless matching the entire short page text
    if len(stripped_quote) < 8 and stripped_quote != page_text.strip():
        return None

    exact_idx = page_text.find(stripped_quote, max(0, preferred_start))
    if exact_idx == -1 and preferred_start > 0:
        exact_idx = page_text.find(stripped_quote)
    if exact_idx != -1:
        return exact_idx, exact_idx + len(stripped_quote)

    lower_page = page_text.lower()
    lower_quote = stripped_quote.lower()
    ci_idx = lower_page.find(lower_quote, max(0, preferred_start))
    if ci_idx == -1 and preferred_start > 0:
        ci_idx = lower_page.find(lower_quote)
    if ci_idx != -1:
        return ci_idx, ci_idx + len(stripped_quote)

    norm_page, idx_map = _normalize_with_map(page_text)
    norm_quote, _ = _normalize_with_map(stripped_quote)
    if len(norm_quote) < 8 and norm_quote != norm_page:
        return None
    norm_pos = norm_page.lower().find(norm_quote.lower())
    if norm_pos == -1:
        return None
    start_orig = idx_map[norm_pos]
    end_norm_idx = norm_pos + len(norm_quote) - 1
    end_orig = idx_map[end_norm_idx] + 1
    return start_orig, end_orig


def _resolve_target_page(
    ref: RawSourceReference,
    *,
    chunk: DocumentChunk,
    pages_by_key: dict[tuple[int, str | None, int | None], list[PageRecordLike]],
) -> tuple[PageRecordLike | SourceBlockSlice | None, int]:
    """Resolve a RawSourceReference strictly against real document pages in the run."""
    block_map = {block.block_ref: block for block in chunk.blocks}
    if ref.block_ref in block_map:
        blk = block_map[ref.block_ref]
        if blk.page_number == ref.page_number:
            return blk, blk.char_start

    # Fallback within chunk only if page_number (and section when specified) match
    for blk in chunk.blocks:
        if blk.page_number != ref.page_number:
            continue
        if ref.source_section and blk.source_section != ref.source_section:
            continue
        if (
            ref.source_section_index is not None
            and blk.source_section_index is not None
            and blk.source_section_index != ref.source_section_index
        ):
            continue
        return blk, blk.char_start

    # Fallback across document pages of this run if page_number & section match
    exact_key = (ref.page_number, ref.source_section, ref.source_section_index)
    if exact_key in pages_by_key:
        return pages_by_key[exact_key][0], 0
    for (p_num, sec, sec_idx), page_list in pages_by_key.items():
        if p_num != ref.page_number:
            continue
        if ref.source_section and sec != ref.source_section:
            continue
        if (
            ref.source_section_index is not None
            and sec_idx is not None
            and sec_idx != ref.source_section_index
        ):
            continue
        return page_list[0], 0
    return None, 0


def verify_source_references(
    raw_refs: list[RawSourceReference],
    *,
    document_id: UUID,
    document_extraction_run_id: UUID,
    chunk: DocumentChunk,
    pages_in_run: list[PageRecordLike],
) -> tuple[list[VerifiedSourceReference], list[str]]:
    """Verify every source reference against real DocumentPage rows and verbatim text."""
    pages_by_key: dict[tuple[int, str | None, int | None], list[PageRecordLike]] = {}
    for page in pages_in_run:
        key = (page.page_number, page.source_section, page.source_section_index)
        pages_by_key.setdefault(key, []).append(page)

    verified: list[VerifiedSourceReference] = []
    seen_keys: set[tuple[UUID, int, int]] = set()
    errors: list[str] = []

    for ref in raw_refs:
        resolved, preferred_start = _resolve_target_page(
            ref, chunk=chunk, pages_by_key=pages_by_key
        )
        if resolved is None:
            errors.append(
                f"Source reference block '{ref.block_ref}' / page {ref.page_number} does not exist in document run."
            )
            continue

        if isinstance(resolved, SourceBlockSlice):
            page_id = resolved.document_page_id
            page_doc_id = resolved.document_id
            page_run_id = resolved.extraction_run_id
            page_num = resolved.page_number
            sec = resolved.source_section
            sec_idx = resolved.source_section_index
            sec_ref = resolved.source_section_ref
            page_text = resolved.full_page_text
        else:
            page_id = resolved.id
            page_doc_id = resolved.document_id
            page_run_id = resolved.extraction_run_id
            page_num = resolved.page_number
            sec = resolved.source_section
            sec_idx = resolved.source_section_index
            sec_ref = format_source_section_ref(page_num, sec, sec_idx)
            page_text = resolved.extracted_text

        if page_doc_id != document_id or page_run_id != document_extraction_run_id:
            errors.append("Source reference belongs to a different document or run.")
            continue

        offsets = locate_quote_offsets(
            page_text, ref.quote, preferred_start=preferred_start
        )
        if offsets is None:
            errors.append(
                f"Quoted excerpt not found on {sec_ref} of extracted document."
            )
            continue

        char_start, char_end = offsets
        dedup_key = (page_id, char_start, char_end)
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)
        verbatim_quote = page_text[char_start:char_end].strip() or ref.quote.strip()

        verified.append(
            VerifiedSourceReference(
                document_id=document_id,
                extraction_run_id=document_extraction_run_id,
                document_page_id=page_id,
                page_number=page_num,
                source_section=sec,
                source_section_index=sec_idx,
                source_section_ref=sec_ref,
                quote=verbatim_quote,
                char_start=char_start,
                char_end=char_end,
            )
        )

    return verified, errors


def validate_and_normalize_candidate(
    raw: RawExtractedCommitment,
    *,
    document_id: UUID,
    document_extraction_run_id: UUID,
    chunk: DocumentChunk,
    pages_in_run: list[PageRecordLike],
    model_name: str,
    extraction_timestamp: datetime,
) -> tuple[ValidatedCommitmentCandidate | None, ValidationResult]:
    """Deterministically validate and normalize one LLM candidate."""
    flags: list[str] = []
    rejections: list[str] = []

    verified_refs, ref_errors = verify_source_references(
        raw.source_references,
        document_id=document_id,
        document_extraction_run_id=document_extraction_run_id,
        chunk=chunk,
        pages_in_run=pages_in_run,
    )
    if ref_errors:
        flags.append("partial_unverified_source_reference")
    if not verified_refs:
        rejections.extend(ref_errors or ["No verified source reference found."])
        return None, ValidationResult(
            is_valid=False, flags=flags, rejection_reasons=rejections
        )

    target_qty = raw.target_value
    if target_qty is not None:
        if target_qty < Decimal("0"):
            flags.append("negative_target_cleared")
            target_qty = None
        else:
            try:
                target_qty = target_qty.quantize(Decimal("0.000001"))
            except InvalidOperation:
                flags.append("target_precision_overflow")
                target_qty = None

    unit, unit_normalized = normalize_unit(raw.target_unit)
    if unit_normalized:
        flags.append("unit_normalized")

    original_deadline, deadline_text, deadline_flags = parse_deadline(raw.deadline)
    flags.extend(deadline_flags)

    if raw.responsible_organization is None:
        flags.append("missing_responsible_party")
    if raw.commitment_type == "ambiguous":
        flags.append("ambiguous_commitment")
    elif raw.commitment_type == "conditional":
        flags.append("conditional_commitment")

    category = normalize_category(raw.category)
    confidence = Decimal(str(round(raw.confidence, 4))).quantize(Decimal("0.0001"))
    primary = verified_refs[0]

    candidate = ValidatedCommitmentCandidate(
        statement=raw.statement,
        normalized_description=raw.normalized_description or raw.statement,
        commitment_type=raw.commitment_type,
        category=category,
        responsible_entity=(
            raw.responsible_organization[:255] if raw.responsible_organization else None
        ),
        responsible_department=(
            raw.responsible_department[:255] if raw.responsible_department else None
        ),
        target_quantity=target_qty,
        unit=unit,
        original_deadline=original_deadline,
        deadline_text=deadline_text,
        frequency=raw.frequency[:100] if raw.frequency else None,
        location=raw.location[:255] if raw.location else None,
        required_activity=raw.normalized_description or raw.statement,
        expected_outcome=None,
        confidence=confidence,
        ambiguous_or_missing=list(dict.fromkeys(raw.ambiguous_or_missing)),
        validation_flags=list(dict.fromkeys(flags)),
        source_references=verified_refs,
        source_page=primary.page_number,
        source_quote=primary.quote,
        source_section_ref=primary.source_section_ref,
        source_char_start=primary.char_start,
        source_char_end=primary.char_end,
        document_page_id=primary.document_page_id,
        review_status="pending_review",
        model_name=model_name,
        prompt_version=PROMPT_VERSION,
        schema_version=SCHEMA_VERSION,
        extraction_timestamp=extraction_timestamp,
    )
    return candidate, ValidationResult(is_valid=True, flags=candidate.validation_flags)


def _normalize_statement_key(statement: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", statement.lower()).strip()


def _meaningful_tokens(statement: str) -> set[str]:
    tokens = set(re.findall(r"[a-z0-9]+", statement.lower()))
    return {t for t in tokens if t not in _STOPWORDS}


def _are_duplicate_commitments(
    left: ValidatedCommitmentCandidate, right: ValidatedCommitmentCandidate
) -> bool:
    left_norm = _normalize_statement_key(left.statement)
    right_norm = _normalize_statement_key(right.statement)
    if left_norm == right_norm:
        return True

    # Never collapse obligations with differing quantitative targets, units, or deadlines
    if left.target_quantity != right.target_quantity:
        return False
    if (left.unit or "").lower() != (right.unit or "").lower():
        return False
    if (left.deadline_text or "").lower() != (right.deadline_text or "").lower():
        return False
    if left.original_deadline != right.original_deadline:
        return False

    left_tokens = _meaningful_tokens(left.statement)
    right_tokens = _meaningful_tokens(right.statement)
    if not left_tokens or not right_tokens:
        return False
    overlap = len(left_tokens & right_tokens) / len(left_tokens | right_tokens)
    return overlap >= 0.88


def _merge_candidates(
    existing: ValidatedCommitmentCandidate, incoming: ValidatedCommitmentCandidate
) -> ValidatedCommitmentCandidate:
    merged_refs = list(existing.source_references)
    seen = {(ref.document_page_id, ref.char_start, ref.char_end) for ref in merged_refs}
    for ref in incoming.source_references:
        key = (ref.document_page_id, ref.char_start, ref.char_end)
        if key not in seen:
            seen.add(key)
            merged_refs.append(ref)

    return existing.model_copy(
        update={
            "normalized_description": (
                existing.normalized_description or incoming.normalized_description
            ),
            "responsible_entity": (
                existing.responsible_entity or incoming.responsible_entity
            ),
            "responsible_department": (
                existing.responsible_department or incoming.responsible_department
            ),
            "location": existing.location or incoming.location,
            "frequency": existing.frequency or incoming.frequency,
            "confidence": max(existing.confidence, incoming.confidence),
            "ambiguous_or_missing": list(
                dict.fromkeys(
                    [*existing.ambiguous_or_missing, *incoming.ambiguous_or_missing]
                )
            ),
            "validation_flags": list(
                dict.fromkeys([*existing.validation_flags, *incoming.validation_flags])
            ),
            "source_references": merged_refs,
        }
    )


def deduplicate_candidates(
    candidates: list[ValidatedCommitmentCandidate],
) -> tuple[list[ValidatedCommitmentCandidate], int]:
    """Deduplicate overlapping chunk matches while keeping distinct commitments separate."""
    unique: list[ValidatedCommitmentCandidate] = []
    removed_count = 0
    for candidate in candidates:
        matched_index = next(
            (
                idx
                for idx, existing in enumerate(unique)
                if _are_duplicate_commitments(existing, candidate)
            ),
            None,
        )
        if matched_index is None:
            unique.append(candidate)
        else:
            unique[matched_index] = _merge_candidates(unique[matched_index], candidate)
            removed_count += 1
    return unique, removed_count
