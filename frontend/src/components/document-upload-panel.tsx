"use client";

import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  fetchProjectDocuments,
  uploadProjectDocument,
} from "@/lib/api";
import type { ProjectDocument } from "@/types/document";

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
};

export function DocumentUploadPanel({ projectId }: Props) {
  const [documents, setDocuments] = useState<ProjectDocument[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setDocuments(await fetchProjectDocuments(projectId));
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to load documents.");
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    let active = true;
    fetchProjectDocuments(projectId)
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
  }, [projectId]);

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
    setUploading(true);
    setError(null);
    setSuccess(null);
    try {
      await uploadProjectDocument(projectId, file);
      setSuccess("Upload complete. Document status is uploaded.");
      setFile(null);
      await load();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <Card>
      <h2 className="text-lg font-semibold text-[#12372a]">Documents</h2>
      <p className="mt-2 text-sm text-[#517166]">
        Upload PDF, TXT, or DOCX files up to {MAX_UPLOAD_MB} MB. Upload stores the file and metadata only; text processing is not started.
      </p>
      <div className="mt-5 flex flex-col gap-3 sm:flex-row sm:items-center">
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
                <p className="font-semibold text-[#12372a]">{document.filename}</p>
                <p className="mt-1 text-xs text-[#517166]">
                  {(document.size_bytes / 1024).toFixed(1)} KB · {document.mime_type} · {document.status}
                </p>
              </div>
            ))}
          </div>
        )}
      </div>
    </Card>
  );
}
