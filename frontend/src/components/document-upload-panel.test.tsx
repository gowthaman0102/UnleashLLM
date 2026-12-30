import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DocumentUploadPanel } from "@/components/document-upload-panel";
import {
  deleteProjectDocument,
  extractDocument,
  fetchDocumentPages,
  fetchExtractionRunPages,
  fetchExtractionRuns,
  fetchProjectDocuments,
  uploadProjectDocument,
} from "@/lib/api";

vi.mock("@/lib/api", () => ({
  fetchProjectDocuments: vi.fn(),
  uploadProjectDocument: vi.fn(),
  deleteProjectDocument: vi.fn(),
  extractDocument: vi.fn(),
  fetchDocumentPages: vi.fn(),
  fetchExtractionRunPages: vi.fn(),
  fetchExtractionRuns: vi.fn(),
  getDocumentDownloadUrl: (id: string) =>
    `http://localhost:8000/api/v1/documents/${id}/download`,
}));

const mockedFetch = vi.mocked(fetchProjectDocuments);
const mockedUpload = vi.mocked(uploadProjectDocument);
const mockedDelete = vi.mocked(deleteProjectDocument);
const mockedExtract = vi.mocked(extractDocument);
const mockedPages = vi.mocked(fetchDocumentPages);
const mockedRunPages = vi.mocked(fetchExtractionRunPages);
const mockedRuns = vi.mocked(fetchExtractionRuns);

beforeEach(() => {
  mockedFetch.mockReset();
  mockedUpload.mockReset();
  mockedDelete.mockReset();
  mockedExtract.mockReset();
  mockedPages.mockReset();
  mockedRunPages.mockReset();
  mockedRuns.mockReset();
  mockedFetch.mockResolvedValue([]);
  mockedRunPages.mockResolvedValue([]);
});

afterEach(() => {
  cleanup();
});

