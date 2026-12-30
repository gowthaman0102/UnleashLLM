"""Accountability API routes: matching, promise drift detection, amendments, review, and dashboard."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    authorize_amendment_action,
    authorize_commitment_action,
    authorize_finding_action,
    authorize_match_action,
    authorize_project_action,
    get_accessible_project_ids,
    get_current_auth,
    require_permission,
)
from app.db.session import get_db
from app.schemas.accountability import (
    AccountabilityAnalysisRunResponse,
    AnalyzeAccountabilityRequest,
    CommitmentAmendmentCreate,
    CommitmentAmendmentResponse,
    CommitmentAmendmentReviewRequest,
    CommitmentEvidenceMatchResponse,
    FindingResponse,
    FindingReviewRequest,
    GlobalAccountabilitySummaryResponse,
    MatchCreateRequest,
    MatchReviewRequest,
    ProjectAccountabilityDashboardResponse,
)
from app.schemas.commitment import CommitmentResponse
from app.services.accountability_dashboard_service import (
    build_global_accountability_summary,
    build_project_accountability_dashboard,
)
from app.services.accountability_job_manager import enqueue_accountability_analysis
from app.services.accountability_service import (
    create_manual_match,
    get_analysis_run,
    list_analysis_runs,
    list_commitment_matches,
    list_project_findings,
    list_project_matches,
    list_unmatched_commitments,
    review_finding,
    review_match,
)
from app.services.amendment_service import (
    create_amendment,
    list_project_amendments,
    review_amendment,
)

router = APIRouter(tags=["accountability"])


@router.post(
    "/projects/{project_id}/accountability/analyze",
    response_model=AccountabilityAnalysisRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_accountability_analysis(
    project_id: UUID,
    reassess: bool = Query(default=False),
    payload: AnalyzeAccountabilityRequest = Body(
        default_factory=AnalyzeAccountabilityRequest
    ),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> AccountabilityAnalysisRunResponse:
    """Trigger AI-assisted commitment-evidence matching and deterministic promise drift analysis."""
    authorize_project_action(db, auth, project_id, "accountability:run")
    run = enqueue_accountability_analysis(
        db,
        project_id,
        reassess=bool(reassess or payload.reassess),
        reassessment_reason=payload.reassessment_reason,
        as_of_date=payload.as_of_date,
    )
    return AccountabilityAnalysisRunResponse.from_run(run)


@router.get(
    "/projects/{project_id}/accountability-runs",
    response_model=list[AccountabilityAnalysisRunResponse],
)
def get_accountability_runs(
    project_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[AccountabilityAnalysisRunResponse]:
    """List accountability analysis runs for an authorized project."""
    authorize_project_action(db, auth, project_id, "accountability:read")
    return [
        AccountabilityAnalysisRunResponse.from_run(run)
        for run in list_analysis_runs(db, project_id)
    ]


@router.get(
    "/projects/{project_id}/accountability-runs/{run_id}",
    response_model=AccountabilityAnalysisRunResponse,
)
def get_accountability_run_detail(
    project_id: UUID,
    run_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> AccountabilityAnalysisRunResponse:
    """Get detailed status for an accountability analysis run."""
    authorize_project_action(db, auth, project_id, "accountability:read")
    return AccountabilityAnalysisRunResponse.from_run(
        get_analysis_run(db, project_id, run_id)
    )


@router.get(
    "/projects/{project_id}/matches",
    response_model=list[CommitmentEvidenceMatchResponse],
)
def get_project_matches(
    project_id: UUID,
    commitment_id: UUID | None = Query(default=None),
    evidence_id: UUID | None = Query(default=None),
    match_status: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    include_superseded: bool = Query(default=False),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[CommitmentEvidenceMatchResponse]:
    """List M:N commitment-to-evidence matches for an authorized project."""
    authorize_project_action(db, auth, project_id, "accountability:read")
    return list_project_matches(
        db,
        project_id,
        commitment_id=commitment_id,
        evidence_id=evidence_id,
        match_status=match_status,
        review_status=review_status,
        include_superseded=include_superseded,
    )


@router.get(
    "/commitments/{commitment_id}/matches",
    response_model=list[CommitmentEvidenceMatchResponse],
)
def get_commitment_matches(
    commitment_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[CommitmentEvidenceMatchResponse]:
    """List all evidence matches linked to an approved commitment."""
    authorize_commitment_action(db, auth, commitment_id, "accountability:read")
    return list_commitment_matches(db, commitment_id)


@router.post(
    "/commitments/{commitment_id}/matches",
    response_model=CommitmentEvidenceMatchResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_manual_match(
    commitment_id: UUID,
    data: MatchCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CommitmentEvidenceMatchResponse:
    """Manually link an evidence record to an approved commitment."""
    authorize_commitment_action(db, auth, commitment_id, "accountability:write")
    return create_manual_match(db, commitment_id, data)


@router.post(
    "/matches/{match_id}/review",
    response_model=CommitmentEvidenceMatchResponse,
)
def submit_match_review(
    match_id: UUID,
    data: MatchReviewRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CommitmentEvidenceMatchResponse:
    """Approve, reject, or adjust a commitment-to-evidence match."""
    authorize_match_action(db, auth, match_id, "accountability:review")
    return review_match(db, match_id, data, reviewer_id=auth.user.id)


@router.get(
    "/projects/{project_id}/unmatched-commitments",
    response_model=list[CommitmentResponse],
)
def get_unmatched_commitments(
    project_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[CommitmentResponse]:
    """List approved commitments that currently have no submitted/matched evidence."""
    authorize_project_action(db, auth, project_id, "accountability:read")
    return list_unmatched_commitments(db, project_id)


@router.get(
    "/projects/{project_id}/findings",
    response_model=list[FindingResponse],
)
def get_project_findings(
    project_id: UUID,
    finding_type: str | None = Query(default=None),
    discrepancy_status: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    commitment_id: UUID | None = Query(default=None),
    include_superseded: bool = Query(default=False),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[FindingResponse]:
    """List promise drift, shortfall, missing report, contradiction, and amendment findings."""
    authorize_project_action(db, auth, project_id, "accountability:read")
    return list_project_findings(
        db,
        project_id,
        finding_type=finding_type,
        discrepancy_status=discrepancy_status,
        review_status=review_status,
        commitment_id=commitment_id,
        include_superseded=include_superseded,
    )


@router.post(
    "/findings/{finding_id}/review",
    response_model=FindingResponse,
)
def submit_finding_review(
    finding_id: UUID,
    data: FindingReviewRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> FindingResponse:
    """Confirm, dismiss, or mark a promise drift finding as needing correction."""
    authorize_finding_action(db, auth, finding_id, "accountability:review")
    return review_finding(db, finding_id, data, reviewer_id=auth.user.id)


@router.get(
    "/projects/{project_id}/amendments",
    response_model=list[CommitmentAmendmentResponse],
)
def get_project_amendments(
    project_id: UUID,
    commitment_id: UUID | None = Query(default=None),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[CommitmentAmendmentResponse]:
    """List proposed and formally authorized commitment amendments for an authorized project."""
    authorize_project_action(db, auth, project_id, "accountability:read")
    return [
        CommitmentAmendmentResponse.model_validate(item)
        for item in list_project_amendments(db, project_id, commitment_id=commitment_id)
    ]


@router.post(
    "/commitments/{commitment_id}/amendments",
    response_model=CommitmentAmendmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_amendment_proposal(
    commitment_id: UUID,
    data: CommitmentAmendmentCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CommitmentAmendmentResponse:
    """Submit a formal or proposed amendment referencing an approved commitment."""
    authorize_commitment_action(db, auth, commitment_id, "accountability:write")
    return CommitmentAmendmentResponse.model_validate(
        create_amendment(db, commitment_id, data)
    )


@router.post(
    "/amendments/{amendment_id}/review",
    response_model=CommitmentAmendmentResponse,
)
def submit_amendment_review(
    amendment_id: UUID,
    data: CommitmentAmendmentReviewRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CommitmentAmendmentResponse:
    """Verify/authorize or reject a proposed commitment amendment."""
    authorize_amendment_action(db, auth, amendment_id, "accountability:review")
    return CommitmentAmendmentResponse.model_validate(
        review_amendment(db, amendment_id, data, reviewer_id=auth.user.id)
    )


@router.get(
    "/projects/{project_id}/accountability",
    response_model=ProjectAccountabilityDashboardResponse,
)
def get_project_accountability_dashboard(
    project_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ProjectAccountabilityDashboardResponse:
    """Return Stage 5.6 project accountability summary, 5-state indicator matrix, and timeline."""
    authorize_project_action(db, auth, project_id, "accountability:read")
    return build_project_accountability_dashboard(db, project_id)


@router.get(
    "/accountability/summary",
    response_model=GlobalAccountabilitySummaryResponse,
)
def get_global_accountability_summary(
    auth: AuthContext = Depends(require_permission("accountability:read")),
    db: Session = Depends(get_db),
) -> GlobalAccountabilitySummaryResponse:
    """Return real accountability summary metrics scoped to projects authorized for caller."""
    allowed_ids = get_accessible_project_ids(db, auth)
    return build_global_accountability_summary(db, allowed_project_ids=allowed_ids)
