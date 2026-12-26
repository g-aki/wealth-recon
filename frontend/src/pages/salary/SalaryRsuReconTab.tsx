import { Download } from "lucide-react";
import { CollapseToggleButton, TablePagination, usePagination } from "../../components/TablePagination";
import { downloadCsv } from "../../utils/csvExport";
import { StatusBadgeWithTooltip } from "./StatusBadgeWithTooltip";
import { fmtSalaryINR as fmtINR, SalaryRsuReconPayload } from "./types";

export function SalaryRsuReconTab({
  rsuRecon,
  filteredRsuReconItems,
  rsuReconStatusFilter,
  setRsuReconStatusFilter,
  openSections,
  toggleSection,
}: {
  rsuRecon: SalaryRsuReconPayload;
  filteredRsuReconItems: SalaryRsuReconPayload["items"];
  rsuReconStatusFilter: string;
  setRsuReconStatusFilter: (v: string) => void;
  openSections: Record<string, boolean>;
  toggleSection: (key: string) => void;
}) {
  const rsuReconPag = usePagination(filteredRsuReconItems, 25);

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">Payslip RSU Perquisite (INR)</div>
          <div className="mt-1 text-2xl font-semibold text-white">
            {fmtINR(rsuRecon.summary.total_payslip_rsu_inr)}
          </div>
          <div className="mt-1 text-xs text-amber-300">
            RSU Tax Withheld: {fmtINR(rsuRecon.summary.total_payslip_rsu_tax_inr)}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">Foreign Stocks RSU Lots (INR)</div>
          <div className="mt-1 text-2xl font-semibold text-sky-400">
            {fmtINR(rsuRecon.summary.total_us_lots_rsu_inr)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            USD Cost Basis: ${rsuRecon.summary.total_us_lots_rsu_usd.toLocaleString("en-US")}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">ESPP Taxable vs Foreign Lots</div>
          <div className="mt-1 text-2xl font-semibold text-indigo-300">
            {fmtINR(rsuRecon.summary.total_payslip_espp_taxable_inr)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            US ESPP Lots (INR): {fmtINR(rsuRecon.summary.total_us_lots_espp_inr)}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">Reconciliation Summary</div>
          <div className="mt-1 text-lg font-semibold text-emerald-400">
            {rsuRecon.summary.matched} Matched / {rsuRecon.summary.sell_to_cover_variance} Net-of-Tax
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Variance: {rsuRecon.summary.variance} | Payslip-Only: {rsuRecon.summary.payslip_only} | Lots-Only: {rsuRecon.summary.us_lots_only}
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
          <span className="text-sm font-semibold text-white">
            Financial Year RSU &amp; ESPP Reconciliation
          </span>
          <CollapseToggleButton expanded={openSections.rsuFyTable} onToggle={() => toggleSection("rsuFyTable")} />
        </div>
        {openSections.rsuFyTable && (
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-2.5">FY</th>
                <th className="px-4 py-2.5 text-right">Payslip RSU (INR)</th>
                <th className="px-4 py-2.5 text-right">Payslip RSU Tax</th>
                <th className="px-4 py-2.5 text-right">US Lots RSU (USD)</th>
                <th className="px-4 py-2.5 text-right">US Lots RSU (INR)</th>
                <th className="px-4 py-2.5 text-right">RSU Diff (INR)</th>
                <th className="px-4 py-2.5 text-right">ESPP Lots (INR)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {rsuRecon.fy_summary.map((row) => (
                <tr key={row.financial_year}>
                  <td className="px-4 py-2.5 font-medium text-white">{row.financial_year}</td>
                  <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(row.payslip_rsu_inr)}</td>
                  <td className="px-4 py-2.5 text-right text-amber-300">{fmtINR(row.payslip_rsu_tax_inr)}</td>
                  <td className="px-4 py-2.5 text-right text-slate-300">${row.us_lots_rsu_usd.toLocaleString("en-US")}</td>
                  <td className="px-4 py-2.5 text-right text-sky-300">{fmtINR(row.us_lots_rsu_inr)}</td>
                  <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(row.rsu_diff_inr)}</td>
                  <td className="px-4 py-2.5 text-right text-indigo-300">{fmtINR(row.us_lots_espp_inr)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
          <span className="text-sm font-semibold text-white">
            Monthly Vesting &amp; Purchase Reconciliation ({filteredRsuReconItems.length} rows)
          </span>
          <div className="flex items-center gap-2">
            <select
              value={rsuReconStatusFilter}
              onChange={(e) => setRsuReconStatusFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
            >
              <option value="ALL">All Statuses</option>
              <option value="MATCHED">MATCHED</option>
              <option value="SELL_TO_COVER_VARIANCE">SELL_TO_COVER_VARIANCE</option>
              <option value="VARIANCE">VARIANCE</option>
              <option value="PAYSLIP_ONLY">PAYSLIP_ONLY</option>
              <option value="US_LOTS_ONLY">US_LOTS_ONLY</option>
            </select>
            <button
              onClick={() =>
                downloadCsv("rsu_stock_reconciliation.csv", filteredRsuReconItems, [
                  { header: "Period", value: (r) => r.pay_period },
                  { header: "FY", value: (r) => r.financial_year },
                  { header: "Symbols", value: (r) => r.symbols },
                  { header: "Payslip RSU INR", value: (r) => r.payslip_rsu_inr },
                  { header: "Payslip RSU Tax INR", value: (r) => r.payslip_rsu_tax_inr },
                  { header: "US Lots RSU USD", value: (r) => r.us_lots_rsu_usd },
                  { header: "US Lots RSU INR", value: (r) => r.us_lots_rsu_inr },
                  { header: "Avg FX Rate", value: (r) => r.avg_fx_rate ?? "" },
                  { header: "Status", value: (r) => r.status },
                ])
              }
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
            >
              <Download className="h-3.5 w-3.5" /> Export RSU Recon CSV
            </button>
            <CollapseToggleButton expanded={openSections.rsuMonthlyTable} onToggle={() => toggleSection("rsuMonthlyTable")} />
          </div>
        </div>
        {openSections.rsuMonthlyTable && (
          <div className="p-4 pt-0">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
                <tr>
                  <th className="px-3 py-2.5">Period</th>
                  <th className="px-3 py-2.5">Symbol(s)</th>
                  <th className="px-3 py-2.5 text-right">Post-Tax RSU</th>
                  <th className="px-3 py-2.5 text-right">US RSU (INR)</th>
                  <th className="px-3 py-2.5 text-right">RSU Diff</th>
                  <th className="px-3 py-2.5 text-right">ESPP 6M Ded</th>
                  <th className="px-3 py-2.5 text-right">US ESPP (INR)</th>
                  <th className="px-3 py-2.5 text-right">FX</th>
                  <th className="px-3 py-2.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {rsuReconPag.pageItems.map((row) => (
                  <tr key={row.pay_period}>
                    <td className="px-3 py-2.5 font-medium text-white">{row.pay_period}</td>
                    <td className="px-3 py-2.5 text-slate-300">{row.symbols}</td>
                    <td className="px-3 py-2.5 text-right text-slate-200">{fmtINR(row.payslip_net_rsu_after_tax_inr)}</td>
                    <td className="px-3 py-2.5 text-right text-sky-300">{fmtINR(row.us_lots_rsu_inr)}</td>
                    <td className="px-3 py-2.5 text-right text-amber-300">{fmtINR(row.post_tax_rsu_diff_inr ?? 0)}</td>
                    <td className="px-3 py-2.5 text-right text-indigo-300">{fmtINR(row.payslip_espp_6m_deductions_inr ?? 0)}</td>
                    <td className="px-3 py-2.5 text-right text-sky-300">{fmtINR(row.us_lots_espp_inr)}</td>
                    <td className="px-3 py-2.5 text-right text-slate-400">{row.avg_fx_rate ?? "-"}</td>
                    <td className="px-3 py-2.5">
                      <StatusBadgeWithTooltip
                        status={row.status}
                        colorClass={
                          row.status === "MATCHED"
                            ? "bg-emerald-500/20 text-emerald-300"
                            : row.status === "SELL_TO_COVER_VARIANCE"
                            ? "bg-sky-500/20 text-sky-300"
                            : row.status === "VARIANCE"
                            ? "bg-amber-500/20 text-amber-300"
                            : "bg-slate-800 text-slate-300"
                        }
                        tooltip={
                          row.status === "SELL_TO_COVER_VARIANCE"
                            ? `Net shares in US broker match Post-Tax RSU (${fmtINR(row.payslip_net_rsu_after_tax_inr)} vs ${fmtINR(row.us_lots_rsu_inr)}, diff ${fmtINR(row.post_tax_rsu_diff_inr ?? 0)}). ${fmtINR(row.payslip_rsu_tax_inr)} was sold-to-cover tax.`
                            : row.status === "MATCHED"
                            ? `Payslip value matches US Stock lots (${fmtINR(row.us_lots_rsu_inr || row.us_lots_espp_inr)}) within FX/rounding tolerance.`
                            : row.status === "VARIANCE"
                            ? `Post-Tax RSU (${fmtINR(row.payslip_net_rsu_after_tax_inr)}) differs from US RSU lots (${fmtINR(row.us_lots_rsu_inr)}) by ${fmtINR(row.post_tax_rsu_diff_inr ?? 0)}. Check for sold/missing RSU lots or partial ESPP cycle.`
                            : row.status === "PAYSLIP_ONLY"
                            ? `Payslip reports ${fmtINR(row.payslip_rsu_inr)} RSU / ${fmtINR(row.payslip_espp_taxable_inr)} ESPP perq, but no matching lot is in Foreign Stocks for this month.`
                            : `Foreign Stocks has ${fmtINR(row.us_lots_rsu_inr || row.us_lots_espp_inr)} acquired in this month, but no RSU/ESPP Table 3 perquisite was printed on the payslip.`
                        }
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <TablePagination
              page={rsuReconPag.page}
              pageSize={rsuReconPag.pageSize}
              totalPages={rsuReconPag.totalPages}
              totalItems={rsuReconPag.totalItems}
              startIdx={rsuReconPag.startIdx}
              endIdx={rsuReconPag.endIdx}
              onPageChange={rsuReconPag.setPage}
              onPageSizeChange={rsuReconPag.setPageSize}
            />
          </div>
        )}
      </div>
    </div>
  );
}
