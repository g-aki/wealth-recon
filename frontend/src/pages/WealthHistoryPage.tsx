import { useEffect, useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  Calendar,
  Camera,
  Filter,
  Search,
  TrendingUp,
  X,
} from "lucide-react";
import { ChartTooltip } from "../components/ChartTooltip";
import ExportCsvButton from "../components/ExportCsvButton";
import { TablePagination, usePagination } from "../components/TablePagination";
import { downloadCsv } from "../utils/csvExport";

interface HistoryPoint {
  month: string;
  snapshot_date: string;
  provenance: "ACTUAL" | "RECONSTRUCTED";
  gross_assets_inr: number;
  total_liabilities_inr: number;
  net_worth_inr: number;
  net_worth_usd: number;
  india_investments_inr?: number;
  us_stocks_inr?: number;
  epf_inr?: number;
  other_assets_inr?: number;
  mom_change_inr?: number | null;
  mom_change_pct?: number | null;
}

interface WealthHistoryResponse {
  summary: {
    current_net_worth_inr: number;
    previous_month_net_worth_inr: number;
    mom_change_inr: number;
    yoy_change_inr: number | null;
    period_change_inr?: number;
    period_change_pct?: number | null;
    peak_net_worth_inr?: number;
    peak_month?: string | null;
    low_net_worth_inr?: number;
    low_month?: string | null;
    cagr_pct?: number | null;
    usd_inr_rate: number;
    actual_snapshots_count: number;
  };
  warnings: string[];
  series: HistoryPoint[];
}

interface AttributionComponent {
  component: string;
  amount_inr: number;
  category: string;
}

interface AttributionResponse {
  gross_assets_inr: number;
  total_liabilities_inr: number;
  net_worth_inr: number;
  us_xirr_pct: number | null;
  components: AttributionComponent[];
}

type ChartMode = "net_worth" | "assets_liabilities" | "buckets";
type ProvenanceFilter = "ALL" | "ACTUAL" | "RECONSTRUCTED";
type HistorySortKey =
  | "month"
  | "provenance"
  | "gross_assets_inr"
  | "total_liabilities_inr"
  | "net_worth_inr"
  | "mom_change_inr"
  | "mom_change_pct";
type AttrSortKey = "component" | "category" | "amount_inr";

function monthToFy(month: string): string {
  const [yStr, mStr] = month.split("-");
  const y = Number(yStr);
  const m = Number(mStr);
  if (!y || !m) return "Unknown";
  const fyStart = m >= 4 ? y : y - 1;
  return `FY ${fyStart}-${String(fyStart + 1).slice(-2)}`;
}

