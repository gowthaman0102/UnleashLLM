"""Evidence extraction, listing, editing, assessment, and review API routes."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    authorize_assessment_action,
    authorize_document_action,
    authorize_evidence_action,
    authorize_project_action,
    get_current_auth,
)
from app.core.rbac import ROLE_STAKEHOLDER
from app.db.session import get_db
from app.schemas.evidence import (
    EvidenceAssessmentCreate,
    EvidenceAssessmentResponse,
    EvidenceDetailResponse,
    EvidenceExtractionRunResponse,
    EvidenceResponse,
    EvidenceReviewRequest,
    EvidenceReviewStatus,
    EvidenceTier,
    EvidenceUpdate,
)
from app.services.evidence_job_manager import enqueue_evidence_extraction
from app.services.evidence_service import (
    create_evidence_assessment,
    get_evidence_detail,
    get_evidence_extraction_run,
    list_document_evidence,
    list_evidence_extraction_runs,
    list_project_evidence,
    review_evidence,
    review_evidence_assessment,
    update_evidence,
)

router = APIRouter(tags=["evidence"])


@router.post(
    "/documents/{document_id}/evidence/extract",
    response_model=EvidenceExtractionRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_evidence_extraction(
    document_id: UUID,
    reextract: bool = Query(default=False),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> EvidenceExtractionRunResponse:
    """Initiate bounded AI evidence extraction for an extracted document."""
    authorize_document_action(db, auth, document_id, "evidence:extract")
    run = enqueue_evidence_extraction(db, document_id, reextract=reextract)
    return EvidenceExtractionRunResponse.from_run(run)


@router.get(
    "/documents/{document_id}/evidence-extraction-runs",
    response_model=list[EvidenceExtractionRunResponse],
)
def get_document_evidence_runs(
    document_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[EvidenceExtractionRunResponse]:
    """List AI evidence extraction runs for a document."""
    authorize_document_action(db, auth, document_id, "evidence:read")
    return [
        EvidenceExtractionRunResponse.from_run(run)
        for run in list_evidence_extraction_runs(db, document_id)
    ]


@router.get(
    "/documents/{document_id}/evidence-extraction-runs/{run_id}",
    response_model=EvidenceExtractionRunResponse,
)
def get_document_evidence_run(
    document_id: UUID,
    run_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> EvidenceExtractionRunResponse:
    """Retrieve status and chunk progress for an AI evidence extraction run."""
    authorize_document_action(db, auth, document_id, "evidence:read")
    return EvidenceExtractionRunResponse.from_run(
        get_evidence_extraction_run(db, document_id, run_id)
    )


@router.get(
    "/documents/{document_id}/evidence",
    response_model=list[EvidenceResponse],
)
def get_document_evidence(
    document_id: UUID,
    include_superseded: bool = Query(default=False),
    review_status: EvidenceReviewStatus | None = Query(default=None),
    category: str | None = Query(default=None),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[EvidenceResponse]:
    """List evidence items extracted from a document (stakeholders see approved only)."""
    _, project_role = authorize_document_action(db, auth, document_id, "evidence:read")
    if project_role == ROLE_STAKEHOLDER:
        if review_status is not None and review_status != EvidenceReviewStatus.APPROVED:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Stakeholders may only view approved evidence records.",
            )
        review_status = EvidenceReviewStatus.APPROVED
        include_superseded = False
    rows = list_document_evidence(
        db,
        document_id,
        include_superseded=include_superseded,
        review_status=review_status,
        category=category,
    )
    return [EvidenceResponse.from_evidence(row) for row in rows]


@router.get(
    "/projects/{project_id}/evidence",
    response_model=list[EvidenceResponse],
)
def get_project_evidence(
    project_id: UUID,
    search: str | None = Query(default=None),
    category: str | None = Query(default=None),
    review_status: EvidenceReviewStatus | None = Query(default=None),
    evidence_tier: EvidenceTier | None = Query(default=None),
    reporting_period_start: date | None = Query(default=None),
    reporting_period_end: date | None = Query(default=None),
    document_id: UUID | None = Query(default=None),
    include_superseded: bool = Query(default=False),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[EvidenceResponse]:
    """List and filter evidence items across an authorized project."""
    _, project_role = authorize_project_action(db, auth, project_id, "evidence:read")
    if project_role == ROLE_STAKEHOLDER:
        if review_status is not None and review_status != EvidenceReviewStatus.APPROVED:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Stakeholders may only view approved evidence records.",
            )
        review_status = EvidenceReviewStatus.APPROVED
        include_superseded = False
    rows = list_project_evidence(
        db,
        project_id,
        search=search,
        category=category,
        review_status=review_status,
        evidence_tier=evidence_tier,
        reporting_period_start=reporting_period_start,
        reporting_period_end=reporting_period_end,
        document_id=document_id,
        include_superseded=include_superseded,
    )
    return [EvidenceResponse.from_evidence(row) for row in rows]


@router.get("/evidence/{evidence_id}", response_model=EvidenceDetailResponse)
def retrieve_evidence(
    evidence_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> EvidenceDetailResponse:
    """Retrieve evidence detail with immutable AI snapshot, assessments, reviews, and source pages."""
    authorize_evidence_action(db, auth, evidence_id, "evidence:read")
    return get_evidence_detail(db, evidence_id)


@router.patch("/evidence/{evidence_id}", response_model=EvidenceDetailResponse)
def edit_evidence(
    evidence_id: UUID,
    data: EvidenceUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> EvidenceDetailResponse:
    """Edit evidence fields while preserving the original AI extraction snapshot."""
    authorize_evidence_action(db, auth, evidence_id, "evidence:write")
    return update_evidence(db, evidence_id, data)


@router.post(
    "/evidence/{evidence_id}/assessments",
    response_model=EvidenceAssessmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_evidence_assessment(
    evidence_id: UUID,
    data: EvidenceAssessmentCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> EvidenceAssessmentResponse:
    """Attach an activity/output/outcome/impact distinction assessment to an evidence item."""
    authorize_evidence_action(db, auth, evidence_id, "evidence:write")
    return create_evidence_assessment(db, evidence_id, data)


@router.post("/evidence/{evidence_id}/review", response_model=EvidenceDetailResponse)
def submit_evidence_review(
    evidence_id: UUID,
    data: EvidenceReviewRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> EvidenceDetailResponse:
    """Approve, reject, or mark an evidence item as needing correction."""
    authorize_evidence_action(db, auth, evidence_id, "evidence:review")
    return review_evidence(db, evidence_id, data, reviewer_id=auth.user.id)


@router.post(
    "/assessments/{assessment_id}/review",
    response_model=EvidenceAssessmentResponse,
)
def submit_assessment_review(
    assessment_id: UUID,
    data: EvidenceReviewRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> EvidenceAssessmentResponse:
    """Approve, reject, or mark an evidence assessment as needing correction."""
    authorize_assessment_action(db, auth, assessment_id, "evidence:review")
    return review_evidence_assessment(db, assessment_id, data, reviewer_id=auth.user.id)
