import { useMemo, useState } from "react";
import { BarChart3 } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BrokerTabId, Transaction, fmtINR } from "../types";
import { downloadCsv } from "../utils/csvExport";
import {
  CHART_AXIS_STROKE,
  CHART_CURSOR_FILL,
  CHART_GRID_STROKE,
  ChartTooltip,
} from "./ChartTooltip";
import ExportCsvButton from "./ExportCsvButton";
import MultiSelectDropdown from "./MultiSelectDropdown";
import { CollapseToggleButton, TablePagination, usePagination } from "./TablePagination";

interface IndianYearlyPurchasesSectionProps {
  activeBroker: BrokerTabId;
  transactions: Transaction[];
}

const ASSET_COLORS: Record<string, string> = {
  Equity: "#0ea5e9",
  "Mutual Fund": "#10b981",
  ETF: "#a855f7",
  Bond: "#f59e0b",
};

const BROKER_COLORS: Record<string, string> = {
  Groww: "#10b981",
  "Paytm Money": "#0ea5e9",
  Zerodha: "#f59e0b",
  "CAMS (RTA)": "#a855f7",
};

const BROKER_LABELS: Record<BrokerTabId, string> = {
  all: "Indian Broker",
  groww: "Groww",
  paytm: "Paytm Money",
  zerodha: "Zerodha",
  cams: "CAMS (RTA)",
  cdsl_cas: "CDSL CAS (Depository)",
};

function toIndianFy(dateStr: string): string {
  const y = Number(dateStr.slice(0, 4));
  const m = Number(dateStr.slice(5, 7));
  if (!y || !m) return "Unknown";
  const fyStart = m >= 4 ? y : y - 1;
  return `FY ${fyStart}-${String(fyStart + 1).slice(-2)}`;
}

function formatCompactInrAxis(v: number): string {
  const abs = Math.abs(v);
  if (abs >= 1e7) return `₹${(v / 1e7).toFixed(1)}Cr`;
  if (abs >= 1e5) return `₹${(v / 1e5).toFixed(1)}L`;
  if (abs >= 1e3) return `₹${(v / 1e3).toFixed(0)}k`;
  return `₹${Math.round(v)}`;
}

