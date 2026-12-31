"""Bilingual HTML5/CSS-to-PDF report renderer with HarfBuzz Tamil support and PyMuPDF fallback."""

from __future__ import annotations

import html
import logging
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any

import fitz

from app.core.config import settings
from app.services.report_translations import t

logger = logging.getLogger(__name__)

_BROWSER_CANDIDATES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
)

_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\Nirmala.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansTamil-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansTamil-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansTamilUI-Regular.ttf",
    "/usr/share/fonts/truetype/lohit-tamil/Lohit-Tamil.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)


def _esc(value: object, *, fallback: str = "") -> str:
    if value is None or str(value).strip() == "":
        return html.escape(fallback, quote=True)
    return html.escape(str(value), quote=True)


def _find_browser_binary() -> str | None:
    if settings.report_pdf_browser_path:
        p = Path(settings.report_pdf_browser_path)
        if p.is_file():
            return str(p)
    for name in ("google-chrome", "chromium", "chrome", "msedge"):
        found = shutil.which(name)
        if found:
            return found
    for candidate in _BROWSER_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    return None


def _find_unicode_font_path() -> Path | None:
    if settings.report_font_path:
        p = Path(settings.report_font_path)
        if p.is_file():
            return p
    for candidate in _FONT_CANDIDATES:
        p = Path(candidate)
        if p.is_file():
            return p
    return None


def _render_table(
    headers: list[str],
    rows: list[list[object]],
    *,
    empty_label: str,
) -> str:
    if not rows:
        return f'<p class="empty-note">{_esc(empty_label)}</p>'
    head_html = "".join(f"<th>{_esc(h)}</th>" for h in headers)
    body_rows: list[str] = []
    for row in rows:
        cells = "".join(f"<td>{_esc(cell, fallback='—')}</td>" for cell in row)
        body_rows.append(f"<tr>{cells}</tr>")
    return (
        "<table>"
        f"<thead><tr>{head_html}</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody>"
        "</table>"
    )


