"""Phase 10 release regression tests for bilingual reports, versioning, and path guards."""

from __future__ import annotations

from uuid import uuid4

from fastapi import HTTPException
import pytest

from app.core.config import Settings
from app.services.report_storage_service import resolve_download_artifact
from app.services.report_translations import t


def test_release_version_defaults_to_v1() -> None:
    isolated = Settings(_env_file=None)
    assert isolated.app_version == "1.0.0"


def test_report_disclaimers_reflect_phase8_rbac_in_english_and_tamil() -> None:
    en_text = t("en", "limitation_body")
    ta_text = t("ta", "limitation_body")

    assert "Single-user prototype" not in en_text
    assert "planned for Phase 8" not in en_text
    assert "RBAC" in en_text
    assert "project-level isolation" in en_text
    assert "human review" in en_text.lower()

    assert "ஒற்றை-பயனர் முன்மாதிரி" not in ta_text
    assert "கட்டம் 8-இல் சேர்க்கப்படும்" not in ta_text
    assert "RBAC" in ta_text
    assert "CSRF" in ta_text


@pytest.mark.parametrize("bad_name", [".", "..", "report.pdf\x00.txt", "../secret.pdf"])
def test_resolve_download_artifact_rejects_unsafe_filenames(bad_name: str) -> None:
    with pytest.raises(HTTPException) as exc:
        resolve_download_artifact(uuid4(), bad_name, "pdf")
    assert exc.value.status_code == 404