export default function IndianYearlyPurchasesSection({
  activeBroker,
  transactions,
}: IndianYearlyPurchasesSectionProps) {
  const [periodMode, setPeriodMode] = useState<"fy" | "calendar">("fy");
  const [viewMode, setViewMode] = useState<"asset" | "broker" | "total">("asset");
  const [metric, setMetric] = useState<"all" | "buys" | "sells" | "net">("buys");
  const [assetFilter, setAssetFilter] = useState<string[]>([]);
  const [brokerFilter, setBrokerFilter] = useState<string[]>([]);
  const [tableExpanded, setTableExpanded] = useState(true);

  const scopedTransactions = useMemo(() => {
    const paytmEqKeys = new Set<string>();
    for (const t of transactions) {
      if (t.source_system === "Paytm_EQ") {
        paytmEqKeys.add(`${t.execution_date}|${t.isin ?? ""}|${t.transaction_type}`);
      }
    }

    const out: { tx: Transaction; brokerLabel: string }[] = [];
    for (const t of transactions) {
      if (!t.execution_date || t.execution_date.length < 7) continue;
      const ss = t.source_system;
      let brokerLabel = "";
      if (ss === "Groww") {
        if (activeBroker !== "all" && activeBroker !== "groww") continue;
        brokerLabel = "Groww";
      } else if (ss === "Paytm_EQ") {
        if (activeBroker !== "all" && activeBroker !== "paytm") continue;
        brokerLabel = "Paytm Money";
      } else if (ss === "Paytm_ATS") {
        if (activeBroker !== "all" && activeBroker !== "paytm") continue;
        const key = `${t.execution_date}|${t.isin ?? ""}|${t.transaction_type}`;
        if (paytmEqKeys.has(key)) continue;
        brokerLabel = "Paytm Money";
      } else if (ss === "Paytm_PDF" && t.asset_class === "Mutual Fund") {
        if (activeBroker !== "all" && activeBroker !== "paytm") continue;
        brokerLabel = "Paytm Money";
      } else if (ss === "Zerodha") {
        if (activeBroker !== "all" && activeBroker !== "zerodha") continue;
        brokerLabel = "Zerodha";
      } else if (ss === "CAMS_PDF" && t.asset_class === "Mutual Fund") {
        if (activeBroker !== "cams") continue;
        brokerLabel = "CAMS (RTA)";
      } else if (ss === "CDSL_CAS") {
        if (activeBroker !== "cdsl_cas") continue;
        brokerLabel = "CDSL CAS (Depository)";
      } else {
        continue;
      }

      const tt = (t.transaction_type || "").toUpperCase();
      if (tt !== "BUY" && tt !== "SELL") continue;
      out.push({ tx: t, brokerLabel });
    }
    return out;
  }, [transactions, activeBroker]);

  const allAssets = useMemo(
    () => Array.from(new Set(scopedTransactions.map((r) => r.tx.asset_class))).sort(),
    [scopedTransactions]
  );
  const allBrokers = useMemo(
    () => Array.from(new Set(scopedTransactions.map((r) => r.brokerLabel))).sort(),
    [scopedTransactions]
  );

  const filteredTransactions = useMemo(
    () =>
      scopedTransactions.filter(({ tx, brokerLabel }) => {
        if (assetFilter.length > 0 && !assetFilter.includes(tx.asset_class)) return false;
        if (brokerFilter.length > 0 && !brokerFilter.includes(brokerLabel)) return false;
        return true;
      }),
    [scopedTransactions, assetFilter, brokerFilter]
  );

  const { totalRows, breakdownRows, chartData, stackKeys } = useMemo(() => {
    const getPeriod = (dt: string) =>
      periodMode === "fy" ? toIndianFy(dt) : dt.slice(0, 4);

    type Agg = {
      period: string;
      group: string;
      buyOrders: number;
      sellOrders: number;
      buyAmount: number;
      sellAmount: number;
      netAmount: number;
    };

    const totalMap = new Map<string, Agg>();
    const groupMap = new Map<string, Agg>();
    const groupNames = new Set<string>();

    for (const { tx, brokerLabel } of filteredTransactions) {
      const period = getPeriod(tx.execution_date);
      const amt = Number(tx.gross_amount || 0);
      const isBuy = (tx.transaction_type || "").toUpperCase() === "BUY";
      const grp = viewMode === "broker" ? brokerLabel : tx.asset_class;
      groupNames.add(grp);

      const tot = totalMap.get(period) ?? {
        period,
        group: "All",
        buyOrders: 0,
        sellOrders: 0,
        buyAmount: 0,
        sellAmount: 0,
        netAmount: 0,
      };
      if (isBuy) {
        tot.buyOrders += 1;
        tot.buyAmount += amt;
        tot.netAmount += amt;
      } else {
        tot.sellOrders += 1;
        tot.sellAmount += amt;
        tot.netAmount -= amt;
      }
      totalMap.set(period, tot);

      const gKey = `${period}__${grp}`;
      const gAgg = groupMap.get(gKey) ?? {
        period,
        group: grp,
        buyOrders: 0,
        sellOrders: 0,
        buyAmount: 0,
        sellAmount: 0,
        netAmount: 0,
      };
      if (isBuy) {
        gAgg.buyOrders += 1;
        gAgg.buyAmount += amt;
        gAgg.netAmount += amt;
      } else {
        gAgg.sellOrders += 1;
        gAgg.sellAmount += amt;
        gAgg.netAmount -= amt;
      }
      groupMap.set(gKey, gAgg);
    }

    const sortedPeriods = Array.from(totalMap.keys()).sort();
    const sortedGroups = Array.from(groupNames).sort();
    const totRows = sortedPeriods.map((p) => totalMap.get(p)!);
    const brkRows = Array.from(groupMap.values()).sort((a, b) =>
      a.period === b.period ? b.buyAmount - a.buyAmount : a.period.localeCompare(b.period)
    );

    const chart = sortedPeriods.map((period) => {
      const row: Record<string, string | number> = { period };
      if (viewMode === "total") {
        const t = totalMap.get(period)!;
        if (metric === "all" || metric === "buys") {
          row["Gross Buys"] = Math.round(t.buyAmount * 100) / 100;
        }
        if (metric === "all" || metric === "sells") {
          row["Sells"] = Math.round(t.sellAmount * 100) / 100;
        }
        if (metric === "all" || metric === "net") {
          row["Net Invested"] = Math.round(t.netAmount * 100) / 100;
        }
      } else {
        for (const g of sortedGroups) {
          const item = groupMap.get(`${period}__${g}`);
          const val = !item
            ? 0
            : metric === "sells"
            ? item.sellAmount
            : metric === "net"
            ? item.netAmount
            : item.buyAmount;
          row[g] = Math.round(val * 100) / 100;
        }
      }
      return row;
    });

    const totalKeys: string[] = [];
    if (metric === "all" || metric === "buys") totalKeys.push("Gross Buys");
    if (metric === "all" || metric === "sells") totalKeys.push("Sells");
    if (metric === "all" || metric === "net") totalKeys.push("Net Invested");

    return {
      totalRows: totRows,
      breakdownRows: brkRows,
      chartData: chart,
      stackKeys: viewMode === "total" ? totalKeys : sortedGroups,
    };
  }, [filteredTransactions, periodMode, viewMode, metric]);

  const activeRows = viewMode === "total" ? totalRows : breakdownRows;
  const pager = usePagination(activeRows, 25);

  const { grandTotalBuys, grandTotalSells, grandTotalNet } = useMemo(
    () => ({
      grandTotalBuys: totalRows.reduce((acc, r) => acc + r.buyAmount, 0),
      grandTotalSells: totalRows.reduce((acc, r) => acc + r.sellAmount, 0),
      grandTotalNet: totalRows.reduce((acc, r) => acc + r.netAmount, 0),
    }),
    [totalRows]
  );

  if (scopedTransactions.length === 0) return null;

  const colorForKey = (k: string): string => {
    if (k === "Gross Buys") return "#0ea5e9";
    if (k === "Sells") return "#f43f5e";
    if (k === "Net Invested") return "#10b981";
    return (viewMode === "broker" ? BROKER_COLORS[k] : ASSET_COLORS[k]) ?? "#38bdf8";
  };

  const activeMetricTotal =
    metric === "sells"
      ? grandTotalSells
      : metric === "net"
      ? grandTotalNet
      : grandTotalBuys;

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <BarChart3 className="h-4 w-4 text-sky-400" />
          <h2 className="text-sm font-semibold text-white">
            Year-Wise {BROKER_LABELS[activeBroker]} Purchases (Based on Execution Date)
          </h2>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1">
            <button
              type="button"
              onClick={() => setPeriodMode("calendar")}
              className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                periodMode === "calendar"
                  ? "bg-emerald-600 text-white"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Calendar Year
            </button>
            <button
              type="button"
              onClick={() => setPeriodMode("fy")}
              className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                periodMode === "fy"
                  ? "bg-emerald-600 text-white"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              FY (Apr–Mar)
            </button>
          </div>

          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1">
            <button
              type="button"
              onClick={() => {
                setViewMode("asset");
                if (metric === "all") setMetric("buys");
              }}
              className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                viewMode === "asset"
                  ? "bg-sky-600 text-white"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Asset-Wise
            </button>
            {activeBroker === "all" && (
              <button
                type="button"
                onClick={() => {
                  setViewMode("broker");
                  if (metric === "all") setMetric("buys");
                }}
                className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                  viewMode === "broker"
                    ? "bg-sky-600 text-white"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                Broker-Wise
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setViewMode("total");
                setMetric("all");
              }}
              className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                viewMode === "total"
                  ? "bg-sky-600 text-white"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Total by Year
            </button>
          </div>

          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1">
            {viewMode === "total" && (
              <button
                type="button"
                onClick={() => setMetric("all")}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                  metric === "all"
                    ? "bg-indigo-600 text-white"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                All
              </button>
            )}
            <button
              type="button"
              onClick={() => setMetric("buys")}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                metric === "buys"
                  ? "bg-indigo-600 text-white"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Buys
            </button>
            <button
              type="button"
              onClick={() => setMetric("sells")}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                metric === "sells"
                  ? "bg-indigo-600 text-white"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Sells
            </button>
            <button
              type="button"
              onClick={() => setMetric("net")}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                metric === "net"
                  ? "bg-indigo-600 text-white"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Net
            </button>
          </div>

          <MultiSelectDropdown
            label="Asset"
            options={allAssets.map((a) => ({ value: a, label: a }))}
            selected={assetFilter}
            onChange={setAssetFilter}
          />

          {activeBroker === "all" && allBrokers.length > 1 && (
            <MultiSelectDropdown
              label="Broker"
              options={allBrokers.map((b) => ({ value: b, label: b }))}
              selected={brokerFilter}
              onChange={setBrokerFilter}
            />
          )}

          <ExportCsvButton
            count={activeRows.length}
            onClick={() =>
              downloadCsv(
                `indian_${activeBroker}_${periodMode}_${viewMode}_purchases`,
                activeRows,
                [
                  {
                    header: periodMode === "fy" ? "Financial Year" : "Year",
                    value: (r) => r.period,
                  },
                  {
                    header: viewMode === "broker" ? "Broker" : "Asset Class",
                    value: (r) => r.group,
                  },
                  { header: "Buy Orders", value: (r) => r.buyOrders },
                  { header: "Sell Orders", value: (r) => r.sellOrders },
                  { header: "Gross Buys (INR)", value: (r) => r.buyAmount.toFixed(2) },
                  { header: "Sells (INR)", value: (r) => r.sellAmount.toFixed(2) },
                  { header: "Net Invested (INR)", value: (r) => r.netAmount.toFixed(2) },
                ]
              )
            }
          />
        </div>
      </div>

      {/* Stacked Bar Chart */}
      <div className="h-72 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={chartData} margin={{ top: 10, right: 16, left: 8, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke={CHART_GRID_STROKE} />
            <XAxis dataKey="period" stroke={CHART_AXIS_STROKE} fontSize={12} />
            <YAxis
              stroke={CHART_AXIS_STROKE}
              fontSize={12}
              tickFormatter={(v) => formatCompactInrAxis(Number(v))}
            />
            <ReferenceLine y={0} stroke="rgba(148, 163, 184, 0.45)" />
            <Tooltip
              cursor={{ fill: CHART_CURSOR_FILL }}
              content={({ active, payload, label }) => (
                <ChartTooltip
                  active={active}
                  payload={payload as never}
                  label={label}
                  formatValue={fmtINR}
                  showPercent={viewMode !== "total"}
                  showTotal={viewMode !== "total"}
                  headerRight={
                    viewMode === "total"
                      ? (items) => {
                          const buys = Number(items.find((p) => p.dataKey === "Gross Buys")?.value ?? 0);
                          const sells = Number(items.find((p) => p.dataKey === "Sells")?.value ?? 0);
                          return buys > 0 && sells > 0
                            ? `Sell/Buy: ${((sells / buys) * 100).toFixed(1)}%`
                            : null;
                        }
                      : undefined
                  }
                />
              )}
            />
            <Legend wrapperStyle={{ fontSize: "12px" }} />
            {stackKeys.map((key) => (
              <Bar
                key={key}
                dataKey={key}
                stackId={viewMode === "total" ? undefined : "stack"}
                fill={colorForKey(key)}
                radius={viewMode === "total" ? [4, 4, 0, 0] : undefined}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* Overall % Mix Pill Bar */}
      {stackKeys.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-slate-400 font-medium">
            {viewMode === "total" ? "Overall Totals:" : "Overall Mix:"}
          </span>
          {viewMode === "total" ? (
            <>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-800 bg-slate-950/60 px-2.5 py-0.5 text-slate-300">
                <span className="h-2 w-2 rounded-full bg-sky-500" />
                <span>Buys:</span>
                <span className="font-semibold text-white">{fmtINR(grandTotalBuys)}</span>
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-800 bg-slate-950/60 px-2.5 py-0.5 text-slate-300">
                <span className="h-2 w-2 rounded-full bg-rose-500" />
                <span>Sells:</span>
                <span className="font-semibold text-white">{fmtINR(grandTotalSells)}</span>
                {grandTotalBuys > 0 && (
                  <span className="text-slate-400">
                    ({((grandTotalSells / grandTotalBuys) * 100).toFixed(1)}%)
                  </span>
                )}
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-800 bg-slate-950/60 px-2.5 py-0.5 text-slate-300">
                <span className="h-2 w-2 rounded-full bg-emerald-500" />
                <span>Net:</span>
                <span className="font-semibold text-white">{fmtINR(grandTotalNet)}</span>
                {grandTotalBuys > 0 && (
                  <span className="text-slate-400">
                    ({((grandTotalNet / grandTotalBuys) * 100).toFixed(1)}%)
                  </span>
                )}
              </span>
            </>
          ) : (
            stackKeys.map((key) => {
              const sumForKey = chartData.reduce((acc, row) => acc + Number(row[key] ?? 0), 0);
              const allSum = chartData.reduce(
                (acc, row) =>
                  acc + stackKeys.reduce((s, k) => s + Math.abs(Number(row[k] ?? 0)), 0),
                0
              );
              const pct = allSum > 0 ? (Math.abs(sumForKey) / allSum) * 100 : 0;
              return (
                <span
                  key={key}
                  className="inline-flex items-center gap-1.5 rounded-full border border-slate-800 bg-slate-950/60 px-2.5 py-0.5 text-slate-300"
                >
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{ backgroundColor: colorForKey(key) }}
                  />
                  <span>{key}:</span>
                  <span className="font-semibold text-white">{pct.toFixed(1)}%</span>
                </span>
              );
            })
          )}
        </div>
      )}

      {/* Breakdown Table */}
      <div className="space-y-3 border-t border-slate-800 pt-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-xs font-medium text-slate-400">
            Year-Wise Purchase Summary ({activeRows.length} rows • Buys:{" "}
            <span className="text-sky-300 font-semibold">{fmtINR(grandTotalBuys)}</span> • Sells:{" "}
            <span className="text-rose-300 font-semibold">{fmtINR(grandTotalSells)}</span> • Net:{" "}
            <span className="text-emerald-400 font-semibold">{fmtINR(grandTotalNet)}</span>)
          </div>
          <CollapseToggleButton
            expanded={tableExpanded}
            onToggle={() => setTableExpanded((v) => !v)}
          />
        </div>

        {tableExpanded && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-2.5 font-medium">
                    {periodMode === "fy" ? "Financial Year" : "Year"}
                  </th>
                  {viewMode !== "total" && (
                    <th className="pb-2.5 font-medium">
                      {viewMode === "broker" ? "Broker" : "Asset Class"}
                    </th>
                  )}
                  <th className="pb-2.5 text-right font-medium">Buy Orders</th>
                  <th className="pb-2.5 text-right font-medium">Sell Orders</th>
                  <th className="pb-2.5 text-right font-medium">Gross Buys</th>
                  <th className="pb-2.5 text-right font-medium">Sells</th>
                  <th className="pb-2.5 text-right font-medium">Net Invested</th>
                  <th className="pb-2.5 text-right font-medium">Share %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {pager.pageItems.map((r, idx) => {
                  const rowMetricVal =
                    metric === "sells"
                      ? r.sellAmount
                      : metric === "net"
                      ? r.netAmount
                      : r.buyAmount;
                  const sharePct =
                    activeMetricTotal !== 0 ? (rowMetricVal / activeMetricTotal) * 100 : 0;
                  return (
                    <tr key={`${r.period}-${r.group}-${idx}`} className="hover:bg-slate-800/30">
                      <td className="py-2 pr-3 font-medium text-white">{r.period}</td>
                      {viewMode !== "total" && (
                        <td className="py-2 pr-3 text-xs text-slate-300">
                          <span className="inline-flex items-center gap-1.5">
                            <span
                              className="h-2 w-2 rounded-full"
                              style={{ backgroundColor: colorForKey(r.group) }}
                            />
                            {r.group}
                          </span>
                        </td>
                      )}
                      <td className="py-2 text-right text-slate-300">{r.buyOrders}</td>
                      <td className="py-2 text-right text-slate-400">{r.sellOrders}</td>
                      <td className="py-2 text-right font-medium text-sky-300">
                        {fmtINR(r.buyAmount)}
                      </td>
                      <td className="py-2 text-right text-rose-300">
                        {r.sellAmount > 0 ? fmtINR(r.sellAmount) : "—"}
                      </td>
                      <td
                        className={`py-2 text-right font-medium ${
                          r.netAmount >= 0 ? "text-emerald-400" : "text-rose-400"
                        }`}
                      >
                        {fmtINR(r.netAmount)}
                      </td>
                      <td className="py-2 text-right text-slate-400">
                        {sharePct.toFixed(1)}%
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <TablePagination
              page={pager.page}
              pageSize={pager.pageSize}
              totalPages={pager.totalPages}
              totalItems={pager.totalItems}
              startIdx={pager.startIdx}
              endIdx={pager.endIdx}
              onPageChange={pager.setPage}
              onPageSizeChange={pager.setPageSize}
            />
          </div>
        )}
      </div>
    </section>
  );
}
