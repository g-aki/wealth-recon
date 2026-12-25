import { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Camera, TrendingUp } from "lucide-react";
import { ChartTooltip } from "../components/ChartTooltip";

interface HistoryPoint {
  month: string;
  snapshot_date: string;
  provenance: "ACTUAL" | "RECONSTRUCTED";
  gross_assets_inr: number;
  total_liabilities_inr: number;
  net_worth_inr: number;
  net_worth_usd: number;
}

interface WealthHistoryResponse {
  summary: {
    current_net_worth_inr: number;
    previous_month_net_worth_inr: number;
    mom_change_inr: number;
    yoy_change_inr: number | null;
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

export default function WealthHistoryPage({ userId }: { userId: number }) {
  const [rangeMode, setRangeMode] = useState<string>("12");
  const [fromFyYear, setFromFyYear] = useState<number>(2023);
  const [toFyYear, setToFyYear] = useState<number>(new Date().getMonth() >= 3 ? new Date().getFullYear() : new Date().getFullYear() - 1);
  const [currency, setCurrency] = useState<"INR" | "USD">("INR");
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
      const res = await fetch(`/api/wealth/snapshots/capture?user_id=${userId}&granularity=MONTHLY`, {
        method: "POST",
      });
      if (res.ok) {
        await loadAll();
      }
    } finally {
      setCapturing(false);
    }
  };

  if (loading) {
    return <div className="p-6 text-sm text-slate-400">Loading historical net worth & attribution...</div>;
  }

  if (error || !history || !attribution) {
    return <div className="p-6 text-sm text-rose-400">{error || "No wealth history available"}</div>;
  }

  const fmtVal = (inr: number) => {
    if (currency === "INR") {
      return `₹${Math.round(inr).toLocaleString("en-IN")}`;
    }
    const usd = inr / (history.summary.usd_inr_rate || 85);
    return `$${Math.round(usd).toLocaleString("en-US")}`;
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

  // Group monthly series into Indian Financial Years (Apr–Mar), taking the latest month's closing net worth per FY
  const fyMap = new Map<string, { fy: string; net_worth_inr: number; net_worth_usd: number }>();
  for (const pt of history.series) {
    const [yStr, mStr] = pt.month.split("-");
    const y = Number(yStr);
    const m = Number(mStr);
    if (!y || !m) continue;
    const fyStart = m >= 4 ? y : y - 1;
    const fyLabel = `FY ${fyStart}-${String(fyStart + 1).slice(-2)}`;
    fyMap.set(fyLabel, {
      fy: fyLabel,
      net_worth_inr: Math.round(pt.net_worth_inr),
      net_worth_usd: Math.round(pt.net_worth_usd),
    });
  }
  const fySeries = Array.from(fyMap.values());

  return (
    <div className="space-y-6">
      {/* Controls & KPIs */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <TrendingUp className="h-4 w-4 text-sky-400" />
          <h2 className="text-sm font-semibold text-white">Historical Net Worth & Performance Attribution</h2>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={rangeMode}
            onChange={(e) => setRangeMode(e.target.value)}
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
              className={`rounded-md px-2.5 py-1 ${currency === "INR" ? "bg-sky-600 text-white" : "text-slate-400"}`}
            >
              INR
            </button>
            <button
              onClick={() => setCurrency("USD")}
              className={`rounded-md px-2.5 py-1 ${currency === "USD" ? "bg-sky-600 text-white" : "text-slate-400"}`}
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

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs uppercase text-slate-400">Current Net Worth</div>
          <div className="mt-1 text-xl font-bold text-white">{fmtVal(history.summary.current_net_worth_inr)}</div>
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
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs uppercase text-slate-400">
            Period Change ({rangeMode === "custom_fy" ? `${history.series.length}M` : `${rangeMode}M`})
          </div>
          <div className="mt-1 text-xl font-bold text-sky-400">
            {history.summary.yoy_change_inr !== null ? fmtVal(history.summary.yoy_change_inr) : "—"}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="text-xs uppercase text-slate-400">Actual Snapshots Stored</div>
          <div className="mt-1 text-xl font-bold text-white">{history.summary.actual_snapshots_count}</div>
        </div>
      </div>

      {history.warnings.length > 0 && (
        <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">
          {history.warnings[0]}
        </div>
      )}

      {/* Net Worth Charts: Monthly Progression + FY-Wise Closing Net Worth */}
      <div className="space-y-6">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <h3 className="mb-4 text-sm font-semibold text-white">Net Worth Progression ({currency})</h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={history.series}>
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
                  dataKey={currency === "INR" ? "net_worth_inr" : "net_worth_usd"}
                  name={`Net Worth (${currency})`}
                  stroke="#0ea5e9"
                  fill="#0ea5e9"
                  fillOpacity={0.2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <h3 className="mb-4 text-sm font-semibold text-white">FY-Wise Closing Net Worth ({currency})</h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={fySeries}>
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
                  dataKey={currency === "INR" ? "net_worth_inr" : "net_worth_usd"}
                  name={`Closing Net Worth (${currency})`}
                  fill="#0ea5e9"
                  radius={[4, 4, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Performance Attribution */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <h3 className="mb-4 text-sm font-semibold text-white">Wealth Creation Attribution (INR)</h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={attribution.components} layout="vertical" margin={{ left: 30 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis
                  type="number"
                  stroke="#94a3b8"
                  fontSize={11}
                  tickFormatter={(v) => `₹${Math.round(Number(v) / 1e5)}L`}
                />
                <YAxis type="category" dataKey="component" stroke="#94a3b8" fontSize={10} width={150} />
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
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Attribution Breakdown</h3>
            {attribution.us_xirr_pct !== null && (
              <span className="rounded bg-emerald-500/20 px-2 py-0.5 text-xs font-medium text-emerald-300">
                US Portfolio XIRR: {attribution.us_xirr_pct}%
              </span>
            )}
          </div>
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-3">Driver</th>
                <th className="py-2 pr-3">Category</th>
                <th className="py-2 text-right">Amount (INR)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {attribution.components.map((c) => (
                <tr key={c.component}>
                  <td className="py-2 pr-3 font-medium text-white">{c.component}</td>
                  <td className="py-2 pr-3 text-slate-400">{c.category}</td>
                  <td
                    className={`py-2 text-right font-medium ${
                      c.amount_inr >= 0 ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {`₹${Math.round(c.amount_inr).toLocaleString("en-IN")}`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
