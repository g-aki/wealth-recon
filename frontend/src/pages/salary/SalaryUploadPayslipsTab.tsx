import { AlertTriangle, CheckCircle2, Download, FileText, RefreshCw, Trash2, Upload } from "lucide-react";
import { TablePagination, usePagination } from "../../components/TablePagination";
import { downloadCsv } from "../../utils/csvExport";
import {
  fmtSalaryINR as fmtINR,
  SalaryComponentItem,
  SavedSalaryRecord,
  StagedPayslipItem,
} from "./types";

export function SalaryUploadTab({
  stagedItems,
  uploading,
  committing,
  onFilesSelected,
  onDiscard,
  onCommit,
  onEditStagedAmount,
  onSaveUnknownMapping,
}: {
  stagedItems: StagedPayslipItem[];
  uploading: boolean;
  committing: boolean;
  onFilesSelected: (files: FileList | null) => void;
  onDiscard: () => void;
  onCommit: () => void;
  onEditStagedAmount: (idx: number, field: "total_earnings" | "total_deductions" | "net_salary", val: number) => void;
  onSaveUnknownMapping: (idx: number, comp: SalaryComponentItem, category: string) => void;
}) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-5">
      <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-700 bg-slate-950/50 p-8 text-center">
        <Upload className="h-8 w-8 text-sky-400 mb-2" />
        <div className="text-sm font-medium text-white">
          Select one or more PDF payslips to parse &amp; validate locally
        </div>
        <p className="mt-1 text-xs text-slate-400">
          Files are parsed locally and staged for review before saving to PostgreSQL.
        </p>
        <label className="mt-4 cursor-pointer rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500">
          {uploading ? "Parsing..." : "Choose PDF Files"}
          <input
            type="file"
            accept=".pdf"
            multiple
            className="hidden"
            disabled={uploading}
            onChange={(e) => onFilesSelected(e.target.files)}
          />
        </label>
      </div>

      {stagedItems.length > 0 && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">
              Staged Parse Preview ({stagedItems.length} file(s))
            </h3>
            <div className="flex gap-2">
              <button
                onClick={onDiscard}
                className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
              >
                Discard Batch
              </button>
              <button
                onClick={onCommit}
                disabled={committing}
                className="rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
              >
                {committing ? "Saving..." : "Approve & Save Valid Payslips"}
              </button>
            </div>
          </div>

          {stagedItems.map((item, idx) => (
            <div key={idx} className="rounded-lg border border-slate-800 bg-slate-950/70 p-4 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <FileText className="h-4 w-4 text-sky-400" />
                  <span className="font-medium text-white text-sm">{item.filename}</span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                    {item.format_id || "unknown"}
                  </span>
                </div>
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${
                    item.status === "PARSED_OK"
                      ? "bg-emerald-500/20 text-emerald-300"
                      : item.status === "PARSED_WITH_WARNINGS"
                      ? "bg-amber-500/20 text-amber-300"
                      : "bg-rose-500/20 text-rose-300"
                  }`}
                >
                  {item.status === "PARSED_OK" ? (
                    <CheckCircle2 className="h-3.5 w-3.5" />
                  ) : (
                    <AlertTriangle className="h-3.5 w-3.5" />
                  )}
                  {item.status}
                </span>
              </div>

              {item.metadata && (
                <div className="grid grid-cols-2 gap-2 text-xs text-slate-300 sm:grid-cols-5 pt-1 items-center">
                  <div>Employer: <span className="text-white">{item.metadata.employer_name || "-"}</span></div>
                  <div>Period: <span className="text-white">{item.metadata.pay_period || "-"}</span></div>
                  <label className="flex items-center gap-1">
                    Gross:
                    <input
                      type="number"
                      value={item.total_earnings ?? 0}
                      onChange={(e) => onEditStagedAmount(idx, "total_earnings", Number(e.target.value))}
                      className="w-24 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-white"
                    />
                  </label>
                  <label className="flex items-center gap-1">
                    Ded:
                    <input
                      type="number"
                      value={item.total_deductions ?? 0}
                      onChange={(e) => onEditStagedAmount(idx, "total_deductions", Number(e.target.value))}
                      className="w-24 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-amber-300"
                    />
                  </label>
                  <label className="flex items-center gap-1">
                    Net:
                    <input
                      type="number"
                      value={item.net_salary ?? 0}
                      onChange={(e) => onEditStagedAmount(idx, "net_salary", Number(e.target.value))}
                      className="w-24 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-emerald-400"
                    />
                  </label>
                </div>
              )}

              {[...(item.earnings || []), ...(item.deductions || [])]
                .filter((c) => c.is_unknown)
                .map((c, uIdx) => (
                  <div key={uIdx} className="mt-2 flex flex-wrap items-center gap-2 rounded bg-amber-500/10 px-2.5 py-1.5 text-xs text-amber-200">
                    <span>Map &quot;{c.original_label}&quot; ({c.component_type}):</span>
                    <select
                      defaultValue=""
                      onChange={(e) => onSaveUnknownMapping(idx, c, e.target.value)}
                      className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-white"
                    >
                      <option value="" disabled>Select category...</option>
                      {c.component_type === "EARNING" ? (
                        <>
                          <option value="other_earnings">Other Earnings</option>
                          <option value="performance_bonus">Performance Bonus</option>
                          <option value="special_allowance">Special Allowance</option>
                          <option value="employer_perquisites">Non-Cash Perquisite</option>
                        </>
                      ) : (
                        <>
                          <option value="other_recoveries">Other Recoveries</option>
                          <option value="income_tax">Income Tax / TDS</option>
                          <option value="insurance_deduction">Insurance Deduction</option>
                          <option value="espp_deduction">ESPP Contribution</option>
                        </>
                      )}
                    </select>
                  </div>
                ))}

              {item.issues && item.issues.length > 0 && (
                <ul className="mt-2 space-y-1 text-xs text-amber-300">
                  {item.issues.map((iss, j) => (
                    <li key={j}>• [{iss.severity}] {iss.title}: {iss.description}</li>
                  ))}
                </ul>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function SalaryPayslipsTab({
  loading,
  filteredPayslips,
  payslipSearch,
  setPayslipSearch,
  payslipStatusFilter,
  setPayslipStatusFilter,
  selectedDetail,
  onOpenDetail,
  onReprocess,
  onDelete,
}: {
  loading: boolean;
  filteredPayslips: SavedSalaryRecord[];
  payslipSearch: string;
  setPayslipSearch: (v: string) => void;
  payslipStatusFilter: string;
  setPayslipStatusFilter: (v: string) => void;
  selectedDetail: { record: SavedSalaryRecord; components: SalaryComponentItem[] } | null;
  onOpenDetail: (rec: SavedSalaryRecord) => void;
  onReprocess: (id: number) => void;
  onDelete: (id: number) => void;
}) {
  const payslipsPag = usePagination(filteredPayslips, 25);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2.5 rounded-xl border border-slate-800 bg-slate-900/50 px-4 py-2.5">
        <input
          type="text"
          placeholder="Search period, employer, designation..."
          value={payslipSearch}
          onChange={(e) => setPayslipSearch(e.target.value)}
          className="w-64 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white placeholder:text-slate-500"
        />
        <select
          value={payslipStatusFilter}
          onChange={(e) => setPayslipStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
        >
          <option value="ALL">All Parse Statuses</option>
          <option value="PARSED_OK">PARSED_OK</option>
          <option value="PARSED_WITH_WARNINGS">PARSED_WITH_WARNINGS</option>
          <option value="REQUIRES_REVIEW">REQUIRES_REVIEW</option>
        </select>
        <button
          onClick={() =>
            downloadCsv("filtered_payslips.csv", filteredPayslips, [
              { header: "Period", value: (r) => r.pay_period },
              { header: "Employer", value: (r) => r.employer_name },
              { header: "Designation", value: (r) => r.designation || "" },
              { header: "Gross", value: (r) => r.total_earnings },
              { header: "Deductions", value: (r) => r.total_deductions },
              { header: "Net Pay", value: (r) => r.net_salary },
              { header: "Status", value: (r) => r.parse_status },
            ])
          }
          className="ml-auto inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
        >
          <Download className="h-3.5 w-3.5" /> Export Filtered CSV
        </button>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
          {loading ? (
            <div className="p-8 text-center text-sm text-slate-400">Loading payslips...</div>
          ) : filteredPayslips.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-400">
              No payslips match the current filters.
            </div>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase text-slate-400">
                <tr>
                  <th className="px-4 py-3">Period</th>
                  <th className="px-4 py-3">Employer</th>
                  <th className="px-4 py-3 text-right">Gross</th>
                  <th className="px-4 py-3 text-right">Deductions</th>
                  <th className="px-4 py-3 text-right">Net Pay</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {payslipsPag.pageItems.map((r) => (
                  <tr
                    key={r.id}
                    onClick={() => onOpenDetail(r)}
                    className="cursor-pointer hover:bg-slate-800/40"
                  >
                    <td className="px-4 py-3 font-medium text-white">{r.pay_period}</td>
                    <td className="px-4 py-3 text-slate-300">
                      <div>{r.employer_name}</div>
                      <div className="text-xs text-slate-500">{r.designation || r.format_id}</div>
                    </td>
                    <td className="px-4 py-3 text-right text-slate-200">{fmtINR(r.total_earnings)}</td>
                    <td className="px-4 py-3 text-right text-amber-300">{fmtINR(r.total_deductions)}</td>
                    <td className="px-4 py-3 text-right font-medium text-emerald-400">{fmtINR(r.net_salary)}</td>
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          onReprocess(r.id);
                        }}
                        title="Reprocess with latest parser"
                        className="mr-1 rounded p-1 text-slate-400 hover:bg-sky-500/20 hover:text-sky-300"
                      >
                        <RefreshCw className="h-4 w-4" />
                      </button>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          onDelete(r.id);
                        }}
                        title="Delete payslip"
                        className="rounded p-1 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <div className="px-4 pb-3">
            <TablePagination
              page={payslipsPag.page}
              pageSize={payslipsPag.pageSize}
              totalPages={payslipsPag.totalPages}
              totalItems={payslipsPag.totalItems}
              startIdx={payslipsPag.startIdx}
              endIdx={payslipsPag.endIdx}
              onPageChange={payslipsPag.setPage}
              onPageSizeChange={payslipsPag.setPageSize}
            />
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          {selectedDetail ? (
            <div className="space-y-4">
              <div>
                <h3 className="font-semibold text-white">
                  {selectedDetail.record.employer_name} — {selectedDetail.record.pay_period}
                </h3>
                <p className="text-xs text-slate-400">
                  Parser: {selectedDetail.record.parser_name} ({selectedDetail.record.parse_status})
                </p>
              </div>
              <div className="space-y-3 max-h-96 overflow-y-auto pr-1 text-xs">
                {(["EARNING", "DEDUCTION", "EMPLOYER_CONTRIBUTION", "STATUTORY_SUMMARY"] as const).map((ctype) => {
                  const rows = selectedDetail.components.filter((c) => c.component_type === ctype);
                  if (rows.length === 0) return null;
                  return (
                    <div key={ctype}>
                      <div className="font-semibold uppercase text-slate-400 mb-1">
                        {ctype === "STATUTORY_SUMMARY" ? "STOCK PERQS & RSU TAX" : ctype.replace("_", " ")}
                      </div>
                      <div className="space-y-1">
                        {rows.map((c, idx) => (
                          <div key={idx} className="flex justify-between text-slate-200">
                            <span>
                              {c.normalized_name}
                              {c.is_non_cash_perq && (
                                <span className="ml-1 text-[10px] text-amber-400">(Perq)</span>
                              )}
                            </span>
                            <span>{fmtINR(c.amount)}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          ) : (
            <div className="py-12 text-center text-xs text-slate-500">
              Select a payslip row to inspect component-level earnings, deductions, and PF details.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
