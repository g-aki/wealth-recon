import { describe, expect, it, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import PageNav from "./PageNav";

describe("PageNav", () => {
  it("renders all 6 core navigation tabs and triggers onSelect", () => {
    const onSelect = vi.fn();
    render(<PageNav activePage="all" onSelect={onSelect} missingGapsCount={3} />);

    expect(screen.getByText("Wealth Overview")).toBeInTheDocument();
    expect(screen.getByText("Indian Brokers")).toBeInTheDocument();
    expect(screen.getByText("Foreign Stocks")).toBeInTheDocument();
    expect(screen.getByText("EPF & Retirement")).toBeInTheDocument();
    expect(screen.getByText("Balance Sheet")).toBeInTheDocument();
    expect(screen.getByText("Net Worth History")).toBeInTheDocument();
    expect(screen.getByText("Portfolio Intel")).toBeInTheDocument();
    expect(screen.getByText("Goals & Reports")).toBeInTheDocument();
    expect(screen.getByText("Forecast & Health")).toBeInTheDocument();
    expect(screen.getByText("Audit & Recon")).toBeInTheDocument();
    expect(screen.getByText("Transactions")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Foreign Stocks"));
    expect(onSelect).toHaveBeenCalledWith("us_stocks");
  });
});
