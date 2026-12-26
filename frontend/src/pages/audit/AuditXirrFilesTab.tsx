import { FileSpreadsheet } from "lucide-react";
import ExportCsvButton from "../../components/ExportCsvButton";
import { TablePagination } from "../../components/TablePagination";
import { fmtINR, SourceFile, XirrAnalysis } from "../../types";
import { downloadCsv } from "../../utils/csvExport";

export function AuditXirrTab({
  xirr,
  filteredXirrHoldings,
  xirrPager,
}: {
  xirr: XirrAnalysis;
  filteredXirrHoldings: XirrAnalysis["holdings"];
  xirrPager: ReturnType<typeof import("../../components/TablePagination").usePagination<XirrAnalysis["holdings"][number]>>;
}) {
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
          <div className="text-xs uppercase text-slate-400">India Consolidated XIRR</div>
          <div className="mt-1.5 text-2xl font-bold text-sky-400">
            {xirr.portfolio_in.xirr_pct !== null ? `${xirr.portfolio_in.xirr_pct}%` : "—"}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Abs Return: {xirr.portfolio_in.abs_return_pct}%
          </div>
        </div>
        {(["Groww", "Paytm Money", "Zerodha"] as const).map((plat) => {
          const p = xirr.by_platform_in[plat];
          return (
            <div key={plat} className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
              <div className="text-xs uppercase text-slate-400">{plat} XIRR</div>
              <div className="mt-1.5 text-2xl font-bold text-white">
                {p.tx_xirr_pct !== null ? `${p.tx_xirr_pct}%` : "—"}
              </div>
              <div className="mt-1 text-xs text-slate-400">
                Abs: {p.abs_return_pct}%
                {p.ledger_xirr_pct !== null ? ` • Ledger XIRR: ${p.ledger_xirr_pct}%` : ""}
              </div>
            </div>
          );
        })}
      </div>

      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-white">
          Per-Holding Cashflow XIRR (India INR) ({filteredXirrHoldings.length} / {xirr.holdings.length})
        </h3>
        <ExportCsvButton
          count={filteredXirrHoldings.length}
          onClick={() =>
            downloadCsv(
              "holdings_xirr_performance",
              filteredXirrHoldings,
              [
                { header: "Instrument", value: (h) => h.instrument_name },
                { header: "Platform", value: (h) => h.platform },
                { header: "Asset Class", value: (h) => h.asset_class },
                { header: "First Buy", value: (h) => h.first_buy_date },
                { header: "Days Held", value: (h) => h.days_held },
                { header: "Invested", value: (h) => h.invested_value },
                { header: "Current Value", value: (h) => h.current_value },
                { header: "Abs Return %", value: (h) => h.abs_return_pct },
                { header: "XIRR %", value: (h) => h.xirr_pct },
              ]
            )
          }
        />
      </div>

      <table className="w-full text-left text-sm">
        <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
          <tr>
            <th className="pb-2.5 font-medium">Instrument</th>
            <th className="pb-2.5 font-medium">Platform</th>
            <th className="pb-2.5 font-medium">Asset</th>
            <th className="pb-2.5 text-right font-medium">First Buy</th>
            <th className="pb-2.5 text-right font-medium">Invested</th>
            <th className="pb-2.5 text-right font-medium">Current</th>
            <th className="pb-2.5 text-right font-medium">Abs %</th>
            <th className="pb-2.5 text-right font-medium">XIRR %</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-800/70">
          {xirrPager.pageItems.map((h, i) => (
            <tr key={i} className="hover:bg-slate-800/30">
              <td className="py-2.5 font-medium text-white">{h.instrument_name}</td>
              <td className="py-2.5 text-xs text-slate-300">{h.platform}</td>
              <td className="py-2.5 text-xs text-slate-400">{h.asset_class}</td>
              <td className="py-2.5 text-right text-xs text-slate-400">{h.first_buy_date || "—"}</td>
              <td className="py-2.5 text-right text-slate-300">{fmtINR(h.invested_value)}</td>
              <td className="py-2.5 text-right font-medium text-white">{fmtINR(h.current_value)}</td>
              <td
                className={`py-2.5 text-right font-medium ${
                  h.abs_return_pct >= 0 ? "text-emerald-400" : "text-rose-400"
                }`}
              >
                {h.abs_return_pct >= 0 ? "+" : ""}
                {h.abs_return_pct}%
              </td>
              <td
                className={`py-2.5 text-right font-semibold ${
                  h.xirr_pct === null
                    ? "text-slate-500"
                    : h.xirr_pct >= 0
                    ? "text-sky-400"
                    : "text-rose-400"
                }`}
              >
                {h.xirr_pct !== null ? `${h.xirr_pct >= 0 ? "+" : ""}${h.xirr_pct}%` : "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <TablePagination
        page={xirrPager.page}
        pageSize={xirrPager.pageSize}
        totalPages={xirrPager.totalPages}
        totalItems={xirrPager.totalItems}
        startIdx={xirrPager.startIdx}
        endIdx={xirrPager.endIdx}
        onPageChange={xirrPager.setPage}
        onPageSizeChange={xirrPager.setPageSize}
      />
    </div>
  );
}

export function AuditFilesTab({
  sourceFilesCount,
  filteredFiles,
  filesPager,
}: {
  sourceFilesCount: number;
  filteredFiles: SourceFile[];
  filesPager: ReturnType<typeof import("../../components/TablePagination").usePagination<SourceFile>>;
}) {
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-white">
          Imported Source Files ({filteredFiles.length} / {sourceFilesCount})
        </h3>
        <ExportCsvButton
          count={filteredFiles.length}
          onClick={() =>
            downloadCsv("imported_source_files", filteredFiles, [
              { header: "Filename", value: (f) => f.filename },
              { header: "Statement Type", value: (f) => f.statement_type },
              { header: "Rows Parsed", value: (f) => f.rows_parsed },
              { header: "SHA-256", value: (f) => f.file_hash },
              { header: "Imported At", value: (f) => f.imported_at },
            ])
          }
        />
      </div>
      {filesPager.pageItems.map((f) => (
        <div
          key={f.id}
          className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-slate-800 bg-slate-950/70 p-4"
        >
          <div className="flex items-center gap-3">
            <FileSpreadsheet className="h-5 w-5 text-sky-400" />
            <div>
              <div className="font-medium text-white">{f.filename}</div>
              <div className="text-xs text-slate-400">
                Type: {f.statement_type} • SHA-256: {f.file_hash.slice(0, 12)}...
              </div>
            </div>
          </div>
          <div className="text-right text-xs text-slate-400">
            <div className="font-medium text-slate-200">{f.rows_parsed} rows imported</div>
            <div>{f.imported_at} UTC</div>
          </div>
        </div>
      ))}
      <TablePagination
        page={filesPager.page}
        pageSize={filesPager.pageSize}
        totalPages={filesPager.totalPages}
        totalItems={filesPager.totalItems}
        startIdx={filesPager.startIdx}
        endIdx={filesPager.endIdx}
        onPageChange={filesPager.setPage}
        onPageSizeChange={filesPager.setPageSize}
      />
    </div>
  );
}
