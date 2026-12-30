import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import DashboardPage from "@/app/dashboard/page";

vi.mock("@/hooks/use-health", () => ({
  useHealth: () => ({
    live: null,
    database: null,
    loading: true,
    error: null,
  }),
}));

describe("dashboard page", () => {
  it("renders dashboard shell and empty data state", () => {
    render(<DashboardPage />);
    expect(
      screen.getByRole("heading", { name: "Accountability overview" }),
    ).toBeVisible();
    expect(screen.getByText("No activity to display")).toBeVisible();
  });
});
