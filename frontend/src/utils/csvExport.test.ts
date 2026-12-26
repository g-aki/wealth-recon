import { describe, expect, it, vi, afterEach } from "vitest";
import { downloadCsv } from "./csvExport";

describe("downloadCsv", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("escapes commas, quotes, and newlines with UTF-8 BOM and triggers download", async () => {
    let capturedBlob: Blob | null = null;
    const createObjectUrlSpy = vi.spyOn(URL, "createObjectURL").mockImplementation((obj: Blob | MediaSource) => {
      capturedBlob = obj as Blob;
      return "blob:mock-url";
    });
    const revokeSpy = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    downloadCsv(
      "test_export",
      [
        { name: 'Alpha, "Direct"', val: 123.45, note: "line1\nline2" },
        { name: "Beta", val: null, note: undefined },
      ],
      [
        { header: "Name", value: (r) => r.name },
        { header: "Value", value: (r) => r.val },
        { header: "Note", value: (r) => r.note },
      ]
    );

    expect(createObjectUrlSpy).toHaveBeenCalledTimes(1);
    expect(clickSpy).toHaveBeenCalledTimes(1);
    expect(revokeSpy).toHaveBeenCalledWith("blob:mock-url");
    expect(capturedBlob).not.toBeNull();

    const bytes = new Uint8Array(await capturedBlob!.arrayBuffer());
    expect(Array.from(bytes.slice(0, 3))).toEqual([0xef, 0xbb, 0xbf]);
    const text = await capturedBlob!.text();
    expect(text).toContain('Name,Value,Note\r\n"Alpha, ""Direct""",123.45,"line1\nline2"\r\nBeta,,');
  });
});
