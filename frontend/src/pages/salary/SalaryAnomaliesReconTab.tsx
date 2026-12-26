import { Download } from "lucide-react";
import { CollapseToggleButton, TablePagination, usePagination } from "../../components/TablePagination";
import { downloadCsv } from "../../utils/csvExport";
import { StatusBadgeWithTooltip } from "./StatusBadgeWithTooltip";
import { fmtSalaryINR as fmtINR, SalaryInsightsPayload, SalaryReconPayload } from "./types";

export function SalaryAnomaliesTab({
  filteredAnomalies,
  anomSeverityFilter,
  setAnomSeverityFilter,
  anomStatusFilter,
  setAnomStatusFilter,
  anomalyNotes,
  setAnomalyNotes,
  openSections,
  toggleSection,
  onAnomalyStatus,
}: {
  filteredAnomalies: SalaryInsightsPayload["anomalies"];
  anomSeverityFilter: string;
  setAnomSeverityFilter: (v: string) => void;
  anomStatusFilter: string;
  setAnomStatusFilter: (v: string) => void;
  anomalyNotes: Record<string, string>;
  setAnomalyNotes: (fn: (prev: Record<string, string>) => Record<string, string>) => void;
  openSections: Record<string, boolean>;
  toggleSection: (key: string) => void;
  onAnomalyStatus: (
    a: SalaryInsightsPayload["anomalies"][number],
    status: "ACKNOWLEDGED" | "RESOLVED"
  ) => void;
}) {
  const anomPag = usePagination(filteredAnomalies, 25);

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-white">
          Detected Salary Anomalies &amp; Review Signals ({filteredAnomalies.length})
        </h3>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={anomSeverityFilter}
            onChange={(e) => setAnomSeverityFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
          >
            <option value="ALL">All Severities</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
          </select>
          <select
            value={anomStatusFilter}
            onChange={(e) => setAnomStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
          >
            <option value="ALL">All Statuses</option>
            <option value="OPEN">OPEN</option>
            <option value="ACKNOWLEDGED">ACKNOWLEDGED</option>
            <option value="RESOLVED">RESOLVED</option>
          </select>
          <button
            onClick={() =>
              downloadCsv("salary_anomalies.csv", filteredAnomalies, [
                { header: "Period", value: (a) => a.pay_period || "" },
                { header: "Employer", value: (a) => a.employer_name || "" },
                { header: "Severity", value: (a) => a.severity },
                { header: "Status", value: (a) => a.status },
                { header: "Title", value: (a) => a.title },
                { header: "Description", value: (a) => a.description },
                { header: "Notes", value: (a) => a.resolution_notes || "" },
              ])
            }
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
          >
            <Download className="h-3.5 w-3.5" /> Export CSV
          </button>
          <CollapseToggleButton expanded={openSections.anomList} onToggle={() => toggleSection("anomList")} />
        </div>
      </div>

      {openSections.anomList && (filteredAnomalies.length === 0 ? (
        <div className="py-8 text-center text-sm text-emerald-400">
          No salary anomalies match the current filters.
        </div>
      ) : (
        <div className="space-y-2">
          {anomPag.pageItems.map((a, idx) => (
            <div key={idx} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 flex flex-wrap items-start justify-between gap-4">
              <div className="space-y-1 flex-1 min-w-[240px]">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium text-white">{a.title}</span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                      a.status === "RESOLVED"
                        ? "bg-emerald-500/20 text-emerald-300"
                        : a.status === "ACKNOWLEDGED"
                        ? "bg-sky-500/20 text-sky-300"
                        : "bg-slate-800 text-slate-300"
                    }`}
                  >
                    {a.status}
                  </span>
                </div>
                <div className="text-xs text-slate-400">{a.description}</div>
                <input
                  type="text"
                  placeholder="Add resolution note..."
                  value={anomalyNotes[a.issue_key] ?? a.resolution_notes ?? ""}
                  onChange={(e) => setAnomalyNotes((prev) => ({ ...prev, [a.issue_key]: e.target.value }))}
                  className="mt-1.5 w-full max-w-md rounded border border-slate-800 bg-slate-900 px-2 py-1 text-xs text-slate-200 placeholder:text-slate-500"
                />
              </div>
              <div className="flex items-center gap-2">
                <span
                  className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium ${
                    a.severity === "HIGH"
                      ? "bg-rose-500/20 text-rose-300"
                      : a.severity === "MEDIUM"
                      ? "bg-amber-500/20 text-amber-300"
                      : "bg-sky-500/20 text-sky-300"
                  }`}
                >
                  {a.severity}
                </span>
                {a.status !== "ACKNOWLEDGED" && (
                  <button
                    onClick={() => onAnomalyStatus(a, "ACKNOWLEDGED")}
                    className="rounded border border-slate-700 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
                  >
                    Acknowledge
                  </button>
                )}
                {a.status !== "RESOLVED" && (
                  <button
                    onClick={() => onAnomalyStatus(a, "RESOLVED")}
                    className="rounded border border-emerald-700/60 bg-emerald-600/20 px-2 py-1 text-[11px] text-emerald-300 hover:bg-emerald-600/30"
                  >
                    Resolve
                  </button>
                )}
              </div>
            </div>
          ))}
          <TablePagination
            page={anomPag.page}
            pageSize={anomPag.pageSize}
            totalPages={anomPag.totalPages}
            totalItems={anomPag.totalItems}
            startIdx={anomPag.startIdx}
            endIdx={anomPag.endIdx}
            onPageChange={anomPag.setPage}
            onPageSizeChange={anomPag.setPageSize}
          />
        </div>
      ))}
    </div>
  );
}

