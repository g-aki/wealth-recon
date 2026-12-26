import { Download, RefreshCw } from "lucide-react";
import { downloadCsv } from "../../utils/csvExport";
import { StatusBadgeWithTooltip } from "./StatusBadgeWithTooltip";
import { fmtSalaryINR as fmtINR, SalaryInsightsPayload } from "./types";

export function SalaryTaxCompTab({
  insights,
  onBackfillEpf,
}: {
  insights: SalaryInsightsPayload;
  onBackfillEpf: () => void;
}) {
  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
        {insights.tax.disclaimer}
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
          <span className="text-sm font-semibold text-white">
            Financial Year Salary Tax &amp; Perquisites Summary
          </span>
          <button
            onClick={() =>
              downloadCsv("salary_tax_summary.csv", insights.tax.by_financial_year, [
                { header: "FY", value: (r) => r.financial_year },
                { header: "Months", value: (r) => r.months_count },
                { header: "Cash Gross", value: (r) => r.gross_earnings },
                { header: "Stock Perqs (RSU+ESPP)", value: (r) => r.non_cash_perquisites },
                { header: "Total TDS", value: (r) => r.tds_deducted },
                { header: "RSU Tax Adj", value: (r) => r.rsu_withholding_adjustment ?? 0 },
                { header: "Cash TDS", value: (r) => r.cash_tds_paid ?? r.tds_deducted },
                { header: "Effective Tax %", value: (r) => r.effective_tds_pct },
                { header: "Professional Tax", value: (r) => r.professional_tax },
                { header: "Employer PF", value: (r) => r.employer_contributions },
              ])
            }
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
          >
            <Download className="h-3.5 w-3.5" /> Export Tax CSV
          </button>
        </div>
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-2.5">FY</th>
              <th className="px-4 py-2.5 text-right">Cash Gross</th>
              <th className="px-4 py-2.5 text-right">Stock Perqs</th>
              <th className="px-4 py-2.5 text-right">Total TDS</th>
              <th className="px-4 py-2.5 text-right">RSU Tax Adj</th>
              <th className="px-4 py-2.5 text-right">Cash TDS</th>
              <th className="px-4 py-2.5 text-right">Eff. Tax %</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {insights.tax.by_financial_year.map((row) => (
              <tr key={row.financial_year}>
                <td className="px-4 py-2.5 font-medium text-white">{row.financial_year}</td>
                <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(row.gross_earnings)}</td>
                <td className="px-4 py-2.5 text-right text-sky-300">{fmtINR(row.non_cash_perquisites)}</td>
                <td className="px-4 py-2.5 text-right text-amber-300">{fmtINR(row.tds_deducted)}</td>
                <td className="px-4 py-2.5 text-right text-emerald-400">{fmtINR(row.rsu_withholding_adjustment ?? 0)}</td>
                <td className="px-4 py-2.5 text-right text-amber-300">{fmtINR(row.cash_tds_paid ?? row.tds_deducted)}</td>
                <td className="px-4 py-2.5 text-right text-slate-300">{row.effective_tds_pct}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
          <div>
            <div className="text-sm font-semibold text-white">Total Compensation (Cash + Employer PF + RSU)</div>
            <div className="text-xs text-slate-400 mt-0.5">{insights.total_compensation.rules_note}</div>
          </div>
          <button
            onClick={() =>
              downloadCsv("total_compensation.csv", insights.total_compensation.by_financial_year, [
                { header: "FY", value: (r) => r.financial_year },
                { header: "Cash Salary", value: (r) => r.fixed_and_other_cash },
                { header: "Cash Bonus", value: (r) => r.cash_bonus },
                { header: "Employer PF", value: (r) => r.employer_contributions },
                { header: "RSU Vested INR", value: (r) => r.rsu_vested_cost_basis_inr },
                { header: "ESPP Contrib", value: (r) => r.espp_payroll_deductions },
                { header: "Total Comp INR", value: (r) => r.total_compensation_inr },
              ])
            }
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
          >
            <Download className="h-3.5 w-3.5" /> Export Total Comp CSV
          </button>
        </div>
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-2.5">FY</th>
              <th className="px-4 py-2.5 text-right">Cash Salary</th>
              <th className="px-4 py-2.5 text-right">Cash Bonus</th>
              <th className="px-4 py-2.5 text-right">Employer PF</th>
              <th className="px-4 py-2.5 text-right">RSU Perq (INR)</th>
              <th className="px-4 py-2.5 text-right">ESPP Disc. Perq</th>
              <th className="px-4 py-2.5 text-right">ESPP Contrib.</th>
              <th className="px-4 py-2.5 text-right">Total Comp</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {insights.total_compensation.by_financial_year.map((row) => (
              <tr key={row.financial_year}>
                <td className="px-4 py-2.5 font-medium text-white">{row.financial_year}</td>
                <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(row.fixed_and_other_cash)}</td>
                <td className="px-4 py-2.5 text-right text-sky-300">{fmtINR(row.cash_bonus)}</td>
                <td className="px-4 py-2.5 text-right text-slate-300">{fmtINR(row.employer_contributions)}</td>
                <td className="px-4 py-2.5 text-right text-indigo-300">{fmtINR(row.rsu_vested_cost_basis_inr)}</td>
                <td className="px-4 py-2.5 text-right text-sky-300">{fmtINR(row.espp_perquisite_value ?? 0)}</td>
                <td className="px-4 py-2.5 text-right text-slate-400">{fmtINR(row.espp_payroll_deductions)}</td>
                <td className="px-4 py-2.5 text-right font-semibold text-emerald-400">{fmtINR(row.total_compensation_inr)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {insights.epf_cross_verification && insights.epf_cross_verification.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
            <div>
              <div className="text-sm font-semibold text-white">EPF Cross-Verification (Payslips vs EPF Passbook)</div>
              <div className="text-xs text-slate-400 mt-0.5">
                Compares payslip-reported Employee &amp; Employer PF against EPF passbook deposits.
              </div>
            </div>
            <button
              onClick={onBackfillEpf}
              className="inline-flex items-center gap-1.5 rounded-lg border border-sky-600/50 bg-sky-600/15 px-3 py-1.5 text-xs font-medium text-sky-300 hover:bg-sky-600/25"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Backfill Missing Employer PF (FY23-24+)
            </button>
          </div>
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-2.5">FY</th>
                <th className="px-4 py-2.5 text-right">Payslip EE PF</th>
                <th className="px-4 py-2.5 text-right">Passbook EE PF</th>
                <th className="px-4 py-2.5 text-right">Payslip ER PF</th>
                <th className="px-4 py-2.5 text-right">Passbook ER PF</th>
                <th className="px-4 py-2.5">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {insights.epf_cross_verification.map((row) => (
                <tr key={row.financial_year}>
                  <td className="px-4 py-2.5 font-medium text-white">{row.financial_year}</td>
                  <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(row.payslip_ee_epf)}</td>
                  <td className="px-4 py-2.5 text-right text-sky-300">{fmtINR(row.passbook_ee_epf)}</td>
                  <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(row.payslip_er_epf)}</td>
                  <td className="px-4 py-2.5 text-right text-sky-300">{fmtINR(row.passbook_er_epf)}</td>
                  <td className="px-4 py-2.5">
                    <StatusBadgeWithTooltip
                      status={row.status}
                      colorClass={
                        row.status === "MATCHED"
                          ? "bg-emerald-500/20 text-emerald-300"
                          : row.status === "EE_MATCHED_ER_NOT_ON_PAYSLIP"
                          ? "bg-sky-500/20 text-sky-300"
                          : "bg-amber-500/20 text-amber-300"
                      }
                      tooltip={
                        row.status === "MATCHED"
                          ? `Employee PF (diff ${fmtINR(row.ee_diff)}) and Employer PF (diff ${fmtINR(row.er_diff)}) match EPF passbook.`
                          : row.status === "EE_MATCHED_ER_NOT_ON_PAYSLIP"
                          ? `Employee PF matches passbook (diff ${fmtINR(row.ee_diff)}). Employer PF (${fmtINR(row.passbook_er_epf)}) is in EPF passbook but not printed on payslip.`
                          : row.status === "VARIANCE"
                          ? `Mismatch vs EPF passbook: EE diff ${fmtINR(row.ee_diff)}, ER diff ${fmtINR(row.er_diff)}. Often due to missing monthly payslips or unimported passbook months.`
                          : row.status === "EPF_PASSBOOK_ONLY"
                          ? `EPF passbook has ${fmtINR(row.passbook_ee_epf)} EE + ${fmtINR(row.passbook_er_epf)} ER, but no payslips are uploaded for this FY.`
                          : "No EPF passbook entries found for this FY."
                      }
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
