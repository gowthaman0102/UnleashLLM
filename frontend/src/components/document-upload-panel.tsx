"use client";

import { useCallback, useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  deleteProjectDocument,
  extractDocument,
  fetchDocumentPages,
  fetchExtractionRunPages,
  fetchExtractionRuns,
  fetchProjectDocuments,
  getDocumentDownloadUrl,
  uploadProjectDocument,
} from "@/lib/api";
import type {
  DocumentPage,
  DocumentRole,
  ExtractionRun,
  ProjectDocument,
} from "@/types/document";

const configuredMaxUploadMb = Number(
  process.env.NEXT_PUBLIC_MAX_UPLOAD_MB ?? "25",
);
const MAX_UPLOAD_MB =
  Number.isFinite(configuredMaxUploadMb) && configuredMaxUploadMb > 0
    ? configuredMaxUploadMb
    : 25;
const MAX_SIZE = MAX_UPLOAD_MB * 1024 * 1024;
const EXTENSIONS = ["pdf", "txt", "docx"];

type Props = {
  projectId: string;
  onDocumentsChanged?: () => void;
};

export function DocumentUploadPanel({ projectId, onDocumentsChanged }: Props) {
  const [documents, setDocuments] = useState<ProjectDocument[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [documentRole, setDocumentRole] =
    useState<DocumentRole>("commitment_source");
  const [documentDate, setDocumentDate] = useState("");
  const [periodStart, setPeriodStart] = useState("");
  const [periodEnd, setPeriodEnd] = useState("");
  const [description, setDescription] = useState("");
  const [roleFilter, setRoleFilter] = useState<DocumentRole | "">("");
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [confirmDeleteDocId, setConfirmDeleteDocId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [pages, setPages] = useState<DocumentPage[]>([]);
  const [runs, setRuns] = useState<ExtractionRun[]>([]);
  const [runPages, setRunPages] = useState<Record<string, DocumentPage[]>>({});
  const [selectedDocument, setSelectedDocument] = useState<string | null>(null);
  const [extracting, setExtracting] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const items = roleFilter
        ? await fetchProjectDocuments(projectId, roleFilter)
        : await fetchProjectDocuments(projectId);
      setDocuments(items);
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to load documents.");
    } finally {
      setLoading(false);
    }
  }, [projectId, roleFilter]);

  useEffect(() => {
    let active = true;
    const req = roleFilter
      ? fetchProjectDocuments(projectId, roleFilter)
      : fetchProjectDocuments(projectId);
    req
      .then((items) => {
        if (active) setDocuments(items);
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Unable to load documents.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId, roleFilter]);

  function selectFile(selected: File | null) {
    setError(null);
    setSuccess(null);
    if (!selected) {
      setFile(null);
      return;
    }
    const extension = selected.name.split(".").pop()?.toLowerCase();
    if (!extension || !EXTENSIONS.includes(extension)) {
      setFile(null);
      setError("Unsupported format. Use PDF, TXT, or DOCX.");
      return;
    }
    if (selected.size > MAX_SIZE) {
      setFile(null);
      setError(`File exceeds the ${MAX_UPLOAD_MB} MB maximum.`);
      return;
    }
    setFile(selected);
  }

  async function upload() {
    if (!file) return;
    if (periodStart && periodEnd && periodEnd < periodStart) {
      setError("Reporting period end date must be on or after start date.");
      return;
    }
    setUploading(true);
    setError(null);
    setSuccess(null);
    try {
      const hasOptionalMeta =
        documentRole !== "commitment_source" ||
        Boolean(documentDate) ||
        Boolean(periodStart) ||
        Boolean(periodEnd) ||
        Boolean(description.trim());
      if (hasOptionalMeta) {
        await uploadProjectDocument(projectId, file, {
          document_role: documentRole,
          document_date: documentDate || undefined,
          reporting_period_start: periodStart || undefined,
          reporting_period_end: periodEnd || undefined,
          description: description.trim() || undefined,
        });
      } else {
        await uploadProjectDocument(projectId, file);
      }
      setSuccess("Upload complete. Document status is uploaded.");
      setFile(null);
      setDocumentDate("");
      setPeriodStart("");
      setPeriodEnd("");
      setDescription("");
      await load();
      onDocumentsChanged?.();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function removeDocument(document: ProjectDocument) {
    if (document.is_locked) {
      setError(
        document.lock_reason ??
          "Document is referenced by verification records and cannot be deleted.",
      );
      return;
    }
    setDeletingId(document.id);
    setError(null);
    setSuccess(null);
    try {
      await deleteProjectDocument(document.id);
      setConfirmDeleteDocId(null);
      setSuccess(`Deleted ${document.filename}.`);
      if (selectedDocument === document.id) {
        setSelectedDocument(null);
      }
      await load();
      onDocumentsChanged?.();
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Unable to delete document.",
      );
      setConfirmDeleteDocId(null);
    } finally {
      setDeletingId(null);
    }
  }

  async function extract(documentId: string, reextract = false) {
      setExtracting(true);
      setError(null);
      setSuccess(null);
      try {
        await extractDocument(documentId, reextract);
        setSuccess("Extraction complete.");
        setSelectedDocument(documentId);
        await load();
        onDocumentsChanged?.();
        const runList = await fetchExtractionRuns(documentId);
        setRuns(runList);
        const grouped: Record<string, DocumentPage[]> = {};
        await Promise.all(
          runList.map(async (run) => {
            grouped[run.id] = await fetchExtractionRunPages(documentId, run.id);
          }),
        );
        setRunPages(grouped);
        setPages(await fetchDocumentPages(documentId));
      } catch (cause) {
        setError(cause instanceof Error ? cause.message : "Extraction failed.");
      } finally {
        setExtracting(false);
      }
  }

  async function showHistory(documentId: string) {
      setSelectedDocument(documentId);
      try {
        const runList = await fetchExtractionRuns(documentId);
        setRuns(runList);
        const grouped: Record<string, DocumentPage[]> = {};
        await Promise.all(
          runList.map(async (run) => {
            grouped[run.id] = await fetchExtractionRunPages(documentId, run.id);
          }),
        );
        setRunPages(grouped);
        setPages(await fetchDocumentPages(documentId));
      } catch (cause) {
        setError(
          cause instanceof Error
            ? cause.message
            : "Unable to load extraction history.",
        );
      }
  }

  return (
    <Card>
      <h2 className="text-lg font-semibold text-[#12372a]">Documents</h2>
      <p className="mt-2 text-sm text-[#517166]">
        Upload PDF, TXT, or DOCX files up to {MAX_UPLOAD_MB} MB. Upload stores the file and metadata only; text processing is not started.
      </p>
      <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-xs font-medium text-[#12372a]">
          Document role
          <select
            aria-label="Document role"
            value={documentRole}
            onChange={(event) =>
              setDocumentRole(event.target.value as DocumentRole)
            }
            className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
          >
            <option value="commitment_source">Commitment source</option>
            <option value="evidence_report">Evidence report</option>
            <option value="amendment">Amendment document</option>
            <option value="general">General document</option>
          </select>
        </label>
        <label className="text-xs font-medium text-[#12372a]">
          Document date
          <input
            aria-label="Document date"
            type="date"
            value={documentDate}
            onChange={(event) => setDocumentDate(event.target.value)}
            className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
          />
        </label>
        <label className="text-xs font-medium text-[#12372a]">
          Reporting period start
          <input
            aria-label="Reporting period start"
            type="date"
            value={periodStart}
            onChange={(event) => setPeriodStart(event.target.value)}
            className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
          />
        </label>
        <label className="text-xs font-medium text-[#12372a]">
          Reporting period end
          <input
            aria-label="Reporting period end"
            type="date"
            value={periodEnd}
            onChange={(event) => setPeriodEnd(event.target.value)}
            className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
          />
        </label>
      </div>
      <div className="mt-3">
        <input
          aria-label="Document description"
          value={description}
          onChange={(event) => setDescription(event.target.value)}
          placeholder="Optional description or reporting summary..."
          className="min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-xs"
        />
      </div>
      <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center">
        <input
          aria-label="Upload document file"
          type="file"
          accept=".pdf,.txt,.docx"
          onChange={(event) => selectFile(event.target.files?.[0] ?? null)}
          className="text-sm"
        />
        <Button type="button" onClick={upload} disabled={!file || uploading}>
          {uploading ? "Uploading…" : "Upload document"}
        </Button>
      </div>
      {error && <p className="mt-3 text-sm text-[#9a3f28]">{error}</p>}
      {success && <p className="mt-3 text-sm text-[#0f766e]">{success}</p>}

      <div className="mt-6">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-semibold uppercase tracking-wide text-[#517166]">
            Uploaded documents
          </span>
          <select
            aria-label="Filter documents by role"
            value={roleFilter}
            onChange={(event) => {
              setLoading(true);
              setRoleFilter(event.target.value as DocumentRole | "");
            }}
            className="min-h-9 rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
          >
            <option value="">All document roles</option>
            <option value="commitment_source">Commitment sources</option>
            <option value="evidence_report">Evidence reports</option>
            <option value="amendment">Amendments</option>
            <option value="general">General</option>
          </select>
        </div>
        {loading && <p className="text-sm text-[#517166]">Loading documents…</p>}
        {!loading && documents.length === 0 && (
          <p className="rounded-lg border border-dashed border-[#b8cbc5] p-5 text-sm text-[#517166]">
            No documents uploaded.
          </p>
        )}
        {!loading && documents.length > 0 && (
          <div className="grid gap-3">
            {documents.map((document) => (
              <div
                key={document.id}
                className="rounded-lg border border-[#d8e3df] p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <p className="font-semibold text-[#12372a]">
                    {document.filename}
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge tone="neutral">
                      {(document.document_role ?? "commitment_source").replaceAll(
                        "_",
                        " ",
                      )}
                    </Badge>
                    {document.is_locked && (
                      <Badge tone="teal">protected</Badge>
                    )}
                  </div>
                </div>
                <p className="mt-1 text-xs text-[#517166]">
                  {(document.size_bytes / 1024).toFixed(1)} KB ·{" "}
                  {document.mime_type} · {document.status}
                  {document.document_date
                    ? ` · dated ${document.document_date}`
                    : ""}
                  {document.reporting_period_start ||
                  document.reporting_period_end
                    ? ` · period ${document.reporting_period_start ?? "?"} to ${document.reporting_period_end ?? "?"}`
                    : ""}
                </p>
                {document.description && (
                  <p className="mt-1 text-xs text-[#517166]">
                    {document.description}
                  </p>
                )}
                {document.is_locked && document.lock_reason && (
                  <p className="mt-1 text-xs text-[#0f766e]">
                    {document.lock_reason}
                  </p>
                )}
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button
                    type="button"
                    disabled={extracting || document.status === "processing"}
                    onClick={() => extract(document.id)}
                  >
                    {document.status === "failed"
                      ? "Retry extraction"
                      : "Extract text"}
                  </Button>
                  {document.status === "processed" ||
                  document.status === "processed_with_warning" ? (
                    <Button
                      type="button"
                      disabled={extracting}
                      onClick={() => extract(document.id, true)}
                    >
                      Re-extract
                    </Button>
                  ) : null}
                  <Button
                    type="button"
                    onClick={() => showHistory(document.id)}
                  >
                    Preview/history
                  </Button>
                  <a
                    href={getDocumentDownloadUrl(document.id)}
                    className="inline-flex min-h-10 items-center justify-center rounded-lg border border-[#b8cbc5] bg-white px-3 text-xs font-semibold text-[#12372a] hover:bg-[#edf4f1]"
                  >
                    Download
                  </a>
                  {confirmDeleteDocId === document.id ? (
                    <span
                      role="group"
                      aria-label={`Confirm deletion of ${document.filename}`}
                      className="inline-flex items-center gap-1.5"
                    >
                      <button
                        type="button"
                        disabled={deletingId === document.id}
                        onClick={() => void removeDocument(document)}
                        className="inline-flex min-h-10 items-center justify-center rounded-lg bg-[#9a3f28] px-3 text-xs font-semibold text-white hover:bg-[#7a3926] disabled:opacity-60"
                      >
                        {deletingId === document.id ? "Deleting…" : "Confirm delete"}
                      </button>
                      <Button
                        type="button"
                        variant="secondary"
                        disabled={deletingId === document.id}
                        onClick={() => setConfirmDeleteDocId(null)}
                      >
                        Cancel
                      </Button>
                    </span>
                  ) : (
                    <Button
                      type="button"
                      variant="secondary"
                      disabled={
                        Boolean(document.is_locked) || deletingId === document.id
                      }
                      onClick={() => setConfirmDeleteDocId(document.id)}
                    >
                      Delete
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
      {selectedDocument && (
        <div className="mt-6 border-t border-[#d8e3df] pt-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-semibold text-[#12372a]">
              Extraction preview and history
            </h3>
            <Button
              type="button"
              variant="secondary"
              className="min-h-9 px-3 text-xs"
              onClick={() => setSelectedDocument(null)}
            >
              Close preview
            </Button>
          </div>
          {runs.map((run) => (
            <div key={run.id} className="mt-4 rounded-lg border border-[#d8e3df] p-3">
              <p className="text-xs text-[#517166]">
                {run.status} · {run.extraction_method} {run.method_version} · {run.trigger_type}
              </p>
              {(runPages[run.id] ?? []).map((page) => (
                <div key={page.id} className="mt-3 rounded-lg bg-[#f4f8f6] p-3">
                  <p className="text-xs font-semibold text-[#517166]">
                    Page {page.page_number} · {page.source_section ?? "source"} {page.source_section_index ?? ""}
                  </p>
                  <pre className="mt-2 whitespace-pre-wrap text-sm text-[#12372a]">{page.extracted_text || "(empty)"}</pre>
                  {page.extraction_warning && <p className="mt-2 text-xs text-[#9a3f28]">{page.extraction_warning}</p>}
                </div>
              ))}
            </div>
          ))}
          {runs.length === 0 && pages.map((page) => (
            <div key={page.id} className="mt-3 rounded-lg bg-[#f4f8f6] p-3">
              <p className="text-xs font-semibold text-[#517166]">
                Legacy page {page.page_number} · {page.source_section ?? "source"} {page.source_section_index ?? ""}
              </p>
              <pre className="mt-2 whitespace-pre-wrap text-sm text-[#12372a]">{page.extracted_text || "(empty)"}</pre>
              {page.extraction_warning && <p className="mt-2 text-xs text-[#9a3f28]">{page.extraction_warning}</p>}
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