export function SalaryReconciliationTab({
  recon,
  filteredReconItems,
  reconStatusFilter,
  setReconStatusFilter,
  openSections,
  toggleSection,
}: {
  recon: SalaryReconPayload;
  filteredReconItems: SalaryReconPayload["items"];
  reconStatusFilter: string;
  setReconStatusFilter: (v: string) => void;
  openSections: Record<string, boolean>;
  toggleSection: (key: string) => void;
}) {
  const reconPag = usePagination(filteredReconItems, 25);

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">Matched</div>
          <div className="mt-1 text-2xl font-semibold text-emerald-400">{recon.summary.matched}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">Timing Diff</div>
          <div className="mt-1 text-2xl font-semibold text-sky-400">{recon.summary.matched_with_timing_diff}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">Amount Mismatch</div>
          <div className="mt-1 text-2xl font-semibold text-amber-300">{recon.summary.amount_mismatch}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">Missing Bank Credit</div>
          <div className="mt-1 text-2xl font-semibold text-rose-400">{recon.summary.missing_bank_credit}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">Missing Payslip</div>
          <div className="mt-1 text-2xl font-semibold text-amber-300">{recon.summary.unmatched_salary_credits}</div>
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
          <span className="text-sm font-semibold text-white">
            Payslip Net Pay vs Bank Credits ({filteredReconItems.length} rows)
          </span>
          <div className="flex items-center gap-2">
            <select
              value={reconStatusFilter}
              onChange={(e) => setReconStatusFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
            >
              <option value="ALL">All Statuses</option>
              <option value="MATCHED">MATCHED</option>
              <option value="MATCHED_WITH_TIMING_DIFF">MATCHED_WITH_TIMING_DIFF</option>
              <option value="AMOUNT_MISMATCH">AMOUNT_MISMATCH</option>
              <option value="MISSING_BANK_CREDIT">MISSING_BANK_CREDIT</option>
            </select>
            <button
              onClick={() =>
                downloadCsv("salary_bank_reconciliation.csv", filteredReconItems, [
                  { header: "Period", value: (r) => r.pay_period },
                  { header: "Employer", value: (r) => r.employer_name },
                  { header: "Net Payslip", value: (r) => r.net_salary },
                  { header: "Bank Date", value: (r) => r.bank_date || "" },
                  { header: "Bank Name", value: (r) => r.bank_name || "" },
                  { header: "Bank Credit", value: (r) => r.bank_credit ?? "" },
                  { header: "Amount Diff", value: (r) => r.amount_diff ?? "" },
                  { header: "Status", value: (r) => r.status },
                ])
              }
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
            >
              <Download className="h-3.5 w-3.5" /> Export Recon CSV
            </button>
            <CollapseToggleButton expanded={openSections.reconTable} onToggle={() => toggleSection("reconTable")} />
          </div>
        </div>
        {openSections.reconTable && (
          <div className="p-4 pt-0">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Period</th>
                  <th className="px-4 py-2.5">Employer</th>
                  <th className="px-4 py-2.5 text-right">Net Payslip</th>
                  <th className="px-4 py-2.5">Bank Date</th>
                  <th className="px-4 py-2.5 text-right">Bank Credit</th>
                  <th className="px-4 py-2.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {reconPag.pageItems.map((row) => (
                  <tr key={row.salary_record_id}>
                    <td className="px-4 py-2.5 font-medium text-white">{row.pay_period}</td>
                    <td className="px-4 py-2.5 text-slate-300">{row.employer_name}</td>
                    <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(row.net_salary)}</td>
                    <td className="px-4 py-2.5 text-slate-300">
                      {row.bank_date ? `${row.bank_date} (${row.bank_name})` : "-"}
                    </td>
                    <td className="px-4 py-2.5 text-right text-emerald-400">
                      {row.bank_credit !== null ? fmtINR(row.bank_credit) : "-"}
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadgeWithTooltip
                        status={row.status}
                        colorClass={
                          row.status === "MATCHED"
                            ? "bg-emerald-500/20 text-emerald-300"
                            : row.status === "MATCHED_WITH_TIMING_DIFF"
                            ? "bg-sky-500/20 text-sky-300"
                            : row.status === "AMOUNT_MISMATCH"
                            ? "bg-amber-500/20 text-amber-300"
                            : "bg-rose-500/20 text-rose-300"
                        }
                        tooltip={
                          row.status === "MATCHED"
                            ? `Exact bank credit match (${row.bank_date}, diff ${fmtINR(row.amount_diff ?? 0)}).`
                            : row.status === "MATCHED_WITH_TIMING_DIFF"
                            ? `Amount matches (${fmtINR(row.bank_credit)}), credited ${row.timing_diff_days ?? 0} day(s) from month-end (${row.bank_date}).`
                            : row.status === "AMOUNT_MISMATCH"
                            ? `Employer credit found on ${row.bank_date} (${fmtINR(row.bank_credit)}), but differs from net payslip by ${fmtINR(row.amount_diff ?? 0)}.`
                            : `No matching bank credit found around month-end. Check if bank statement for this period is imported.`
                        }
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <TablePagination
              page={reconPag.page}
              pageSize={reconPag.pageSize}
              totalPages={reconPag.totalPages}
              totalItems={reconPag.totalItems}
              startIdx={reconPag.startIdx}
              endIdx={reconPag.endIdx}
              onPageChange={reconPag.setPage}
              onPageSizeChange={reconPag.setPageSize}
            />
          </div>
        )}
      </div>
    </div>
  );
}
