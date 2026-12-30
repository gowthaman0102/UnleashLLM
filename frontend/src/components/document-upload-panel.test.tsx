import {
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DocumentUploadPanel } from "@/components/document-upload-panel";
import {
  fetchProjectDocuments,
  uploadProjectDocument,
} from "@/lib/api";

vi.mock("@/lib/api", () => ({
  fetchProjectDocuments: vi.fn(),
  uploadProjectDocument: vi.fn(),
}));

const mockedFetch = vi.mocked(fetchProjectDocuments);
const mockedUpload = vi.mocked(uploadProjectDocument);

beforeEach(() => {
  mockedFetch.mockReset();
  mockedUpload.mockReset();
  mockedFetch.mockResolvedValue([]);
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
});
