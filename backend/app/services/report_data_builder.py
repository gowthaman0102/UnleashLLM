"""PostgreSQL-grounded report snapshot assembly with strict source traceability."""

from __future__ import annotations

from datetime import UTC, date, datetime
import json
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models.accountability import CommitmentEvidenceMatch
from app.models.amendment import CommitmentAmendment
from app.models.audit_event import AuditEvent
from app.models.commitment import Commitment
from app.models.document import Document
from app.models.evidence import Evidence
from app.models.finding import Finding
from app.models.geospatial import GeospatialSite
from app.models.project import Project
from app.models.report import Report
from app.services.accountability_dashboard_service import (
    INDICATOR_LABELS,
    build_project_accountability_dashboard,
)
from app.services.analytics_service import get_portfolio_analytics
from app.services.geospatial_service import (
    compute_spatial_alignment,
    get_geospatial_map,
)
from app.services.report_translations import t


def _in_period(
    val: date | datetime | None,
    period_start: date | None,
    period_end: date | None,
) -> bool:
    if period_start is None and period_end is None:
        return True
    if val is None:
        return True
    d = val.date() if isinstance(val, datetime) else val
    if period_start is not None and d < period_start:
        return False
    if period_end is not None and d > period_end:
        return False
    return True


def _serialize_date(val: date | datetime | None) -> str | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.astimezone(UTC).isoformat()
    return val.isoformat()


def _cap_list(
    items: list[dict[str, object]],
) -> tuple[list[dict[str, object]], int, bool]:
    limit = settings.report_max_records_per_section
    if len(items) <= limit:
        return items, len(items), False
    return items[:limit], len(items), True


def _provenance_for_commitment(c: Commitment) -> str:
    if c.review_status == "approved":
        return "human_approved_commitment"
    return "ai_extracted_pending_review"


def _provenance_for_evidence(ev: Evidence) -> str:
    if ev.review_status == "approved":
        return "human_verified_evidence"
    return "evidence_pending_review"


def _provenance_for_finding(f: Finding) -> str:
    if (
        f.discrepancy_status == "confirmed_discrepancy"
        and f.review_status == "approved"
    ):
        return "human_confirmed_discrepancy"
    if f.discrepancy_status == "dismissed":
        return "dismissed_discrepancy"
    return "potential_discrepancy_unconfirmed"


