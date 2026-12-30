"""DOCX ZIP/XML resource and embedded-content preflight."""

from __future__ import annotations

import re
import posixpath
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from lxml import etree

from app.core.config import settings

CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

DTD_ENTITY = re.compile(
    rb"<!\s*(?:DOCTYPE|ENTITY)\b",
    re.IGNORECASE,
)

REJECTED_REL_TYPES = (
    "vbaProject",
    "oleObject",
    "embeddedPackage",
    "control",
    "activeX",
    "activex",
)


def _is_relevant_xml(name: str) -> bool:
    lowered = name.lower()
    return (
        lowered
        in {
            "[content_types].xml",
            "_rels/.rels",
            "word/document.xml",
            "word/_rels/document.xml.rels",
        }
        or lowered.startswith("word/")
        and (lowered.endswith(".xml") or lowered.endswith(".rels"))
    )


def _safe_zip_name(name: str) -> bool:
    normalized = name.replace("\\", "/")
    return (
        bool(normalized)
        and not normalized.startswith("/")
        and not normalized.startswith("\\")
        and ".." not in normalized.split("/")
    )


def _parse_xml(raw: bytes, entry_name: str) -> etree._Element:
    if DTD_ENTITY.search(raw):
        raise ValueError(f"DTD/entity declarations rejected in {entry_name}.")
    parser = etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
        huge_tree=False,
    )
    try:
        root = etree.fromstring(raw, parser=parser)
    except etree.XMLSyntaxError as exc:
        raise ValueError(f"Invalid XML in {entry_name}.") from exc
    if root.getroottree().docinfo.doctype:
        raise ValueError(f"DTD/entity declarations rejected in {entry_name}.")
    if any(True for _ in root.iter(etree.Entity)):
        raise ValueError(f"DTD/entity declarations rejected in {entry_name}.")
    return root


def validate_docx_package(path: Path) -> None:
    """Preflight relevant ZIP/XML entries before python-docx parsing."""
    try:
        with ZipFile(path) as archive:
            entries = archive.infolist()
            names = [entry.filename for entry in entries]
            name_set = set(names)
            if len(names) != len(set(names)):
                raise ValueError("Duplicate DOCX ZIP entries rejected.")
            if len(entries) > settings.max_docx_entries:
                raise ValueError("DOCX entry count exceeds configured limit.")
            total_uncompressed = 0
            relevant = {}
            for entry in entries:
                name = entry.filename
                if not _safe_zip_name(name):
                    raise ValueError("Unsafe DOCX ZIP entry path rejected.")
                if entry.flag_bits & 0x1:
                    raise ValueError("Encrypted DOCX ZIP entries rejected.")
                uncompressed = entry.file_size
                compressed = entry.compress_size
                total_uncompressed += uncompressed
                if uncompressed > settings.max_docx_entry_uncompressed_bytes:
                    raise ValueError(
                        "DOCX entry exceeds configured uncompressed limit."
                    )
                if total_uncompressed > settings.max_docx_uncompressed_bytes:
                    raise ValueError("DOCX total uncompressed size exceeds limit.")
                if (
                    compressed > 0
                    and uncompressed / compressed > settings.max_docx_compression_ratio
                ):
                    raise ValueError("DOCX compression ratio exceeds configured limit.")
                lowered = name.lower()
                if (
                    lowered.startswith("word/vbaproject.bin")
                    or lowered.startswith("word/embeddings/")
                    or lowered.startswith("word/oleobject")
                    or lowered.startswith("word/activex/")
                ):
                    raise ValueError(
                        "Embedded executable/active DOCX content rejected."
                    )
                if _is_relevant_xml(name):
                    raw = archive.read(entry)
                    if not raw:
                        raise ValueError(
                            f"Zero-sized relevant XML entry {name} rejected."
                        )
                    relevant[name] = raw
            if total_uncompressed > settings.max_docx_uncompressed_bytes:
                raise ValueError("DOCX total uncompressed size exceeds limit.")
            if (
                "[Content_Types].xml" not in relevant
                or "word/document.xml" not in relevant
            ):
                raise ValueError("Required DOCX XML entries missing.")
            content_types = _parse_xml(
                relevant["[Content_Types].xml"], "[Content_Types].xml"
            )
            if content_types.tag != f"{{{CONTENT_TYPES_NS}}}Types":
                raise ValueError("Invalid DOCX content types root.")
            for item in content_types:
                content_type = item.get("ContentType", "")
                if any(
                    token in content_type.lower()
                    for token in (
                        "vbaproject",
                        "oleobject",
                        "embeddedpackage",
                        "activex",
                    )
                ):
                    raise ValueError("Embedded executable DOCX content type rejected.")
            document_xml = _parse_xml(
                relevant["word/document.xml"], "word/document.xml"
            )
            if document_xml.tag != f"{{{WORD_NS}}}document":
                raise ValueError("Invalid DOCX document root.")
            rels_raw = relevant.get("_rels/.rels")
            if rels_raw:
                rels = _parse_xml(rels_raw, "_rels/.rels")
                if rels.tag != f"{{{REL_NS}}}Relationships":
                    raise ValueError("Invalid DOCX root relationships.")
                for relationship in rels:
                    target_mode = relationship.get("TargetMode")
                    target = relationship.get("Target", "")
                    if target_mode == "External":
                        rel_type = relationship.get("Type", "")
                        if (
                            "hyperlink" not in rel_type.lower()
                            and "image" not in rel_type.lower()
                        ):
                            raise ValueError(
                                "External executable DOCX relationship rejected."
                            )
                    elif target:
                        normalized = target.replace("\\", "/")
                        resolved = posixpath.normpath(normalized)
                        if resolved == ".." or resolved.startswith("../"):
                            raise ValueError(
                                "Unsafe DOCX relationship target rejected."
                            )
                        if resolved not in name_set:
                            raise ValueError(
                                "Missing DOCX relationship target rejected."
                            )
            document_rels_raw = relevant.get("word/_rels/document.xml.rels")
            if document_rels_raw:
                document_rels = _parse_xml(
                    document_rels_raw, "word/_rels/document.xml.rels"
                )
                if document_rels.tag != f"{{{REL_NS}}}Relationships":
                    raise ValueError("Invalid DOCX document relationships.")
                for relationship in document_rels:
                    rel_type = relationship.get("Type", "")
                    if any(token in rel_type for token in REJECTED_REL_TYPES):
                        raise ValueError(
                            "Embedded executable/active DOCX relationship rejected."
                        )
                    target_mode = relationship.get("TargetMode")
                    target = relationship.get("Target", "")
                    if target_mode == "External":
                        if (
                            "hyperlink" not in rel_type.lower()
                            and "image" not in rel_type.lower()
                        ):
                            raise ValueError(
                                "External executable DOCX relationship rejected."
                            )
                    elif target and (target.startswith("/")):
                        raise ValueError("Unsafe DOCX relationship target rejected.")
                    elif target:
                        normalized_target = target.replace("\\", "/")
                        source_part = "word/document.xml"
                        base_dir = posixpath.dirname(source_part)
                        resolved = posixpath.normpath(
                            posixpath.join(base_dir, normalized_target)
                        )
                        if resolved == ".." or resolved.startswith("../"):
                            raise ValueError(
                                "Unsafe DOCX relationship target rejected."
                            )
                        if resolved not in name_set:
                            raise ValueError(
                                "Missing DOCX relationship target rejected."
                            )
    except BadZipFile as exc:
        raise ValueError("Invalid DOCX ZIP container.") from exc
