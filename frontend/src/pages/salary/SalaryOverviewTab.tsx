import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ChartTooltip } from "../../components/ChartTooltip";
import { CollapseToggleButton } from "../../components/TablePagination";
import { StatusBadgeWithTooltip } from "./StatusBadgeWithTooltip";
import {
  fmtSalaryINR as fmtINR,
  PIE_COLORS,
  SalaryAnalyticsPayload,
  SavedSalaryRecord,
} from "./types";

interface OverviewExtras {
  peakGross: SalaryAnalyticsPayload["monthly_series"][number];
  peakNet: SalaryAnalyticsPayload["monthly_series"][number];
  fixedCash: number;
  fixedPct: number;
  varPct: number;
  wealthBuilt: number;
}

export function SalaryOverviewTab({
  analytics,
  monthlyChartData,
  overviewExtras,
  records,
  excludeSpikes,
  setExcludeSpikes,
  yearViewMode,
  setYearViewMode,
  openSections,
  toggleSection,
  onGoToUpload,
  onInspectPayslip,
}: {
  analytics: SalaryAnalyticsPayload | null;
  monthlyChartData: SalaryAnalyticsPayload["monthly_series"];
  overviewExtras: OverviewExtras | null;
  records: SavedSalaryRecord[];
  excludeSpikes: boolean;
  setExcludeSpikes: (fn: (prev: boolean) => boolean) => void;
  yearViewMode: "fy" | "cy";
  setYearViewMode: (m: "fy" | "cy") => void;
  openSections: Record<string, boolean>;
  toggleSection: (key: string) => void;
  onGoToUpload: () => void;
  onInspectPayslip: (rec: SavedSalaryRecord) => void;
}) {
  const ov = analytics?.overview;
  if (!ov || ov.records_count === 0) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
        No payslips match the current filters.{" "}
        <button onClick={onGoToUpload} className="text-sky-400 underline">
          Upload &amp; Review
        </button>{" "}
        or reset filters.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">Latest Month ({ov.latest_period})</div>
          <div className="mt-1 text-2xl font-semibold text-white">{fmtINR(ov.latest_gross)}</div>
          <div className="mt-1 text-xs text-emerald-400">Net: {fmtINR(ov.latest_net)}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">Actual Total Gross ({ov.months_covered} mo)</div>
          <div className="mt-1 text-2xl font-semibold text-white">{fmtINR(ov.total_earnings)}</div>
          <div className="mt-1 text-xs text-slate-400">Net Take-Home: {fmtINR(ov.total_net)}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">Total Income Tax (TDS)</div>
          <div className="mt-1 text-2xl font-semibold text-amber-300">{fmtINR(ov.total_tds)}</div>
          <div className="mt-1 text-xs text-slate-400">
            Eff. TDS: {ov.effective_tds_pct}% | EE EPF+VPF: {fmtINR(ov.total_employee_epf + ov.total_vpf)}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">Take-Home Rate</div>
          <div className="mt-1 text-2xl font-semibold text-emerald-400">{ov.take_home_pct}%</div>
          <div className="mt-1 text-xs text-slate-400">
            Annualized Est. Gross: {fmtINR(ov.annualized_estimate_gross)}
          </div>
        </div>
      </div>

      {overviewExtras && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="text-xs text-slate-400">Fixed vs Variable / Bonus</div>
            <div className="mt-1 text-lg font-semibold text-white">
              {overviewExtras.fixedPct}% Fixed / {overviewExtras.varPct}% Var
            </div>
            <div className="mt-1 text-xs text-slate-400">
              Bonus: {fmtINR(ov.total_bonus)} | Arrears: {fmtINR(ov.total_arrears)}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="text-xs text-slate-400">Wealth Built via Payroll</div>
            <div className="mt-1 text-lg font-semibold text-sky-400">
              {fmtINR(overviewExtras.wealthBuilt)}
            </div>
            <div className="mt-1 text-xs text-slate-400">
              Net + EPF/VPF + ESPP ({fmtINR(ov.total_espp_deduction)})
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="text-xs text-slate-400">Peak Gross Month</div>
            <div className="mt-1 text-lg font-semibold text-white">
              {fmtINR(overviewExtras.peakGross.gross)}
            </div>
            <div className="mt-1 text-xs text-slate-400">
              {overviewExtras.peakGross.pay_period} ({overviewExtras.peakGross.employer_name})
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="text-xs text-slate-400">Peak Net Take-Home Month</div>
            <div className="mt-1 text-lg font-semibold text-emerald-400">
              {fmtINR(overviewExtras.peakNet.net)}
            </div>
            <div className="mt-1 text-xs text-slate-400">
              {overviewExtras.peakNet.pay_period} ({overviewExtras.peakNet.employer_name})
            </div>
          </div>
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white">
            Annual Compensation &amp; Tax Trajectory (By Financial Year)
          </h3>
          <CollapseToggleButton expanded={openSections.ovAnnual} onToggle={() => toggleSection("ovAnnual")} />
        </div>
        {openSections.ovAnnual && (
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={[...(analytics?.fy_summary || [])].reverse()}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
                <XAxis dataKey="financial_year" stroke="#64748b" fontSize={12} />
                <YAxis stroke="#64748b" fontSize={12} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
                <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} showPercent={false} showTotal={false} />} />
                <Legend />
                <Bar dataKey="total_gross" name="Gross Earnings" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="total_net" name="Net Take-Home" fill="#34d399" radius={[4, 4, 0, 0]} />
                <Bar dataKey="total_tds" name="TDS" fill="#fbbf24" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-white">Monthly Salary Trajectory</h3>
            <span className="text-[11px] text-slate-400">Click any point to inspect that month&apos;s payslip</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setExcludeSpikes((v) => !v)}
              className={`rounded-lg px-3 py-1 text-xs font-medium transition ${
                excludeSpikes
                  ? "bg-sky-600 text-white"
                  : "border border-slate-700 text-slate-300 hover:bg-slate-800"
              }`}
            >
              {excludeSpikes ? "Showing Base Gross (Spikes Excluded)" : "Hide Bonus / Arrears Spikes"}
            </button>
            <CollapseToggleButton expanded={openSections.ovMonthly} onToggle={() => toggleSection("ovMonthly")} />
          </div>
        </div>
        {openSections.ovMonthly && (
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart
                data={monthlyChartData}
                onClick={(state) => {
                  const rid = (state as { activePayload?: { payload?: { record_id?: number } }[] })
                    ?.activePayload?.[0]?.payload?.record_id;
                  if (rid) {
                    const match = records.find((r) => r.id === rid);
                    if (match) onInspectPayslip(match);
                  }
                }}
              >
                <defs>
                  <linearGradient id="grossGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#38bdf8" stopOpacity={0.02} />
                  </linearGradient>
                  <linearGradient id="netGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#34d399" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#34d399" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
                <XAxis dataKey="pay_period" stroke="#64748b" fontSize={11} minTickGap={24} />
                <YAxis stroke="#64748b" fontSize={12} tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} />
                <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} showPercent={false} showTotal={false} />} />
                <Legend />
                <Area type="monotone" dataKey="gross" name="Gross Earnings" stroke="#38bdf8" fill="url(#grossGrad)" strokeWidth={2} />
                <Area type="monotone" dataKey="net" name="Net Take-Home" stroke="#34d399" fill="url(#netGrad)" strokeWidth={2} />
                <Line type="monotone" dataKey="tds" name="TDS" stroke="#fbbf24" dot={false} strokeWidth={1.5} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
          <span className="text-sm font-semibold text-white">
            {yearViewMode === "fy" ? "Financial Year" : "Calendar Year"} Summary (Actual Recorded Payslips)
          </span>
          <div className="flex items-center gap-1.5">
            <button
              onClick={() => setYearViewMode("fy")}
              className={`rounded px-2.5 py-1 text-xs font-medium ${yearViewMode === "fy" ? "bg-sky-600 text-white" : "border border-slate-700 text-slate-300"}`}
            >
              Financial Year
            </button>
            <button
              onClick={() => setYearViewMode("cy")}
              className={`rounded px-2.5 py-1 text-xs font-medium ${yearViewMode === "cy" ? "bg-sky-600 text-white" : "border border-slate-700 text-slate-300"}`}
            >
              Calendar Year
            </button>
            <CollapseToggleButton expanded={openSections.ovYearTable} onToggle={() => toggleSection("ovYearTable")} />
          </div>
        </div>
        {openSections.ovYearTable && (yearViewMode === "fy" ? (
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Financial Year</th>
                <th className="px-4 py-2.5">Months</th>
                <th className="px-4 py-2.5 text-right">Gross</th>
                <th className="px-4 py-2.5 text-right">TDS</th>
                <th className="px-4 py-2.5 text-right">EPF + VPF</th>
                <th className="px-4 py-2.5 text-right">Net Pay</th>
                <th className="px-4 py-2.5 text-right">TDS %</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {(analytics?.fy_summary || []).map((f) => (
                <tr key={f.financial_year}>
                  <td className="px-4 py-2.5 font-medium text-white">
                    {f.financial_year}
                    {f.is_partial_year && (
                      <span className="ml-2">
                        <StatusBadgeWithTooltip
                          status={`Partial (${f.months_count}m)`}
                          colorClass="bg-amber-500/20 text-amber-300"
                          tooltip={
                            f.missing_months && f.missing_months.length > 0
                              ? `Missing payslip(s): ${f.missing_months.join(", ")}`
                              : `${f.months_count} of 12 months recorded.`
                          }
                        />
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-slate-300">{f.months_count}</td>
                  <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(f.total_gross)}</td>
                  <td className="px-4 py-2.5 text-right text-amber-300">{fmtINR(f.total_tds)}</td>
                  <td className="px-4 py-2.5 text-right text-sky-300">{fmtINR(f.total_epf)}</td>
                  <td className="px-4 py-2.5 text-right font-medium text-emerald-400">{fmtINR(f.total_net)}</td>
                  <td className="px-4 py-2.5 text-right text-slate-300">{f.effective_tds_pct}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Calendar Year</th>
                <th className="px-4 py-2.5">Months</th>
                <th className="px-4 py-2.5 text-right">Gross</th>
                <th className="px-4 py-2.5 text-right">TDS</th>
                <th className="px-4 py-2.5 text-right">Net Pay</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {(analytics?.calendar_year_summary || []).map((c) => (
                <tr key={c.year}>
                  <td className="px-4 py-2.5 font-medium text-white">
                    {c.year}
                    {c.is_partial_year && (
                      <span className="ml-2">
                        <StatusBadgeWithTooltip
                          status={`Partial (${c.months_count}m)`}
                          colorClass="bg-amber-500/20 text-amber-300"
                          tooltip={
                            c.missing_months && c.missing_months.length > 0
                              ? `Missing payslip(s): ${c.missing_months.join(", ")}`
                              : `${c.months_count} of 12 months recorded.`
                          }
                        />
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-slate-300">{c.months_count}</td>
                  <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(c.total_gross)}</td>
                  <td className="px-4 py-2.5 text-right text-amber-300">{fmtINR(c.total_tds)}</td>
                  <td className="px-4 py-2.5 text-right font-medium text-emerald-400">{fmtINR(c.total_net)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ))}
      </div>
    </div>
  );
}

export function SalaryEarningsTab({ analytics }: { analytics: SalaryAnalyticsPayload }) {
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h3 className="mb-2 text-sm font-semibold text-white">Earnings Mix</h3>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={analytics.component_breakdown.earnings.slice(0, 7)}
                  dataKey="total_amount"
                  nameKey="name"
                  innerRadius={55}
                  outerRadius={88}
                  paddingAngle={2}
                >
                  {analytics.component_breakdown.earnings.slice(0, 7).map((_, i) => (
                    <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} showTotal={false} />} />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h3 className="mb-2 text-sm font-semibold text-white">Deductions Mix</h3>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={analytics.component_breakdown.deductions.slice(0, 7)}
                  dataKey="total_amount"
                  nameKey="name"
                  innerRadius={55}
                  outerRadius={88}
                  paddingAngle={2}
                >
                  {analytics.component_breakdown.deductions.slice(0, 7).map((_, i) => (
                    <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} showTotal={false} />} />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h3 className="mb-4 text-sm font-semibold text-white">Monthly Earnings Composition</h3>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={analytics.monthly_series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
                <XAxis dataKey="pay_period" stroke="#64748b" fontSize={11} minTickGap={24} />
                <YAxis stroke="#64748b" fontSize={11} tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} />
                <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} />} />
                <Legend />
                <Area type="monotone" dataKey="basic" stackId="1" name="Basic" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.6} />
                <Area type="monotone" dataKey="hra" stackId="1" name="HRA" stroke="#818cf8" fill="#818cf8" fillOpacity={0.6} />
                <Area type="monotone" dataKey="special_allowance" stackId="1" name="Special Allow." stroke="#34d399" fill="#34d399" fillOpacity={0.6} />
                <Area type="monotone" dataKey="bonus" stackId="1" name="Bonus" stroke="#fbbf24" fill="#fbbf24" fillOpacity={0.7} />
                <Area type="monotone" dataKey="other_earnings" stackId="1" name="Other / Arrears" stroke="#94a3b8" fill="#94a3b8" fillOpacity={0.5} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h3 className="mb-4 text-sm font-semibold text-white">Monthly Deductions Trend</h3>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={analytics.monthly_series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
                <XAxis dataKey="pay_period" stroke="#64748b" fontSize={11} minTickGap={24} />
                <YAxis stroke="#64748b" fontSize={11} tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} />
                <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} />} />
                <Legend />
                <Area type="monotone" dataKey="tds" stackId="1" name="TDS" stroke="#fbbf24" fill="#fbbf24" fillOpacity={0.65} />
                <Area type="monotone" dataKey="epf" stackId="1" name="EPF + VPF" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.6} />
                <Area type="monotone" dataKey="espp" stackId="1" name="ESPP" stroke="#818cf8" fill="#818cf8" fillOpacity={0.6} />
                <Area type="monotone" dataKey="other_deductions" stackId="1" name="Other" stroke="#f472b6" fill="#f472b6" fillOpacity={0.5} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h3 className="mb-3 text-sm font-semibold text-white">Earnings Breakdown</h3>
          <div className="space-y-2 text-sm">
            {analytics.component_breakdown.earnings.map((e) => (
              <div key={e.category} className="flex items-center justify-between">
                <span className="text-slate-300">{e.name}</span>
                <span className="text-white font-medium">
                  {fmtINR(e.total_amount)} <span className="text-xs text-slate-400">({e.share_pct}%)</span>
                </span>
              </div>
            ))}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h3 className="mb-3 text-sm font-semibold text-white">Deductions Breakdown</h3>
          <div className="space-y-2 text-sm">
            {analytics.component_breakdown.deductions.map((d) => (
              <div key={d.category} className="flex items-center justify-between">
                <span className="text-slate-300">{d.name}</span>
                <span className="text-amber-300 font-medium">
                  {fmtINR(d.total_amount)} <span className="text-xs text-slate-400">({d.share_pct}%)</span>
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
