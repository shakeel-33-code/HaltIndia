import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { DomainCard } from "./domain-card";

describe("DomainCard", () => {
  it("presents the domain and implementation status", () => {
    render(<DomainCard title="PARK" description="Vehicle-compatible parking" />);
    expect(screen.getByRole("heading", { name: "PARK" })).toBeInTheDocument();
    expect(screen.getByText("Planned")).toBeInTheDocument();
  });
});
