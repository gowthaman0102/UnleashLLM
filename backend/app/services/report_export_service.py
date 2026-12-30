"""CSV and JSON report export formatters with CSV formula injection protection."""

from __future__ import annotations

import csv
from io import StringIO
import json
import re
from typing import Any

_NUMERIC_RE = re.compile(r"^-?\d+(\.\d+)?$")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: object) -> str:
    """Neutralize spreadsheet formula injection while preserving signed numeric values."""
    if value is None:
        return ""
    text = str(value)
    if text == "":
        return ""
    if _NUMERIC_RE.fullmatch(text):
        return text
    if text.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text


def export_report_csv_bytes(
    snapshot: dict[str, Any],
    *,
    executive_summary: str,
    ai_summary_status: str,
    ai_model_name: str | None,
) -> bytes:
    """Render report records into UTF-8 BOM CSV matching the immutable report snapshot."""
    buf = StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")

    headers = [
        "section",
        "record_id",
        "project_name",
        "category_or_type",
        "status_or_indicator",
        "provenance_stage",
        "statement_or_title",
        "value_or_target",
        "unit",
        "date_or_deadline",
        "human_review_status",
        "source_document_id",
        "source_document_filename",
        "source_page",
        "notes_or_explanation",
    ]
    writer.writerow(headers)

    meta = snapshot.get("metadata") or {}
    project = snapshot.get("project") or {}
    proj_name = project.get("name") or "Portfolio"

    def write_row(values: list[object]) -> None:
        writer.writerow([sanitize_csv_cell(v) for v in values])

    write_row(
        [
            "metadata",
            meta.get("report_id"),
            proj_name,
            meta.get("report_type"),
            f"v{meta.get('version')} ({meta.get('language')})",
            ai_summary_status,
            meta.get("title"),
            ai_model_name or "",
            "",
            meta.get("generated_at"),
            "",
            "",
            "",
            "",
            executive_summary,
        ]
    )

    for key, val in (snapshot.get("kpis") or {}).items():
        write_row(
            [
                "kpi",
                key,
                proj_name,
                "kpi",
                "",
                "deterministic",
                key,
                val,
                "",
                "",
                "",
                "",
                "",
                "",
                "",
            ]
        )

    for c in snapshot.get("commitments") or []:
        write_row(
            [
                "commitment",
                c.get("commitment_id"),
                proj_name,
                c.get("category"),
                c.get("indicator_status"),
                c.get("provenance_stage"),
                c.get("statement"),
                c.get("effective_target_quantity"),
                c.get("effective_unit"),
                c.get("effective_deadline"),
                c.get("review_status"),
                c.get("document_id"),
                c.get("document_filename"),
                c.get("source_page"),
                c.get("source_quote"),
            ]
        )

    for ev in snapshot.get("evidence_items") or []:
        write_row(
            [
                "evidence",
                ev.get("evidence_id"),
                proj_name,
                ev.get("evidence_tier"),
                ev.get("evidence_type"),
                ev.get("provenance_stage"),
                ev.get("title"),
                ev.get("measured_value"),
                ev.get("unit"),
                ev.get("evidence_date"),
                ev.get("review_status"),
                ev.get("document_id"),
                ev.get("document_filename"),
                ev.get("source_page"),
                ev.get("source_quote"),
            ]
        )

    for f in snapshot.get("findings") or []:
        write_row(
            [
                "finding",
                f.get("finding_id"),
                proj_name,
                f.get("finding_type"),
                f.get("discrepancy_status"),
                f.get("provenance_stage"),
                f.get("original_statement"),
                f.get("reported_value"),
                f.get("reported_unit"),
                f.get("reported_date") or f.get("expected_deadline"),
                f.get("review_status"),
                "",
                "",
                "",
                f.get("explanation"),
            ]
        )

    for am in snapshot.get("amendments") or []:
        write_row(
            [
                "amendment",
                am.get("amendment_id"),
                proj_name,
                "authorized" if am.get("is_authorized") else "unverified",
                am.get("review_status"),
                "amendment",
                am.get("amendment_title"),
                am.get("new_target_quantity"),
                am.get("new_unit"),
                am.get("new_deadline") or am.get("amendment_date"),
                am.get("review_status"),
                am.get("document_id"),
                am.get("document_filename"),
                am.get("source_page"),
                am.get("amendment_summary"),
            ]
        )

    geo = snapshot.get("geospatial")
    if isinstance(geo, dict):
        for s in geo.get("sites") or []:
            write_row(
                [
                    "geospatial_site",
                    s.get("site_id"),
                    proj_name,
                    s.get("site_type"),
                    s.get("spatial_alignment_status"),
                    s.get("coordinate_source"),
                    s.get("name"),
                    f"{s.get('latitude')},{s.get('longitude')}",
                    s.get("distance_from_project_km"),
                    s.get("reviewed_at"),
                    s.get("verification_status"),
                    s.get("document_id"),
                    s.get("document_filename"),
                    s.get("source_page"),
                    s.get("source_reference"),
                ]
            )

    portfolio = snapshot.get("portfolio")
    if isinstance(portfolio, dict):
        for row in portfolio.get("project_comparisons") or []:
            write_row(
                [
                    "portfolio_project",
                    row.get("project_id"),
                    row.get("project_name"),
                    row.get("project_type"),
                    row.get("dominant_indicator"),
                    row.get("attention_level"),
                    row.get("project_name"),
                    row.get("approved_commitments"),
                    "commitments",
                    "",
                    row.get("status"),
                    "",
                    "",
                    "",
                    f"verified_evidence={row.get('evidence_verified')}, confirmed_discrepancies={row.get('confirmed_discrepancies')}",
                ]
            )

    for doc in snapshot.get("source_documents") or []:
        write_row(
            [
                "source_document",
                doc.get("document_id"),
                doc.get("project_name") or proj_name,
                doc.get("document_role"),
                doc.get("status"),
                "source_document",
                doc.get("filename"),
                doc.get("size_bytes"),
                "bytes",
                doc.get("document_date"),
                "",
                doc.get("document_id"),
                doc.get("filename"),
                "",
                doc.get("sha256"),
            ]
        )

    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def export_report_json_bytes(
    snapshot: dict[str, Any],
    *,
    executive_summary: str,
    ai_summary_status: str,
    ai_model_name: str | None,
) -> bytes:
    """Serialize immutable verified report payload as UTF-8 JSON."""
    payload = {
        **snapshot,
        "executive_summary": executive_summary,
        "ai_summary_status": ai_summary_status,
        "ai_model_name": ai_model_name,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
