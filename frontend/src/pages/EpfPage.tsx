import { useMemo, useState } from "react";
import { AlertTriangle, ArrowRight, Building2, CheckCircle2, Landmark, Search, Upload } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  CHART_AXIS_STROKE,
  CHART_CURSOR_FILL,
  CHART_GRID_STROKE,
  ChartTooltip,
} from "../components/ChartTooltip";
import EpfEligibilityPanel from "../components/EpfEligibilityPanel";
import ExportCsvButton from "../components/ExportCsvButton";
import MultiSelectDropdown from "../components/MultiSelectDropdown";
import { CollapseToggleButton, TablePagination, usePagination } from "../components/TablePagination";
import { EpfSummaryData, fmtINR } from "../types";
import { downloadCsv } from "../utils/csvExport";

interface EpfPageProps {
  data: EpfSummaryData | null;
  userId?: number;
  onOpenUpload: () => void;
}

export default function EpfPage({ data, userId = 1, onOpenUpload }: EpfPageProps) {
  const [epfTab, setEpfTab] = useState<"overview" | "eligibility" | "audit" | "ledger" | "interest">("overview");
  const [ledgerExpanded, setLedgerExpanded] = useState(true);
  const [chartView, setChartView] = useState<"fy" | "company" | "overall">("fy");
  const [chartCompanyFilter, setChartCompanyFilter] = useState<string[]>([]);
  const [search, setSearch] = useState("");
  const [companyFilter, setCompanyFilter] = useState<string[]>([]);
  const [fyFilter, setFyFilter] = useState<string[]>([]);
  const [typeFilter, setTypeFilter] = useState<string[]>([]);

  const companyOptions = useMemo(() => {
    const vals = Array.from(new Set((data?.entries ?? []).map((e) => e.company_name))).sort();
    return vals.map((v) => ({ value: v, label: v }));
  }, [data]);

  const { chartByFy, chartByCompany, chartOverall } = useMemo(() => {
    const entries = (data?.entries ?? []).filter(
      (e) => chartCompanyFilter.length === 0 || chartCompanyFilter.includes(e.company_name),
    );
    const fyMap = new Map<string, { financial_year: string; ee_contrib: number; er_contrib: number; interest: number }>();
    const compMap = new Map<string, { company_name: string; ee_contrib: number; er_contrib: number; interest: number }>();
    let ee = 0;
    let er = 0;
    let interest = 0;
    let eps = 0;

    for (const e of entries) {
      const fy = e.financial_year || "Unknown";
      let fyRow = fyMap.get(fy);
      if (!fyRow) {
        fyRow = { financial_year: fy, ee_contrib: 0, er_contrib: 0, interest: 0 };
        fyMap.set(fy, fyRow);
      }

      let compRow = compMap.get(e.company_name);
      if (!compRow) {
        compRow = { company_name: e.company_name, ee_contrib: 0, er_contrib: 0, interest: 0 };
        compMap.set(e.company_name, compRow);
      }

      if (e.tx_type === "CONTRIBUTION") {
        fyRow.ee_contrib += e.ee_deposit;
        fyRow.er_contrib += e.er_deposit;
        compRow.ee_contrib += e.ee_deposit;
        compRow.er_contrib += e.er_deposit;
        ee += e.ee_deposit;
        er += e.er_deposit;
      } else if (e.tx_type === "INTEREST") {
        const amt = e.ee_deposit + e.er_deposit;
        fyRow.interest += amt;
        compRow.interest += amt;
        interest += amt;
      }
      eps += e.eps_contribution;
    }

    return {
      chartByFy: Array.from(fyMap.values()).sort((a, b) => a.financial_year.localeCompare(b.financial_year)),
      chartByCompany: Array.from(compMap.values()),
      chartOverall: { ee, er, interest, eps },
    };
  }, [data, chartCompanyFilter]);

  const fyOptions = useMemo(() => {
    const vals = Array.from(new Set((data?.entries ?? []).map((e) => e.financial_year))).sort();
    return vals.map((v) => ({ value: v, label: v }));
  }, [data]);

  const filteredEntries = useMemo(() => {
    const items = data?.entries ?? [];
    const q = search.trim().toLowerCase();
    return items.filter((e) => {
      if (companyFilter.length > 0 && !companyFilter.includes(e.company_name)) return false;
      if (fyFilter.length > 0 && !fyFilter.includes(e.financial_year)) return false;
      if (typeFilter.length > 0 && !typeFilter.includes(e.tx_type)) return false;
      if (
        q &&
        !`${e.company_name} ${e.member_id} ${e.financial_year} ${e.particulars} ${e.wage_month} ${e.tx_type}`
          .toLowerCase()
          .includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [data, companyFilter, fyFilter, typeFilter, search]);

  const ledgerPager = usePagination(filteredEntries, 25);

  if (!data || !data.has_epf) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-10 text-center">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-sky-500/15 text-sky-400">
          <Landmark className="h-6 w-6" />
        </div>
        <h2 className="mt-4 text-lg font-semibold text-white">No EPF Passbooks Uploaded Yet</h2>
        <p className="mx-auto mt-2 max-w-lg text-sm text-slate-400">
          Upload EPFO Passbook PDFs or Excel/CSV statements across multiple financial years and employers to
          generate a consolidated EPF statement tracking contributions, interest, transfers, and withdrawals.
        </p>
        <button
          onClick={onOpenUpload}
          className="mt-5 inline-flex items-center gap-2 rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500"
        >
          <Upload className="h-4 w-4" />
          Upload EPF Statements
        </button>
      </div>
    );
  }

  const s = data.summary;

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase tracking-wider text-slate-400">Net EPF Balance (EE + ER)</div>
          <div className="mt-2 text-2xl font-bold text-emerald-400">{fmtINR(s.net_epf_balance)}</div>
          <div className="mt-1 text-xs text-slate-400">
            Across {s.companies_count} employer(s) • {s.entries_count} entries
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase tracking-wider text-slate-400">Total Contributions</div>
          <div className="mt-2 text-2xl font-bold text-white">
            {fmtINR(s.total_ee_contrib + s.total_er_contrib)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            EE: {fmtINR(s.total_ee_contrib)} • ER: {fmtINR(s.total_er_contrib)}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase tracking-wider text-slate-400">Total Interest Earned</div>
          <div className="mt-2 text-2xl font-bold text-sky-400">{fmtINR(s.total_interest)}</div>
          <div className="mt-1 text-xs text-slate-400">EPS Pension: {fmtINR(s.total_eps_pension)}</div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase tracking-wider text-slate-400">Transfers &amp; Withdrawals</div>
          <div className="mt-2 text-2xl font-bold text-amber-300">{fmtINR(s.total_withdrawals)}</div>
          <div className="mt-1 text-xs text-slate-400">
            Trf In: {fmtINR(s.total_transfers_in)} • Trf Out: {fmtINR(s.total_transfers_out)}
          </div>
        </div>
      </div>

      {Math.abs(s.unmatched_transfer_gap) > 1 && (
        <div className="flex items-center gap-3 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
          <span>
            Unpaired EPF transfer gap of <strong>{fmtINR(Math.abs(s.unmatched_transfer_gap))}</strong> detected
            (Transfer Out: {fmtINR(s.total_transfers_out)} vs Transfer In: {fmtINR(s.total_transfers_in)}). Check
            the Transfer Reconciliation Audit below for which older employer passbooks are missing.
          </span>
        </div>
      )}

      {/* EPF Sub-Navigation Tabs */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 pb-3">
        {[
          { id: "overview", label: "Overview & Charts" },
          { id: "eligibility", label: "Withdrawal Eligibility" },
          {
            id: "audit",
            label: `Transfer Audit${
              data.transfer_audit ? ` (${data.transfer_audit.transfers.length})` : ""
            }`,
          },
          { id: "ledger", label: `Passbook Ledger (${data.entries.length})` },
          {
            id: "interest",
            label: `Interest Audit${
              data.interest_audit?.summary.pending_fys.length
                ? ` (${data.interest_audit.summary.pending_fys.length} Pending)`
                : ""
            }`,
          },
        ].map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setEpfTab(tab.id as typeof epfTab)}
            className={`rounded-lg px-3.5 py-2 text-xs font-medium transition ${
              epfTab === tab.id
                ? "bg-sky-600 text-white shadow-sm"
                : "border border-slate-800 bg-slate-900/60 text-slate-300 hover:border-slate-700 hover:text-white"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Sub-tab: Withdrawal Eligibility */}
      {epfTab === "eligibility" && <EpfEligibilityPanel userId={userId} />}

      {/* Sub-tab: Overview & Charts */}
      {epfTab === "overview" && (
        <>
          {/* Interactive EPF Contributions & Corpus Charts */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-white">EPF Contributions &amp; Corpus Breakdown</h2>
            <p className="text-xs text-slate-400">
              Visualize Employee Share, Employer Share, and Interest across Financial Years, Companies, or Overall
            </p>
          </div>
            <div className="flex flex-wrap items-center gap-3">
              <MultiSelectDropdown
                label="Company"
                options={companyOptions}
                selected={chartCompanyFilter}
                onChange={setChartCompanyFilter}
              />
              <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1 text-xs">
                {[
                  { id: "fy", label: "By FY" },
                  { id: "company", label: "By Company" },
                  { id: "overall", label: "Overall" },
                ].map((tab) => (
                  <button
                    key={tab.id}
                    onClick={() => setChartView(tab.id as typeof chartView)}
                    className={`rounded-md px-3 py-1.5 font-medium transition ${
                      chartView === tab.id
                        ? "bg-sky-600 text-white"
                        : "text-slate-400 hover:text-white"
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {chartView === "fy" && (
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartByFy} margin={{ top: 10, right: 20, left: 10, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={CHART_GRID_STROKE} />
                <XAxis dataKey="financial_year" stroke={CHART_AXIS_STROKE} fontSize={12} />
                <YAxis
                  stroke={CHART_AXIS_STROKE}
                  fontSize={12}
                  tickFormatter={(v) => (v >= 100000 ? `₹${(v / 100000).toFixed(1)}L` : `₹${(v / 1000).toFixed(0)}k`)}
                />
                <Tooltip
                  cursor={{ fill: CHART_CURSOR_FILL }}
                  content={({ active, payload, label }) => (
                    <ChartTooltip
                      active={active}
                      payload={payload as never}
                      label={label}
                      formatValue={fmtINR}
                    />
                  )}
                />
                <Legend />
                <Bar dataKey="ee_contrib" name="EE Contrib" stackId="a" fill="#10b981" />
                <Bar dataKey="er_contrib" name="ER Contrib" stackId="a" fill="#38bdf8" />
                <Bar dataKey="interest" name="Interest" stackId="a" fill="#a855f7" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}

        {chartView === "company" && (
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={chartByCompany.map((c) => ({
                  ...c,
                  short_name:
                    c.company_name.length > 22 ? `${c.company_name.slice(0, 20)}…` : c.company_name,
                }))}
                margin={{ top: 10, right: 20, left: 10, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke={CHART_GRID_STROKE} />
                <XAxis dataKey="short_name" stroke={CHART_AXIS_STROKE} fontSize={12} />
                <YAxis
                  stroke={CHART_AXIS_STROKE}
                  fontSize={12}
                  tickFormatter={(v) => (v >= 100000 ? `₹${(v / 100000).toFixed(1)}L` : `₹${(v / 1000).toFixed(0)}k`)}
                />
                <Tooltip
                  cursor={{ fill: CHART_CURSOR_FILL }}
                  content={({ active, payload, label }) => (
                    <ChartTooltip
                      active={active}
                      payload={payload as never}
                      label={label}
                      formatValue={fmtINR}
                    />
                  )}
                />
                <Legend />
                <Bar dataKey="ee_contrib" name="EE Contrib" stackId="a" fill="#10b981" />
                <Bar dataKey="er_contrib" name="ER Contrib" stackId="a" fill="#38bdf8" />
                <Bar dataKey="interest" name="Interest" stackId="a" fill="#a855f7" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}

        {chartView === "overall" && (() => {
          const overallSlices = [
            { name: "Employee Share (EE)", value: chartOverall.ee, color: "#10b981" },
            { name: "Employer Share (ER)", value: chartOverall.er, color: "#38bdf8" },
            { name: "Interest Earned", value: chartOverall.interest, color: "#a855f7" },
          ].filter((x) => x.value > 0);
          const overallTotal = overallSlices.reduce((acc, x) => acc + x.value, 0);

          return (
            <div className="grid grid-cols-1 items-center gap-6 md:grid-cols-2">
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={overallSlices}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={58}
                      outerRadius={92}
                      paddingAngle={3}
                    >
                      {overallSlices.map((sl) => (
                        <Cell key={sl.name} fill={sl.color} />
                      ))}
                    </Pie>
                    <Tooltip
                      content={({ active, payload }) => (
                        <ChartTooltip
                          active={active}
                          payload={payload as never}
                          formatValue={fmtINR}
                          showTotal={false}
                          headerRight={(items) => {
                            const val = Number(items[0]?.value ?? 0);
                            const pct = overallTotal > 0 ? ((val / overallTotal) * 100).toFixed(1) : "0.0";
                            return `${pct}%`;
                          }}
                        />
                      )}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="space-y-3">
                {overallSlices.map((sl) => {
                  const pct = overallTotal > 0 ? ((sl.value / overallTotal) * 100).toFixed(1) : "0.0";
                  return (
                    <div
                      key={sl.name}
                      className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-4 py-2.5 text-sm"
                    >
                      <div className="flex items-center gap-2.5">
                        <span className="h-3 w-3 rounded-full" style={{ backgroundColor: sl.color }} />
                        <span className="text-slate-200">{sl.name}</span>
                      </div>
                      <div className="text-right">
                        <div className="font-semibold text-white">{fmtINR(sl.value)}</div>
                        <div className="text-xs text-slate-400">{pct}%</div>
                      </div>
                    </div>
                  );
                })}
                <div className="flex items-center justify-between rounded-lg border border-slate-800/70 bg-slate-950/40 px-4 py-2 text-xs text-slate-400">
                  <span>EPS Pension (Separate Pension Pool)</span>
                  <span className="font-medium text-slate-200">{fmtINR(chartOverall.eps)}</span>
                </div>
              </div>
            </div>
          );
        })()}
      </section>

      {/* Company / Member ID Breakdown */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-sky-400" />
            <h2 className="text-sm font-semibold text-white">
              Employer / Member ID Breakdown ({data.by_company.length})
            </h2>
          </div>
          <ExportCsvButton
            count={data.by_company.length}
            onClick={() =>
              downloadCsv("epf_employer_summary", data.by_company, [
                { header: "Status", value: (c) => c.status },
                { header: "Company", value: (c) => c.company_name },
                { header: "Member ID", value: (c) => c.member_id },
                { header: "UAN", value: (c) => c.uan },
                { header: "FYs Covered", value: (c) => c.fys_covered.join(", ") },
                { header: "EE Contrib", value: (c) => c.ee_contrib },
                { header: "ER Contrib", value: (c) => c.er_contrib },
                { header: "Interest", value: (c) => c.interest },
                { header: "Transfer In", value: (c) => c.transfers_in },
                { header: "Transfer Out", value: (c) => c.transfers_out },
                { header: "Withdrawals", value: (c) => c.withdrawals },
                { header: "EPS Pension", value: (c) => c.eps_pension },
                { header: "Closing Balance", value: (c) => c.closing_balance },
              ])
            }
          />
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[920px] text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="pb-2.5 pr-3 font-medium whitespace-nowrap">Status</th>
                <th className="pb-2.5 px-3 font-medium min-w-[220px]">Company / Member ID</th>
                <th className="pb-2.5 px-3 font-medium whitespace-nowrap">FYs</th>
                <th className="pb-2.5 px-3 text-right font-medium whitespace-nowrap">EE Contrib</th>
                <th className="pb-2.5 px-3 text-right font-medium whitespace-nowrap">ER Contrib</th>
                <th className="pb-2.5 px-3 text-right font-medium whitespace-nowrap">Interest</th>
                <th className="pb-2.5 px-3 text-right font-medium whitespace-nowrap">Trf In / Out</th>
                <th className="pb-2.5 px-3 text-right font-medium whitespace-nowrap">Withdrawals</th>
                <th className="pb-2.5 pl-3 text-right font-medium whitespace-nowrap">Closing Bal</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {data.by_company.map((c) => (
                <tr key={c.member_id} className="hover:bg-slate-800/30">
                  <td className="py-2.5 pr-3 whitespace-nowrap">
                    <span
                      className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                        c.status === "ACTIVE"
                          ? "bg-emerald-500/15 text-emerald-300"
                          : c.status === "TRANSFERRED"
                          ? "bg-sky-500/15 text-sky-300"
                          : "bg-slate-700 text-slate-300"
                      }`}
                    >
                      {c.status}
                    </span>
                  </td>
                  <td className="py-2.5 px-3">
                    <div className="font-medium text-white">{c.company_name}</div>
                    <div className="text-xs text-slate-400">
                      {c.member_id}
                      {c.uan ? ` • UAN: ${c.uan}` : ""}
                    </div>
                  </td>
                  <td className="py-2.5 px-3 text-xs text-slate-300 min-w-[170px] max-w-[230px]">
                    <div className="flex flex-wrap gap-1">
                      {c.fys_covered.map((fy) => (
                        <span
                          key={fy}
                          className="rounded bg-slate-800/80 px-1.5 py-0.5 text-[11px] text-slate-300 whitespace-nowrap"
                        >
                          {fy}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="py-2.5 px-3 text-right text-slate-200 whitespace-nowrap">{fmtINR(c.ee_contrib)}</td>
                  <td className="py-2.5 px-3 text-right text-slate-200 whitespace-nowrap">{fmtINR(c.er_contrib)}</td>
                  <td className="py-2.5 px-3 text-right text-sky-300 whitespace-nowrap">{fmtINR(c.interest)}</td>
                  <td className="py-2.5 px-3 text-right text-xs text-slate-300 whitespace-nowrap">
                    <div>+{fmtINR(c.transfers_in)}</div>
                    <div className="text-slate-400">-{fmtINR(c.transfers_out)}</div>
                  </td>
                  <td className="py-2.5 px-3 text-right text-amber-300 whitespace-nowrap">{fmtINR(c.withdrawals)}</td>
                  <td className="py-2.5 pl-3 text-right font-semibold text-white whitespace-nowrap">{fmtINR(c.closing_balance)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
        </>
      )}

      {/* Sub-tab: Transfer Audit */}
      {epfTab === "audit" && data.transfer_audit && (
        <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-white">
                EPF Transfer Reconciliation &amp; Completeness Audit
              </h2>
              <p className="text-xs text-slate-400">
                Verifies that every outgoing PF transfer matches incoming Principal + Interest in the receiving account
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5" />
                {data.transfer_audit.matched_count} Matched ({fmtINR(data.transfer_audit.matched_amount)})
              </span>
              {data.transfer_audit.mismatch_count > 0 && (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-rose-500/30 bg-rose-500/10 px-3 py-1 text-rose-300">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  {data.transfer_audit.mismatch_count} Mismatch
                </span>
              )}
              {(data.transfer_audit.missing_source_count > 0 || data.transfer_audit.missing_dest_count > 0) && (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/10 px-3 py-1 text-amber-300">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  {data.transfer_audit.missing_source_count + data.transfer_audit.missing_dest_count} Missing Passbook (
                  {fmtINR(data.transfer_audit.unpaired_amount)})
                </span>
              )}
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 ${
                  data.transfer_audit.missing_fys.length === 0
                    ? "border-sky-500/30 bg-sky-500/10 text-sky-300"
                    : "border-amber-500/30 bg-amber-500/10 text-amber-300"
                }`}
              >
                {data.transfer_audit.missing_fys.length === 0
                  ? "FY Coverage: Complete (0 gaps)"
                  : `${data.transfer_audit.missing_fys.length} Missing FY(s)`}
              </span>
            </div>
          </div>

          {data.transfer_audit.missing_fys.length > 0 && (
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-200">
              <strong>Missing Financial Year Passbooks:</strong>{" "}
              {data.transfer_audit.missing_fys
                .map((m) => `${m.company_name} (${m.member_id}) — ${m.expected_fy}`)
                .join("; ")}
            </div>
          )}

          {data.transfer_audit.transfers.length === 0 ? (
            <div className="text-xs text-slate-400">No inter-company EPF transfers recorded in uploaded passbooks.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[860px] text-left text-sm">
                <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="pb-2.5 pr-3 font-medium whitespace-nowrap">Status</th>
                    <th className="pb-2.5 px-3 font-medium">From Employer / Member ID</th>
                    <th className="pb-2.5 px-2 text-center font-medium"></th>
                    <th className="pb-2.5 px-3 font-medium">To Employer / Member ID</th>
                    <th className="pb-2.5 px-3 text-right font-medium whitespace-nowrap">Transfer Out</th>
                    <th className="pb-2.5 px-3 text-right font-medium whitespace-nowrap">Transfer In (Prin + Int)</th>
                    <th className="pb-2.5 pl-3 text-right font-medium whitespace-nowrap">Diff</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {data.transfer_audit.transfers.map((t, idx) => (
                    <tr key={`${t.from_member_id}-${t.to_member_id}-${idx}`} className="hover:bg-slate-800/30">
                      <td className="py-2.5 pr-3 whitespace-nowrap">
                        <span
                          className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                            t.status === "MATCHED"
                              ? "bg-emerald-500/15 text-emerald-300"
                              : t.status === "MISMATCH"
                              ? "bg-rose-500/15 text-rose-300"
                              : "bg-amber-500/15 text-amber-300"
                          }`}
                        >
                          {t.status === "MATCHED"
                            ? "MATCHED"
                            : t.status === "MISMATCH"
                            ? "MISMATCH"
                            : t.status === "MISSING_SOURCE"
                            ? "MISSING SOURCE"
                            : "MISSING DEST"}
                        </span>
                      </td>
                      <td className="py-2.5 px-3">
                        <div className="font-medium text-white">{t.from_company}</div>
                        <div className="text-xs text-slate-400">
                          {t.from_member_id}
                          {t.transfer_out_date ? ` • ${t.transfer_out_date}` : ""}
                        </div>
                        {t.status !== "MATCHED" && (
                          <div className="mt-0.5 text-[11px] text-amber-300/90">{t.note}</div>
                        )}
                      </td>
                      <td className="py-2.5 px-2 text-center text-slate-500">
                        <ArrowRight className="inline h-4 w-4" />
                      </td>
                      <td className="py-2.5 px-3">
                        <div className="font-medium text-white">{t.to_company}</div>
                        <div className="text-xs text-slate-400">
                          {t.to_member_id}
                          {t.transfer_in_dates.length > 0 ? ` • ${t.transfer_in_dates.join(", ")}` : ""}
                        </div>
                      </td>
                      <td className="py-2.5 px-3 text-right text-slate-200 whitespace-nowrap">
                        {t.transfer_out_amount > 0 ? (
                          fmtINR(t.transfer_out_amount)
                        ) : (t.source_corpus_amount ?? 0) > 0 ? (
                          <div>
                            <div>{fmtINR(t.source_corpus_amount ?? 0)}</div>
                            <div className="text-[11px] text-slate-400">pre-transfer corpus</div>
                          </div>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="py-2.5 px-3 text-right whitespace-nowrap">
                        <div className="font-medium text-sky-300">
                          {t.transfer_in_total > 0 ? fmtINR(t.transfer_in_total) : "—"}
                        </div>
                        {t.transfer_in_interest > 0 && (
                          <div className="text-[11px] text-slate-400">
                            {fmtINR(t.transfer_in_principal)} + {fmtINR(t.transfer_in_interest)} int
                          </div>
                        )}
                      </td>
                      <td
                        className={`py-2.5 pl-3 text-right font-medium whitespace-nowrap ${
                          Math.abs(t.diff) <= 1 ? "text-emerald-400" : "text-amber-300"
                        }`}
                      >
                        {fmtINR(t.diff)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* Sub-tab: Overview & Charts (Year-Wise Consolidated Statement) */}
      {epfTab === "overview" && (
      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-sm font-semibold text-white">
            Year-Wise Consolidated EPF Statement ({data.by_fy.length} FYs)
          </h2>
          <ExportCsvButton
            count={data.by_fy.length}
            onClick={() =>
              downloadCsv("epf_consolidated_by_fy", data.by_fy, [
                { header: "Financial Year", value: (f) => f.financial_year },
                { header: "EE Contrib", value: (f) => f.ee_contrib },
                { header: "ER Contrib", value: (f) => f.er_contrib },
                { header: "Interest", value: (f) => f.interest },
                { header: "Transfer In", value: (f) => f.transfers_in },
                { header: "Transfer Out", value: (f) => f.transfers_out },
                { header: "Withdrawals", value: (f) => f.withdrawals },
                { header: "EPS Pension", value: (f) => f.eps_pension },
                { header: "Net Change", value: (f) => f.net_change },
                { header: "Closing Balance", value: (f) => f.closing_balance },
              ])
            }
          />
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="pb-2.5 font-medium">Financial Year</th>
                <th className="pb-2.5 text-right font-medium">EE Contrib</th>
                <th className="pb-2.5 text-right font-medium">ER Contrib</th>
                <th className="pb-2.5 text-right font-medium">Interest</th>
                <th className="pb-2.5 text-right font-medium">Withdrawals</th>
                <th className="pb-2.5 text-right font-medium">EPS Pension</th>
                <th className="pb-2.5 text-right font-medium">Net Change</th>
                <th className="pb-2.5 text-right font-medium">Closing Balance</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {data.by_fy.map((f) => (
                <tr key={f.financial_year} className="hover:bg-slate-800/30">
                  <td className="py-2.5 font-medium text-white">{f.financial_year}</td>
                  <td className="py-2.5 text-right text-slate-200">{fmtINR(f.ee_contrib)}</td>
                  <td className="py-2.5 text-right text-slate-200">{fmtINR(f.er_contrib)}</td>
                  <td className="py-2.5 text-right text-sky-300">{fmtINR(f.interest)}</td>
                  <td className="py-2.5 text-right text-amber-300">{fmtINR(f.withdrawals)}</td>
                  <td className="py-2.5 text-right text-slate-400">{fmtINR(f.eps_pension)}</td>
                  <td
                    className={`py-2.5 text-right font-medium ${
                      f.net_change >= 0 ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {fmtINR(f.net_change)}
                  </td>
                  <td className="py-2.5 text-right font-semibold text-white">{fmtINR(f.closing_balance)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      )}

      {/* Sub-tab: Passbook Ledger */}
      {epfTab === "ledger" && (
      <section className="rounded-xl border border-slate-800 bg-slate-900/60">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 px-5 py-4">
          <h2 className="text-sm font-semibold text-white">
            EPF Passbook Ledger ({filteredEntries.length} / {data.entries.length})
          </h2>
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search company, particulars..."
                className="rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>
            <MultiSelectDropdown
              label="Company"
              options={companyOptions}
              selected={companyFilter}
              onChange={setCompanyFilter}
            />
            <MultiSelectDropdown
              label="FY"
              options={fyOptions}
              selected={fyFilter}
              onChange={setFyFilter}
            />
            <MultiSelectDropdown
              label="Type"
              options={[
                { value: "CONTRIBUTION", label: "Contribution" },
                { value: "INTEREST", label: "Interest" },
                { value: "TRANSFER_IN", label: "Transfer In" },
                { value: "TRANSFER_OUT", label: "Transfer Out" },
                { value: "WITHDRAWAL", label: "Withdrawal" },
              ]}
              selected={typeFilter}
              onChange={setTypeFilter}
            />
            <ExportCsvButton
              count={filteredEntries.length}
              onClick={() =>
                downloadCsv("epf_passbook_ledger", filteredEntries, [
                  { header: "Date", value: (e) => e.transaction_date },
                  { header: "FY", value: (e) => e.financial_year },
                  { header: "Wage Month", value: (e) => e.wage_month },
                  { header: "Company", value: (e) => e.company_name },
                  { header: "Member ID", value: (e) => e.member_id },
                  { header: "Type", value: (e) => e.tx_type },
                  { header: "Particulars", value: (e) => e.particulars },
                  { header: "EE Deposit", value: (e) => e.ee_deposit },
                  { header: "ER Deposit", value: (e) => e.er_deposit },
                  { header: "EPS Pension", value: (e) => e.eps_contribution },
                  { header: "EE Withdrawal", value: (e) => e.ee_withdrawal },
                  { header: "ER Withdrawal", value: (e) => e.er_withdrawal },
                ])
              }
            />
            <CollapseToggleButton expanded={ledgerExpanded} onToggle={() => setLedgerExpanded((v) => !v)} />
          </div>
        </div>
        {ledgerExpanded && (
        <div className="overflow-x-auto p-5">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="pb-2.5 font-medium">Type</th>
                <th className="pb-2.5 font-medium">Date</th>
                <th className="pb-2.5 font-medium">FY / Month</th>
                <th className="pb-2.5 font-medium">Company</th>
                <th className="pb-2.5 font-medium">Particulars</th>
                <th className="pb-2.5 text-right font-medium">EE</th>
                <th className="pb-2.5 text-right font-medium">ER</th>
                <th className="pb-2.5 text-right font-medium">EPS</th>
                <th className="pb-2.5 text-right font-medium">Withdrawal</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {ledgerPager.pageItems.map((e) => (
                <tr key={e.id} className="hover:bg-slate-800/30">
                  <td className="py-2 pr-3">
                    <span
                      className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                        e.tx_type === "CONTRIBUTION"
                          ? "bg-emerald-500/15 text-emerald-300"
                          : e.tx_type === "INTEREST"
                          ? "bg-sky-500/15 text-sky-300"
                          : e.tx_type === "TRANSFER_IN"
                          ? "bg-indigo-500/15 text-indigo-300"
                          : "bg-amber-500/15 text-amber-300"
                      }`}
                    >
                      {e.tx_type}
                    </span>
                  </td>
                  <td className="py-2 pr-3 text-slate-300">{e.transaction_date}</td>
                  <td className="py-2 pr-3 text-xs text-slate-400">
                    <div>{e.financial_year}</div>
                    {e.wage_month && <div>{e.wage_month}</div>}
                  </td>
                  <td className="py-2 pr-3 text-xs text-slate-300">{e.company_name}</td>
                  <td className="py-2 pr-3 text-xs text-slate-300 max-w-xs truncate">{e.particulars}</td>
                  <td className="py-2 text-right text-slate-200">{fmtINR(e.ee_deposit)}</td>
                  <td className="py-2 text-right text-slate-200">{fmtINR(e.er_deposit)}</td>
                  <td className="py-2 text-right text-slate-400">{fmtINR(e.eps_contribution)}</td>
                  <td className="py-2 text-right text-amber-300">
                    {fmtINR(e.ee_withdrawal + e.er_withdrawal)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <TablePagination
            page={ledgerPager.page}
            pageSize={ledgerPager.pageSize}
            totalPages={ledgerPager.totalPages}
            totalItems={ledgerPager.totalItems}
            startIdx={ledgerPager.startIdx}
            endIdx={ledgerPager.endIdx}
            onPageChange={ledgerPager.setPage}
            onPageSizeChange={ledgerPager.setPageSize}
          />
        </div>
        )}
      </section>
      )}

      {/* Sub-tab: Interest Audit */}
      {epfTab === "interest" && data.interest_audit && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs font-medium text-slate-400">Actual Credited Interest</div>
              <div className="mt-1.5 text-xl font-bold text-emerald-400">
                {fmtINR(data.interest_audit.summary.total_actual_interest)}
              </div>
              <div className="mt-1 text-xs text-slate-400">
                {data.interest_audit.summary.matched_fys_count} FY(s) matched exactly
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs font-medium text-slate-400">Expected (Completed FYs)</div>
              <div className="mt-1.5 text-xl font-bold text-sky-400">
                {fmtINR(data.interest_audit.summary.total_expected_completed)}
              </div>
              <div className="mt-1 text-xs text-slate-400">
                EPFO monthly opening-balance formula
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs font-medium text-slate-400">Pending / Uncredited Interest</div>
              <div
                className={`mt-1.5 text-xl font-bold ${
                  data.interest_audit.summary.pending_interest_amount > 0
                    ? "text-amber-300"
                    : "text-emerald-400"
                }`}
              >
                {fmtINR(data.interest_audit.summary.pending_interest_amount)}
              </div>
              <div className="mt-1 text-xs text-slate-400">
                {data.interest_audit.summary.pending_fys.length > 0
                  ? `Missing in: ${data.interest_audit.summary.pending_fys.join(", ")}`
                  : "No pending completed FYs"}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs font-medium text-slate-400">Current FY Accrued (YTD)</div>
              <div className="mt-1.5 text-xl font-bold text-indigo-400">
                {fmtINR(data.interest_audit.summary.ongoing_ytd_accrued)}
              </div>
              <div className="mt-1 text-xs text-slate-400">
                Provisional accrual (credited post Mar 31)
              </div>
            </div>
          </div>

          {data.interest_audit.summary.pending_fys.length > 0 && (
            <div className="flex items-start gap-2.5 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400 mt-0.5" />
              <div>
                <strong>Pending Interest Detected:</strong> Completed financial year(s){" "}
                <strong>{data.interest_audit.summary.pending_fys.join(", ")}</strong> show ₹0.00
                interest posted in your uploaded passbooks. Based on EPFO&apos;s declared rate,
                expected interest is{" "}
                <strong>{fmtINR(data.interest_audit.summary.pending_interest_amount)}</strong>.
              </div>
            </div>
          )}

          {/* Expected vs Actual Bar Chart */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-white">
                  Expected vs Actual EPF Interest by Financial Year
                </h2>
                <p className="text-xs text-slate-400">
                  Calculated per Member ID using official historical EPFO rates on monthly opening balances
                </p>
              </div>
              <ExportCsvButton
                count={data.interest_audit.rows.length}
                onClick={() =>
                  downloadCsv("epf_interest_audit", data.interest_audit?.rows ?? [], [
                    { header: "Financial Year", value: (r) => r.financial_year },
                    { header: "EPFO Rate (%)", value: (r) => r.rate_pct },
                    { header: "Actual Credited (INR)", value: (r) => r.actual_interest.toFixed(2) },
                    { header: "Expected (INR)", value: (r) => r.expected_interest.toFixed(2) },
                    { header: "Transfer-In Interest (INR)", value: (r) => r.transfer_interest.toFixed(2) },
                    { header: "Difference (INR)", value: (r) => r.difference.toFixed(2) },
                    { header: "Status", value: (r) => r.status },
                    { header: "Note", value: (r) => r.note },
                  ])
                }
              />
            </div>

            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={data.interest_audit.rows}
                  margin={{ top: 10, right: 20, left: 10, bottom: 5 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke={CHART_GRID_STROKE} />
                  <XAxis dataKey="financial_year" stroke={CHART_AXIS_STROKE} fontSize={12} />
                  <YAxis
                    stroke={CHART_AXIS_STROKE}
                    fontSize={12}
                    tickFormatter={(v) =>
                      v >= 100000 ? `₹${(v / 100000).toFixed(1)}L` : `₹${(v / 1000).toFixed(0)}k`
                    }
                  />
                  <Tooltip
                    cursor={{ fill: CHART_CURSOR_FILL }}
                    content={({ active, payload, label }) => (
                      <ChartTooltip
                        active={active}
                        payload={payload as never}
                        label={label}
                        formatValue={fmtINR}
                        showPercent={false}
                        showTotal={false}
                        hideZero={false}
                      />
                    )}
                  />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                  <Bar dataKey="expected_interest" name="Expected Interest" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="actual_interest" name="Actual Credited" fill="#10b981" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>

          {/* FY-Wise Validation Table */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <h3 className="mb-3 text-sm font-semibold text-white">
              FY-Wise Interest Validation Details
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="pb-2.5 font-medium">Financial Year</th>
                    <th className="pb-2.5 text-right font-medium">EPFO Rate</th>
                    <th className="pb-2.5 text-right font-medium">Expected</th>
                    <th className="pb-2.5 text-right font-medium">Actual Credited</th>
                    <th className="pb-2.5 text-right font-medium">Difference</th>
                    <th className="pb-2.5 font-medium pl-4">Status</th>
                    <th className="pb-2.5 font-medium">Audit Note</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {data.interest_audit.rows.map((r) => (
                    <tr key={r.financial_year} className="hover:bg-slate-800/30">
                      <td className="py-2.5 pr-3 font-medium text-white">{r.financial_year}</td>
                      <td className="py-2.5 text-right text-slate-300">{r.rate_pct.toFixed(2)}%</td>
                      <td className="py-2.5 text-right text-sky-300">{fmtINR(r.expected_interest)}</td>
                      <td className="py-2.5 text-right font-medium text-emerald-400">
                        {fmtINR(r.actual_interest)}
                      </td>
                      <td
                        className={`py-2.5 text-right font-medium ${
                          Math.abs(r.difference) <= 50
                            ? "text-slate-400"
                            : r.difference < 0
                            ? "text-amber-300"
                            : "text-emerald-400"
                        }`}
                      >
                        {r.difference >= 0 ? `+${fmtINR(r.difference)}` : fmtINR(r.difference)}
                      </td>
                      <td className="py-2.5 pl-4 pr-3">
                        <span
                          className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            r.status === "MATCHED"
                              ? "bg-emerald-500/15 text-emerald-300"
                              : r.status === "PENDING_CREDIT"
                              ? "bg-amber-500/15 text-amber-300"
                              : r.status === "ONGOING_FY"
                              ? "bg-indigo-500/15 text-indigo-300"
                              : r.status === "TRANSFER_TIMING"
                              ? "bg-sky-500/15 text-sky-300"
                              : "bg-rose-500/15 text-rose-300"
                          }`}
                        >
                          {r.status.replace("_", " ")}
                        </span>
                      </td>
                      <td className="py-2.5 text-xs text-slate-400">{r.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