describe("DocumentUploadPanel", () => {
  it("allows file selection and enables upload", async () => {
    render(<DocumentUploadPanel projectId="project-id" />);
    const input = screen.getByLabelText("Upload document file");
    const file = new File(["hello"], "sample.txt", { type: "text/plain" });
    fireEvent.change(input, { target: { files: [file] } });
    expect(screen.getByRole("button", { name: "Upload document" })).toBeEnabled();
  });

  it("rejects unsupported file format", async () => {
    render(<DocumentUploadPanel projectId="project-id" />);
    const input = screen.getByLabelText("Upload document file");
    const file = new File(["bad"], "sample.exe", {
      type: "application/octet-stream",
    });

    fireEvent.change(input, { target: { files: [file] } });
    expect(
      await screen.findByText("Unsupported format. Use PDF, TXT, or DOCX."),
    ).toBeVisible();
  });

  it("rejects oversized file", async () => {
    render(<DocumentUploadPanel projectId="project-id" />);
    const input = screen.getByLabelText("Upload document file");
    const file = new File(["x"], "large.pdf", { type: "application/pdf" });
    Object.defineProperty(file, "size", { value: 25 * 1024 * 1024 + 1 });
    fireEvent.change(input, { target: { files: [file] } });
    expect(
      await screen.findByText("File exceeds the 25 MB maximum."),
    ).toBeVisible();
  });

  it("renders upload success", async () => {
    mockedUpload.mockResolvedValue({
      id: "doc-id",
      project_id: "project-id",
      filename: "sample.txt",
      mime_type: "text/plain",
      size_bytes: 5,
      sha256: "hash",
      status: "uploaded",
      extraction_error: null,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    });
    render(<DocumentUploadPanel projectId="project-id" />);
    const input = screen.getByLabelText("Upload document file");
    const file = new File(["hello"], "sample.txt", { type: "text/plain" });
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Upload document" }));
    expect(
      await screen.findByText("Upload complete. Document status is uploaded."),
    ).toBeVisible();
  });

  it("renders upload failure", async () => {
    mockedUpload.mockRejectedValue(new Error("Upload failed."));
    render(<DocumentUploadPanel projectId="project-id" />);
    const input = screen.getByLabelText("Upload document file");
    const file = new File(["hello"], "sample.txt", { type: "text/plain" });
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Upload document" }));
    expect(await screen.findByText("Upload failed.")).toBeVisible();
  });

  it("renders existing document list", async () => {
    mockedFetch.mockResolvedValue([
      {
        id: "doc-id",
        project_id: "project-id",
        filename: "existing.pdf",
        mime_type: "application/pdf",
        size_bytes: 2048,
        sha256: "hash",
        status: "uploaded",
        extraction_error: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ]);
    render(<DocumentUploadPanel projectId="project-id" />);
    expect(await screen.findByText("existing.pdf")).toBeVisible();
    expect(screen.getByText(/application\/pdf/)).toBeVisible();
  });

  it("extracts and renders extraction preview", async () => {
    mockedFetch.mockResolvedValue([{
      id: "doc-id", project_id: "project-id", filename: "sample.txt",
      mime_type: "text/plain", size_bytes: 5, sha256: "hash",
      status: "processed", extraction_error: null,
      created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z",
    }]);
    mockedExtract.mockResolvedValue({ id: "run-id", document_id: "doc-id", status: "processed", extraction_method: "txt", method_version: "utf8-1", started_at: "2026-01-01T00:00:00Z", completed_at: "2026-01-01T00:00:00Z", error: null, trigger_type: "manual", created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" });
    mockedPages.mockResolvedValue([{ id: "page-id", document_id: "doc-id", extraction_run_id: "run-id", page_number: 1, extracted_text: "தமிழ் text", extraction_method: "txt", extraction_warning: null, source_section: "form_feed_page", source_section_index: 1, extraction_timestamp: "2026-01-01T00:00:00Z", extraction_method_version: "utf8-1", created_at: "2026-01-01T00:00:00Z" }]);
    mockedRunPages.mockResolvedValue([{ id: "page-id", document_id: "doc-id", extraction_run_id: "run-id", page_number: 1, extracted_text: "தமிழ் text", extraction_method: "txt", extraction_warning: null, source_section: "form_feed_page", source_section_index: 1, extraction_timestamp: "2026-01-01T00:00:00Z", extraction_method_version: "utf8-1", created_at: "2026-01-01T00:00:00Z" }]);
    mockedRuns.mockResolvedValue([{ id: "run-id", document_id: "doc-id", status: "processed", extraction_method: "txt", method_version: "utf8-1", started_at: "2026-01-01T00:00:00Z", completed_at: "2026-01-01T00:00:00Z", error: null, trigger_type: "manual", created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" }]);
    render(<DocumentUploadPanel projectId="project-id" />);
    fireEvent.click(await screen.findByRole("button", { name: "Extract text" }));
    expect(await screen.findByText("Extraction complete.")).toBeVisible();
    expect(screen.getByText("தமிழ் text")).toBeVisible();
  });

  it("shows processing and warning states", async () => {
    mockedFetch.mockResolvedValue([
      {
        id: "processing-id",
        project_id: "project-id",
        filename: "processing.pdf",
        mime_type: "application/pdf",
        size_bytes: 100,
        sha256: "hash",
        status: "processing",
        extraction_error: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ]);
    render(<DocumentUploadPanel projectId="project-id" />);
    expect(await screen.findByText(/processing/)).toBeVisible();
    expect(screen.getByRole("button", { name: "Extract text" })).toBeDisabled();
  });

  it("shows failure and retry action", async () => {
    mockedFetch.mockResolvedValue([
      {
        id: "failed-id",
        project_id: "project-id",
        filename: "failed.pdf",
        mime_type: "application/pdf",
        size_bytes: 100,
        sha256: "hash",
        status: "failed",
        extraction_error: "Extraction failed.",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ]);
    render(<DocumentUploadPanel projectId="project-id" />);
    expect(await screen.findByRole("button", { name: "Retry extraction" })).toBeEnabled();
  });

  it("shows processed-with-warning status", async () => {
    mockedFetch.mockResolvedValue([
      {
        id: "warning-id",
        project_id: "project-id",
        filename: "scanned.pdf",
        mime_type: "application/pdf",
        size_bytes: 100,
        sha256: "hash",
        status: "processed_with_warning",
        extraction_error: "OCR unavailable for image-only PDF page.",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ]);
    render(<DocumentUploadPanel projectId="project-id" />);
    expect(await screen.findByText(/processed_with_warning/)).toBeVisible();
  });

  it("offers re-extraction and run history", async () => {
    mockedFetch.mockResolvedValue([
      {
        id: "processed-id",
        project_id: "project-id",
        filename: "processed.txt",
        mime_type: "text/plain",
        size_bytes: 100,
        sha256: "hash",
        status: "processed",
        extraction_error: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ]);
    mockedRuns.mockResolvedValue([
      {
        id: "run-id",
        document_id: "processed-id",
        status: "processed",
        extraction_method: "txt",
        method_version: "utf8-1",
        started_at: "2026-01-01T00:00:00Z",
        completed_at: "2026-01-01T00:00:00Z",
        error: null,
        trigger_type: "explicit_reextract",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ]);
    render(<DocumentUploadPanel projectId="project-id" />);
    expect(await screen.findByRole("button", { name: "Re-extract" })).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: "Preview/history" }));
    expect(await screen.findByText(/processed · txt utf8-1 · explicit_reextract/)).toBeVisible();
  });

  it("supports evidence role upload metadata, role filter, and protected delete state", async () => {
    mockedUpload.mockResolvedValue({
      id: "ev-doc",
      project_id: "project-id",
      filename: "q1_report.txt",
      mime_type: "text/plain",
      size_bytes: 120,
      sha256: "hash",
      document_role: "evidence_report",
      document_date: "2026-04-05",
      reporting_period_start: "2026-01-01",
      reporting_period_end: "2026-03-31",
      description: "Q1 report",
      status: "uploaded",
      extraction_error: null,
      is_locked: true,
      lock_reason: "Document is referenced by verified evidence records.",
      created_at: "2026-04-05T00:00:00Z",
      updated_at: "2026-04-05T00:00:00Z",
    });
    mockedFetch.mockResolvedValue([
      {
        id: "ev-doc",
        project_id: "project-id",
        filename: "q1_report.txt",
        mime_type: "text/plain",
        size_bytes: 120,
        sha256: "hash",
        document_role: "evidence_report",
        status: "processed",
        extraction_error: null,
        is_locked: true,
        lock_reason: "Document is referenced by verified evidence records.",
        created_at: "2026-04-05T00:00:00Z",
        updated_at: "2026-04-05T00:00:00Z",
      },
    ]);

    render(<DocumentUploadPanel projectId="project-id" />);
    expect(await screen.findByText("q1_report.txt")).toBeVisible();
    expect(screen.getByText("protected")).toBeVisible();
    expect(screen.getByRole("button", { name: "Delete" })).toBeDisabled();

    fireEvent.change(screen.getByLabelText("Document role"), {
      target: { value: "evidence_report" },
    });
    fireEvent.change(screen.getByLabelText("Reporting period start"), {
      target: { value: "2026-01-01" },
    });
    fireEvent.change(screen.getByLabelText("Reporting period end"), {
      target: { value: "2026-03-31" },
    });
    const input = screen.getByLabelText("Upload document file");
    const file = new File(["report"], "q1_report.txt", { type: "text/plain" });
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Upload document" }));

    expect(
      await screen.findByText("Upload complete. Document status is uploaded."),
    ).toBeVisible();
    expect(mockedUpload).toHaveBeenCalledWith(
      "project-id",
      file,
      expect.objectContaining({
        document_role: "evidence_report",
        reporting_period_start: "2026-01-01",
        reporting_period_end: "2026-03-31",
      }),
    );

    fireEvent.change(screen.getByLabelText("Filter documents by role"), {
      target: { value: "evidence_report" },
    });
    expect(mockedFetch).toHaveBeenCalledWith("project-id", "evidence_report");
  });
});
