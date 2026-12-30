"""Commitment AI extraction, listing, editing, and human review API routes."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    authorize_commitment_action,
    authorize_document_action,
    authorize_project_action,
    get_current_auth,
)
from app.core.rbac import ROLE_STAKEHOLDER
from app.db.session import get_db
from app.schemas.commitment import (
    CommitmentDetailResponse,
    CommitmentExtractionRunResponse,
    CommitmentResponse,
    CommitmentReviewRequest,
    CommitmentReviewStatus,
    CommitmentUpdate,
    ProjectCommitmentSummaryResponse,
)
from app.services.commitment_job_manager import enqueue_commitment_extraction
from app.services.commitment_service import (
    get_commitment_detail,
    get_commitment_extraction_run,
    get_project_commitment_summary,
    list_commitment_extraction_runs,
    list_document_commitments,
    list_project_commitments,
    review_commitment,
    update_commitment,
)

router = APIRouter(tags=["commitments"])


@router.post(
    "/documents/{document_id}/commitments/extract",
    response_model=CommitmentExtractionRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_commitment_extraction(
    document_id: UUID,
    reextract: bool = Query(default=False),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CommitmentExtractionRunResponse:
    """Initiate bounded AI environmental commitment extraction for an extracted document."""
    authorize_document_action(db, auth, document_id, "commitments:extract")
    run = enqueue_commitment_extraction(db, document_id, reextract=reextract)
    return CommitmentExtractionRunResponse.from_run(run)


@router.get(
    "/documents/{document_id}/commitment-extraction-runs",
    response_model=list[CommitmentExtractionRunResponse],
)
def get_document_commitment_runs(
    document_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[CommitmentExtractionRunResponse]:
    """List AI commitment extraction runs for a document."""
    authorize_document_action(db, auth, document_id, "commitments:read")
    runs = list_commitment_extraction_runs(db, document_id)
    return [CommitmentExtractionRunResponse.from_run(run) for run in runs]


@router.get(
    "/documents/{document_id}/commitment-extraction-runs/{run_id}",
    response_model=CommitmentExtractionRunResponse,
)
def get_document_commitment_run(
    document_id: UUID,
    run_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CommitmentExtractionRunResponse:
    """Retrieve status and chunk progress for a specific AI commitment extraction run."""
    authorize_document_action(db, auth, document_id, "commitments:read")
    run = get_commitment_extraction_run(db, document_id, run_id)
    return CommitmentExtractionRunResponse.from_run(run)


@router.get(
    "/documents/{document_id}/commitments",
    response_model=list[CommitmentResponse],
)
def get_document_commitments(
    document_id: UUID,
    include_superseded: bool = Query(default=False),
    review_status: CommitmentReviewStatus | None = Query(default=None),
    category: str | None = Query(default=None),
    run_id: UUID | None = Query(default=None),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[CommitmentResponse]:
    """List commitments extracted from a document (stakeholders see approved records only)."""
    _, project_role = authorize_document_action(
        db, auth, document_id, "commitments:read"
    )
    if project_role == ROLE_STAKEHOLDER:
        if (
            review_status is not None
            and review_status != CommitmentReviewStatus.APPROVED
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Stakeholders may only view approved commitments.",
            )
        review_status = CommitmentReviewStatus.APPROVED
        include_superseded = False
    rows = list_document_commitments(
        db,
        document_id,
        include_superseded=include_superseded,
        review_status=review_status,
        category=category,
        run_id=run_id,
    )
    return [CommitmentResponse.from_commitment(row) for row in rows]


@router.get(
    "/projects/{project_id}/commitments",
    response_model=list[CommitmentResponse],
)
def get_project_commitments(
    project_id: UUID,
    search: str | None = Query(default=None),
    category: str | None = Query(default=None),
    review_status: CommitmentReviewStatus | None = Query(default=None),
    responsible_entity: str | None = Query(default=None),
    location: str | None = Query(default=None),
    deadline_before: date | None = Query(default=None),
    deadline_after: date | None = Query(default=None),
    document_id: UUID | None = Query(default=None),
    include_superseded: bool = Query(default=False),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[CommitmentResponse]:
    """List and filter environmental commitments across an authorized project."""
    _, project_role = authorize_project_action(db, auth, project_id, "commitments:read")
    if project_role == ROLE_STAKEHOLDER:
        if (
            review_status is not None
            and review_status != CommitmentReviewStatus.APPROVED
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Stakeholders may only view approved commitments.",
            )
        review_status = CommitmentReviewStatus.APPROVED
        include_superseded = False
    rows = list_project_commitments(
        db,
        project_id,
        search=search,
        category=category,
        review_status=review_status,
        responsible_entity=responsible_entity,
        location=location,
        deadline_before=deadline_before,
        deadline_after=deadline_after,
        document_id=document_id,
        include_superseded=include_superseded,
    )
    return [CommitmentResponse.from_commitment(row) for row in rows]


@router.get(
    "/projects/{project_id}/commitments/summary",
    response_model=ProjectCommitmentSummaryResponse,
)
def get_project_commitments_summary(
    project_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ProjectCommitmentSummaryResponse:
    """Return real database counts of commitment candidates, review states, and failed jobs."""
    authorize_project_action(db, auth, project_id, "commitments:read")
    return get_project_commitment_summary(db, project_id)


@router.get(
    "/commitments/{commitment_id}",
    response_model=CommitmentDetailResponse,
)
def retrieve_commitment(
    commitment_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CommitmentDetailResponse:
    """Retrieve a commitment with its immutable AI baseline, review history, and source text."""
    authorize_commitment_action(db, auth, commitment_id, "commitments:read")
    return get_commitment_detail(db, commitment_id)


@router.patch(
    "/commitments/{commitment_id}",
    response_model=CommitmentDetailResponse,
)
def edit_commitment(
    commitment_id: UUID,
    data: CommitmentUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CommitmentDetailResponse:
    """Edit commitment fields while preserving the original AI extraction snapshot."""
    authorize_commitment_action(db, auth, commitment_id, "commitments:write")
    return update_commitment(db, commitment_id, data)


@router.post(
    "/commitments/{commitment_id}/review",
    response_model=CommitmentDetailResponse,
)
def submit_commitment_review(
    commitment_id: UUID,
    data: CommitmentReviewRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CommitmentDetailResponse:
    """Approve, reject, or mark a commitment as needing correction."""
    authorize_commitment_action(db, auth, commitment_id, "commitments:review")
    return review_commitment(db, commitment_id, data, reviewer_id=auth.user.id)