def build_report_snapshot(
    db: Session, report: Report
) -> tuple[dict[str, object], dict[str, object]]:
    """Build complete source-traceable report snapshot directly from PostgreSQL."""
    generated_at = datetime.now(UTC)
    lang = report.language
    rtype = report.report_type
    p_start = report.reporting_period_start
    p_end = report.reporting_period_end
    as_of = p_end or generated_at.date()

    include_commitments = rtype in {
        "project_accountability",
        "environmental_commitments",
        "promise_drift_discrepancy",
        "comprehensive_project",
    }
    include_evidence = rtype in {
        "project_accountability",
        "evidence_verification",
        "promise_drift_discrepancy",
        "comprehensive_project",
    }
    include_findings = rtype in {
        "project_accountability",
        "promise_drift_discrepancy",
        "comprehensive_project",
    }
    include_analytics = rtype in {
        "project_accountability",
        "environmental_analytics",
        "comprehensive_project",
    }
    include_geospatial = rtype in {
        "geospatial_project",
        "comprehensive_project",
    }

    if rtype == "portfolio_accountability":
        analytics = get_portfolio_analytics(
            db, date_from=p_start, date_to=p_end, granularity="month"
        )
        geo_map = get_geospatial_map(db)
        all_docs = list(
            db.scalars(select(Document).order_by(Document.created_at.desc())).all()
        )
        scoped_docs = [
            d
            for d in all_docs
            if _in_period(d.document_date or d.created_at, p_start, p_end)
        ]
        audits = list(
            db.scalars(
                select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(100)
            ).all()
        )
        projects_by_id = {p.id: p.name for p in db.scalars(select(Project)).all()}

        doc_rows, docs_total_avail, docs_trunc = _cap_list(
            [
                {
                    "document_id": str(d.id),
                    "project_id": str(d.project_id),
                    "project_name": projects_by_id.get(d.project_id),
                    "filename": d.filename,
                    "document_role": d.document_role,
                    "document_date": _serialize_date(d.document_date),
                    "sha256": d.sha256,
                    "status": d.status,
                }
                for d in scoped_docs
            ]
        )
        audit_rows = [
            {
                "audit_event_id": str(a.id),
                "action": a.action,
                "entity_type": a.entity_type,
                "entity_id": str(a.entity_id),
                "created_at": _serialize_date(a.created_at),
                "summary": json.dumps(a.changes or {}, ensure_ascii=False)[:240],
            }
            for a in audits
        ]

        summary_dict = analytics.summary.model_dump(mode="json")
        snapshot: dict[str, object] = {
            "schema_version": "phase7-report-v1",
            "metadata": {
                "report_id": str(report.id),
                "version": report.version,
                "parent_report_id": str(report.parent_report_id)
                if report.parent_report_id
                else None,
                "report_type": rtype,
                "report_type_label": t(lang, f"report_type_{rtype}"),
                "language": lang,
                "title": report.title,
                "generated_at": generated_at.isoformat(),
                "reporting_period_start": _serialize_date(p_start),
                "reporting_period_end": _serialize_date(p_end),
                "include_ai_summary": report.include_ai_summary,
            },
            "project": None,
            "kpis": {
                **summary_dict,
                "overdue_commitments": 0,
            },
            "indicator_breakdown": analytics.indicator_breakdown,
            "portfolio": {
                "summary": summary_dict,
                "project_comparisons": [
                    row.model_dump(mode="json") for row in analytics.project_comparisons
                ],
                "category_breakdown": [
                    row.model_dump(mode="json") for row in analytics.category_breakdown
                ],
                "evidence_tier_breakdown": [
                    row.model_dump(mode="json")
                    for row in analytics.evidence_tier_breakdown
                ],
                "finding_classification_breakdown": [
                    row.model_dump(mode="json")
                    for row in analytics.finding_classification_breakdown
                ],
                "reporting_trends": [
                    row.model_dump(mode="json") for row in analytics.reporting_trends
                ],
                "regional_breakdown": [
                    row.model_dump(mode="json") for row in geo_map.regional_breakdown
                ],
                "unmapped_projects": [
                    row.model_dump(mode="json")
                    for row in geo_map.unmapped_projects_list
                ],
                "spatial_alerts_count": len(geo_map.spatial_alerts),
                "satellite_integration": geo_map.satellite_integration.model_dump(
                    mode="json"
                ),
            },
            "source_documents": doc_rows,
            "audit_trail": audit_rows,
            "truncation": {"source_documents": docs_trunc},
            "disclaimer": analytics.disclaimer,
            "limitations": t(lang, "limitation_body"),
        }
        source_summary: dict[str, object] = {
            "scope": "portfolio",
            "projects_count": analytics.summary.projects_count,
            "documents_count": docs_total_avail,
            "approved_commitments": analytics.summary.approved_commitments,
            "evidence_count": analytics.summary.evidence_total,
            "findings_count": (
                analytics.summary.potential_discrepancies
                + analytics.summary.confirmed_discrepancies
            ),
            "geospatial_sites_count": analytics.summary.geospatial_sites_total,
            "audit_events_count": len(audit_rows),
        }
        return snapshot, source_summary

    # Project-scoped reports (A–G)
    if report.project_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="project_id is required for project-scoped reports.",
        )
    project = db.get(Project, report.project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )

    dashboard = build_project_accountability_dashboard(db, project.id)
    analytics = get_portfolio_analytics(
        db,
        project_id=project.id,
        date_from=p_start,
        date_to=p_end,
        granularity="month",
    )
    geo_map = get_geospatial_map(db, project_id=project.id)

    docs = list(
        db.scalars(
            select(Document)
            .where(Document.project_id == project.id)
            .order_by(Document.created_at.desc())
        ).all()
    )
    docs_by_id = {d.id: d for d in docs}

    commitments_raw = list(
        db.scalars(
            select(Commitment)
            .where(
                Commitment.project_id == project.id,
                Commitment.is_active.is_(True),
            )
            .order_by(Commitment.created_at.asc())
        ).all()
    )
    amendments_raw = list(
        db.scalars(
            select(CommitmentAmendment)
            .where(CommitmentAmendment.project_id == project.id)
            .order_by(CommitmentAmendment.created_at.desc())
        ).all()
    )
    evidence_raw = list(
        db.scalars(
            select(Evidence)
            .options(selectinload(Evidence.assessments))
            .where(
                Evidence.project_id == project.id,
                Evidence.is_active.is_(True),
            )
            .order_by(Evidence.created_at.desc())
        ).all()
    )
    matches_raw = list(
        db.scalars(
            select(CommitmentEvidenceMatch)
            .where(
                CommitmentEvidenceMatch.project_id == project.id,
                CommitmentEvidenceMatch.is_active.is_(True),
            )
            .order_by(CommitmentEvidenceMatch.created_at.desc())
        ).all()
    )
    findings_raw = list(
        db.scalars(
            select(Finding)
            .where(
                Finding.project_id == project.id,
                Finding.is_active.is_(True),
            )
            .order_by(Finding.created_at.desc())
        ).all()
    )
    sites_raw = list(
        db.scalars(
            select(GeospatialSite)
            .where(GeospatialSite.project_id == project.id)
            .order_by(GeospatialSite.created_at.desc())
        ).all()
    )

    entity_ids: set[UUID] = {project.id}
    entity_ids.update(d.id for d in docs)
    entity_ids.update(c.id for c in commitments_raw)
    entity_ids.update(e.id for e in evidence_raw)
    entity_ids.update(f.id for f in findings_raw)
    entity_ids.update(a.id for a in amendments_raw)
    entity_ids.update(m.id for m in matches_raw)
    entity_ids.update(s.id for s in sites_raw)

    audits_raw = list(
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.entity_id.in_(list(entity_ids)))
            .order_by(AuditEvent.created_at.desc())
            .limit(150)
        ).all()
    )

    matrix_by_cid = {row.commitment_id: row for row in dashboard.matrix}
    comm_rows_list: list[dict[str, object]] = []
    overdue_rows_list: list[dict[str, object]] = []

    for c in commitments_raw:
        doc = docs_by_id.get(c.document_id) if c.document_id else None
        mrow = matrix_by_cid.get(c.id)
        eff_qty = (
            str(mrow.effective_target_quantity)
            if mrow and mrow.effective_target_quantity is not None
            else (str(c.target_quantity) if c.target_quantity is not None else None)
        )
        eff_unit = (mrow.effective_unit if mrow else None) or c.unit
        eff_deadline = (
            mrow.effective_deadline if mrow else None
        ) or c.original_deadline
        indicator = mrow.indicator_status if mrow else "pending_human_review"
        indicator_lbl = (
            INDICATOR_LABELS.get(indicator, indicator)
            if mrow
            else "Extracted commitment awaiting human approval"
        )
        is_overdue = (
            c.review_status == "approved"
            and eff_deadline is not None
            and eff_deadline < as_of
            and indicator
            in {
                "no_evidence_submitted",
                "evidence_submitted_unreviewed",
                "potential_discrepancy_identified",
                "discrepancy_confirmed",
            }
        )

        item_dict: dict[str, object] = {
            "commitment_id": str(c.id),
            "statement": c.statement,
            "category": c.category,
            "responsible_entity": c.responsible_entity,
            "target_quantity": str(c.target_quantity)
            if c.target_quantity is not None
            else None,
            "unit": c.unit,
            "original_deadline": _serialize_date(c.original_deadline),
            "effective_target_quantity": eff_qty,
            "effective_unit": eff_unit,
            "effective_deadline": _serialize_date(eff_deadline),
            "frequency": c.frequency,
            "review_status": c.review_status,
            "reviewed_at": _serialize_date(c.reviewed_at),
            "reviewer_notes": c.reviewer_notes,
            "indicator_status": indicator,
            "indicator_label": indicator_lbl,
            "provenance_stage": _provenance_for_commitment(c),
            "document_id": str(c.document_id) if c.document_id else None,
            "document_filename": doc.filename if doc else None,
            "document_sha256": doc.sha256 if doc else None,
            "source_page": c.source_page,
            "source_section_ref": c.source_section_ref,
            "source_quote": c.source_quote,
            "commitment_extraction_run_id": str(c.commitment_extraction_run_id)
            if c.commitment_extraction_run_id
            else None,
            "is_overdue_as_of_report": is_overdue,
        }
        comm_rows_list.append(item_dict)
        if is_overdue:
            overdue_rows_list.append(item_dict)

    scoped_evidence = [
        ev
        for ev in evidence_raw
        if _in_period(
            ev.evidence_date or ev.reporting_period_end or ev.created_at, p_start, p_end
        )
    ]
    evidence_rows_list: list[dict[str, object]] = []
    for ev in scoped_evidence:
        doc = docs_by_id.get(ev.source_document_id) if ev.source_document_id else None
        assessments = [
            {
                "assessment_id": str(ass.id),
                "assessment_level": ass.assessment_level,
                "status": ass.status,
                "what_it_supports": ass.what_it_supports,
                "what_it_does_not_establish": ass.what_it_does_not_establish,
                "review_status": ass.review_status,
                "provenance_stage": "ai_evidence_assessment",
            }
            for ass in ev.assessments
        ]
        evidence_rows_list.append(
            {
                "evidence_id": str(ev.id),
                "commitment_id": str(ev.commitment_id) if ev.commitment_id else None,
                "title": ev.title,
                "evidence_type": ev.evidence_type,
                "evidence_tier": ev.evidence_tier,
                "category": ev.category,
                "measured_value": str(ev.measured_value)
                if ev.measured_value is not None
                else None,
                "unit": ev.unit,
                "evidence_date": _serialize_date(ev.evidence_date),
                "reporting_period_start": _serialize_date(ev.reporting_period_start),
                "reporting_period_end": _serialize_date(ev.reporting_period_end),
                "review_status": ev.review_status,
                "reviewed_at": _serialize_date(ev.reviewed_at),
                "reviewer_notes": ev.reviewer_notes,
                "provenance_stage": _provenance_for_evidence(ev),
                "document_id": str(ev.source_document_id)
                if ev.source_document_id
                else None,
                "document_filename": doc.filename if doc else None,
                "document_sha256": doc.sha256 if doc else None,
                "source_page": ev.source_page,
                "source_section_ref": ev.source_section_ref,
                "source_quote": ev.source_quote,
                "latitude": str(ev.latitude) if ev.latitude is not None else None,
                "longitude": str(ev.longitude) if ev.longitude is not None else None,
                "spatial_precision": ev.spatial_precision,
                "assessments": assessments,
            }
        )

    scoped_findings = [
        f
        for f in findings_raw
        if _in_period(f.reported_date or f.created_at, p_start, p_end)
    ]
    finding_rows_list: list[dict[str, object]] = []
    for f in scoped_findings:
        finding_rows_list.append(
            {
                "finding_id": str(f.id),
                "commitment_id": str(f.commitment_id),
                "evidence_id": str(f.evidence_id) if f.evidence_id else None,
                "match_id": str(f.match_id) if f.match_id else None,
                "amendment_id": str(f.amendment_id) if f.amendment_id else None,
                "finding_type": f.finding_type,
                "classification": f.classification,
                "discrepancy_status": f.discrepancy_status,
                "provenance_stage": _provenance_for_finding(f),
                "original_statement": f.original_statement,
                "later_statement": f.later_statement,
                "difference": f.difference,
                "explanation": f.explanation,
                "expected_value": str(f.expected_value)
                if f.expected_value is not None
                else None,
                "reported_value": str(f.reported_value)
                if f.reported_value is not None
                else None,
                "expected_unit": f.expected_unit,
                "reported_unit": f.reported_unit,
                "expected_deadline": _serialize_date(f.expected_deadline),
                "reported_date": _serialize_date(f.reported_date),
                "review_status": f.review_status,
                "reviewed_at": _serialize_date(f.reviewed_at),
                "reviewer_notes": f.reviewer_notes,
                "source_citations": list(f.source_citations or []),
            }
        )

    amendment_rows_list = [
        {
            "amendment_id": str(am.id),
            "commitment_id": str(am.commitment_id),
            "amendment_title": am.amendment_title,
            "amendment_summary": am.amendment_summary,
            "amendment_date": _serialize_date(am.amendment_date),
            "new_target_quantity": str(am.new_target_quantity)
            if am.new_target_quantity is not None
            else None,
            "new_unit": am.new_unit,
            "new_deadline": _serialize_date(am.new_deadline),
            "is_authorized": am.is_authorized,
            "authorization_reference": am.authorization_reference,
            "review_status": am.review_status,
            "document_id": str(am.source_document_id)
            if am.source_document_id
            else None,
            "document_filename": (
                docs_by_id[am.source_document_id].filename
                if am.source_document_id in docs_by_id
                else None
            ),
            "source_page": am.source_page,
            "source_quote": am.source_quote,
        }
        for am in amendments_raw
    ]

    site_rows_list: list[dict[str, object]] = []
    for s in sites_raw:
        dist_km, alignment = compute_spatial_alignment(
            project,
            float(s.latitude),
            float(s.longitude),
            float(s.buffer_radius_km) if s.buffer_radius_km is not None else None,
        )
        doc = docs_by_id.get(s.source_document_id) if s.source_document_id else None
        site_rows_list.append(
            {
                "site_id": str(s.id),
                "name": s.name,
                "site_type": s.site_type,
                "latitude": str(s.latitude),
                "longitude": str(s.longitude),
                "buffer_radius_km": str(s.buffer_radius_km)
                if s.buffer_radius_km is not None
                else None,
                "coordinate_source": s.coordinate_source,
                "precision_label": s.precision_label,
                "verification_status": s.verification_status,
                "reviewed_at": _serialize_date(s.reviewed_at),
                "distance_from_project_km": dist_km,
                "spatial_alignment_status": alignment,
                "document_id": str(s.source_document_id)
                if s.source_document_id
                else None,
                "document_filename": doc.filename if doc else None,
                "source_page": s.source_page,
                "source_reference": s.source_reference,
            }
        )

    source_doc_rows_list = [
        {
            "document_id": str(d.id),
            "filename": d.filename,
            "document_role": d.document_role,
            "document_date": _serialize_date(d.document_date),
            "reporting_period_start": _serialize_date(d.reporting_period_start),
            "reporting_period_end": _serialize_date(d.reporting_period_end),
            "size_bytes": d.size_bytes,
            "sha256": d.sha256,
            "status": d.status,
        }
        for d in docs
    ]

    audit_rows_list = [
        {
            "audit_event_id": str(a.id),
            "action": a.action,
            "entity_type": a.entity_type,
            "entity_id": str(a.entity_id),
            "created_at": _serialize_date(a.created_at),
            "summary": json.dumps(a.changes or {}, ensure_ascii=False)[:240],
        }
        for a in audits_raw
    ]

    comm_rows, comm_avail, comm_trunc = _cap_list(comm_rows_list)
    ev_rows, ev_avail, ev_trunc = _cap_list(evidence_rows_list)
    find_rows, find_avail, find_trunc = _cap_list(finding_rows_list)
    am_rows, _am_avail, am_trunc = _cap_list(amendment_rows_list)
    site_rows, site_avail, site_trunc = _cap_list(site_rows_list)
    doc_rows, doc_avail, doc_trunc = _cap_list(source_doc_rows_list)

    kpis = {
        "approved_commitments": dashboard.approved_commitments,
        "pending_commitments": dashboard.pending_commitments,
        "evidence_total": dashboard.evidence_total,
        "evidence_verified": dashboard.evidence_verified,
        "evidence_unverified": dashboard.evidence_unverified,
        "commitments_awaiting_evidence": dashboard.commitments_awaiting_evidence,
        "pending_human_reviews": dashboard.pending_human_reviews,
        "potential_discrepancies": dashboard.potential_discrepancies,
        "confirmed_discrepancies": dashboard.confirmed_discrepancies,
        "missed_reporting_periods_total": dashboard.missed_reporting_periods_total,
        "overdue_commitments": len(overdue_rows_list),
        "geospatial_sites_total": len(sites_raw),
        "geospatial_sites_verified": sum(
            1 for s in sites_raw if s.verification_status == "verified"
        ),
        "evidence_coverage_pct": analytics.summary.evidence_coverage_pct,
    }

    snapshot = {
        "schema_version": "phase7-report-v1",
        "metadata": {
            "report_id": str(report.id),
            "version": report.version,
            "parent_report_id": str(report.parent_report_id)
            if report.parent_report_id
            else None,
            "report_type": rtype,
            "report_type_label": t(lang, f"report_type_{rtype}"),
            "language": lang,
            "title": report.title,
            "generated_at": generated_at.isoformat(),
            "reporting_period_start": _serialize_date(p_start),
            "reporting_period_end": _serialize_date(p_end),
            "as_of_date": as_of.isoformat(),
            "include_ai_summary": report.include_ai_summary,
        },
        "project": {
            "id": str(project.id),
            "name": project.name,
            "project_type": project.project_type,
            "proponent": project.proponent,
            "location": project.location,
            "state": project.state,
            "district": project.district,
            "latitude": str(project.latitude) if project.latitude is not None else None,
            "longitude": str(project.longitude)
            if project.longitude is not None
            else None,
            "status": project.status,
            "description": project.description,
        },
        "kpis": kpis,
        "indicator_breakdown": dashboard.indicator_breakdown,
        "commitments": comm_rows if include_commitments else [],
        "overdue_commitments": overdue_rows_list[
            : settings.report_max_records_per_section
        ]
        if include_commitments
        else [],
        "evidence_items": ev_rows if include_evidence else [],
        "findings": find_rows if include_findings else [],
        "amendments": am_rows if (include_commitments or include_findings) else [],
        "analytics": (
            {
                "category_breakdown": [
                    row.model_dump(mode="json") for row in analytics.category_breakdown
                ],
                "evidence_tier_breakdown": [
                    row.model_dump(mode="json")
                    for row in analytics.evidence_tier_breakdown
                ],
                "finding_classification_breakdown": [
                    row.model_dump(mode="json")
                    for row in analytics.finding_classification_breakdown
                ],
                "reporting_trends": [
                    row.model_dump(mode="json") for row in analytics.reporting_trends
                ],
            }
            if include_analytics
            else None
        ),
        "geospatial": (
            {
                "sites": site_rows,
                "geo_tagged_evidence_count": geo_map.summary.geo_tagged_evidence_total,
                "outside_buffer_alerts": geo_map.summary.outside_buffer_alerts,
                "spatial_alerts": [
                    row.model_dump(mode="json") for row in geo_map.spatial_alerts[:50]
                ],
                "satellite_integration": geo_map.satellite_integration.model_dump(
                    mode="json"
                ),
            }
            if include_geospatial
            else None
        ),
        "source_documents": doc_rows,
        "audit_trail": audit_rows_list,
        "truncation": {
            "commitments": comm_trunc,
            "evidence_items": ev_trunc,
            "findings": find_trunc,
            "amendments": am_trunc,
            "geospatial_sites": site_trunc,
            "source_documents": doc_trunc,
        },
        "disclaimer": analytics.disclaimer,
        "limitations": t(lang, "limitation_body"),
    }

    source_summary = {
        "scope": "project",
        "project_id": str(project.id),
        "documents_count": doc_avail,
        "commitments_count": comm_avail,
        "evidence_count": ev_avail,
        "findings_count": find_avail,
        "overdue_count": len(overdue_rows_list),
        "geospatial_sites_count": site_avail,
        "audit_events_count": len(audit_rows_list),
    }
    return snapshot, source_summary
