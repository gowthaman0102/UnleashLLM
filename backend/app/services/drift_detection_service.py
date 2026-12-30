"""Deterministic Stage 5.4 promise drift, periodic cadence gap, contradiction, and amendment detection."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from app.models.amendment import CommitmentAmendment
from app.models.commitment import Commitment
from app.models.evidence import Evidence
from app.services.accountability_units import compare_units_and_convert
from app.services.commitment_validation import normalize_unit

_CONCENTRATION_OR_NOISE_UNITS = frozenset(
    {"mg/l", "mg/nm3", "ug/m3", "ppm", "db(a)", "db"}
)
_RATE_OR_PERCENT_UNITS = frozenset({"%", "w", "kld", "mld", "tpd", "tpa", "kw", "mw"})


@dataclass(frozen=True)
class DetectedDriftCandidate:
    """Deterministic drift/discrepancy finding prior to DB persistence and human review."""

    commitment_id: UUID
    evidence_id: UUID | None
    match_id: UUID | None
    amendment_id: UUID | None
    finding_type: str
    classification: str
    discrepancy_status: str
    original_statement: str
    later_statement: str
    difference: str
    explanation: str
    expected_value: Decimal | None
    reported_value: Decimal | None
    expected_unit: str | None
    reported_unit: str | None
    expected_deadline: date | None
    reported_date: date | None
    deterministic_metrics: dict[str, object]
    missing_or_contradictory_details: list[str]
    confidence: Decimal
    source_citations: list[dict[str, object]]
    ai_snapshot: dict[str, object]


def _normalize_frequency(freq: str | None) -> str | None:
    if not freq:
        return None
    f = freq.strip().lower()
    if any(k in f for k in ("month", "every 30 days")):
        return "monthly"
    if any(k in f for k in ("quarter", "3 month", "quarterly")):
        return "quarterly"
    if any(k in f for k in ("semi", "half", "6 month", "biannual", "twice a year")):
        return "semi_annual"
    if any(k in f for k in ("annual", "year", "12 month")):
        return "annual"
    return None


def _month_add(d: date, months: int) -> date:
    total = (d.year * 12 + (d.month - 1)) + months
    year, month_idx = divmod(total, 12)
    month = month_idx + 1
    return date(year, month, 1)


def _completed_period_windows(
    frequency: str, start_anchor: date, as_of: date
) -> list[tuple[date, date, str]]:
    """Build completed calendar reporting windows between start_anchor and as_of (capped at 8)."""
    step_months = {"monthly": 1, "quarterly": 3, "semi_annual": 6, "annual": 12}.get(
        frequency
    )
    if step_months is None or start_anchor >= as_of:
        return []

    cursor = date(start_anchor.year, start_anchor.month, 1)
    if frequency == "quarterly":
        q_month = ((start_anchor.month - 1) // 3) * 3 + 1
        cursor = date(start_anchor.year, q_month, 1)
    elif frequency == "semi_annual":
        h_month = 1 if start_anchor.month <= 6 else 7
        cursor = date(start_anchor.year, h_month, 1)
    elif frequency == "annual":
        cursor = date(start_anchor.year, 1, 1)

    windows: list[tuple[date, date, str]] = []
    while True:
        next_start = _month_add(cursor, step_months)
        win_end = next_start - timedelta(days=1)
        if win_end >= as_of:
            break
        if frequency == "monthly":
            label = f"{cursor.year}-{cursor.month:02d}"
        elif frequency == "quarterly":
            label = f"{cursor.year}-Q{((cursor.month - 1) // 3) + 1}"
        elif frequency == "semi_annual":
            label = f"{cursor.year}-H{1 if cursor.month == 1 else 2}"
        else:
            label = f"{cursor.year}"
        windows.append((cursor, win_end, label))
        cursor = next_start
    return windows[-8:]


def _evidence_covers_window(ev: Evidence, win_start: date, win_end: date) -> bool:
    if ev.reporting_period_start and ev.reporting_period_end:
        return (
            ev.reporting_period_start <= win_end
            and ev.reporting_period_end >= win_start
        )
    if ev.evidence_date:
        return win_start <= ev.evidence_date <= win_end
    return False


def _evidence_citations(ev: Evidence) -> list[dict[str, object]]:
    if ev.source_references:
        return list(ev.source_references)
    return [
        {
            "document_id": str(ev.source_document_id)
            if ev.source_document_id
            else None,
            "page_number": ev.source_page,
            "source_section_ref": ev.source_section_ref,
            "quote": ev.source_quote,
        }
    ]


def _commitment_citations(c: Commitment) -> list[dict[str, object]]:
    if c.source_references:
        return list(c.source_references)
    return [
        {
            "document_id": str(c.document_id) if c.document_id else None,
            "page_number": c.source_page,
            "source_section_ref": c.source_section_ref,
            "quote": c.source_quote,
        }
    ]


def detect_promise_drift(
    *,
    approved_commitments: list[Commitment],
    matches_and_evidence: list[tuple[UUID | None, Commitment, str, str, Evidence]],
    amendments: list[CommitmentAmendment],
    as_of_date: date | None = None,
) -> list[DetectedDriftCandidate]:
    """Deterministically detect missed deadlines, shortfalls, cadence gaps, contradictions, and amendments.

    `matches_and_evidence` contains tuples of
    `(match_id, commitment, match_status, match_review_status, evidence)`
    for non-unrelated, non-rejected evidence links.
    """
    today = as_of_date or datetime.now(UTC).date()
    findings: list[DetectedDriftCandidate] = []

    amendments_by_cid: dict[UUID, list[CommitmentAmendment]] = {}
    for am in amendments:
        amendments_by_cid.setdefault(am.commitment_id, []).append(am)

    links_by_cid: dict[UUID, list[tuple[UUID | None, str, Evidence]]] = {}
    for match_id, comm, match_status, match_review_status, ev in matches_and_evidence:
        if match_status == "unrelated" or match_review_status == "rejected":
            continue
        if not ev.is_active or ev.review_status == "rejected":
            continue
        links_by_cid.setdefault(comm.id, []).append((match_id, match_status, ev))

    for comm in approved_commitments:
        comm_amendments = amendments_by_cid.get(comm.id, [])
        authorized = [
            a
            for a in comm_amendments
            if a.review_status == "approved" and a.is_authorized
        ]
        authorized.sort(
            key=lambda a: (a.amendment_date or date.min, a.created_at), reverse=True
        )
        active_auth = authorized[0] if authorized else None

        unverified_ams = [
            a
            for a in comm_amendments
            if a.review_status != "rejected"
            and not (a.review_status == "approved" and a.is_authorized)
        ]

        eff_target = (
            active_auth.new_target_quantity
            if active_auth and active_auth.new_target_quantity is not None
            else comm.target_quantity
        )
        eff_unit = (
            active_auth.new_unit
            if active_auth and active_auth.new_unit is not None
            else comm.unit
        )
        eff_deadline = (
            active_auth.new_deadline
            if active_auth and active_auth.new_deadline is not None
            else comm.original_deadline
        )
        eff_frequency = (
            active_auth.new_frequency
            if active_auth and active_auth.new_frequency is not None
            else comm.frequency
        )

        # 1. Amendment findings (preserving original commitment statement & detecting unauthorized amendments)
        if active_auth is not None:
            diff_parts: list[str] = []
            if (
                active_auth.new_target_quantity is not None
                and active_auth.new_target_quantity != comm.target_quantity
            ):
                diff_parts.append(
                    f"Target modified from {comm.target_quantity} {comm.unit or ''} to {active_auth.new_target_quantity} {active_auth.new_unit or comm.unit or ''}".strip()
                )
            if (
                active_auth.new_deadline is not None
                and active_auth.new_deadline != comm.original_deadline
            ):
                diff_parts.append(
                    f"Deadline modified from {comm.original_deadline} to {active_auth.new_deadline}"
                )
            if (
                active_auth.new_frequency is not None
                and active_auth.new_frequency != comm.frequency
            ):
                diff_parts.append(
                    f"Frequency modified from {comm.frequency} to {active_auth.new_frequency}"
                )
            findings.append(
                DetectedDriftCandidate(
                    commitment_id=comm.id,
                    evidence_id=None,
                    match_id=None,
                    amendment_id=active_auth.id,
                    finding_type="amendment_variance",
                    classification="amendment_change",
                    discrepancy_status="no_discrepancy",
                    original_statement=comm.statement,
                    later_statement=f"{active_auth.amendment_title}: {active_auth.amendment_summary}",
                    difference="; ".join(diff_parts)
                    or "Formally authorized amendment applied.",
                    explanation=(
                        "An authorized and human-approved amendment updated the benchmark for "
                        "accountability evaluation while preserving the original commitment record."
                    ),
                    expected_value=comm.target_quantity,
                    reported_value=active_auth.new_target_quantity,
                    expected_unit=comm.unit,
                    reported_unit=active_auth.new_unit,
                    expected_deadline=comm.original_deadline,
                    reported_date=active_auth.new_deadline,
                    deterministic_metrics={
                        "authorization_reference": active_auth.authorization_reference,
                        "is_authorized": True,
                    },
                    missing_or_contradictory_details=[],
                    confidence=Decimal("0.9800"),
                    source_citations=_commitment_citations(comm),
                    ai_snapshot={"deterministic_rule": "authorized_amendment_variance"},
                )
            )

        for unverified in unverified_ams:
            findings.append(
                DetectedDriftCandidate(
                    commitment_id=comm.id,
                    evidence_id=None,
                    match_id=None,
                    amendment_id=unverified.id,
                    finding_type="unauthorized_amendment",
                    classification="amendment_change",
                    discrepancy_status="potential_discrepancy",
                    original_statement=comm.statement,
                    later_statement=f"{unverified.amendment_title}: {unverified.amendment_summary}",
                    difference="Unverified or unauthorized amendment proposal; original obligation remains in effect.",
                    explanation=(
                        "A proposed modification exists without formal authorization and human approval. "
                        "Deterministic accountability checks continue to enforce the original commitment terms."
                    ),
                    expected_value=comm.target_quantity,
                    reported_value=unverified.new_target_quantity,
                    expected_unit=comm.unit,
                    reported_unit=unverified.new_unit,
                    expected_deadline=comm.original_deadline,
                    reported_date=unverified.new_deadline,
                    deterministic_metrics={"is_authorized": False},
                    missing_or_contradictory_details=[
                        "amendment_lacks_formal_authorization_or_approval"
                    ],
                    confidence=Decimal("0.9500"),
                    source_citations=_commitment_citations(comm),
                    ai_snapshot={"deterministic_rule": "unverified_amendment_guard"},
                )
            )

        linked = links_by_cid.get(comm.id, [])
        if not linked:
            # No evidence submitted: flag missed_deadline ONLY if deadline passed!
            if eff_deadline is not None and today > eff_deadline:
                days_overdue = (today - eff_deadline).days
                findings.append(
                    DetectedDriftCandidate(
                        commitment_id=comm.id,
                        evidence_id=None,
                        match_id=None,
                        amendment_id=None,
                        finding_type="missed_deadline",
                        classification="potential_drift",
                        discrepancy_status="potential_discrepancy",
                        original_statement=comm.statement,
                        later_statement="No matched evidence submitted before or after the commitment deadline.",
                        difference=f"Deadline {eff_deadline.isoformat()} passed {days_overdue} day(s) ago with no submitted evidence.",
                        explanation=(
                            "No supporting evidence records have been matched for this commitment past its stated deadline. "
                            "Caveat: absence of submitted documentation does not automatically prove the underlying action was not executed."
                        ),
                        expected_value=eff_target,
                        reported_value=None,
                        expected_unit=eff_unit,
                        reported_unit=None,
                        expected_deadline=eff_deadline,
                        reported_date=None,
                        deterministic_metrics={
                            "days_overdue": days_overdue,
                            "as_of_date": today.isoformat(),
                            "caveat": "Missing evidence does not constitute proof of non-execution.",
                        },
                        missing_or_contradictory_details=["no_submitted_evidence"],
                        confidence=Decimal("0.9000"),
                        source_citations=_commitment_citations(comm),
                        ai_snapshot={
                            "deterministic_rule": "missed_deadline_no_evidence"
                        },
                    )
                )
            continue

        # 2. Contradictory matches flagged by match classification
        for match_id, match_status, ev in linked:
            if match_status == "contradicts":
                findings.append(
                    DetectedDriftCandidate(
                        commitment_id=comm.id,
                        evidence_id=ev.id,
                        match_id=match_id,
                        amendment_id=None,
                        finding_type="contradictory_evidence",
                        classification="contradiction",
                        discrepancy_status="potential_discrepancy",
                        original_statement=comm.statement,
                        later_statement=ev.reported_activity
                        or ev.description
                        or ev.title,
                        difference="Submitted evidence appears to contradict the stated environmental commitment.",
                        explanation=(
                            "Matched evidence record conflicts with the commitment requirements or reported parameters. "
                            "Human verification is required before recording a confirmed discrepancy."
                        ),
                        expected_value=eff_target,
                        reported_value=ev.measured_value,
                        expected_unit=eff_unit,
                        reported_unit=ev.unit,
                        expected_deadline=eff_deadline,
                        reported_date=ev.reporting_period_end or ev.evidence_date,
                        deterministic_metrics={"evidence_tier": ev.evidence_tier},
                        missing_or_contradictory_details=["contradictory_match_status"],
                        confidence=Decimal("0.8800"),
                        source_citations=_evidence_citations(ev),
                        ai_snapshot={"deterministic_rule": "contradictory_match"},
                    )
                )

        # 3. Activity-only vs quantitative/outcome target caveat
        substantive = [
            (m_id, ev)
            for m_id, _st, ev in linked
            if ev.evidence_tier in {"evidence_submitted", "outcome_verified"}
        ]
        if not substantive and (eff_target is not None or comm.expected_outcome):
            first_mid, _, first_ev = linked[0]
            findings.append(
                DetectedDriftCandidate(
                    commitment_id=comm.id,
                    evidence_id=first_ev.id,
                    match_id=first_mid,
                    amendment_id=None,
                    finding_type="incomplete_evidence",
                    classification="missing_evidence",
                    discrepancy_status="potential_discrepancy",
                    original_statement=comm.statement,
                    later_statement=first_ev.reported_activity or first_ev.title,
                    difference="Only self-reported activity records exist; quantitative or independently verified outcome evidence is missing.",
                    explanation=(
                        "Reported contractor or proponent activities are recorded, but activity logs alone do not establish "
                        "that the required environmental target or outcome was achieved."
                    ),
                    expected_value=eff_target,
                    reported_value=first_ev.measured_value,
                    expected_unit=eff_unit,
                    reported_unit=first_ev.unit,
                    expected_deadline=eff_deadline,
                    reported_date=first_ev.reporting_period_end
                    or first_ev.evidence_date,
                    deterministic_metrics={"evidence_tier": first_ev.evidence_tier},
                    missing_or_contradictory_details=[
                        "activity_reported_only_no_outcome_verification"
                    ],
                    confidence=Decimal("0.9200"),
                    source_citations=_evidence_citations(first_ev),
                    ai_snapshot={"deterministic_rule": "activity_vs_outcome_gap"},
                )
            )

        # 4. Deterministic numeric quantity comparison across substantive evidence
        if eff_target is not None and eff_unit is not None and substantive:
            canon_eff_unit, _ = normalize_unit(eff_unit)
            unit_key = (canon_eff_unit or eff_unit).strip().lower()
            compatible_vals: list[tuple[UUID | None, Evidence, Decimal, str]] = []
            incompatible_evs: list[tuple[UUID | None, Evidence, str]] = []

            for m_id, ev in substantive:
                if ev.measured_value is None:
                    continue
                conv = compare_units_and_convert(eff_unit, ev.measured_value, ev.unit)
                if conv.compatible and conv.reported_in_expected_unit is not None:
                    compatible_vals.append(
                        (
                            m_id,
                            ev,
                            conv.reported_in_expected_unit,
                            conv.canonical_expected or eff_unit,
                        )
                    )
                elif ev.unit is not None:
                    incompatible_evs.append(
                        (m_id, ev, conv.reason or "incompatible_units")
                    )

            if not compatible_vals and incompatible_evs:
                bad_mid, bad_ev, reason = incompatible_evs[0]
                findings.append(
                    DetectedDriftCandidate(
                        commitment_id=comm.id,
                        evidence_id=bad_ev.id,
                        match_id=bad_mid,
                        amendment_id=None,
                        finding_type="incomplete_evidence",
                        classification="missing_evidence",
                        discrepancy_status="potential_discrepancy",
                        original_statement=comm.statement,
                        later_statement=f"{bad_ev.title}: {bad_ev.measured_value} {bad_ev.unit}",
                        difference=f"Unit mismatch prevents direct quantitative comparison ({eff_unit} vs {bad_ev.unit}).",
                        explanation=(
                            "Submitted evidence reports measurements in an incompatible unit relative to the commitment target. "
                            "Human review is needed to confirm conversion factors or request aligned reporting."
                        ),
                        expected_value=eff_target,
                        reported_value=bad_ev.measured_value,
                        expected_unit=eff_unit,
                        reported_unit=bad_ev.unit,
                        expected_deadline=eff_deadline,
                        reported_date=bad_ev.reporting_period_end
                        or bad_ev.evidence_date,
                        deterministic_metrics={"unit_mismatch_reason": reason},
                        missing_or_contradictory_details=[reason],
                        confidence=Decimal("0.9300"),
                        source_citations=_evidence_citations(bad_ev),
                        ai_snapshot={"deterministic_rule": "incompatible_unit_gap"},
                    )
                )
            elif compatible_vals:
                # Check conflicting values across same period & location
                by_bucket: dict[
                    tuple[date | None, date | None, str],
                    list[tuple[UUID | None, Evidence, Decimal]],
                ] = {}
                for m_id, ev, val, _ in compatible_vals:
                    bucket_key = (
                        ev.reporting_period_start,
                        ev.reporting_period_end or ev.evidence_date,
                        (ev.location or "").strip().lower(),
                    )
                    by_bucket.setdefault(bucket_key, []).append((m_id, ev, val))
                for bucket_key, bucket_items in by_bucket.items():
                    if bucket_key[0] is None and bucket_key[1] is None:
                        continue
                    if len(bucket_items) >= 2:
                        vals = [x[2] for x in bucket_items]
                        hi, lo = max(vals), min(vals)
                        if hi > Decimal("0") and ((hi - lo) / hi) > Decimal("0.05"):
                            ev_a_id, ev_a, val_a = min(bucket_items, key=lambda x: x[2])
                            _, ev_b, val_b = max(bucket_items, key=lambda x: x[2])
                            findings.append(
                                DetectedDriftCandidate(
                                    commitment_id=comm.id,
                                    evidence_id=ev_b.id,
                                    match_id=ev_a_id,
                                    amendment_id=None,
                                    finding_type="contradictory_evidence",
                                    classification="contradiction",
                                    discrepancy_status="potential_discrepancy",
                                    original_statement=f"{ev_a.title}: {val_a} {eff_unit}",
                                    later_statement=f"{ev_b.title}: {val_b} {eff_unit}",
                                    difference=f"Conflicting measurements reported for overlapping period/location ({lo} vs {hi} {eff_unit}).",
                                    explanation=(
                                        "Two submitted evidence records report divergent quantities for the same location and period."
                                    ),
                                    expected_value=eff_target,
                                    reported_value=val_b,
                                    expected_unit=eff_unit,
                                    reported_unit=eff_unit,
                                    expected_deadline=eff_deadline,
                                    reported_date=ev_b.reporting_period_end
                                    or ev_b.evidence_date,
                                    deterministic_metrics={
                                        "min_reported": str(lo),
                                        "max_reported": str(hi),
                                    },
                                    missing_or_contradictory_details=[
                                        "divergent_evidence_quantities"
                                    ],
                                    confidence=Decimal("0.9100"),
                                    source_citations=[
                                        *_evidence_citations(ev_a),
                                        *_evidence_citations(ev_b),
                                    ],
                                    ai_snapshot={
                                        "deterministic_rule": "conflicting_period_measurements"
                                    },
                                )
                            )

                if unit_key in _CONCENTRATION_OR_NOISE_UNITS:
                    worst_mid, worst_ev, worst_val, canon_u = max(
                        compatible_vals, key=lambda x: x[2]
                    )
                    if worst_val > eff_target:
                        excess = (worst_val - eff_target).quantize(Decimal("0.000001"))
                        findings.append(
                            DetectedDriftCandidate(
                                commitment_id=comm.id,
                                evidence_id=worst_ev.id,
                                match_id=worst_mid,
                                amendment_id=None,
                                finding_type="contradictory_evidence",
                                classification="potential_drift",
                                discrepancy_status="potential_discrepancy",
                                original_statement=comm.statement,
                                later_statement=f"{worst_ev.title}: measured {worst_val} {canon_u}",
                                difference=f"Reported value {worst_val} {canon_u} exceeds stated limit {eff_target} {canon_u} by {excess} {canon_u}.",
                                explanation=(
                                    "Deterministic threshold comparison indicates a reported measurement above the stated commitment limit. "
                                    "Requires human verification against calibrated sampling records."
                                ),
                                expected_value=eff_target,
                                reported_value=worst_val,
                                expected_unit=canon_u,
                                reported_unit=canon_u,
                                expected_deadline=eff_deadline,
                                reported_date=worst_ev.reporting_period_end
                                or worst_ev.evidence_date,
                                deterministic_metrics={
                                    "excess_abs": str(excess),
                                    "limit_value": str(eff_target),
                                },
                                missing_or_contradictory_details=["limit_exceeded"],
                                confidence=Decimal("0.9400"),
                                source_citations=_evidence_citations(worst_ev),
                                ai_snapshot={
                                    "deterministic_rule": "concentration_limit_exceeded"
                                },
                            )
                        )
                elif unit_key in _RATE_OR_PERCENT_UNITS:
                    latest_mid, latest_ev, latest_val, canon_u = max(
                        compatible_vals,
                        key=lambda x: (
                            x[1].reporting_period_end or x[1].evidence_date or date.min,
                            x[1].created_at,
                        ),
                    )
                    if latest_val < eff_target:
                        shortfall = (eff_target - latest_val).quantize(
                            Decimal("0.000001")
                        )
                        pct = (
                            ((shortfall / eff_target) * Decimal("100")).quantize(
                                Decimal("0.01")
                            )
                            if eff_target > 0
                            else Decimal("0")
                        )
                        findings.append(
                            DetectedDriftCandidate(
                                commitment_id=comm.id,
                                evidence_id=latest_ev.id,
                                match_id=latest_mid,
                                amendment_id=None,
                                finding_type="quantity_shortfall",
                                classification="potential_drift",
                                discrepancy_status="potential_discrepancy",
                                original_statement=comm.statement,
                                later_statement=f"{latest_ev.title}: reported {latest_val} {canon_u}",
                                difference=f"Reported {latest_val} {canon_u} is below target {eff_target} {canon_u} (shortfall {shortfall} {canon_u}, {pct}%).",
                                explanation=(
                                    "Latest submitted measurement falls below the stated rate/percentage target. "
                                    "Human review is required to confirm seasonal variance or compliance shortfall."
                                ),
                                expected_value=eff_target,
                                reported_value=latest_val,
                                expected_unit=canon_u,
                                reported_unit=canon_u,
                                expected_deadline=eff_deadline,
                                reported_date=latest_ev.reporting_period_end
                                or latest_ev.evidence_date,
                                deterministic_metrics={
                                    "shortfall_abs": str(shortfall),
                                    "shortfall_pct": str(pct),
                                    "comparison_mode": "latest_rate",
                                },
                                missing_or_contradictory_details=[
                                    "quantity_below_target"
                                ],
                                confidence=Decimal("0.9400"),
                                source_citations=_evidence_citations(latest_ev),
                                ai_snapshot={"deterministic_rule": "rate_shortfall"},
                            )
                        )
                else:
                    # Cumulative physical target (e.g., trees planted, hectares greenbelt, kL harvested)
                    total_reported = sum(
                        (item[2] for item in compatible_vals), Decimal("0")
                    ).quantize(Decimal("0.000001"))
                    latest_mid, latest_ev, _, canon_u = max(
                        compatible_vals,
                        key=lambda x: (
                            x[1].reporting_period_end or x[1].evidence_date or date.min,
                            x[1].created_at,
                        ),
                    )
                    if total_reported < eff_target:
                        shortfall = (eff_target - total_reported).quantize(
                            Decimal("0.000001")
                        )
                        pct = (
                            ((shortfall / eff_target) * Decimal("100")).quantize(
                                Decimal("0.01")
                            )
                            if eff_target > 0
                            else Decimal("0")
                        )
                        findings.append(
                            DetectedDriftCandidate(
                                commitment_id=comm.id,
                                evidence_id=latest_ev.id,
                                match_id=latest_mid,
                                amendment_id=None,
                                finding_type="quantity_shortfall",
                                classification="potential_drift",
                                discrepancy_status="potential_discrepancy",
                                original_statement=comm.statement,
                                later_statement=f"Cumulative reported evidence total: {total_reported} {canon_u} across {len(compatible_vals)} record(s).",
                                difference=f"Cumulative reported {total_reported} {canon_u} is below stated target {eff_target} {canon_u} by {shortfall} {canon_u} ({pct}%).",
                                explanation=(
                                    "Aggregated verified/submitted evidence measurements currently fall below the commitment quantity target. "
                                    "If interim reporting is still ongoing before deadline, a reviewer can confirm interim progress or mark a shortfall."
                                ),
                                expected_value=eff_target,
                                reported_value=total_reported,
                                expected_unit=canon_u,
                                reported_unit=canon_u,
                                expected_deadline=eff_deadline,
                                reported_date=latest_ev.reporting_period_end
                                or latest_ev.evidence_date,
                                deterministic_metrics={
                                    "shortfall_abs": str(shortfall),
                                    "shortfall_pct": str(pct),
                                    "evidence_count": len(compatible_vals),
                                    "comparison_mode": "cumulative_sum",
                                },
                                missing_or_contradictory_details=[
                                    "quantity_below_target"
                                ],
                                confidence=Decimal("0.9300"),
                                source_citations=_evidence_citations(latest_ev),
                                ai_snapshot={
                                    "deterministic_rule": "cumulative_quantity_shortfall"
                                },
                            )
                        )

        # 5. Delayed implementation vs deadline check
        if eff_deadline is not None:
            dated_links = [
                (m_id, ev, ev.reporting_period_end or ev.evidence_date)
                for m_id, _st, ev in linked
                if (ev.reporting_period_end or ev.evidence_date) is not None
            ]
            late_links = [
                (m_id, ev, d)
                for m_id, ev, d in dated_links
                if d is not None and d > eff_deadline
            ]
            if late_links and not any(
                d is not None and d <= eff_deadline for _m, _e, d in dated_links
            ):
                late_mid, late_ev, late_d = min(late_links, key=lambda x: x[2])
                days_late = (late_d - eff_deadline).days
                findings.append(
                    DetectedDriftCandidate(
                        commitment_id=comm.id,
                        evidence_id=late_ev.id,
                        match_id=late_mid,
                        amendment_id=None,
                        finding_type="delayed_implementation",
                        classification="potential_drift",
                        discrepancy_status="potential_discrepancy",
                        original_statement=comm.statement,
                        later_statement=f"{late_ev.title} (dated {late_d.isoformat()})",
                        difference=f"All matched evidence is dated after commitment deadline {eff_deadline.isoformat()} (+{days_late} days).",
                        explanation=(
                            "Available evidence dates fall after the original/authorized deadline with no timely prior submission recorded."
                        ),
                        expected_value=eff_target,
                        reported_value=late_ev.measured_value,
                        expected_unit=eff_unit,
                        reported_unit=late_ev.unit,
                        expected_deadline=eff_deadline,
                        reported_date=late_d,
                        deterministic_metrics={"days_delayed": days_late},
                        missing_or_contradictory_details=["submission_after_deadline"],
                        confidence=Decimal("0.9100"),
                        source_citations=_evidence_citations(late_ev),
                        ai_snapshot={"deterministic_rule": "delayed_implementation"},
                    )
                )

        # 6. Periodic reporting cadence gap detection
        canon_freq = _normalize_frequency(eff_frequency)
        if canon_freq is not None:
            dated_evs = [
                ev.reporting_period_start or ev.evidence_date
                for _m, _st, ev in linked
                if (ev.reporting_period_start or ev.evidence_date) is not None
            ]
            if dated_evs:
                anchor = min(dated_evs)
                windows = _completed_period_windows(canon_freq, anchor, today)
                missing_labels = [
                    label
                    for w_start, w_end, label in windows
                    if not any(
                        _evidence_covers_window(ev, w_start, w_end)
                        for _m, _st, ev in linked
                    )
                ]
                if missing_labels:
                    findings.append(
                        DetectedDriftCandidate(
                            commitment_id=comm.id,
                            evidence_id=None,
                            match_id=None,
                            amendment_id=None,
                            finding_type="missing_periodic_report",
                            classification="missing_evidence",
                            discrepancy_status="potential_discrepancy",
                            original_statement=comm.statement,
                            later_statement=f"Missing {canon_freq} report(s) for period(s): {', '.join(missing_labels)}",
                            difference=f"{len(missing_labels)} expected {canon_freq} reporting period(s) have no matched evidence.",
                            explanation=(
                                "Expected periodic monitoring submissions were not found for all completed periods since reporting began. "
                                "Caveat: missing periodic filings do not establish that underlying environmental safeguards failed."
                            ),
                            expected_value=None,
                            reported_value=None,
                            expected_unit=None,
                            reported_unit=None,
                            expected_deadline=eff_deadline,
                            reported_date=None,
                            deterministic_metrics={
                                "frequency": canon_freq,
                                "missing_periods": missing_labels,
                                "missing_period_count": len(missing_labels),
                                "caveat": "Missing periodic report does not prove non-execution.",
                            },
                            missing_or_contradictory_details=missing_labels,
                            confidence=Decimal("0.9200"),
                            source_citations=_commitment_citations(comm),
                            ai_snapshot={
                                "deterministic_rule": "missing_periodic_report"
                            },
                        )
                    )

    return findings
