import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CollapseToggleButton, TablePagination, usePagination } from "./TablePagination";

function PaginationHarness({ count }: { count: number }) {
  const items = Array.from({ length: count }, (_, i) => `Row ${i + 1}`);
  const pager = usePagination(items, 10);
  return (
    <div>
      <div data-testid="items">{pager.pageItems.join(",")}</div>
      <TablePagination
        page={pager.page}
        pageSize={pager.pageSize}
        totalPages={pager.totalPages}
        totalItems={pager.totalItems}
        startIdx={pager.startIdx}
        endIdx={pager.endIdx}
        onPageChange={pager.setPage}
        onPageSizeChange={pager.setPageSize}
      />
    </div>
  );
}

describe("TablePagination & CollapseToggleButton", () => {
  it("paginates items and updates slice on Next/Prev and page size change", () => {
    render(<PaginationHarness count={25} />);
    expect(screen.getByTestId("items").textContent).toContain("Row 1,Row 2");
    expect(screen.getByTestId("items").textContent).not.toContain("Row 11");

    fireEvent.click(screen.getByRole("button", { name: /next/i }));
    expect(screen.getByTestId("items").textContent).toContain("Row 11");
    expect(screen.getByTestId("items").textContent).not.toContain("Row 21");

    const select = screen.getByRole("combobox");
    fireEvent.change(select, { target: { value: "25" } });
    expect(screen.getByTestId("items").textContent).toContain("Row 25");
  });

  it("renders CollapseToggleButton with Expand/Close labels and triggers callback", () => {
    const onToggle = vi.fn();
    const { rerender } = render(<CollapseToggleButton expanded={true} onToggle={onToggle} />);
    fireEvent.click(screen.getByRole("button", { name: /close/i }));
    expect(onToggle).toHaveBeenCalledTimes(1);

    rerender(<CollapseToggleButton expanded={false} onToggle={onToggle} />);
    expect(screen.getByRole("button", { name: /expand/i })).toBeTruthy();
  });
});
