import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { HealthStatus } from "@/components/health-status";
import { useHealth } from "@/hooks/use-health";

vi.mock("@/hooks/use-health", () => ({ useHealth: vi.fn() }));

const mockedUseHealth = vi.mocked(useHealth);

beforeEach(() => {
  mockedUseHealth.mockReset();
});

describe("HealthStatus", () => {
  it("renders loading state", () => {
    mockedUseHealth.mockReturnValue({
      live: null,
      database: null,
      loading: true,
      error: null,
    });
    render(<HealthStatus />);
    expect(screen.getByText("Checking backend and database health…")).toBeVisible();
  });

  it("renders error state", () => {
    mockedUseHealth.mockReturnValue({
      live: null,
      database: null,
      loading: false,
      error: "connection refused",
    });
    render(<HealthStatus />);
    expect(screen.getByText(/Backend health unavailable/)).toBeVisible();
  });

  it("renders live and database success", () => {
    mockedUseHealth.mockReturnValue({
      live: {
        status: "ok",
        application: {
          name: "TerraTrace AI",
          version: "0.1.0",
          environment: "development",
        },
      },
      database: {
        status: "healthy",
        application: {
          name: "TerraTrace AI",
          version: "0.1.0",
          environment: "development",
        },
        database: {
          status: "healthy",
          backend: "postgresql",
          connection_tested: true,
          detail: "SELECT 1 succeeded.",
        },
      },
      loading: false,
      error: null,
    });
    render(<HealthStatus />);
    expect(screen.getByText("Live")).toBeVisible();
    expect(screen.getByText("Connected")).toBeVisible();
  });
});