export default function WealthHistoryPage({ userId }: { userId: number }) {
  const [rangeMode, setRangeMode] = useState<string>("12");
  const [fromFyYear, setFromFyYear] = useState<number>(2023);
  const [toFyYear, setToFyYear] = useState<number>(
    new Date().getMonth() >= 3 ? new Date().getFullYear() : new Date().getFullYear() - 1
  );
  const [currency, setCurrency] = useState<"INR" | "USD">("INR");
  const [chartMode, setChartMode] = useState<ChartMode>("net_worth");
  const [provenanceFilter, setProvenanceFilter] = useState<ProvenanceFilter>("ALL");
  const [selectedFy, setSelectedFy] = useState<string>("ALL");
  const [historySearch, setHistorySearch] = useState<string>("");
  const [historySort, setHistorySort] = useState<{ key: HistorySortKey; dir: "asc" | "desc" }>({
    key: "month",
    dir: "desc",
  });
  const [selectedMonth, setSelectedMonth] = useState<string | null>(null);

  const [attrCategory, setAttrCategory] = useState<string>("ALL");
  const [attrSort, setAttrSort] = useState<{ key: AttrSortKey; dir: "asc" | "desc" }>({
    key: "amount_inr",
    dir: "desc",
  });

  const [history, setHistory] = useState<WealthHistoryResponse | null>(null);
  const [attribution, setAttribution] = useState<AttributionResponse | null>(null);
  const [capturing, setCapturing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const historyParams = new URLSearchParams({ user_id: String(userId) });
      if (rangeMode === "custom_fy") {
        const startY = Math.min(fromFyYear, toFyYear);
        const endY = Math.max(fromFyYear, toFyYear);
        historyParams.set("start_date", `${startY}-04-01`);
        historyParams.set("end_date", `${endY + 1}-03-31`);
      } else {
        historyParams.set("months", rangeMode);
      }

      const [hRes, aRes] = await Promise.all([
        fetch(`/api/wealth/history?${historyParams.toString()}`),
        fetch(`/api/analytics/attribution?user_id=${userId}`),
      ]);
      if (!hRes.ok || !aRes.ok) {
        throw new Error("Failed to load wealth history and attribution");
      }
      const [hData, aData] = await Promise.all([hRes.json(), aRes.json()]);
      setHistory(hData);
      setAttribution(aData);
      if (hData.series?.length > 0) {
        setSelectedMonth(hData.series[hData.series.length - 1].month);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [userId, rangeMode, fromFyYear, toFyYear]);

  const handleCapture = async () => {
    setCapturing(true);
    try {
      const res = await fetch(
        `/api/wealth/snapshots/capture?user_id=${userId}&granularity=MONTHLY`,
        { method: "POST" }
      );
      if (res.ok) {
        await loadAll();
      }
    } finally {
      setCapturing(false);
    }
  };

  const fxRate = history?.summary.usd_inr_rate || 85;
  const toDisplayVal = (inr: number) => (currency === "INR" ? inr : inr / fxRate);

  const fmtVal = (inr: number) => {
    if (currency === "INR") {
      return `₹${Math.round(inr).toLocaleString("en-IN")}`;
    }
    return `$${Math.round(inr / fxRate).toLocaleString("en-US")}`;
  };

  const fmtAxis = (val: number) => {
    if (currency === "INR") {
      if (Math.abs(val) >= 1e7) return `₹${(val / 1e7).toFixed(1)}Cr`;
      if (Math.abs(val) >= 1e5) return `₹${Math.round(val / 1e5)}L`;
      return `₹${Math.round(val).toLocaleString("en-IN")}`;
    }
    if (Math.abs(val) >= 1e6) return `$${(val / 1e6).toFixed(1)}M`;
    if (Math.abs(val) >= 1e3) return `$${Math.round(val / 1e3)}k`;
    return `$${Math.round(val)}`;
  };

  const fmtTooltipVal = (v: number) =>
    currency === "INR"
      ? `₹${Math.round(v).toLocaleString("en-IN")}`
      : `$${Math.round(v).toLocaleString("en-US")}`;

  const fyOptions = useMemo(() => {
    if (!history) return [];
    const set = new Set<string>();
    for (const pt of history.series) {
      set.add(monthToFy(pt.month));
    }
    return Array.from(set);
  }, [history]);

  // Filtered chronological series for charts
  const chartSeries = useMemo(() => {
    if (!history) return [];
    return history.series
      .filter((pt) => {
        if (provenanceFilter !== "ALL" && pt.provenance !== provenanceFilter) return false;
        if (selectedFy !== "ALL" && monthToFy(pt.month) !== selectedFy) return false;
        return true;
      })
      .map((pt) => ({
        ...pt,
        fy: monthToFy(pt.month),
        disp_net_worth: Math.round(toDisplayVal(pt.net_worth_inr)),
        disp_gross_assets: Math.round(toDisplayVal(pt.gross_assets_inr)),
        disp_liabilities: Math.round(toDisplayVal(pt.total_liabilities_inr)),
        disp_india: Math.round(toDisplayVal(pt.india_investments_inr ?? 0)),
        disp_us: Math.round(toDisplayVal(pt.us_stocks_inr ?? 0)),
        disp_epf: Math.round(toDisplayVal(pt.epf_inr ?? 0)),
        disp_other: Math.round(toDisplayVal(pt.other_assets_inr ?? 0)),
      }));
  }, [history, provenanceFilter, selectedFy, currency, fxRate]);

  // FY-Wise Closing Net Worth across full range (filtered only by provenance)
  const fySeries = useMemo(() => {
    if (!history) return [];
    const fyMap = new Map<
      string,
      { fy: string; net_worth: number; gross_assets: number; liabilities: number }
    >();
    for (const pt of history.series) {
      if (provenanceFilter !== "ALL" && pt.provenance !== provenanceFilter) continue;
      const fyLabel = monthToFy(pt.month);
      fyMap.set(fyLabel, {
        fy: fyLabel,
        net_worth: Math.round(toDisplayVal(pt.net_worth_inr)),
        gross_assets: Math.round(toDisplayVal(pt.gross_assets_inr)),
        liabilities: Math.round(toDisplayVal(pt.total_liabilities_inr)),
      });
    }
    return Array.from(fyMap.values());
  }, [history, provenanceFilter, currency, fxRate]);

  // Filtered & sorted rows for Monthly History Table
  const tableRows = useMemo(() => {
    if (!history) return [];
    const q = historySearch.trim().toLowerCase();
    const filtered = history.series.filter((pt) => {
      if (provenanceFilter !== "ALL" && pt.provenance !== provenanceFilter) return false;
      if (selectedFy !== "ALL" && monthToFy(pt.month) !== selectedFy) return false;
      if (q) {
        const hay = `${pt.month} ${pt.snapshot_date} ${pt.provenance} ${monthToFy(pt.month)}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    const dir = historySort.dir === "asc" ? 1 : -1;
    return [...filtered].sort((a, b) => {
      const k = historySort.key;
      if (k === "month" || k === "provenance") {
        return a[k].localeCompare(b[k]) * dir;
      }
      const av = Number(a[k] ?? -Infinity);
      const bv = Number(b[k] ?? -Infinity);
      return (av - bv) * dir;
    });
  }, [history, provenanceFilter, selectedFy, historySearch, historySort]);

  const historyPager = usePagination(tableRows, 12);

  const selectedPoint = useMemo(() => {
    if (!history || history.series.length === 0) return null;
    return (
      history.series.find((p) => p.month === selectedMonth) ??
      history.series[history.series.length - 1]
    );
  }, [history, selectedMonth]);

  const attrCategories = useMemo(() => {
    if (!attribution) return [];
    return Array.from(new Set(attribution.components.map((c) => c.category)));
  }, [attribution]);

  const filteredAttribution = useMemo(() => {
    if (!attribution) return [];
    const list = attribution.components.filter(
      (c) => attrCategory === "ALL" || c.category === attrCategory
    );
    const dir = attrSort.dir === "asc" ? 1 : -1;
    return [...list].sort((a, b) => {
      if (attrSort.key === "amount_inr") {
        return (a.amount_inr - b.amount_inr) * dir;
      }
      return a[attrSort.key].localeCompare(b[attrSort.key]) * dir;
    });
  }, [attribution, attrCategory, attrSort]);

  const toggleHistorySort = (key: HistorySortKey) => {
    setHistorySort((prev) =>
      prev.key === key
        ? { key, dir: prev.dir === "asc" ? "desc" : "asc" }
        : { key, dir: key === "month" ? "desc" : "desc" }
    );
  };

  const toggleAttrSort = (key: AttrSortKey) => {
    setAttrSort((prev) =>
      prev.key === key ? { key, dir: prev.dir === "asc" ? "desc" : "asc" } : { key, dir: "desc" }
    );
  };

  const renderSortIcon = (active: boolean, dir: "asc" | "desc") => {
    if (!active) return <ArrowUpDown className="ml-1 inline h-3 w-3 opacity-40" />;
    return dir === "asc" ? (
      <ArrowUp className="ml-1 inline h-3 w-3 text-sky-400" />
    ) : (
      <ArrowDown className="ml-1 inline h-3 w-3 text-sky-400" />
    );
  };

  if (loading) {
    return (
      <div className="p-6 text-sm text-slate-400">
        Loading historical net worth &amp; attribution...
      </div>
    );
  }

  if (error || !history || !attribution) {
    return <div className="p-6 text-sm text-rose-400">{error || "No wealth history available"}</div>;
  }

  const latestPt = history.series[history.series.length - 1];
  const momPct = latestPt?.mom_change_pct ?? null;
  const periodDelta = history.summary.period_change_inr ?? history.summary.yoy_change_inr;
  const periodPct = history.summary.period_change_pct ?? null;

  return (
    <div className="space-y-6">
      {/* Header Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <TrendingUp className="h-4 w-4 text-sky-400" />
          <h2 className="text-sm font-semibold text-white">
            Historical Net Worth &amp; Performance Attribution
          </h2>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={rangeMode}
            onChange={(e) => {
              setRangeMode(e.target.value);
              setSelectedFy("ALL");
            }}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="6">Last 6 Months</option>
            <option value="12">Last 12 Months</option>
            <option value="24">Last 24 Months</option>
            <option value="36">Last 36 Months</option>
            <option value="60">Last 5 Years</option>
            <option value="120">Last 10 Years</option>
            <option value="custom_fy">Custom FY Range</option>
          </select>

          {rangeMode === "custom_fy" && (
            <div className="flex items-center gap-1.5 text-xs">
              <select
                value={fromFyYear}
                onChange={(e) => setFromFyYear(Number(e.target.value))}
                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-white"
              >
                {Array.from({ length: 12 }, (_, idx) => 2016 + idx).map((y) => (
                  <option key={y} value={y}>
                    From FY {y}-{String(y + 1).slice(-2)}
                  </option>
                ))}
              </select>
              <span className="text-slate-400">to</span>
              <select
                value={toFyYear}
                onChange={(e) => setToFyYear(Number(e.target.value))}
                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-white"
              >
                {Array.from({ length: 12 }, (_, idx) => 2016 + idx).map((y) => (
                  <option key={y} value={y}>
                    To FY {y}-{String(y + 1).slice(-2)}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-xs">
            <button
              onClick={() => setCurrency("INR")}
              className={`rounded-md px-2.5 py-1 ${
                currency === "INR" ? "bg-sky-600 text-white" : "text-slate-400"
              }`}
            >
              INR
            </button>
            <button
              onClick={() => setCurrency("USD")}
              className={`rounded-md px-2.5 py-1 ${
                currency === "USD" ? "bg-sky-600 text-white" : "text-slate-400"
              }`}
            >
              USD
            </button>
          </div>

          <button
            onClick={handleCapture}
            disabled={capturing}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-500 disabled:opacity-60"
          >
            <Camera className="h-3.5 w-3.5" />
            <span>{capturing ? "Capturing..." : "Capture Monthly Snapshot"}</span>
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs uppercase text-slate-400">Current Net Worth</div>
          <div className="mt-1 text-xl font-bold text-white">
            {fmtVal(history.summary.current_net_worth_inr)}
          </div>
          {latestPt && (
            <div className="mt-1 text-[11px] text-slate-400">
              Assets {fmtVal(latestPt.gross_assets_inr)} • Debt {fmtVal(latestPt.total_liabilities_inr)}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs uppercase text-slate-400">Month-on-Month Change</div>
          <div
            className={`mt-1 text-xl font-bold ${
              history.summary.mom_change_inr >= 0 ? "text-emerald-400" : "text-rose-400"
            }`}
          >
            {history.summary.mom_change_inr >= 0 ? "+" : ""}
            {fmtVal(history.summary.mom_change_inr)}
          </div>
          <div className="mt-1 text-[11px] text-slate-400">
            {momPct !== null ? `${momPct >= 0 ? "+" : ""}${momPct}% vs prior month` : "No prior month"}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs uppercase text-slate-400">
            Period Change ({rangeMode === "custom_fy" ? `${history.series.length}M` : `${rangeMode}M`})
          </div>
          <div
            className={`mt-1 text-xl font-bold ${
              (periodDelta ?? 0) >= 0 ? "text-sky-400" : "text-rose-400"
            }`}
          >
            {periodDelta !== null && periodDelta !== undefined
              ? `${periodDelta >= 0 ? "+" : ""}${fmtVal(periodDelta)}`
              : "—"}
          </div>
          <div className="mt-1 text-[11px] text-slate-400">
            {periodPct !== null ? `${periodPct >= 0 ? "+" : ""}${periodPct}%` : "—"}
            {history.summary.cagr_pct !== null && history.summary.cagr_pct !== undefined
              ? ` • ${history.summary.cagr_pct}% CAGR`
              : ""}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs uppercase text-slate-400">Peak &amp; Snapshots</div>
          <div className="mt-1 text-xl font-bold text-white">
            {fmtVal(history.summary.peak_net_worth_inr ?? history.summary.current_net_worth_inr)}
          </div>
          <div className="mt-1 text-[11px] text-slate-400">
            {history.summary.peak_month ? `Peak: ${history.summary.peak_month} • ` : ""}
            {history.summary.actual_snapshots_count} actual snapshot(s)
          </div>
        </div>
      </div>

      {history.warnings.length > 0 && (
        <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">
          {history.warnings[0]}
        </div>
      )}

      {/* Filter Bar for Charts & Table */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1 font-medium text-slate-400">
            <Filter className="h-3.5 w-3.5" /> Provenance:
          </span>
          {(["ALL", "ACTUAL", "RECONSTRUCTED"] as ProvenanceFilter[]).map((pf) => (
            <button
              key={pf}
              onClick={() => setProvenanceFilter(pf)}
              className={`rounded-md px-2.5 py-1 font-medium transition ${
                provenanceFilter === pf
                  ? "bg-sky-600 text-white"
                  : "border border-slate-700 bg-slate-950 text-slate-300 hover:bg-slate-800"
              }`}
            >
              {pf === "ALL" ? "All Months" : pf === "ACTUAL" ? "Actual Only" : "Reconstructed Only"}
            </button>
          ))}

          <span className="ml-2 inline-flex items-center gap-1 font-medium text-slate-400">
            <Calendar className="h-3.5 w-3.5" /> FY:
          </span>
          <select
            value={selectedFy}
            onChange={(e) => setSelectedFy(e.target.value)}
            className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
          >
            <option value="ALL">All FYs</option>
            {fyOptions.map((fy) => (
              <option key={fy} value={fy}>
                {fy}
              </option>
            ))}
          </select>
          {selectedFy !== "ALL" && (
            <button
              onClick={() => setSelectedFy("ALL")}
              className="inline-flex items-center gap-1 rounded-md border border-sky-500/30 bg-sky-500/10 px-2 py-1 text-[11px] text-sky-300 hover:bg-sky-500/20"
            >
              {selectedFy} <X className="h-3 w-3" />
            </button>
          )}
        </div>

        <div className="flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-xs">
          <button
            onClick={() => setChartMode("net_worth")}
            className={`rounded-md px-2.5 py-1 ${
              chartMode === "net_worth" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            Net Worth
          </button>
          <button
            onClick={() => setChartMode("assets_liabilities")}
            className={`rounded-md px-2.5 py-1 ${
              chartMode === "assets_liabilities"
                ? "bg-sky-600 text-white"
                : "text-slate-400 hover:text-white"
            }`}
          >
            Assets vs Debt
          </button>
          <button
            onClick={() => setChartMode("buckets")}
            className={`rounded-md px-2.5 py-1 ${
              chartMode === "buckets" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            Asset Buckets
          </button>
        </div>
      </div>

      {/* Progression Chart + Selected Month Breakdown */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">
              {chartMode === "net_worth"
                ? `Net Worth Progression (${currency})`
                : chartMode === "assets_liabilities"
                ? `Gross Assets vs Liabilities (${currency})`
                : `Asset Composition Over Time (${currency})`}
            </h3>
            <span className="text-[11px] text-slate-400">
              Click any point to inspect month breakdown
            </span>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              {chartMode === "net_worth" ? (
                <AreaChart
                  data={chartSeries}
                  onClick={(state) => {
                    if (state && state.activeLabel) {
                      setSelectedMonth(String(state.activeLabel));
                    }
                  }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="month" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} tickFormatter={fmtAxis} width={68} />
                  <Tooltip
                    content={({ active, payload, label }) => (
                      <ChartTooltip
                        active={active}
                        label={String(label ?? "")}
                        payload={payload as never}
                        formatValue={fmtTooltipVal}
                        showTotal={false}
                      />
                    )}
                  />
                  <Area
                    type="monotone"
                    dataKey="disp_net_worth"
                    name={`Net Worth (${currency})`}
                    stroke="#0ea5e9"
                    fill="#0ea5e9"
                    fillOpacity={0.22}
                  />
                </AreaChart>
              ) : chartMode === "assets_liabilities" ? (
                <ComposedChart
                  data={chartSeries}
                  onClick={(state) => {
                    if (state && state.activeLabel) {
                      setSelectedMonth(String(state.activeLabel));
                    }
                  }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="month" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} tickFormatter={fmtAxis} width={68} />
                  <Tooltip
                    content={({ active, payload, label }) => (
                      <ChartTooltip
                        active={active}
                        label={String(label ?? "")}
                        payload={payload as never}
                        formatValue={fmtTooltipVal}
                        showTotal={false}
                      />
                    )}
                  />
                  <Legend wrapperStyle={{ fontSize: "11px" }} />
                  <Area
                    type="monotone"
                    dataKey="disp_gross_assets"
                    name="Gross Assets"
                    stroke="#10b981"
                    fill="#10b981"
                    fillOpacity={0.18}
                  />
                  <Bar
                    dataKey="disp_liabilities"
                    name="Liabilities"
                    fill="#f43f5e"
                    radius={[3, 3, 0, 0]}
                  />
                  <Line
                    type="monotone"
                    dataKey="disp_net_worth"
                    name="Net Worth"
                    stroke="#0ea5e9"
                    strokeWidth={2}
                    dot={false}
                  />
                </ComposedChart>
              ) : (
                <AreaChart
                  data={chartSeries}
                  onClick={(state) => {
                    if (state && state.activeLabel) {
                      setSelectedMonth(String(state.activeLabel));
                    }
                  }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="month" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} tickFormatter={fmtAxis} width={68} />
                  <Tooltip
                    content={({ active, payload, label }) => (
                      <ChartTooltip
                        active={active}
                        label={String(label ?? "")}
                        payload={payload as never}
                        formatValue={fmtTooltipVal}
                        showTotal
                      />
                    )}
                  />
                  <Legend wrapperStyle={{ fontSize: "11px" }} />
                  <Area
                    type="monotone"
                    stackId="1"
                    dataKey="disp_india"
                    name="India Investments"
                    stroke="#38bdf8"
                    fill="#38bdf8"
                    fillOpacity={0.45}
                  />
                  <Area
                    type="monotone"
                    stackId="1"
                    dataKey="disp_us"
                    name="US Stocks"
                    stroke="#818cf8"
                    fill="#818cf8"
                    fillOpacity={0.45}
                  />
                  <Area
                    type="monotone"
                    stackId="1"
                    dataKey="disp_epf"
                    name="EPF"
                    stroke="#10b981"
                    fill="#10b981"
                    fillOpacity={0.45}
                  />
                  <Area
                    type="monotone"
                    stackId="1"
                    dataKey="disp_other"
                    name="Other Assets"
                    stroke="#f59e0b"
                    fill="#f59e0b"
                    fillOpacity={0.45}
                  />
                </AreaChart>
              )}
            </ResponsiveContainer>
          </div>
        </div>

        {/* Selected Month Breakdown Card */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          {selectedPoint ? (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <div className="text-xs uppercase text-slate-400">Selected Month</div>
                  <h3 className="text-base font-semibold text-white">
                    {selectedPoint.month}{" "}
                    <span className="text-xs font-normal text-slate-400">
                      ({monthToFy(selectedPoint.month)})
                    </span>
                  </h3>
                </div>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                    selectedPoint.provenance === "ACTUAL"
                      ? "bg-emerald-500/15 text-emerald-300"
                      : "bg-slate-800 text-slate-300"
                  }`}
                >
                  {selectedPoint.provenance}
                </span>
              </div>

              <div className="space-y-2 border-t border-slate-800 pt-3 text-xs">
                <div className="flex justify-between">
                  <span className="text-slate-400">India Investments</span>
                  <span className="font-medium text-white">
                    {fmtVal(selectedPoint.india_investments_inr ?? 0)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">US Stocks</span>
                  <span className="font-medium text-white">
                    {fmtVal(selectedPoint.us_stocks_inr ?? 0)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">EPF Corpus</span>
                  <span className="font-medium text-white">
                    {fmtVal(selectedPoint.epf_inr ?? 0)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Other Balance Sheet Assets</span>
                  <span className="font-medium text-white">
                    {fmtVal(selectedPoint.other_assets_inr ?? 0)}
                  </span>
                </div>
                <div className="flex justify-between border-t border-slate-800/70 pt-2">
                  <span className="text-slate-300 font-medium">Gross Assets</span>
                  <span className="font-semibold text-emerald-400">
                    {fmtVal(selectedPoint.gross_assets_inr)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-300 font-medium">Total Liabilities</span>
                  <span className="font-semibold text-rose-400">
                    -{fmtVal(selectedPoint.total_liabilities_inr)}
                  </span>
                </div>
                <div className="flex justify-between border-t border-slate-800 pt-2 text-sm">
                  <span className="font-semibold text-white">Net Worth</span>
                  <span className="font-bold text-sky-400">
                    {fmtVal(selectedPoint.net_worth_inr)}
                  </span>
                </div>
                <div className="flex justify-between text-[11px] text-slate-400">
                  <span>MoM Change</span>
                  <span
                    className={
                      (selectedPoint.mom_change_inr ?? 0) >= 0 ? "text-emerald-400" : "text-rose-400"
                    }
                  >
                    {selectedPoint.mom_change_inr !== null &&
                    selectedPoint.mom_change_inr !== undefined
                      ? `${selectedPoint.mom_change_inr >= 0 ? "+" : ""}${fmtVal(
                          selectedPoint.mom_change_inr
                        )}${
                          selectedPoint.mom_change_pct !== null &&
                          selectedPoint.mom_change_pct !== undefined
                            ? ` (${selectedPoint.mom_change_pct >= 0 ? "+" : ""}${
                                selectedPoint.mom_change_pct
                              }%)`
                            : ""
                        }`
                      : "—"}
                  </span>
                </div>
              </div>
            </div>
          ) : (
            <div className="text-xs text-slate-400">No month data available.</div>
          )}
        </div>
      </div>

      {/* FY-Wise Closing Net Worth (click a bar to filter by FY) */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white">
            FY-Wise Closing Net Worth ({currency})
          </h3>
          <span className="text-[11px] text-slate-400">
            Click an FY bar to filter charts &amp; monthly table
          </span>
        </div>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={fySeries}
              onClick={(state) => {
                if (state && state.activeLabel) {
                  const fy = String(state.activeLabel);
                  setSelectedFy((prev) => (prev === fy ? "ALL" : fy));
                }
              }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="fy" stroke="#94a3b8" fontSize={11} />
              <YAxis stroke="#94a3b8" fontSize={11} tickFormatter={fmtAxis} width={68} />
              <Tooltip
                content={({ active, payload, label }) => (
                  <ChartTooltip
                    active={active}
                    label={String(label ?? "")}
                    payload={payload as never}
                    formatValue={fmtTooltipVal}
                    showTotal={false}
                  />
                )}
              />
              <Bar
                dataKey="net_worth"
                name={`Closing Net Worth (${currency})`}
                fill="#0ea5e9"
                radius={[4, 4, 0, 0]}
                className="cursor-pointer"
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Monthly Net Worth History Table */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-white">
              Monthly Net Worth Ledger ({tableRows.length})
            </h3>
            <p className="text-xs text-slate-400">
              Click column headers to sort or click any row to inspect its asset breakdown.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
              <input
                type="text"
                value={historySearch}
                onChange={(e) => setHistorySearch(e.target.value)}
                placeholder="Search month, FY, type..."
                className="rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-3 text-xs text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>
            <ExportCsvButton
              count={tableRows.length}
              onClick={() =>
                downloadCsv("wealth_history_monthly.csv", tableRows, [
                  { header: "Month", value: (r) => r.month },
                  { header: "Snapshot Date", value: (r) => r.snapshot_date },
                  { header: "FY", value: (r) => monthToFy(r.month) },
                  { header: "Provenance", value: (r) => r.provenance },
                  { header: "India Investments (INR)", value: (r) => r.india_investments_inr ?? 0 },
                  { header: "US Stocks (INR)", value: (r) => r.us_stocks_inr ?? 0 },
                  { header: "EPF (INR)", value: (r) => r.epf_inr ?? 0 },
                  { header: "Other Assets (INR)", value: (r) => r.other_assets_inr ?? 0 },
                  { header: "Gross Assets (INR)", value: (r) => r.gross_assets_inr },
                  { header: "Liabilities (INR)", value: (r) => r.total_liabilities_inr },
                  { header: "Net Worth (INR)", value: (r) => r.net_worth_inr },
                  { header: "MoM Change (INR)", value: (r) => r.mom_change_inr ?? "" },
                  { header: "MoM Change (%)", value: (r) => r.mom_change_pct ?? "" },
                ])
              }
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th
                  onClick={() => toggleHistorySort("month")}
                  className="cursor-pointer py-2 pr-3 hover:text-white"
                >
                  Month {renderSortIcon(historySort.key === "month", historySort.dir)}
                </th>
                <th
                  onClick={() => toggleHistorySort("provenance")}
                  className="cursor-pointer py-2 pr-3 hover:text-white"
                >
                  Provenance {renderSortIcon(historySort.key === "provenance", historySort.dir)}
                </th>
                <th
                  onClick={() => toggleHistorySort("gross_assets_inr")}
                  className="cursor-pointer py-2 pr-3 text-right hover:text-white"
                >
                  Gross Assets{" "}
                  {renderSortIcon(historySort.key === "gross_assets_inr", historySort.dir)}
                </th>
                <th
                  onClick={() => toggleHistorySort("total_liabilities_inr")}
                  className="cursor-pointer py-2 pr-3 text-right hover:text-white"
                >
                  Liabilities{" "}
                  {renderSortIcon(historySort.key === "total_liabilities_inr", historySort.dir)}
                </th>
                <th
                  onClick={() => toggleHistorySort("net_worth_inr")}
                  className="cursor-pointer py-2 pr-3 text-right hover:text-white"
                >
                  Net Worth {renderSortIcon(historySort.key === "net_worth_inr", historySort.dir)}
                </th>
                <th
                  onClick={() => toggleHistorySort("mom_change_inr")}
                  className="cursor-pointer py-2 pr-3 text-right hover:text-white"
                >
                  MoM Change {renderSortIcon(historySort.key === "mom_change_inr", historySort.dir)}
                </th>
                <th
                  onClick={() => toggleHistorySort("mom_change_pct")}
                  className="cursor-pointer py-2 text-right hover:text-white"
                >
                  MoM % {renderSortIcon(historySort.key === "mom_change_pct", historySort.dir)}
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {historyPager.pageItems.map((row) => {
                const isSelected = selectedPoint?.month === row.month;
                return (
                  <tr
                    key={row.month}
                    onClick={() => setSelectedMonth(row.month)}
                    className={`cursor-pointer transition ${
                      isSelected ? "bg-sky-500/10" : "hover:bg-slate-800/40"
                    }`}
                  >
                    <td className="py-2 pr-3 font-medium text-white">
                      {row.month}{" "}
                      <span className="text-[11px] text-slate-500">({monthToFy(row.month)})</span>
                    </td>
                    <td className="py-2 pr-3">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                          row.provenance === "ACTUAL"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "bg-slate-800 text-slate-300"
                        }`}
                      >
                        {row.provenance}
                      </span>
                    </td>
                    <td className="py-2 pr-3 text-right text-slate-200">
                      {fmtVal(row.gross_assets_inr)}
                    </td>
                    <td className="py-2 pr-3 text-right text-rose-400">
                      {fmtVal(row.total_liabilities_inr)}
                    </td>
                    <td className="py-2 pr-3 text-right font-semibold text-white">
                      {fmtVal(row.net_worth_inr)}
                    </td>
                    <td
                      className={`py-2 pr-3 text-right font-medium ${
                        (row.mom_change_inr ?? 0) >= 0 ? "text-emerald-400" : "text-rose-400"
                      }`}
                    >
                      {row.mom_change_inr !== null && row.mom_change_inr !== undefined
                        ? `${row.mom_change_inr >= 0 ? "+" : ""}${fmtVal(row.mom_change_inr)}`
                        : "—"}
                    </td>
                    <td
                      className={`py-2 text-right ${
                        (row.mom_change_pct ?? 0) >= 0 ? "text-emerald-400" : "text-rose-400"
                      }`}
                    >
                      {row.mom_change_pct !== null && row.mom_change_pct !== undefined
                        ? `${row.mom_change_pct >= 0 ? "+" : ""}${row.mom_change_pct}%`
                        : "—"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <TablePagination
          totalItems={tableRows.length}
          page={historyPager.page}
          pageSize={historyPager.pageSize}
          totalPages={historyPager.totalPages}
          startIdx={historyPager.startIdx}
          endIdx={historyPager.endIdx}
          onPageChange={historyPager.setPage}
          onPageSizeChange={historyPager.setPageSize}
        />
      </div>

      {/* Performance Attribution */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <h3 className="mb-4 text-sm font-semibold text-white">
            Wealth Creation Attribution (INR)
          </h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={filteredAttribution} layout="vertical" margin={{ left: 30 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis
                  type="number"
                  stroke="#94a3b8"
                  fontSize={11}
                  tickFormatter={(v) => `₹${Math.round(Number(v) / 1e5)}L`}
                />
                <YAxis
                  type="category"
                  dataKey="component"
                  stroke="#94a3b8"
                  fontSize={10}
                  width={150}
                />
                <Tooltip
                  content={({ active, payload, label }) => (
                    <ChartTooltip
                      active={active}
                      label={String(label ?? "")}
                      payload={payload as never}
                      formatValue={(v: number) => `₹${Math.round(v).toLocaleString("en-IN")}`}
                      showTotal={false}
                    />
                  )}
                />
                <Bar dataKey="amount_inr" name="Amount (INR)" fill="#10b981" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-semibold text-white">Attribution Breakdown</h3>
              {attribution.us_xirr_pct !== null && (
                <span className="rounded bg-emerald-500/20 px-2 py-0.5 text-xs font-medium text-emerald-300">
                  US Portfolio XIRR: {attribution.us_xirr_pct}%
                </span>
              )}
            </div>
            <div className="flex items-center gap-2">
              <select
                value={attrCategory}
                onChange={(e) => setAttrCategory(e.target.value)}
                className="rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
              >
                <option value="ALL">All Categories</option>
                {attrCategories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
              <ExportCsvButton
                count={filteredAttribution.length}
                onClick={() =>
                  downloadCsv("wealth_attribution.csv", filteredAttribution, [
                    { header: "Driver", value: (c) => c.component },
                    { header: "Category", value: (c) => c.category },
                    { header: "Amount (INR)", value: (c) => c.amount_inr },
                  ])
                }
              />
            </div>
          </div>
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th
                  onClick={() => toggleAttrSort("component")}
                  className="cursor-pointer py-2 pr-3 hover:text-white"
                >
                  Driver {renderSortIcon(attrSort.key === "component", attrSort.dir)}
                </th>
                <th
                  onClick={() => toggleAttrSort("category")}
                  className="cursor-pointer py-2 pr-3 hover:text-white"
                >
                  Category {renderSortIcon(attrSort.key === "category", attrSort.dir)}
                </th>
                <th
                  onClick={() => toggleAttrSort("amount_inr")}
                  className="cursor-pointer py-2 pr-3 text-right hover:text-white"
                >
                  Amount (INR) {renderSortIcon(attrSort.key === "amount_inr", attrSort.dir)}
                </th>
                <th className="py-2 text-right">Share</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {filteredAttribution.map((c) => {
                const share =
                  attribution.gross_assets_inr > 0
                    ? ((c.amount_inr / attribution.gross_assets_inr) * 100).toFixed(1)
                    : "0.0";
                return (
                  <tr key={c.component}>
                    <td className="py-2 pr-3 font-medium text-white">{c.component}</td>
                    <td className="py-2 pr-3 text-slate-400">{c.category}</td>
                    <td
                      className={`py-2 pr-3 text-right font-medium ${
                        c.amount_inr >= 0 ? "text-emerald-400" : "text-rose-400"
                      }`}
                    >
                      {`₹${Math.round(c.amount_inr).toLocaleString("en-IN")}`}
                    </td>
                    <td className="py-2 text-right text-slate-400">{share}%</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