def build_report_html(
    snapshot: dict[str, Any],
    *,
    executive_summary: str,
    ai_summary_status: str,
) -> str:
    """Build self-contained, CSP-restricted bilingual HTML for report PDF rendering."""
    meta = snapshot.get("metadata") or {}
    lang = str(meta.get("language") or "en")
    if lang not in {"en", "ta"}:
        lang = "en"
    not_avail = t(lang, "not_available")
    empty_sec = t(lang, "empty_section")

    p_start = meta.get("reporting_period_start")
    p_end = meta.get("reporting_period_end")
    period_str = (
        f"{p_start} — {p_end}"
        if p_start and p_end
        else (
            f">= {p_start}"
            if p_start
            else (f"<= {p_end}" if p_end else t(lang, "reporting_period_all"))
        )
    )

    brand = t(lang, "brand_tagline")
    conf = t(lang, "confidentiality_notice")
    page_lbl = t(lang, "page_label")
    of_lbl = t(lang, "of_label")

    project = snapshot.get("project")
    kpis = snapshot.get("kpis") or {}

    summary_mode = (
        t(lang, "summary_mode_ai")
        if ai_summary_status == "generated"
        else t(lang, "summary_mode_deterministic")
    )

    meta_grid = f"""
    <div class="meta-grid">
      <div><span class="lbl">{_esc(t(lang, "lbl_report_id"))}</span><span class="val mono">{_esc(meta.get("report_id"))}</span></div>
      <div><span class="lbl">{_esc(t(lang, "lbl_version"))}</span><span class="val">v{_esc(meta.get("version"))}</span></div>
      <div><span class="lbl">{_esc(t(lang, "lbl_language"))}</span><span class="val">{"தமிழ் (ta)" if lang == "ta" else "English (en)"}</span></div>
      <div><span class="lbl">{_esc(t(lang, "lbl_generated_at"))}</span><span class="val mono">{_esc(meta.get("generated_at"))}</span></div>
      <div><span class="lbl">{_esc(t(lang, "lbl_reporting_period"))}</span><span class="val">{_esc(period_str)}</span></div>
      <div><span class="lbl">{_esc(t(lang, "lbl_summary_mode"))}</span><span class="val">{_esc(summary_mode)} ({_esc(ai_summary_status)})</span></div>
    </div>
    """

    project_section = ""
    if project:
        coords = (
            f"{project['latitude']}, {project['longitude']}"
            if project.get("latitude") and project.get("longitude")
            else not_avail
        )
        project_section = f"""
        <section>
          <h2>{_esc(t(lang, "sec_project_overview"))}</h2>
          <div class="meta-grid">
            <div><span class="lbl">{_esc(t(lang, "lbl_project_name"))}</span><span class="val">{_esc(project.get("name"))}</span></div>
            <div><span class="lbl">{_esc(t(lang, "lbl_proponent"))}</span><span class="val">{_esc(project.get("proponent"), fallback=not_avail)}</span></div>
            <div><span class="lbl">{_esc(t(lang, "lbl_project_type"))}</span><span class="val">{_esc(project.get("project_type"), fallback=not_avail)}</span></div>
            <div><span class="lbl">{_esc(t(lang, "lbl_location"))}</span><span class="val">{_esc(project.get("location"), fallback=not_avail)}</span></div>
            <div><span class="lbl">{_esc(t(lang, "lbl_coordinates"))}</span><span class="val mono">{_esc(coords)}</span></div>
            <div><span class="lbl">{_esc(t(lang, "col_status"))}</span><span class="val">{_esc(project.get("status"))}</span></div>
          </div>
        </section>
        """

    kpi_cards = [
        (t(lang, "kpi_approved_commitments"), kpis.get("approved_commitments", 0)),
        (t(lang, "kpi_pending_commitments"), kpis.get("pending_commitments", 0)),
        (t(lang, "kpi_evidence_total"), kpis.get("evidence_total", 0)),
        (t(lang, "kpi_evidence_verified"), kpis.get("evidence_verified", 0)),
        (
            t(lang, "kpi_awaiting_evidence"),
            kpis.get("commitments_awaiting_evidence", 0),
        ),
        (t(lang, "kpi_overdue_commitments"), kpis.get("overdue_commitments", 0)),
        (
            t(lang, "kpi_potential_discrepancies"),
            kpis.get("potential_discrepancies", 0),
        ),
        (
            t(lang, "kpi_confirmed_discrepancies"),
            kpis.get("confirmed_discrepancies", 0),
        ),
        (
            t(lang, "kpi_geospatial_sites"),
            f"{kpis.get('geospatial_sites_total', 0)} ({kpis.get('geospatial_sites_verified', 0)})",
        ),
        (
            t(lang, "kpi_evidence_coverage"),
            f"{float(kpis.get('evidence_coverage_pct', 0.0)):.1f}%",
        ),
    ]
    kpi_html = "".join(
        f'<div class="kpi"><div class="kpi-val">{_esc(v)}</div><div class="kpi-lbl">{_esc(lbl)}</div></div>'
        for lbl, v in kpi_cards
    )

    sections_html: list[str] = []

    commitments = snapshot.get("commitments") or []
    if commitments or snapshot.get("metadata", {}).get("report_type") in {
        "project_accountability",
        "environmental_commitments",
        "promise_drift_discrepancy",
        "comprehensive_project",
    }:
        comm_rows = [
            [
                str(c.get("commitment_id", ""))[:8],
                c.get("statement"),
                c.get("responsible_entity") or not_avail,
                f"{c.get('effective_target_quantity') or not_avail} {c.get('effective_unit') or ''} | {c.get('effective_deadline') or not_avail}".strip(),
                c.get("indicator_label") or c.get("indicator_status"),
                t(lang, f"stage_{c.get('provenance_stage')}"),
                f"{c.get('document_filename') or not_avail} (p.{c.get('source_page') or '—'})",
            ]
            for c in commitments
        ]
        sections_html.append(
            f"<section><h2>{_esc(t(lang, 'sec_commitments'))} ({len(commitments)})</h2>"
            + _render_table(
                [
                    t(lang, "col_id"),
                    t(lang, "col_commitment"),
                    t(lang, "col_entity"),
                    t(lang, "col_target"),
                    t(lang, "col_indicator"),
                    t(lang, "col_provenance"),
                    t(lang, "col_source"),
                ],
                comm_rows,
                empty_label=empty_sec,
            )
            + "</section>"
        )

    overdue = snapshot.get("overdue_commitments") or []
    if overdue:
        overdue_rows = [
            [
                str(o.get("commitment_id", ""))[:8],
                o.get("statement"),
                o.get("effective_deadline") or not_avail,
                o.get("indicator_label") or o.get("indicator_status"),
                f"{o.get('document_filename') or not_avail} (p.{o.get('source_page') or '—'})",
            ]
            for o in overdue
        ]
        sections_html.append(
            f"<section><h2>{_esc(t(lang, 'sec_overdue'))} ({len(overdue)})</h2>"
            + _render_table(
                [
                    t(lang, "col_id"),
                    t(lang, "col_commitment"),
                    t(lang, "col_target"),
                    t(lang, "col_indicator"),
                    t(lang, "col_source"),
                ],
                overdue_rows,
                empty_label=empty_sec,
            )
            + "</section>"
        )

    evidence = snapshot.get("evidence_items") or []
    if evidence or snapshot.get("metadata", {}).get("report_type") in {
        "project_accountability",
        "evidence_verification",
        "promise_drift_discrepancy",
        "comprehensive_project",
    }:
        ev_rows = [
            [
                str(ev.get("evidence_id", ""))[:8],
                f"{ev.get('title')} — {ev.get('measured_value') or not_avail} {ev.get('unit') or ''}".strip(),
                ev.get("evidence_tier"),
                ev.get("review_status"),
                t(lang, f"stage_{ev.get('provenance_stage')}"),
                f"{ev.get('document_filename') or not_avail} (p.{ev.get('source_page') or '—'})",
            ]
            for ev in evidence
        ]
        sections_html.append(
            f"<section><h2>{_esc(t(lang, 'sec_evidence'))} ({len(evidence)})</h2>"
            + _render_table(
                [
                    t(lang, "col_id"),
                    t(lang, "col_evidence"),
                    t(lang, "col_tier"),
                    t(lang, "col_review"),
                    t(lang, "col_provenance"),
                    t(lang, "col_source"),
                ],
                ev_rows,
                empty_label=empty_sec,
            )
            + "</section>"
        )

    findings = snapshot.get("findings") or []
    if findings or snapshot.get("metadata", {}).get("report_type") in {
        "project_accountability",
        "promise_drift_discrepancy",
        "comprehensive_project",
    }:
        f_rows = [
            [
                str(f.get("finding_id", ""))[:8],
                f.get("finding_type"),
                f.get("discrepancy_status"),
                f"Expected: {f.get('expected_value') or '—'} {f.get('expected_unit') or ''} | Reported: {f.get('reported_value') or '—'} {f.get('reported_unit') or ''}",
                f.get("explanation"),
                t(lang, f"stage_{f.get('provenance_stage')}"),
            ]
            for f in findings
        ]
        sections_html.append(
            f"<section><h2>{_esc(t(lang, 'sec_discrepancies'))} ({len(findings)})</h2>"
            + _render_table(
                [
                    t(lang, "col_id"),
                    t(lang, "col_finding_type"),
                    t(lang, "col_discrepancy_status"),
                    t(lang, "col_comparison"),
                    t(lang, "col_explanation"),
                    t(lang, "col_provenance"),
                ],
                f_rows,
                empty_label=empty_sec,
            )
            + "</section>"
        )

    analytics_data = snapshot.get("analytics")
    if isinstance(analytics_data, dict):
        cat_rows = [
            [
                row.get("category"),
                row.get("commitments_count"),
                row.get("evidence_verified_count"),
                row.get("awaiting_evidence_count"),
                row.get("potential_discrepancies_count"),
                row.get("confirmed_discrepancies_count"),
                f"{float(row.get('coverage_pct', 0.0)):.1f}%",
            ]
            for row in (analytics_data.get("category_breakdown") or [])
        ]
        sections_html.append(
            f"<section><h2>{_esc(t(lang, 'sec_analytics'))}</h2>"
            + _render_table(
                [
                    t(lang, "col_category"),
                    t(lang, "kpi_approved_commitments"),
                    t(lang, "kpi_evidence_verified"),
                    t(lang, "kpi_awaiting_evidence"),
                    t(lang, "kpi_potential_discrepancies"),
                    t(lang, "kpi_confirmed_discrepancies"),
                    t(lang, "kpi_evidence_coverage"),
                ],
                cat_rows,
                empty_label=empty_sec,
            )
            + "</section>"
        )

    geo_data = snapshot.get("geospatial")
    if isinstance(geo_data, dict):
        sites = geo_data.get("sites") or []
        site_rows = [
            [
                s.get("name"),
                s.get("site_type"),
                f"{s.get('latitude')}, {s.get('longitude')}",
                f"{s.get('distance_from_project_km')} km"
                if s.get("distance_from_project_km") is not None
                else not_avail,
                s.get("spatial_alignment_status"),
                s.get("verification_status"),
                f"{s.get('document_filename') or not_avail} (p.{s.get('source_page') or '—'})",
            ]
            for s in sites
        ]
        sat_msg = (geo_data.get("satellite_integration") or {}).get("message") or ""
        sections_html.append(
            f"<section><h2>{_esc(t(lang, 'sec_geospatial'))}</h2>"
            + (f'<p class="callout">{_esc(sat_msg)}</p>' if sat_msg else "")
            + _render_table(
                [
                    t(lang, "col_site"),
                    t(lang, "col_site_type"),
                    t(lang, "lbl_coordinates"),
                    t(lang, "col_distance"),
                    t(lang, "col_alignment"),
                    t(lang, "col_review"),
                    t(lang, "col_source"),
                ],
                site_rows,
                empty_label=empty_sec,
            )
            + "</section>"
        )

    portfolio = snapshot.get("portfolio")
    if isinstance(portfolio, dict):
        p_rows = [
            [
                row.get("project_name"),
                row.get("state") or not_avail,
                row.get("approved_commitments"),
                row.get("evidence_verified"),
                row.get("potential_discrepancies"),
                row.get("confirmed_discrepancies"),
                row.get("attention_level"),
            ]
            for row in (portfolio.get("project_comparisons") or [])
        ]
        sections_html.append(
            f"<section><h2>{_esc(t(lang, 'sec_portfolio'))}</h2>"
            + _render_table(
                [
                    t(lang, "lbl_project_name"),
                    t(lang, "lbl_location"),
                    t(lang, "kpi_approved_commitments"),
                    t(lang, "kpi_evidence_verified"),
                    t(lang, "kpi_potential_discrepancies"),
                    t(lang, "kpi_confirmed_discrepancies"),
                    t(lang, "col_status"),
                ],
                p_rows,
                empty_label=empty_sec,
            )
            + "</section>"
        )

    source_docs = snapshot.get("source_documents") or []
    src_rows = [
        [
            str(d.get("document_id", ""))[:8],
            d.get("filename"),
            d.get("document_role"),
            d.get("document_date") or not_avail,
            str(d.get("sha256") or "")[:16] + ("…" if d.get("sha256") else ""),
            d.get("status"),
        ]
        for d in source_docs
    ]
    sections_html.append(
        f"<section><h2>{_esc(t(lang, 'sec_sources'))} ({len(source_docs)})</h2>"
        + _render_table(
            [
                t(lang, "col_id"),
                t(lang, "col_document"),
                t(lang, "col_role"),
                t(lang, "lbl_generated_at"),
                t(lang, "col_sha256"),
                t(lang, "col_status"),
            ],
            src_rows,
            empty_label=empty_sec,
        )
        + "</section>"
    )

    audits = snapshot.get("audit_trail") or []
    audit_rows = [
        [
            a.get("created_at"),
            a.get("action"),
            f"{a.get('entity_type')} ({str(a.get('entity_id', ''))[:8]})",
            a.get("summary"),
        ]
        for a in audits[:40]
    ]
    sections_html.append(
        f"<section><h2>{_esc(t(lang, 'sec_audit'))} ({len(audits)})</h2>"
        + _render_table(
            [
                t(lang, "col_timestamp"),
                t(lang, "col_action"),
                t(lang, "col_id"),
                t(lang, "col_explanation"),
            ],
            audit_rows,
            empty_label=empty_sec,
        )
        + "</section>"
    )

    summary_paras = "".join(
        f"<p>{_esc(line)}</p>"
        for line in executive_summary.splitlines()
        if line.strip()
    )

    return f"""<!DOCTYPE html>
<html lang="{_esc(lang)}">
<head>
<meta charset="utf-8" />
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'none'; object-src 'none'; style-src 'unsafe-inline'; img-src 'none';" />
<title>{_esc(meta.get("title"))}</title>
<style>
@page {{
  size: A4;
  margin: 21mm 14mm 18mm 14mm;
  @top-left {{
    content: "{_esc(brand)}";
    font-family: "Nirmala UI", "Noto Sans Tamil", Arial, sans-serif;
    font-size: 7.5pt;
    color: #517166;
  }}
  @top-right {{
    content: "{_esc(conf)}";
    font-family: "Nirmala UI", "Noto Sans Tamil", Arial, sans-serif;
    font-size: 7.5pt;
    color: #12372a;
  }}
  @bottom-left {{
    content: "{_esc(meta.get("report_type_label"))} · v{_esc(meta.get("version"))}";
    font-family: "Nirmala UI", "Noto Sans Tamil", Arial, sans-serif;
    font-size: 7.5pt;
    color: #517166;
  }}
  @bottom-right {{
    content: "{_esc(page_lbl)} " counter(page) " {_esc(of_lbl)} " counter(pages);
    font-family: "Nirmala UI", "Noto Sans Tamil", Arial, sans-serif;
    font-size: 7.5pt;
    color: #12372a;
  }}
}}
* {{ box-sizing: border-box; }}
body {{
  font-family: "Nirmala UI", "Noto Sans Tamil", "Segoe UI", Arial, sans-serif;
  font-size: 9pt;
  line-height: 1.45;
  color: #17342b;
  margin: 0;
}}
.banner {{
  border-bottom: 2pt solid #12372a;
  padding-bottom: 8pt;
  margin-bottom: 10pt;
}}
.brand {{ font-size: 8.5pt; font-weight: bold; color: #0f766e; text-transform: uppercase; letter-spacing: 0.08em; }}
h1 {{ font-size: 15pt; color: #12372a; margin: 4pt 0 2pt 0; }}
h2 {{ font-size: 11pt; color: #12372a; border-left: 3pt solid #0f766e; padding-left: 6pt; margin: 14pt 0 6pt 0; page-break-after: avoid; }}
.meta-grid {{
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6pt;
  background: #f7faf8;
  border: 0.75pt solid #d8e3df;
  border-radius: 4pt;
  padding: 7pt;
}}
.meta-grid .lbl {{ display: block; font-size: 7pt; text-transform: uppercase; color: #517166; }}
.meta-grid .val {{ display: block; font-size: 8.5pt; font-weight: 600; color: #12372a; word-break: break-word; }}
.mono {{ font-family: Consolas, monospace; font-size: 8pt; }}
.kpi-grid {{
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 6pt;
  margin-top: 6pt;
}}
.kpi {{
  border: 0.75pt solid #d8e3df;
  border-radius: 4pt;
  background: #ffffff;
  padding: 6pt;
  break-inside: avoid;
}}
.kpi-val {{ font-size: 12pt; font-weight: bold; color: #12372a; }}
.kpi-lbl {{ font-size: 7pt; color: #517166; margin-top: 2pt; }}
.summary-box {{
  background: #edf4f1;
  border: 0.75pt solid #cbdad5;
  border-radius: 4pt;
  padding: 8pt 10pt;
}}
.callout {{
  background: #fffaf0;
  border: 0.75pt solid #d8cbb5;
  padding: 6pt 8pt;
  font-size: 8pt;
  color: #6f4c12;
  margin: 4pt 0 8pt 0;
}}
table {{ width: 100%; border-collapse: collapse; margin-top: 4pt; font-size: 8pt; }}
thead {{ display: table-header-group; }}
tr {{ break-inside: avoid; }}
th {{
  background: #12372a;
  color: #ffffff;
  text-align: left;
  padding: 4.5pt 5pt;
  border: 0.6pt solid #12372a;
  font-size: 7.5pt;
}}
td {{
  padding: 4pt 5pt;
  border: 0.6pt solid #d8e3df;
  vertical-align: top;
  word-break: break-word;
}}
tbody tr:nth-child(even) {{ background: #f9fbfa; }}
.empty-note {{ font-style: italic; color: #517166; font-size: 8.5pt; }}
.limitations {{
  margin-top: 10pt;
  padding: 8pt;
  background: #f7faf8;
  border: 0.75pt solid #cbdad5;
  font-size: 8pt;
  color: #517166;
  break-inside: avoid;
}}
</style>
</head>
<body>
  <div class="banner">
    <div class="brand">{_esc(brand)}</div>
    <h1>{_esc(meta.get("title"))}</h1>
  </div>
  <section>
    <h2>{_esc(t(lang, "sec_metadata"))}</h2>
    {meta_grid}
  </section>
  {project_section}
  <section>
    <h2>{_esc(t(lang, "sec_executive_summary"))}</h2>
    <div class="summary-box">{summary_paras}</div>
  </section>
  <section>
    <h2>{_esc(t(lang, "sec_kpis"))}</h2>
    <div class="kpi-grid">{kpi_html}</div>
  </section>
  {"".join(sections_html)}
  <section>
    <h2>{_esc(t(lang, "sec_methodology"))}</h2>
    <div class="limitations">{_esc(t(lang, "limitation_body"))}</div>
  </section>
</body>
</html>"""


