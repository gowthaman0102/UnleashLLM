"""Pydantic schemas for Phase 7 stakeholder accountability reporting and exports."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ReportType = Literal[
    "project_accountability",
    "environmental_commitments",
    "evidence_verification",
    "promise_drift_discrepancy",
    "environmental_analytics",
    "geospatial_project",
    "comprehensive_project",
    "portfolio_accountability",
]
ReportLanguage = Literal["en", "ta"]
ReportStatus = Literal["processing", "completed", "failed"]
ReportExportFormat = Literal["pdf", "csv", "json"]


class ReportCreateRequest(BaseModel):
    """Trigger asynchronous generation of a persistent bilingual accountability report."""

    report_type: ReportType
    project_id: UUID | None = None
    language: ReportLanguage = "en"
    title: str | None = Field(default=None, max_length=255)
    reporting_period_start: date | None = None
    reporting_period_end: date | None = None
    include_ai_summary: bool = False

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed or None

    @model_validator(mode="after")
    def validate_scope_and_dates(self) -> "ReportCreateRequest":
        if (
            self.report_type == "portfolio_accountability"
            and self.project_id is not None
        ):
            raise ValueError(
                "portfolio_accountability reports cover all projects and must not specify project_id."
            )
        if self.report_type != "portfolio_accountability" and self.project_id is None:
            raise ValueError("project_id is required for project-scoped report types.")
        if (
            self.reporting_period_start is not None
            and self.reporting_period_end is not None
            and self.reporting_period_end < self.reporting_period_start
        ):
            raise ValueError(
                "reporting_period_end must be on or after reporting_period_start."
            )
        return self


class ReportRegenerateRequest(BaseModel):
    """Create a new versioned snapshot from an existing report configuration."""

    language: ReportLanguage | None = None
    title: str | None = Field(default=None, max_length=255)
    reporting_period_start: date | None = None
    reporting_period_end: date | None = None
    include_ai_summary: bool | None = None

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed or None


class ReportStatusResponse(BaseModel):
    """Lightweight status view for background report generation polling."""

    id: UUID
    project_id: UUID | None = None
    report_type: ReportType | str
    language: ReportLanguage | str
    version: int
    status: ReportStatus | str
    ai_summary_status: str | None = None
    pdf_renderer_engine: str | None = None
    pdf_page_count: int | None = None
    pdf_available: bool
    csv_available: bool
    json_available: bool
    error: str | None = None
    error_code: str | None = None
    started_at: datetime
    completed_at: datetime | None = None


class ReportResponse(BaseModel):
    """Public metadata view of a generated report (never exposes filesystem paths)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID | None = None
    project_name: str | None = None
    parent_report_id: UUID | None = None
    version: int
    report_type: ReportType | str
    language: ReportLanguage | str
    status: ReportStatus | str
    title: str
    reporting_period_start: date | None = None
    reporting_period_end: date | None = None
    include_ai_summary: bool
    ai_summary_status: str | None = None
    ai_model_name: str | None = None
    executive_summary: str | None = None
    pdf_renderer_engine: str | None = None
    pdf_size_bytes: int | None = None
    pdf_sha256: str | None = None
    pdf_page_count: int | None = None
    csv_size_bytes: int | None = None
    csv_sha256: str | None = None
    json_size_bytes: int | None = None
    json_sha256: str | None = None
    pdf_available: bool
    csv_available: bool
    json_available: bool
    source_summary: dict[str, object] = Field(default_factory=dict)
    error: str | None = None
    error_code: str | None = None
    started_at: datetime
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_report(
        cls, report: object, *, project_name: str | None = None
    ) -> "ReportResponse":
        internal_error = getattr(report, "error", None)
        public_error = getattr(report, "public_error", None)
        error_code = getattr(report, "error_code", None)
        proj = getattr(report, "project", None)
        resolved_project_name = project_name or (
            getattr(proj, "name", None) if proj is not None else None
        )
        return cls(
            id=report.id,
            project_id=report.project_id,
            project_name=resolved_project_name,
            parent_report_id=report.parent_report_id,
            version=report.version,
            report_type=report.report_type,
            language=report.language,
            status=report.status,
            title=report.title,
            reporting_period_start=report.reporting_period_start,
            reporting_period_end=report.reporting_period_end,
            include_ai_summary=bool(report.include_ai_summary),
            ai_summary_status=report.ai_summary_status,
            ai_model_name=report.ai_model_name,
            executive_summary=report.executive_summary,
            pdf_renderer_engine=report.pdf_renderer_engine,
            pdf_size_bytes=report.pdf_size_bytes,
            pdf_sha256=report.pdf_sha256,
            pdf_page_count=report.pdf_page_count,
            csv_size_bytes=report.csv_size_bytes,
            csv_sha256=report.csv_sha256,
            json_size_bytes=report.json_size_bytes,
            json_sha256=report.json_sha256,
            pdf_available=bool(report.pdf_stored_filename),
            csv_available=bool(report.csv_stored_filename),
            json_available=bool(report.json_stored_filename),
            source_summary=dict(getattr(report, "source_summary", {}) or {}),
            error=(
                public_error
                if public_error
                else ("Report generation failed." if internal_error else None)
            ),
            error_code=(
                error_code
                if error_code
                else ("REPORT_GENERATION_FAILED" if internal_error else None)
            ),
            started_at=report.started_at,
            completed_at=report.completed_at,
            created_at=report.created_at,
            updated_at=report.updated_at,
        )


class ReportDetailResponse(ReportResponse):
    """Full immutable report snapshot detail alongside report metadata."""

    report_snapshot: dict[str, object] | None = None

    @classmethod
    def from_report_detail(
        cls, report: object, *, project_name: str | None = None
    ) -> "ReportDetailResponse":
        base = ReportResponse.from_report(report, project_name=project_name)
        return cls(
            **base.model_dump(),
            report_snapshot=getattr(report, "report_snapshot", None),
        )
