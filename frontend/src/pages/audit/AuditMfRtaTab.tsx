import ExportCsvButton from "../../components/ExportCsvButton";
import { ComparisonData, fmtINR, fmtNum, PaytmMfAudit } from "../../types";
import { downloadCsv } from "../../utils/csvExport";

export function AuditMfRtaTab({
  mfAuditBroker,
  paytmMfAudit,
  comparison,
  filteredGrowwCams,
}: {
  mfAuditBroker: "groww" | "paytm";
  paytmMfAudit?: PaytmMfAudit | null;
  comparison: ComparisonData | null;
  filteredGrowwCams: ComparisonData["holdings_comparison"];
}) {
  if (mfAuditBroker === "paytm" && paytmMfAudit) {
    return (
      <div className="space-y-5">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            <div className="text-xs uppercase text-slate-400">Paytm MF vs CAMS Summary</div>
            <div className="mt-2 flex flex-wrap gap-2 text-xs">
              <span className="rounded-md bg-emerald-500/15 px-2.5 py-1 text-emerald-300">
                Matched: {paytmMfAudit.summary.status_counts.MATCHED ?? 0}
              </span>
              <span className="rounded-md bg-amber-500/15 px-2.5 py-1 text-amber-300">
                Unit Diff: {paytmMfAudit.summary.status_counts.UNIT_MISMATCH ?? 0}
              </span>
            </div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            <div className="text-xs uppercase text-slate-400">Paytm MF Valuation</div>
            <div className="mt-2 text-lg font-semibold text-white">
              {fmtINR(paytmMfAudit.summary.paytm_total_value)}
            </div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            <div className="text-xs uppercase text-slate-400">Paytm Orders Confirmed in CAMS</div>
            <div className="mt-2 text-lg font-semibold text-sky-400">
              {paytmMfAudit.summary.paytm_confirmed_in_cams} / {paytmMfAudit.summary.paytm_orders_count}
            </div>
          </div>
        </div>
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
            <tr>
              <th className="pb-3 pr-3 font-medium">Status</th>
              <th className="pb-3 pr-3 font-medium">Folio</th>
              <th className="pb-3 pr-4 font-medium">Scheme</th>
              <th className="pb-3 text-right font-medium">Paytm Units</th>
              <th className="pb-3 text-right font-medium">CAMS Units</th>
              <th className="pb-3 text-right font-medium">Unit Diff</th>
              <th className="pb-3 text-right font-medium">Paytm Val</th>
              <th className="pb-3 text-right font-medium">CAMS Val</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {paytmMfAudit.items.map((row, idx) => (
              <tr key={`${row.folio_no}-${idx}`} className="hover:bg-slate-800/30">
                <td className="py-2.5 pr-3">
                  <span className="rounded-md bg-slate-800 px-2 py-0.5 text-xs text-slate-200">{row.status}</span>
                </td>
                <td className="py-2.5 pr-3 text-xs text-slate-300">{row.folio_no}</td>
                <td className="py-2.5 pr-4 text-white">{row.paytm_scheme || row.cams_scheme}</td>
                <td className="py-2.5 text-right text-slate-300">{fmtNum(row.paytm_units, 3)}</td>
                <td className="py-2.5 text-right text-slate-300">{fmtNum(row.cams_units, 3)}</td>
                <td className="py-2.5 text-right text-slate-400">{fmtNum(row.unit_diff, 3)}</td>
                <td className="py-2.5 text-right text-white">{fmtINR(row.paytm_value)}</td>
                <td className="py-2.5 text-right text-slate-300">{fmtINR(row.cams_value)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  if (mfAuditBroker === "groww" && comparison) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            <div className="text-xs uppercase text-slate-400">Holdings Match Summary</div>
            <div className="mt-2 flex flex-wrap gap-2 text-xs">
              <span className="rounded-md bg-emerald-500/15 px-2.5 py-1 text-emerald-300">
                Matched: {comparison.holdings_summary.status_counts.MATCHED ?? 0}
              </span>
              <span className="rounded-md bg-amber-500/15 px-2.5 py-1 text-amber-300">
                Unit Diff: {comparison.holdings_summary.status_counts.UNIT_MISMATCH ?? 0}
              </span>
              <span className="rounded-md bg-sky-500/15 px-2.5 py-1 text-sky-300">
                Only Groww: {comparison.holdings_summary.status_counts.ONLY_IN_GROWW ?? 0}
              </span>
            </div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            <div className="text-xs uppercase text-slate-400">MF Valuation Comparison</div>
            <div className="mt-2 space-y-1 text-xs">
              <div className="flex justify-between">
                <span className="text-slate-400">Groww ({comparison.holdings_summary.groww_count}):</span>
                <span className="text-white">{fmtINR(comparison.holdings_summary.groww_total_value)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">CAMS PDF ({comparison.holdings_summary.cams_pdf_count}):</span>
                <span className="text-white">{fmtINR(comparison.holdings_summary.cams_total_value)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Paytm ({comparison.holdings_summary.paytm_pdf_count}):</span>
                <span className="text-white">{fmtINR(comparison.holdings_summary.paytm_total_value)}</span>
              </div>
            </div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            <div className="text-xs uppercase text-slate-400">Transaction Overlap</div>
            <div className="mt-2 space-y-1 text-xs text-slate-300">
              <div className="flex justify-between">
                <span>Groww in CAMS PDF:</span>
                <span className="text-emerald-400">
                  {comparison.transactions_overlap.groww_confirmed_in_cams_pdf} /{" "}
                  {comparison.transactions_overlap.groww_mf_orders}
                </span>
              </div>
              <div className="flex justify-between">
                <span>Paytm in CAMS PDF:</span>
                <span className="text-emerald-400">
                  {comparison.transactions_overlap.paytm_confirmed_in_cams_pdf} /{" "}
                  {comparison.transactions_overlap.paytm_pdf_orders}
                </span>
              </div>
              <div className="flex justify-between">
                <span>CAMS XLS in CAMS PDF:</span>
                <span className="text-amber-300">
                  {comparison.transactions_overlap.cams_xls_duplicated_in_cams_pdf} /{" "}
                  {comparison.transactions_overlap.cams_xls_orders}
                </span>
              </div>
            </div>
          </div>
        </div>

        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white">
            Scheme-Level Comparison ({filteredGrowwCams.length} / {comparison.holdings_comparison.length})
          </h3>
          <ExportCsvButton
            count={filteredGrowwCams.length}
            onClick={() =>
              downloadCsv("groww_vs_cams_mf_audit", filteredGrowwCams, [
                { header: "Status", value: (r) => r.status },
                { header: "Folio", value: (r) => r.folio_no },
                { header: "Groww Scheme", value: (r) => r.groww_scheme ?? "" },
                { header: "CAMS Scheme", value: (r) => r.cams_scheme ?? "" },
                { header: "Groww Units", value: (r) => r.groww_units },
                { header: "CAMS Units", value: (r) => r.cams_units },
                { header: "Unit Diff", value: (r) => r.unit_diff },
                { header: "Groww Value", value: (r) => r.groww_value },
                { header: "CAMS Value", value: (r) => r.cams_value },
              ])
            }
          />
        </div>

        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
            <tr>
              <th className="pb-3 font-medium">Status</th>
              <th className="pb-3 font-medium">Folio</th>
              <th className="pb-3 font-medium">Scheme</th>
              <th className="pb-3 text-right font-medium">Groww Units</th>
              <th className="pb-3 text-right font-medium">CAMS Units</th>
              <th className="pb-3 text-right font-medium">Unit Diff</th>
              <th className="pb-3 text-right font-medium">Groww Value</th>
              <th className="pb-3 text-right font-medium">CAMS Value</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {filteredGrowwCams.map((row, idx) => (
              <tr key={idx} className="hover:bg-slate-800/30">
                <td className="py-2.5 pr-3">
                  <span
                    className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                      row.status === "MATCHED"
                        ? "bg-emerald-500/15 text-emerald-300"
                        : row.status === "UNIT_MISMATCH"
                        ? "bg-amber-500/15 text-amber-300"
                        : "bg-sky-500/15 text-sky-300"
                    }`}
                  >
                    {row.status}
                  </span>
                </td>
                <td className="py-2.5 pr-3 text-xs text-slate-300">{row.folio_no}</td>
                <td className="py-2.5 pr-4 text-white">{row.groww_scheme || row.cams_scheme}</td>
                <td className="py-2.5 text-right text-slate-300">{fmtNum(row.groww_units, 3)}</td>
                <td className="py-2.5 text-right text-slate-300">{fmtNum(row.cams_units, 3)}</td>
                <td className="py-2.5 text-right text-slate-400">{fmtNum(row.unit_diff, 3)}</td>
                <td className="py-2.5 text-right text-white">{fmtINR(row.groww_value)}</td>
                <td className="py-2.5 text-right text-slate-300">{fmtINR(row.cams_value)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  return null;
}