def _render_with_chromium(browser: str, html_content: str) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        html_path = tmp_dir / "report.html"
        pdf_path = tmp_dir / "report.pdf"
        profile_dir = tmp_dir / "browser-profile"
        profile_dir.mkdir(exist_ok=True)
        html_path.write_text(html_content, encoding="utf-8")

        result = subprocess.run(
            [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--no-default-browser-check",
                "--no-pdf-header-footer",
                "--disable-extensions",
                "--disable-background-networking",
                f"--user-data-dir={profile_dir}",
                f"--print-to-pdf={pdf_path}",
                html_path.as_uri(),
            ],
            capture_output=True,
            text=True,
            timeout=settings.report_generation_timeout_seconds,
        )
        if result.returncode != 0 or not pdf_path.is_file():
            raise RuntimeError(
                f"Chromium PDF render failed (code={result.returncode}): {result.stderr[:300]}"
            )
        pdf_bytes = pdf_path.read_bytes()
        if not pdf_bytes.startswith(b"%PDF-"):
            raise RuntimeError("Generated Chromium PDF lacks %PDF- header.")
        return pdf_bytes


def _render_with_pymupdf_fallback(html_content: str, *, title: str, lang: str) -> bytes:
    from io import BytesIO

    font_path = _find_unicode_font_path()
    archive = None
    font_bytes: bytes | None = None
    if font_path is not None:
        font_bytes = font_path.read_bytes()
        archive = fitz.Archive([(font_bytes, font_path.name)])
        html_content = html_content.replace(
            "<style>",
            f'<style>@font-face {{ font-family: "Nirmala UI"; src: url("{font_path.name}"); }}\n',
            1,
        )

    story = fitz.Story(html=html_content, archive=archive)
    mediabox = fitz.paper_rect("a4")
    where = fitz.Rect(36, 56, mediabox.width - 36, mediabox.height - 46)

    raw_stream = BytesIO()
    writer = fitz.DocumentWriter(raw_stream)
    for _ in range(500):
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev, None)
        writer.end_page()
        if not more:
            break
    writer.close()

    with fitz.open(stream=raw_stream.getvalue(), filetype="pdf") as doc:
        total_pages = len(doc)
        brand = t(lang, "brand_tagline")
        page_lbl = t(lang, "page_label")
        of_lbl = t(lang, "of_label")
        for idx, page in enumerate(doc, start=1):
            if font_bytes is not None:
                page.insert_font(fontname="terraf", fontbuffer=font_bytes)
                fontname = "terraf"
            else:
                fontname = "helv"
            page.draw_line(
                fitz.Point(36, 44),
                fitz.Point(mediabox.width - 36, 44),
                color=(0.78, 0.85, 0.82),
                width=0.6,
            )
            page.insert_text(
                fitz.Point(36, 35),
                brand[:90],
                fontname=fontname,
                fontsize=7.5,
                color=(0.07, 0.22, 0.16),
            )
            page.draw_line(
                fitz.Point(36, mediabox.height - 34),
                fitz.Point(mediabox.width - 36, mediabox.height - 34),
                color=(0.78, 0.85, 0.82),
                width=0.6,
            )
            page.insert_text(
                fitz.Point(36, mediabox.height - 22),
                f"{title[:70]}  |  {page_lbl} {idx} {of_lbl} {total_pages}",
                fontname=fontname,
                fontsize=7.5,
                color=(0.32, 0.44, 0.40),
            )
        doc.subset_fonts()
        return doc.tobytes(garbage=4, deflate=True)


