"""Bilingual deterministic executive summaries with optional Ollama grounding."""

from __future__ import annotations

import logging
from typing import Any

from app.ai.base import LLMGenerationRequest, LLMProvider
from app.ai.exceptions import LLMError
from app.ai.matching_prompts import _safe_json
from app.ai.ollama_client import get_llm_provider

logger = logging.getLogger(__name__)


def build_deterministic_executive_summary(
    snapshot: dict[str, Any], language: str
) -> str:
    """Build an accurate, non-speculative summary from persisted snapshot facts."""
    meta = snapshot.get("metadata") or {}
    project = snapshot.get("project")
    kpis = snapshot.get("kpis") or {}

    approved = int(kpis.get("approved_commitments", 0))
    pending = int(kpis.get("pending_commitments", 0))
    ev_total = int(kpis.get("evidence_total", 0))
    ev_verified = int(kpis.get("evidence_verified", 0))
    awaiting = int(kpis.get("commitments_awaiting_evidence", 0))
    overdue = int(kpis.get("overdue_commitments", 0))
    potential = int(kpis.get("potential_discrepancies", 0))
    confirmed = int(kpis.get("confirmed_discrepancies", 0))
    coverage = float(kpis.get("evidence_coverage_pct", 0.0))
    sites_total = int(kpis.get("geospatial_sites_total", 0))
    sites_verified = int(kpis.get("geospatial_sites_verified", 0))

    period_start = meta.get("reporting_period_start")
    period_end = meta.get("reporting_period_end")
    period_text_en = (
        f"{period_start} to {period_end}"
        if period_start and period_end
        else (
            f"from {period_start}"
            if period_start
            else (f"up to {period_end}" if period_end else "all recorded dates")
        )
    )
    period_text_ta = (
        f"{period_start} முதல் {period_end} வரை"
        if period_start and period_end
        else (
            f"{period_start} முதல்"
            if period_start
            else (
                f"{period_end} வரை" if period_end else "பதிவுசெய்யப்பட்ட அனைத்து தேதிகளும்"
            )
        )
    )

    if language == "ta":
        if project:
            coords = (
                f"{project['latitude']}, {project['longitude']}"
                if project.get("latitude") and project.get("longitude")
                else "புவியியல் ஆயத்தொலைவுகள் பதிவாகவில்லை"
            )
            intro = (
                f"திட்டம் '{project.get('name')}' ({project.get('project_type')}, "
                f"நிறுவனம்: {project.get('proponent')}, இடம்: {project.get('location')}, "
                f"அறிக்கை காலம்: {period_text_ta}) தொடர்பான உறுதிமொழிகள் மற்றும் ஆதார நிலை தொகுப்பு. "
                f"திட்ட மைய ஆயத்தொலைவு: {coords}; பதிவுசெய்யப்பட்ட கண்காணிப்பு இடங்கள்: {sites_total} "
                f"(சரிபார்க்கப்பட்டவை: {sites_verified})."
            )
        else:
            mapped = int(kpis.get("mapped_projects_count", 0))
            proj_count = int(kpis.get("projects_count", 0))
            intro = (
                f"ஒருங்கிணைந்த அறிக்கை காலம் ({period_text_ta}): மொத்தம் {proj_count} திட்டங்கள் "
                f"({mapped} புவியியல் ஆயத்தொலைவுகளுடன்). மொத்த கண்காணிப்பு இடங்கள்: {sites_total} "
                f"(சரிபார்க்கப்பட்டவை: {sites_verified})."
            )

        body = (
            f" மனிதரால் ஒப்புதல் பெற்ற உறுதிமொழிகள்: {approved} "
            f"(மதிப்பாய்வில் உள்ளவை: {pending}). ஆதாரப் பதிவுகள்: {ev_total} "
            f"(மனிதரால் சரிபார்க்கப்பட்டவை: {ev_verified}; ஆதார இணைப்பு விகிதம்: {coverage:.1f}%). "
            f"ஆதாரம் இல்லாத உறுதிமொழிகள்: {awaiting}; காலாவதியானவை: {overdue}. "
            f"மனித ஆய்விற்கான சாத்தியமான முரண்பாடுகள்: {potential}; "
            f"மனிதரால் உறுதிசெய்யப்பட்ட முரண்பாடுகள்: {confirmed}. "
            f"குறிப்பு: சாத்தியமான முரண்பாடுகள் மற்றும் ஆதார இடைவெளிகள் தானியங்கி சட்ட மீறல் தீர்மானங்கள் அல்ல."
        )
        return f"{intro}\n{body}"

    # English deterministic executive summary
    if project:
        coords = (
            f"{project['latitude']}, {project['longitude']} (WGS84)"
            if project.get("latitude") and project.get("longitude")
            else "anchor coordinates not recorded in database"
        )
        intro = (
            f"Project '{project.get('name')}' ({project.get('project_type')}, proponent: "
            f"{project.get('proponent')}, location: {project.get('location')}) is evaluated over "
            f"{period_text_en}. Geographic status: {coords}; tracked geospatial sites: "
            f"{sites_total} ({sites_verified} human-verified)."
        )
    else:
        mapped = int(kpis.get("mapped_projects_count", 0))
        proj_count = int(kpis.get("projects_count", 0))
        intro = (
            f"Portfolio summary covering {proj_count} environmental projects ({mapped} with "
            f"WGS84 coordinates) across {period_text_en}. Tracked geospatial monitoring sites: "
            f"{sites_total} ({sites_verified} human-verified)."
        )

    body = (
        f" Approved commitments stand at {approved} (with {pending} pending human approval). "
        f"Submitted evidence records total {ev_total} ({ev_verified} human-verified), providing "
        f"{coverage:.1f}% commitment-to-evidence linkage coverage while {awaiting} approved "
        f"commitments remain without linked evidence and {overdue} commitments are past their "
        f"effective deadline as of the reporting cutoff. Automated screening flagged {potential} "
        f"potential discrepancies awaiting human confirmation alongside {confirmed} "
        f"human-confirmed discrepancies. Note: unverified discrepancies and evidence gaps are "
        f"analytical indicators requiring human review and are not automatic legal violation determinations."
    )
    return f"{intro}\n{body}"


