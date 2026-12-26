import { Building2, TrendingUp } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ChartTooltip } from "../../components/ChartTooltip";
import { CollapseToggleButton } from "../../components/TablePagination";
import { fmtSalaryINR as fmtINR, PIE_COLORS, SalaryAnalyticsPayload } from "./types";

export function SalaryGrowthTab({
  analytics,
  employerTrajectory,
  excludeSpikes,
  setExcludeSpikes,
  openSections,
  toggleSection,
}: {
  analytics: SalaryAnalyticsPayload;
  employerTrajectory: { empNames: string[]; data: Record<string, string | number>[] };
  excludeSpikes: boolean;
  setExcludeSpikes: (fn: (prev: boolean) => boolean) => void;
  openSections: Record<string, boolean>;
  toggleSection: (key: string) => void;
}) {
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">Employers Tracked</div>
          <div className="mt-1 text-2xl font-semibold text-white">{analytics.employer_progression.length}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">Monthly Gross CAGR</div>
          <div className="mt-1 text-2xl font-semibold text-emerald-400 flex items-center gap-1.5">
            <TrendingUp className="h-5 w-5" />
            {analytics.overall_cagr_pct !== null ? `${analytics.overall_cagr_pct}%` : "N/A (<12m span)"}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs text-slate-400">ESPP Payroll Contributions</div>
          <div className="mt-1 text-2xl font-semibold text-sky-400">
            {fmtINR(analytics.overview.total_espp_deduction)}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Avg &amp; Range Monthly Pay by Employer</h3>
            <CollapseToggleButton expanded={openSections.growthEmp} onToggle={() => toggleSection("growthEmp")} />
          </div>
          {openSections.growthEmp && (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={analytics.employer_progression}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
                  <XAxis dataKey="employer_name" stroke="#64748b" fontSize={12} />
                  <YAxis stroke="#64748b" fontSize={11} tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} />
                  <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} showPercent={false} showTotal={false} />} />
                  <Legend />
                  <Bar dataKey="avg_monthly_gross" name="Avg Gross/mo" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="avg_monthly_net" name="Avg Net/mo" fill="#34d399" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="min_monthly_gross" name="Min Gross/mo" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Cumulative Earned by Employer</h3>
            <CollapseToggleButton expanded={openSections.growthEmp} onToggle={() => toggleSection("growthEmp")} />
          </div>
          {openSections.growthEmp && (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={analytics.employer_progression}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
                  <XAxis dataKey="employer_name" stroke="#64748b" fontSize={12} />
                  <YAxis stroke="#64748b" fontSize={11} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
                  <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} showPercent={false} showTotal={false} />} />
                  <Legend />
                  <Bar dataKey="total_gross" name="Total Gross" fill="#818cf8" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="total_net" name="Total Net" fill="#34d399" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-white">Career Monthly Gross by Employer</h3>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setExcludeSpikes((v) => !v)}
              className={`rounded-lg px-3 py-1 text-xs font-medium transition ${
                excludeSpikes
                  ? "bg-sky-600 text-white"
                  : "border border-slate-700 text-slate-300 hover:bg-slate-800"
              }`}
            >
              {excludeSpikes ? "Base Gross (Spikes Hidden)" : "Hide Bonus / Arrears Spikes"}
            </button>
            <CollapseToggleButton expanded={openSections.growthChart} onToggle={() => toggleSection("growthChart")} />
          </div>
        </div>
        {openSections.growthChart && (
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={employerTrajectory.data}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
                <XAxis dataKey="pay_period" stroke="#64748b" fontSize={11} minTickGap={24} />
                <YAxis stroke="#64748b" fontSize={11} tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} />
                <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} showPercent={false} showTotal={false} />} />
                <Legend />
                {employerTrajectory.empNames.map((empName, i) => (
                  <Area
                    key={empName}
                    type="monotone"
                    dataKey={empName}
                    name={empName}
                    stroke={PIE_COLORS[i % PIE_COLORS.length]}
                    fill={PIE_COLORS[i % PIE_COLORS.length]}
                    fillOpacity={0.25}
                    strokeWidth={2}
                    connectNulls={false}
                  />
                ))}
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
        <h3 className="mb-4 text-sm font-semibold text-white">Take-Home % Trajectory</h3>
        <div className="h-56 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={analytics.monthly_series}>
              <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
              <XAxis dataKey="pay_period" stroke="#64748b" fontSize={11} minTickGap={24} />
              <YAxis stroke="#64748b" fontSize={12} domain={[0, 100]} tickFormatter={(v) => `${v}%`} />
              <Tooltip content={<ChartTooltip formatValue={(v) => `${v.toFixed(1)}%`} showPercent={false} showTotal={false} />} />
              <Line type="monotone" dataKey="take_home_pct" name="Take-Home %" stroke="#34d399" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
        {analytics.employer_progression.map((ep, idx) => {
          const accentColor = PIE_COLORS[idx % PIE_COLORS.length];
          const takeHomePct = ep.take_home_pct ?? (ep.total_gross > 0 ? Math.round((ep.total_net / ep.total_gross) * 1000) / 10 : 0);
          const taxPct = ep.effective_tax_pct ?? (ep.total_gross > 0 && ep.total_tds ? Math.round((ep.total_tds / ep.total_gross) * 1000) / 10 : 0);
          const otherDedPct = Math.max(0, Math.round((100 - takeHomePct - taxPct) * 10) / 10);
          return (
            <div
              key={ep.employer_id}
              className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden flex flex-col justify-between"
              style={{ borderTopColor: accentColor, borderTopWidth: "3px" }}
            >
              <div className="p-4 space-y-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2 font-semibold text-white text-base">
                      <Building2 className="h-4 w-4 shrink-0" style={{ color: accentColor }} />
                      <span>{ep.employer_name}</span>
                    </div>
                    <div className="mt-1 text-xs text-slate-400">
                      {ep.first_period} → {ep.last_period} ·{" "}
                      <span className="font-medium text-slate-200">{ep.months_count} months</span>
                    </div>
                  </div>
                  <div className="flex flex-col items-end gap-1">
                    <span className="rounded-full bg-emerald-500/15 border border-emerald-500/30 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
                      {takeHomePct.toFixed(1)}% Take-Home
                    </span>
                    {ep.cagr_pct !== undefined && ep.cagr_pct !== null && (
                      <span className="rounded-full bg-sky-500/15 border border-sky-500/30 px-2 py-0.5 text-[11px] font-medium text-sky-300">
                        {ep.cagr_pct >= 0 ? "+" : ""}{ep.cagr_pct}% CAGR
                      </span>
                    )}
                  </div>
                </div>

                {ep.designations.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 text-xs">
                    {ep.designations.map((d, di) => (
                      <div key={d} className="flex items-center gap-1.5">
                        <span className="rounded-md bg-slate-800/80 border border-slate-700/70 px-2 py-0.5 text-sky-300 font-medium">
                          {d}
                        </span>
                        {di < ep.designations.length - 1 && <span className="text-slate-500">→</span>}
                      </div>
                    ))}
                  </div>
                )}

                <div className="grid grid-cols-2 gap-3 rounded-lg bg-slate-950/50 border border-slate-800/80 p-3 text-xs">
                  <div>
                    <div className="text-slate-400">Avg Gross / mo</div>
                    <div className="mt-0.5 text-sm font-semibold text-white">{fmtINR(ep.avg_monthly_gross)}</div>
                  </div>
                  <div>
                    <div className="text-slate-400">Avg Net / mo</div>
                    <div className="mt-0.5 text-sm font-semibold text-emerald-400">{fmtINR(ep.avg_monthly_net)}</div>
                  </div>
                  <div>
                    <div className="text-slate-400">Total Gross Earned</div>
                    <div className="mt-0.5 font-semibold text-white">{fmtINR(ep.total_gross)}</div>
                  </div>
                  <div>
                    <div className="text-slate-400">Total Net Take-Home</div>
                    <div className="mt-0.5 font-semibold text-emerald-300">{fmtINR(ep.total_net)}</div>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div>
                    <div className="text-slate-400">Monthly Gross Range</div>
                    <div className="mt-0.5 font-medium text-slate-200">
                      {fmtINR(ep.min_monthly_gross)} – {fmtINR(ep.max_monthly_gross)}
                    </div>
                  </div>
                  {ep.first_monthly_gross !== undefined && ep.last_monthly_gross !== undefined && (
                    <div>
                      <div className="text-slate-400 flex items-center gap-1.5">
                        <span>Start → Latest</span>
                        {ep.tenure_growth_pct !== undefined && ep.tenure_growth_pct !== null && (
                          <span
                            className={`font-semibold ${
                              ep.tenure_growth_pct >= 0 ? "text-emerald-400" : "text-amber-400"
                            }`}
                          >
                            ({ep.tenure_growth_pct >= 0 ? "+" : ""}{ep.tenure_growth_pct}%)
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 font-medium text-slate-200">
                        {fmtINR(ep.first_monthly_gross)} → {fmtINR(ep.last_monthly_gross)}
                      </div>
                    </div>
                  )}
                </div>

                <div className="grid grid-cols-2 gap-2 border-t border-slate-800/80 pt-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">TDS ({taxPct.toFixed(1)}%)</span>
                    <span className="font-medium text-amber-300">{fmtINR(ep.total_tds ?? 0)}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">EPF + VPF</span>
                    <span className="font-medium text-sky-300">{fmtINR(ep.total_epf ?? 0)}</span>
                  </div>
                  {(ep.total_espp ?? 0) > 0 && (
                    <div className="flex items-center justify-between">
                      <span className="text-slate-400">ESPP</span>
                      <span className="font-medium text-indigo-300">{fmtINR(ep.total_espp ?? 0)}</span>
                    </div>
                  )}
                  {(ep.total_bonus ?? 0) > 0 && (
                    <div className="flex items-center justify-between">
                      <span className="text-slate-400">Bonuses</span>
                      <span className="font-medium text-emerald-300">{fmtINR(ep.total_bonus ?? 0)}</span>
                    </div>
                  )}
                </div>
              </div>

              <div className="px-4 pb-3 pt-1">
                <div className="flex h-2 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className="bg-emerald-400"
                    style={{ width: `${Math.min(100, takeHomePct)}%` }}
                    title={`Net Take-Home: ${takeHomePct.toFixed(1)}%`}
                  />
                  <div
                    className="bg-amber-400"
                    style={{ width: `${Math.min(100 - takeHomePct, taxPct)}%` }}
                    title={`Income Tax (TDS): ${taxPct.toFixed(1)}%`}
                  />
                  <div
                    className="bg-sky-400"
                    style={{ width: `${Math.max(0, otherDedPct)}%` }}
                    title={`EPF / ESPP / Other Deductions: ${otherDedPct.toFixed(1)}%`}
                  />
                </div>
                <div className="mt-1.5 flex items-center justify-between text-[10px] text-slate-400">
                  <span className="flex items-center gap-1">
                    <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-400" />
                    Net {takeHomePct.toFixed(1)}%
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="inline-block h-1.5 w-1.5 rounded-full bg-amber-400" />
                    Tax {taxPct.toFixed(1)}%
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="inline-block h-1.5 w-1.5 rounded-full bg-sky-400" />
                    EPF/ESPP/Other {otherDedPct.toFixed(1)}%
                  </span>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
