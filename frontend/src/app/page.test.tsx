import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import Home from "@/app/page";

describe("landing page", () => {
  it("renders TerraTrace value proposition and dashboard link", () => {
    render(<Home />);
    expect(
      screen.getByRole("heading", { name: /Tracking Promises/i }),
    ).toBeVisible();
    expect(
      screen.getAllByRole("link", { name: "Open dashboard" }).length,
    ).toBeGreaterThan(0);
  });
});