def generate_executive_summary(
    snapshot: dict[str, Any],
    language: str,
    *,
    include_ai_summary: bool,
    provider_factory: Any = None,
) -> tuple[str, str, str | None]:
    """Generate deterministic summary and optionally enrich with local Ollama fallback-safely.

    Returns: (summary_text, ai_summary_status, ai_model_name)
    """
    deterministic = build_deterministic_executive_summary(snapshot, language)
    if not include_ai_summary:
        return deterministic, "not_requested", None

    try:
        provider: LLMProvider = (
            provider_factory() if provider_factory is not None else get_llm_provider()
        )
        health = provider.check_health()
        if health.status != "healthy" or not health.model_available:
            return deterministic, "unavailable_fallback", health.configured_model
    except Exception as exc:
        logger.warning("Local Ollama unavailable for report summary: %s", exc)
        return deterministic, "unavailable_fallback", None

    compact_facts = {
        "report_type": (snapshot.get("metadata") or {}).get("report_type"),
        "project": snapshot.get("project"),
        "kpis": snapshot.get("kpis"),
        "indicator_breakdown": snapshot.get("indicator_breakdown"),
        "top_findings": [
            {
                "type": f.get("finding_type"),
                "status": f.get("discrepancy_status"),
                "difference": f.get("difference"),
            }
            for f in (snapshot.get("findings") or [])[:8]
        ],
    }
    safe_facts = _safe_json(compact_facts)
    target_lang_name = "Tamil (தமிழ்)" if language == "ta" else "English"
    system_prompt = (
        "You are an environmental accountability report writer. Summarize ONLY the JSON facts "
        "inside <VERIFIED_DATABASE_SNAPSHOT>. Never invent numbers, names, dates, or citations. "
        "Never declare legal non-compliance or environmental guilt. Always distinguish potential "
        "discrepancies from human-confirmed findings. Return ONLY valid JSON with key "
        "'executive_summary' (a concise 2-paragraph factual narrative string)."
    )
    user_prompt = (
        f"Write the executive_summary in {target_lang_name}.\n"
        f"<VERIFIED_DATABASE_SNAPSHOT>\n{safe_facts}\n</VERIFIED_DATABASE_SNAPSHOT>"
    )

    try:
        response = provider.generate_structured(
            LLMGenerationRequest(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                json_schema={
                    "type": "object",
                    "required": ["executive_summary"],
                    "properties": {"executive_summary": {"type": "string"}},
                },
                temperature=0.0,
            )
        )
        candidate = str(
            (response.parsed_json or {}).get("executive_summary") or ""
        ).strip()
        if len(candidate) < 40:
            return deterministic, "failed_fallback", provider.model_name
        prefix = (
            "[AI-உதவி சுருக்கம் — சரிபார்க்கப்பட்ட தரவுத்தளப் பதிவின் அடிப்படையில்]\n"
            if language == "ta"
            else "[AI-assisted summary grounded in persisted database snapshot]\n"
        )
        combined = f"{prefix}{candidate}\n\n{deterministic}"
        return combined, "generated", response.model or provider.model_name
    except (LLMError, Exception) as exc:
        logger.warning("AI report summary failed, using deterministic summary: %s", exc)
        return deterministic, "failed_fallback", getattr(provider, "model_name", None)