def render_report_pdf(
    snapshot: dict[str, Any],
    *,
    executive_summary: str,
    ai_summary_status: str,
) -> tuple[bytes, int, str]:
    """Render bilingual accountability PDF and return (pdf_bytes, page_count, renderer_engine)."""
    meta = snapshot.get("metadata") or {}
    lang = str(meta.get("language") or "en")
    title = str(meta.get("title") or "TerraTrace AI Report")
    html_content = build_report_html(
        snapshot,
        executive_summary=executive_summary,
        ai_summary_status=ai_summary_status,
    )

    browser = _find_browser_binary()
    renderer_engine = "pymupdf_story"
    pdf_bytes: bytes | None = None

    if browser is not None:
        try:
            pdf_bytes = _render_with_chromium(browser, html_content)
            renderer_engine = "chromium_skia"
        except Exception as exc:
            logger.warning(
                "Chromium PDF rendering failed (%s); falling back to PyMuPDF Story.",
                exc,
            )

    if pdf_bytes is None:
        pdf_bytes = _render_with_pymupdf_fallback(html_content, title=title, lang=lang)
        renderer_engine = "pymupdf_story"

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        page_count = len(doc)
        if page_count < 1:
            raise RuntimeError("Rendered PDF contains zero pages.")

    return pdf_bytes, page_count, renderer_engine
