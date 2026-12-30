"use client";

import { useCallback, useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  fetchEvidenceExtractionRun,
  fetchEvidenceExtractionRuns,
  fetchProjectDocuments,
  startEvidenceExtraction,
} from "@/lib/api";
import type { ProjectDocument } from "@/types/document";
import type { EvidenceExtractionRun } from "@/types/evidence";

type Props = {
  projectId: string;
  refreshToken?: number;
  onExtractionCompleted?: () => void;
};

function isDocumentTextReady(doc: ProjectDocument | undefined): boolean {
  return (
    doc?.status === "processed" || doc?.status === "processed_with_warning"
  );
}

export function EvidenceExtractionPanel({
  projectId,
  refreshToken = 0,
  onExtractionCompleted,
}: Props) {
  const [documents, setDocuments] = useState<ProjectDocument[]>([]);
  const [selectedDocId, setSelectedDocId] = useState<string>("");
  const [runs, setRuns] = useState<EvidenceExtractionRun[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [loadingRuns, setLoadingRuns] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadRuns = useCallback(async (docId: string) => {
    if (!docId) {
      setRuns([]);
      return;
    }
    setLoadingRuns(true);
    try {
      const list = await fetchEvidenceExtractionRuns(docId);
      setRuns(list);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to load AI evidence extraction history.",
      );
    } finally {
      setLoadingRuns(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    fetchProjectDocuments(projectId)
      .then((docs) => {
        if (!active) return;
        setDocuments(docs);
        setSelectedDocId((current) => {
          if (current && docs.some((d) => d.id === current)) return current;
          const readyEvidence = docs.find(
            (d) =>
              d.document_role === "evidence_report" && isDocumentTextReady(d),
          );
          const anyEvidence = docs.find(
            (d) => d.document_role === "evidence_report",
          );
          const anyReady = docs.find((d) => isDocumentTextReady(d));
          return (
            readyEvidence?.id ??
            anyEvidence?.id ??
            anyReady?.id ??
            docs[0]?.id ??
            ""
          );
        });
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Unable to load project documents.",
          );
        }
      })
      .finally(() => {
        if (active) setLoadingDocs(false);
      });
    return () => {
      active = false;
    };
  }, [projectId, refreshToken]);

  useEffect(() => {
    if (!selectedDocId) {
      return;
    }
    let active = true;
    fetchEvidenceExtractionRuns(selectedDocId)
      .then((list) => {
        if (active) setRuns(list);
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Unable to load AI evidence extraction history.",
          );
        }
      });
    return () => {
      active = false;
    };
  }, [selectedDocId]);

  const activeProcessingRun = runs.find((run) => run.status === "processing");

  useEffect(() => {
    if (!selectedDocId || !activeProcessingRun) return;
    let active = true;
    const timer = setInterval(() => {
      fetchEvidenceExtractionRun(selectedDocId, activeProcessingRun.id)
        .then((updatedRun) => {
          if (!active) return;
          setRuns((prev) =>
            prev.map((item) => (item.id === updatedRun.id ? updatedRun : item)),
          );
          if (updatedRun.status !== "processing") {
            if (updatedRun.status === "failed") {
              setError(
                updatedRun.error ?? "AI evidence extraction failed.",
              );
              setSuccess(null);
            } else {
              setSuccess(
                `Evidence extraction ${updatedRun.status.replace("_", " ")}: ${updatedRun.candidate_count} candidate(s) extracted.`,
              );
              setError(null);
            }
            onExtractionCompleted?.();
          }
        })
        .catch(() => {
          // Keep polling quietly on transient poll error
        });
    }, 1500);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [selectedDocId, activeProcessingRun, onExtractionCompleted]);

  const selectedDoc = documents.find((d) => d.id === selectedDocId);
  const latestRun = runs[0];
  const textReady = isDocumentTextReady(selectedDoc);
  const isProcessing = latestRun?.status === "processing";
  const hasCompletedRun =
    latestRun?.status === "completed" ||
    latestRun?.status === "partial_completed";

  async function triggerExtraction(reextract: boolean) {
    if (!selectedDocId) return;
    setStarting(true);
    setError(null);
    setSuccess(null);
    try {
      const run = await startEvidenceExtraction(selectedDocId, reextract);
      setRuns((prev) => [run, ...prev.filter((item) => item.id !== run.id)]);
      if (run.status === "processing") {
        setSuccess("AI evidence extraction started via local Qwen3.");
      } else if (run.status === "failed") {
        setError(run.error ?? "AI evidence extraction failed.");
      } else {
        setSuccess(
          `Evidence extraction complete: ${run.candidate_count} candidate(s) ready for human verification.`,
        );
        onExtractionCompleted?.();
      }
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to start AI evidence extraction.",
      );
      await loadRuns(selectedDocId);
    } finally {
      setStarting(false);
    }
  }

  return (
    <Card>
      <h2 className="text-lg font-semibold text-[#12372a]">
        AI evidence extraction & classification (Qwen3)
      </h2>
      <p className="mt-1 text-sm text-[#517166]">
        Extract structured observations, measurements, and reporting periods
        from text-extracted reports while distinguishing reported activities from
        verified outcomes.
      </p>

      {loadingDocs && (
        <p className="mt-4 text-sm text-[#517166]">Loading documents…</p>
      )}

      {!loadingDocs && documents.length === 0 && (
        <p className="mt-4 rounded-lg border border-dashed border-[#b8cbc5] p-4 text-sm text-[#517166]">
          Upload and extract text from an evidence report (PDF, TXT, or DOCX)
          first.
        </p>
      )}

      {!loadingDocs && documents.length > 0 && (
        <div className="mt-5 space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <label className="flex-1 text-sm font-medium text-[#12372a]">
              Target evidence document
              <select
                aria-label="Target document for evidence extraction"
                value={selectedDocId}
                onChange={(event) => {
                  setError(null);
                  setSuccess(null);
                  setRuns([]);
                  setSelectedDocId(event.target.value);
                }}
                className="mt-2 min-h-11 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              >
                {documents.map((doc) => (
                  <option key={doc.id} value={doc.id}>
                    {doc.filename} ({doc.document_role ?? "general"} ·{" "}
                    {doc.status})
                  </option>
                ))}
              </select>
            </label>

            <div className="flex flex-wrap gap-2">
              {!hasCompletedRun && (
                <Button
                  type="button"
                  disabled={!textReady || starting || isProcessing}
                  onClick={() => triggerExtraction(false)}
                >
                  {starting || isProcessing
                    ? "Extracting…"
                    : latestRun?.status === "failed"
                      ? "Retry evidence extraction"
                      : "Extract evidence (AI)"}
                </Button>
              )}
              {hasCompletedRun && (
                <Button
                  type="button"
                  variant="secondary"
                  disabled={!textReady || starting || isProcessing}
                  onClick={() => triggerExtraction(true)}
                >
                  {starting || isProcessing
                    ? "Re-extracting…"
                    : "Re-extract evidence"}
                </Button>
              )}
              <Button
                type="button"
                variant="secondary"
                disabled={!selectedDocId || loadingRuns}
                onClick={() => loadRuns(selectedDocId)}
              >
                Refresh runs
              </Button>
            </div>
          </div>

          {selectedDoc && !textReady && (
            <p className="rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-3 text-sm text-[#7a3926]">
              Text extraction is required before running AI evidence extraction
              (current status: {selectedDoc.status}).
            </p>
          )}

          {error && (
            <p className="rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-3 text-sm text-[#7a3926]">
              {error}
            </p>
          )}
          {success && (
            <p className="rounded-lg border border-[#b8e2d8] bg-[#eef9f6] p-3 text-sm text-[#0f766e]">
              {success}
            </p>
          )}

          {latestRun?.status === "processing" && (
            <div className="rounded-lg border border-[#b8cbc5] bg-[#f4f8f6] p-4 text-sm text-[#12372a]">
              <p className="font-semibold">
                Processing evidence extraction via {latestRun.model_name}…
              </p>
              <p className="mt-1 text-xs text-[#517166]">
                Chunks processed: {latestRun.processed_chunks} /{" "}
                {latestRun.chunk_count || "?"} · Trigger:{" "}
                {latestRun.trigger_type}
              </p>
            </div>
          )}

          {runs.length > 0 && (
            <div className="border-t border-[#d8e3df] pt-4">
              <h3 className="text-sm font-semibold text-[#12372a]">
                Evidence extraction run history
              </h3>
              <div className="mt-3 space-y-2">
                {runs.map((run) => (
                  <div
                    key={run.id}
                    className="rounded-lg border border-[#d8e3df] bg-[#f7faf8] p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge
                          tone={
                            run.status === "completed"
                              ? "teal"
                              : run.status === "processing"
                                ? "green"
                                : "neutral"
                          }
                        >
                          {run.status}
                        </Badge>
                        <span className="font-semibold text-[#12372a]">
                          {run.model_name}
                        </span>
                        <span className="text-[#517166]">
                          {run.trigger_type} · {run.prompt_version}
                        </span>
                      </div>
                      <span className="text-[#517166]">
                        {run.candidate_count} candidate(s) ·{" "}
                        {run.processed_chunks}/{run.chunk_count} chunk(s)
                      </span>
                    </div>
                    {run.deduplicated_count > 0 ||
                    run.rejected_candidates_count > 0 ? (
                      <p className="mt-1 text-[#517166]">
                        Deduplicated: {run.deduplicated_count} · Unverified
                        rejected: {run.rejected_candidates_count}
                      </p>
                    ) : null}
                    {run.error && (
                      <p className="mt-2 text-[#9a3f28]">{run.error}</p>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
