"""Deterministic tests for Stage 4.2 commitment extraction engine, chunking, validation, and provenance."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from app.ai.base import LLMGenerationRequest, LLMGenerationResponse, LLMHealthStatus
from app.ai.exceptions import (
    LLMConnectionError,
    LLMModelNotFoundError,
    LLMResponseFormatError,
    LLMTimeoutError,
)
from app.services.commitment_chunking import build_document_chunks
from app.services.commitment_extraction_engine import run_commitment_extraction_engine


@dataclass
class FakePage:
    id: UUID
    document_id: UUID
    extraction_run_id: UUID | None
    page_number: int
    extracted_text: str
    source_section: str | None = "page"
    source_section_index: int | None = 1


class MockLLMProvider:
    def __init__(self, handler, model: str = "qwen3:4b") -> None:
        self._handler = handler
        self._model = model
        self.calls: list[LLMGenerationRequest] = []

    @property
    def model_name(self) -> str:
        return self._model

    def check_health(self) -> LLMHealthStatus:
        return LLMHealthStatus(
            status="healthy",
            provider="ollama",
            configured_model=self._model,
            model_available=True,
        )

    def generate_structured(
        self, request: LLMGenerationRequest
    ) -> LLMGenerationResponse:
        self.calls.append(request)
        payload = self._handler(request, len(self.calls) - 1)
        if isinstance(payload, Exception):
            raise payload
        return LLMGenerationResponse(
            parsed_json=payload,
            raw_text=str(payload),
            model=self._model,
        )


def test_empty_document_returns_completed_with_zero_candidates() -> None:
    doc_id = uuid4()
    run_id = uuid4()
    pages = [
        FakePage(
            id=uuid4(),
            document_id=doc_id,
            extraction_run_id=run_id,
            page_number=1,
            extracted_text="   \n\t ",
        )
    ]
    provider = MockLLMProvider(lambda _req, _idx: {"commitments": []})
    result = run_commitment_extraction_engine(
        document_id=doc_id,
        document_filename="empty.txt",
        document_extraction_run_id=run_id,
        pages=pages,
        llm_provider=provider,
    )
    assert result.status == "completed"
    assert result.chunk_count == 0
    assert result.candidates == []
    assert provider.calls == []


def test_no_commitments_found_and_missing_fields_stay_null() -> None:
    doc_id = uuid4()
    run_id = uuid4()
    pages = [
        FakePage(
            id=uuid4(),
            document_id=doc_id,
            extraction_run_id=run_id,
            page_number=1,
            extracted_text="This baseline report describes ambient weather conditions in 2024.",
        )
    ]
    provider = MockLLMProvider(lambda _req, _idx: {"commitments": []})
    result = run_commitment_extraction_engine(
        document_id=doc_id,
        document_filename="baseline.pdf",
        document_extraction_run_id=run_id,
        pages=pages,
        llm_provider=provider,
    )
    assert result.status == "completed"
    assert result.processed_chunks == 1
    assert result.candidates == []


def test_multiple_distinct_commitments_unit_normalization_and_dates() -> None:
    doc_id = uuid4()
    run_id = uuid4()
    text = (
        "1. Plant 5,000 trees along the northern greenbelt by December 31, 2027.\n"
        "2. Maintain at least 80% survival of planted trees for 5 years.\n"
        "3. Install rainwater harvesting capacity of 250 cubic meters (responsible party unstated)."
    )
    page_id = uuid4()
    pages = [
        FakePage(
            id=page_id,
            document_id=doc_id,
            extraction_run_id=run_id,
            page_number=1,
            extracted_text=text,
            source_section="paragraph",
            source_section_index=1,
        )
    ]

    def handler(_req: LLMGenerationRequest, _idx: int) -> dict:
        return {
            "commitments": [
                {
                    "statement": "Plant 5,000 trees along the northern greenbelt by December 31, 2027.",
                    "normalized_description": "Plant 5,000 trees along the northern greenbelt.",
                    "commitment_type": "explicit",
                    "category": "Afforestation and greenbelt development",
                    "responsible_organization": "Greenfield Infra Ltd",
                    "responsible_department": None,
                    "target_value": "5,000",
                    "target_unit": "trees",
                    "location": "Northern greenbelt",
                    "deadline": "December 31, 2027",
                    "frequency": None,
                    "confidence": 0.94,
                    "ambiguous_or_missing": ["responsible_department"],
                    "source_references": [
                        {
                            "block_ref": "block_1",
                            "page_number": 1,
                            "source_section": "paragraph",
                            "source_section_index": 1,
                            "quote": "Plant 5,000 trees along the northern greenbelt by December 31, 2027.",
                        }
                    ],
                },
                {
                    "statement": "Maintain at least 80% survival of planted trees for 5 years.",
                    "normalized_description": "Maintain at least 80% survival of planted trees.",
                    "commitment_type": "explicit",
                    "category": "afforestation_and_greenbelt",
                    "responsible_organization": None,
                    "responsible_department": None,
                    "target_value": 80,
                    "target_unit": "pct",
                    "location": None,
                    "deadline": "within 5 years",
                    "frequency": "annual",
                    "confidence": 0.89,
                    "ambiguous_or_missing": ["responsible_organization"],
                    "source_references": [
                        {
                            "block_ref": "block_1",
                            "page_number": 1,
                            "source_section": "paragraph",
                            "source_section_index": 1,
                            "quote": "Maintain at least 80% survival of planted trees for 5 years.",
                        }
                    ],
                },
                {
                    "statement": "Install rainwater harvesting capacity of 250 m3.",
                    "normalized_description": "Install 250 m3 rainwater harvesting system.",
                    "commitment_type": "ambiguous",
                    "category": "water_conservation",
                    "responsible_organization": None,
                    "responsible_department": None,
                    "target_value": 250,
                    "target_unit": "cubic meters",
                    "location": None,
                    "deadline": None,
                    "frequency": None,
                    "confidence": 0.65,
                    "ambiguous_or_missing": ["responsible_organization", "deadline"],
                    "source_references": [
                        {
                            "block_ref": "block_1",
                            "page_number": 1,
                            "source_section": "paragraph",
                            "source_section_index": 1,
                            "quote": "Install rainwater harvesting capacity of 250 cubic meters (responsible party unstated).",
                        }
                    ],
                },
            ]
        }

    provider = MockLLMProvider(handler)
    result = run_commitment_extraction_engine(
        document_id=doc_id,
        document_filename="clearance.docx",
        document_extraction_run_id=run_id,
        pages=pages,
        llm_provider=provider,
    )
    assert result.status == "completed"
    # Planting trees vs survival rate must NOT be collapsed!
    assert len(result.candidates) == 3

    c1, c2, c3 = result.candidates
    assert c1.category == "afforestation_and_greenbelt"
    assert c1.target_quantity == Decimal("5000.000000")
    assert c1.unit == "trees"
    assert c1.original_deadline == date(2027, 12, 31)
    assert c1.source_section_ref == "paragraph 1 (logical page 1)"
    assert c1.document_page_id == page_id
    assert c1.source_char_start == 3
    assert text[c1.source_char_start : c1.source_char_end] == c1.source_quote

    # Percentage unit normalized deterministically, relative deadline NOT fabricated into a date
    assert c2.unit == "%"
    assert c2.target_quantity == Decimal("80.000000")
    assert c2.original_deadline is None
    assert c2.deadline_text == "within 5 years"
    assert "missing_responsible_party" in c2.validation_flags
    assert "non_exact_deadline" in c2.validation_flags

    # Ambiguous commitment preserved with flags and cubic meters normalized to m3
    assert c3.commitment_type == "ambiguous"
    assert c3.unit == "m3"
    assert c3.original_deadline is None
    assert c3.deadline_text is None
    assert "missing_deadline" in c3.validation_flags
    assert "ambiguous_commitment" in c3.validation_flags
    assert "unit_normalized" in c3.validation_flags


def test_invalid_source_reference_is_rejected_without_fabrication() -> None:
    doc_id = uuid4()
    run_id = uuid4()
    pages = [
        FakePage(
            id=uuid4(),
            document_id=doc_id,
            extraction_run_id=run_id,
            page_number=1,
            extracted_text="Install continuous ambient air quality monitoring station at gate 2.",
        )
    ]

    def handler(_req: LLMGenerationRequest, _idx: int) -> dict:
        return {
            "commitments": [
                {
                    "statement": "Hallucinated obligation on nonexistent page.",
                    "normalized_description": "Hallucinated obligation.",
                    "commitment_type": "explicit",
                    "category": "air_pollution_control",
                    "responsible_organization": "Org",
                    "responsible_department": None,
                    "target_value": None,
                    "target_unit": None,
                    "location": None,
                    "deadline": None,
                    "frequency": None,
                    "confidence": 0.9,
                    "ambiguous_or_missing": [],
                    "source_references": [
                        {
                            "block_ref": "block_99",
                            "page_number": 99,
                            "source_section": "page",
                            "source_section_index": 99,
                            "quote": "Install continuous ambient air quality monitoring station at gate 2.",
                        }
                    ],
                },
                {
                    "statement": "Fabricated quote on valid page.",
                    "normalized_description": "Fabricated quote.",
                    "commitment_type": "explicit",
                    "category": "air_pollution_control",
                    "responsible_organization": "Org",
                    "responsible_department": None,
                    "target_value": None,
                    "target_unit": None,
                    "location": None,
                    "deadline": None,
                    "frequency": None,
                    "confidence": 0.9,
                    "ambiguous_or_missing": [],
                    "source_references": [
                        {
                            "block_ref": "block_1",
                            "page_number": 1,
                            "source_section": "page",
                            "source_section_index": 1,
                            "quote": "This text was completely invented by the LLM and is not on page 1.",
                        }
                    ],
                },
            ]
        }

    result = run_commitment_extraction_engine(
        document_id=doc_id,
        document_filename="doc.pdf",
        document_extraction_run_id=run_id,
        pages=pages,
        llm_provider=MockLLMProvider(handler),
    )
    assert result.status == "completed"
    assert result.candidates == []
    assert result.rejected_candidates_count == 2


def test_long_document_chunking_overlap_and_deduplication_preserves_provenance() -> (
    None
):
    doc_id = uuid4()
    run_id = uuid4()
    p1_text = (
        "Section 1 describes baseline hydrology. " * 15
        + "The proponent shall treat 100% of industrial wastewater in an ETP before reuse."
    )
    p2_text = (
        "Continuation: The proponent shall treat 100% of industrial wastewater in an ETP before reuse. "
        + "Additionally, monitor groundwater quality quarterly across 4 piezometers."
    )
    page1 = FakePage(
        id=uuid4(),
        document_id=doc_id,
        extraction_run_id=run_id,
        page_number=1,
        extracted_text=p1_text,
    )
    page2 = FakePage(
        id=uuid4(),
        document_id=doc_id,
        extraction_run_id=run_id,
        page_number=2,
        extracted_text=p2_text,
    )
    chunks = build_document_chunks(
        [page1, page2],
        chunk_size_chars=800,
        chunk_overlap_chars=120,
        max_input_tokens=4096,
    )
    assert len(chunks) >= 2
    assert "<UNTRUSTED_DOCUMENT_DATA>" not in chunks[0].rendered_text

    def handler(req: LLMGenerationRequest, idx: int) -> dict:
        if idx == 0:
            return {
                "commitments": [
                    {
                        "statement": "The proponent shall treat 100% of industrial wastewater in an ETP before reuse.",
                        "normalized_description": "Treat 100% of industrial wastewater in an ETP.",
                        "commitment_type": "explicit",
                        "category": "water_pollution_prevention",
                        "responsible_organization": "The proponent",
                        "responsible_department": None,
                        "target_value": 100,
                        "target_unit": "%",
                        "location": None,
                        "deadline": None,
                        "frequency": "continuous",
                        "confidence": 0.91,
                        "ambiguous_or_missing": [],
                        "source_references": [
                            {
                                "block_ref": "block_1",
                                "page_number": 1,
                                "source_section": "page",
                                "source_section_index": 1,
                                "quote": "The proponent shall treat 100% of industrial wastewater in an ETP before reuse.",
                            }
                        ],
                    }
                ]
            }
        # Chunk 2 sees the duplicated obligation on page 2 plus a second distinct obligation
        return {
            "commitments": [
                {
                    "statement": "The proponent shall treat 100% of industrial wastewater in an ETP before reuse.",
                    "normalized_description": "Treat 100% of industrial wastewater in an ETP.",
                    "commitment_type": "explicit",
                    "category": "water_pollution_prevention",
                    "responsible_organization": "The proponent",
                    "responsible_department": None,
                    "target_value": 100,
                    "target_unit": "percent",
                    "location": None,
                    "deadline": None,
                    "frequency": "continuous",
                    "confidence": 0.95,
                    "ambiguous_or_missing": [],
                    "source_references": [
                        {
                            "block_ref": "block_2",
                            "page_number": 2,
                            "source_section": "page",
                            "source_section_index": 1,
                            "quote": "The proponent shall treat 100% of industrial wastewater in an ETP before reuse.",
                        }
                    ],
                },
                {
                    "statement": "Monitor groundwater quality quarterly across 4 piezometers.",
                    "normalized_description": "Monitor groundwater quality quarterly across 4 piezometers.",
                    "commitment_type": "explicit",
                    "category": "environmental_monitoring",
                    "responsible_organization": None,
                    "responsible_department": None,
                    "target_value": 4,
                    "target_unit": "piezometers",
                    "location": None,
                    "deadline": None,
                    "frequency": "quarterly",
                    "confidence": 0.88,
                    "ambiguous_or_missing": [],
                    "source_references": [
                        {
                            "block_ref": "block_2",
                            "page_number": 2,
                            "source_section": "page",
                            "source_section_index": 1,
                            "quote": "monitor groundwater quality quarterly across 4 piezometers.",
                        }
                    ],
                },
            ]
        }

    provider = MockLLMProvider(handler)
    result = run_commitment_extraction_engine(
        document_id=doc_id,
        document_filename="long.pdf",
        document_extraction_run_id=run_id,
        pages=[page1, page2],
        llm_provider=provider,
        chunk_size_chars=800,
        chunk_overlap_chars=120,
    )
    assert result.status == "completed"
    assert result.deduplicated_count == 1
    assert len(result.candidates) == 2
    etp = result.candidates[0]
    assert len(etp.source_references) == 2
    assert {ref.page_number for ref in etp.source_references} == {1, 2}
    assert etp.confidence == Decimal("0.9500")


def test_partial_failure_and_full_failure_handling() -> None:
    doc_id = uuid4()
    run_id = uuid4()
    pages = [
        FakePage(
            id=uuid4(),
            document_id=doc_id,
            extraction_run_id=run_id,
            page_number=1,
            extracted_text="A" * 350 + " Install acoustic barriers along the highway.",
        ),
        FakePage(
            id=uuid4(),
            document_id=doc_id,
            extraction_run_id=run_id,
            page_number=2,
            extracted_text="B" * 350
            + " Dispose hazardous oil through authorized recyclers.",
        ),
    ]

    # Chunk 1 succeeds, chunk 2 times out -> partial_completed
    def partial_handler(_req: LLMGenerationRequest, idx: int) -> dict:
        if idx == 1:
            raise LLMTimeoutError("chunk 2 timed out")
        return {
            "commitments": [
                {
                    "statement": "Install acoustic barriers along the highway.",
                    "normalized_description": "Install acoustic barriers along the highway.",
                    "commitment_type": "explicit",
                    "category": "noise_pollution_control",
                    "responsible_organization": None,
                    "responsible_department": None,
                    "target_value": None,
                    "target_unit": None,
                    "location": "highway",
                    "deadline": None,
                    "frequency": None,
                    "confidence": 0.82,
                    "ambiguous_or_missing": [],
                    "source_references": [
                        {
                            "block_ref": "block_1",
                            "page_number": 1,
                            "source_section": "page",
                            "source_section_index": 1,
                            "quote": "Install acoustic barriers along the highway.",
                        }
                    ],
                }
            ]
        }

    partial = run_commitment_extraction_engine(
        document_id=doc_id,
        document_filename="partial.pdf",
        document_extraction_run_id=run_id,
        pages=pages,
        llm_provider=MockLLMProvider(partial_handler),
        chunk_size_chars=800,
        chunk_overlap_chars=0,
    )
    assert partial.status == "partial_completed"
    assert partial.chunk_count == 2
    assert partial.processed_chunks == 1
    assert partial.failed_chunks == 1
    assert len(partial.candidates) == 1

    # Connection error on chunk 1 fails fast with zero candidates
    down = run_commitment_extraction_engine(
        document_id=doc_id,
        document_filename="down.pdf",
        document_extraction_run_id=run_id,
        pages=pages,
        llm_provider=MockLLMProvider(
            lambda _r, _i: (_ for _ in ()).throw(LLMConnectionError("refused"))
        ),
        chunk_size_chars=800,
        chunk_overlap_chars=0,
    )
    assert down.status == "failed"
    assert down.error_code == "LLM_UNAVAILABLE"
    assert down.candidates == []

    # Missing model fails cleanly
    missing_model = run_commitment_extraction_engine(
        document_id=doc_id,
        document_filename="missing.pdf",
        document_extraction_run_id=run_id,
        pages=pages,
        llm_provider=MockLLMProvider(
            lambda _r, _i: (_ for _ in ()).throw(LLMModelNotFoundError("qwen3:4b"))
        ),
    )
    assert missing_model.status == "failed"
    assert missing_model.error_code == "LLM_MODEL_UNAVAILABLE"
    assert missing_model.candidates == []

    # Malformed structured schema response fails cleanly
    malformed = run_commitment_extraction_engine(
        document_id=doc_id,
        document_filename="bad.pdf",
        document_extraction_run_id=run_id,
        pages=pages[:1],
        llm_provider=MockLLMProvider(
            lambda _r, _i: (_ for _ in ()).throw(LLMResponseFormatError("bad json"))
        ),
    )
    assert malformed.status == "failed"
    assert malformed.error_code == "LLM_INVALID_RESPONSE"
    assert malformed.candidates == []
