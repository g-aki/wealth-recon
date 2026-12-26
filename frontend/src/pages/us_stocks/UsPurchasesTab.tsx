import { BarChart3 } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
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
} from "../../components/ChartTooltip";
import ExportCsvButton from "../../components/ExportCsvButton";
import MultiSelectDropdown from "../../components/MultiSelectDropdown";
import { fmtINR, fmtNum, fmtUSD } from "../../types";
import { downloadCsv } from "../../utils/csvExport";

const SYMBOL_BAR_COLORS = ["#38bdf8", "#34d399", "#fbbf24", "#a78bfa", "#f472b6", "#fb7185", "#2dd4bf"];

export interface YearlyTotalRow {
  year: string;
  lots_count: number;
  shares: number;
  cost_basis: number;
  market_value: number;
  gain_loss: number;
  return_pct: number;
}

export interface YearlyStockRow {
  year: string;
  symbol: string;
  lots_count: number;
  shares: number;
  avg_cost: number;
  cost_basis: number;
  market_value: number;
  gain_loss: number;
  return_pct: number;
}

export function UsPurchasesTab({
  displayCurrency,
  isInr,
  subTab,
  groupBySymbol,
  setGroupBySymbol,
  yearlyPeriodMode,
  setYearlyPeriodMode,
  yearlyView,
  setYearlyView,
  yearlyMetric,
  setYearlyMetric,
  allSymbols,
  yearlySymbolFilter,
  setYearlySymbolFilter,
  yearlyTotalRows,
  yearlyStockRows,
  yearlyChartData,
}: {
  displayCurrency: "USD" | "INR";
  isInr: boolean;
  subTab: "positions" | "lots";
  groupBySymbol: boolean;
  setGroupBySymbol: (fn: (v: boolean) => boolean) => void;
  yearlyPeriodMode: "calendar" | "fy";
  setYearlyPeriodMode: (m: "calendar" | "fy") => void;
  yearlyView: "stock" | "total";
  setYearlyView: (v: "stock" | "total") => void;
  yearlyMetric: "cost" | "market";
  setYearlyMetric: (m: "cost" | "market") => void;
  allSymbols: string[];
  yearlySymbolFilter: string[];
  setYearlySymbolFilter: (s: string[]) => void;
  yearlyTotalRows: YearlyTotalRow[];
  yearlyStockRows: YearlyStockRow[];
  yearlyChartData: Record<string, string | number>[];
}) {
  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <BarChart3 className="h-4 w-4 text-sky-400" />
          <h2 className="text-sm font-semibold text-white">
            Year-Wise US Stock Purchases (Based on Lot Acquisition Date)
          </h2>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {subTab === "positions" && (
            <button
              type="button"
              onClick={() => setGroupBySymbol((v) => !v)}
              className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                groupBySymbol
                  ? "border-sky-500/60 bg-sky-500/15 text-sky-300"
                  : "border-slate-700 bg-slate-950 text-slate-300 hover:text-white"
              }`}
            >
              {groupBySymbol ? "Grouped by Symbol" : "Group by Symbol"}
            </button>
          )}
          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1">
            <button
              onClick={() => setYearlyPeriodMode("calendar")}
              className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                yearlyPeriodMode === "calendar" ? "bg-emerald-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              Calendar Year
            </button>
            <button
              onClick={() => setYearlyPeriodMode("fy")}
              className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                yearlyPeriodMode === "fy" ? "bg-emerald-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              FY (Apr–Mar)
            </button>
          </div>

          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1">
            <button
              onClick={() => setYearlyView("stock")}
              className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                yearlyView === "stock" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              Stock-Wise
            </button>
            <button
              onClick={() => setYearlyView("total")}
              className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                yearlyView === "total" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              Total by Year
            </button>
          </div>

          {yearlyView === "stock" && (
            <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1">
              <button
                onClick={() => setYearlyMetric("cost")}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                  yearlyMetric === "cost" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
                }`}
              >
                Cost Basis
              </button>
              <button
                onClick={() => setYearlyMetric("market")}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                  yearlyMetric === "market" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
                }`}
              >
                Market Value
              </button>
            </div>
          )}

          <MultiSelectDropdown
            label="Stock"
            options={allSymbols.map((sym) => ({ value: sym, label: sym }))}
            selected={yearlySymbolFilter}
            onChange={setYearlySymbolFilter}
          />

          <ExportCsvButton
            count={yearlyView === "total" ? yearlyTotalRows.length : yearlyStockRows.length}
            onClick={() =>
              yearlyView === "total"
                ? downloadCsv(
                    yearlyPeriodMode === "fy" ? "us_fy_purchases_total" : "us_yearly_purchases_total",
                    yearlyTotalRows,
                    [
                      { header: yearlyPeriodMode === "fy" ? "Financial Year" : "Year", value: (r) => r.year },
                      { header: "Lots", value: (r) => r.lots_count },
                      { header: "Shares", value: (r) => r.shares.toFixed(4) },
                      { header: `Cost Basis (${displayCurrency})`, value: (r) => r.cost_basis.toFixed(2) },
                      { header: `Market Value (${displayCurrency})`, value: (r) => r.market_value.toFixed(2) },
                      { header: `Gain/Loss (${displayCurrency})`, value: (r) => r.gain_loss.toFixed(2) },
                      { header: "Return (%)", value: (r) => r.return_pct.toFixed(2) },
                    ]
                  )
                : downloadCsv(
                    yearlyPeriodMode === "fy" ? "us_fy_purchases_stock_wise" : "us_yearly_purchases_stock_wise",
                    yearlyStockRows,
                    [
                      { header: yearlyPeriodMode === "fy" ? "Financial Year" : "Year", value: (r) => r.year },
                      { header: "Symbol", value: (r) => r.symbol },
                      { header: "Lots", value: (r) => r.lots_count },
                      { header: "Shares", value: (r) => r.shares.toFixed(4) },
                      { header: `Avg Cost/Sh (${displayCurrency})`, value: (r) => r.avg_cost.toFixed(4) },
                      { header: `Cost Basis (${displayCurrency})`, value: (r) => r.cost_basis.toFixed(2) },
                      { header: `Market Value (${displayCurrency})`, value: (r) => r.market_value.toFixed(2) },
                      { header: `Gain/Loss (${displayCurrency})`, value: (r) => r.gain_loss.toFixed(2) },
                      { header: "Return (%)", value: (r) => r.return_pct.toFixed(2) },
                    ]
                  )
            }
          />
        </div>
      </div>

      <div className="h-72 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={yearlyChartData} margin={{ top: 10, right: 16, left: 8, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke={CHART_GRID_STROKE} />
            <XAxis dataKey="year" stroke={CHART_AXIS_STROKE} fontSize={12} />
            <YAxis
              stroke={CHART_AXIS_STROKE}
              fontSize={12}
              tickFormatter={(v) => {
                const n = Number(v);
                if (isInr) {
                  return n >= 100000 ? `₹${(n / 100000).toFixed(1)}L` : `₹${Math.round(n / 1000)}k`;
                }
                return `$${Math.round(n / 1000)}k`;
              }}
            />
            <Tooltip
              cursor={{ fill: CHART_CURSOR_FILL }}
              content={({ active, payload, label }) => (
                <ChartTooltip
                  active={active}
                  payload={payload as never}
                  label={label}
                  formatValue={(v) => (isInr ? fmtINR(v) : fmtUSD(v))}
                  showPercent={yearlyView !== "total"}
                  showTotal={yearlyView !== "total"}
                />
              )}
            />
            <Legend wrapperStyle={{ fontSize: "12px" }} />
            {yearlyView === "total" ? (
              <>
                <Bar dataKey="Cost Basis" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Market Value" fill="#34d399" radius={[4, 4, 0, 0]} />
              </>
            ) : (
              (yearlySymbolFilter.length > 0 ? yearlySymbolFilter : allSymbols).map((sym, idx) => (
                <Bar
                  key={sym}
                  dataKey={sym}
                  stackId="a"
                  fill={SYMBOL_BAR_COLORS[idx % SYMBOL_BAR_COLORS.length]}
                  radius={
                    idx === (yearlySymbolFilter.length > 0 ? yearlySymbolFilter : allSymbols).length - 1
                      ? [4, 4, 0, 0]
                      : [0, 0, 0, 0]
                  }
                />
              ))
            )}
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="overflow-x-auto">
        {yearlyView === "total" ? (
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="pb-2.5 font-medium">Year</th>
                <th className="pb-2.5 text-right font-medium">Lots</th>
                <th className="pb-2.5 text-right font-medium">Shares Purchased</th>
                <th className="pb-2.5 text-right font-medium">Cost Basis ({displayCurrency})</th>
                <th className="pb-2.5 text-right font-medium">Market Value ({displayCurrency})</th>
                <th className="pb-2.5 text-right font-medium">Gain / Loss</th>
                <th className="pb-2.5 text-right font-medium">Return %</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {yearlyTotalRows.map((r) => (
                <tr key={r.year} className="hover:bg-slate-800/30">
                  <td className="py-2.5 font-semibold text-white">{r.year}</td>
                  <td className="py-2.5 text-right text-slate-300">{r.lots_count}</td>
                  <td className="py-2.5 text-right text-slate-300">{fmtNum(r.shares, 4)}</td>
                  <td className="py-2.5 text-right text-slate-300">{isInr ? fmtINR(r.cost_basis) : fmtUSD(r.cost_basis)}</td>
                  <td className="py-2.5 text-right font-medium text-white">{isInr ? fmtINR(r.market_value) : fmtUSD(r.market_value)}</td>
                  <td
                    className={`py-2.5 text-right font-medium ${
                      r.gain_loss >= 0 ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {isInr ? fmtINR(r.gain_loss) : fmtUSD(r.gain_loss)}
                  </td>
                  <td
                    className={`py-2.5 text-right font-medium ${
                      r.return_pct >= 0 ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {r.return_pct >= 0 ? "+" : ""}
                    {r.return_pct.toFixed(2)}%
                  </td>
                </tr>
              ))}
            </tbody>
            <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
              <tr>
                <td className="py-2.5 text-xs uppercase text-slate-400">
                  Total ({yearlyTotalRows.length} yrs)
                </td>
                <td className="py-2.5 text-right text-slate-200">
                  {yearlyTotalRows.reduce((a, r) => a + r.lots_count, 0)}
                </td>
                <td className="py-2.5 text-right text-slate-200">
                  {fmtNum(yearlyTotalRows.reduce((a, r) => a + r.shares, 0), 4)}
                </td>
                <td className="py-2.5 text-right text-slate-200">
                  {(isInr ? fmtINR : fmtUSD)(yearlyTotalRows.reduce((a, r) => a + r.cost_basis, 0))}
                </td>
                <td className="py-2.5 text-right text-white">
                  {(isInr ? fmtINR : fmtUSD)(yearlyTotalRows.reduce((a, r) => a + r.market_value, 0))}
                </td>
                <td className="py-2.5 text-right text-emerald-400">
                  {(isInr ? fmtINR : fmtUSD)(yearlyTotalRows.reduce((a, r) => a + r.gain_loss, 0))}
                </td>
                <td className="py-2.5 text-right text-slate-300">—</td>
              </tr>
            </tfoot>
          </table>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="pb-2.5 font-medium">Year</th>
                <th className="pb-2.5 font-medium">Symbol</th>
                <th className="pb-2.5 text-right font-medium">Lots</th>
                <th className="pb-2.5 text-right font-medium">Shares</th>
                <th className="pb-2.5 text-right font-medium">Avg Cost/Sh</th>
                <th className="pb-2.5 text-right font-medium">Cost Basis ({displayCurrency})</th>
                <th className="pb-2.5 text-right font-medium">Market Value ({displayCurrency})</th>
                <th className="pb-2.5 text-right font-medium">Gain / Loss</th>
                <th className="pb-2.5 text-right font-medium">Return %</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {yearlyStockRows.map((r) => (
                <tr key={`${r.year}-${r.symbol}`} className="hover:bg-slate-800/30">
                  <td className="py-2.5 font-medium text-slate-300">{r.year}</td>
                  <td className="py-2.5 font-semibold text-white">{r.symbol}</td>
                  <td className="py-2.5 text-right text-slate-300">{r.lots_count}</td>
                  <td className="py-2.5 text-right text-slate-300">{fmtNum(r.shares, 4)}</td>
                  <td className="py-2.5 text-right text-slate-300">{(isInr ? fmtINR : fmtUSD)(r.avg_cost)}</td>
                  <td className="py-2.5 text-right text-slate-300">{(isInr ? fmtINR : fmtUSD)(r.cost_basis)}</td>
                  <td className="py-2.5 text-right font-medium text-white">{(isInr ? fmtINR : fmtUSD)(r.market_value)}</td>
                  <td
                    className={`py-2.5 text-right font-medium ${
                      r.gain_loss >= 0 ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {(isInr ? fmtINR : fmtUSD)(r.gain_loss)}
                  </td>
                  <td
                    className={`py-2.5 text-right font-medium ${
                      r.return_pct >= 0 ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {r.return_pct >= 0 ? "+" : ""}
                    {r.return_pct.toFixed(2)}%
                  </td>
                </tr>
              ))}
            </tbody>
            <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
              <tr>
                <td colSpan={2} className="py-2.5 text-xs uppercase text-slate-400">
                  Total ({yearlyStockRows.length} rows)
                </td>
                <td className="py-2.5 text-right text-slate-200">
                  {yearlyStockRows.reduce((a, r) => a + r.lots_count, 0)}
                </td>
                <td className="py-2.5 text-right text-slate-200">
                  {fmtNum(yearlyStockRows.reduce((a, r) => a + r.shares, 0), 4)}
                </td>
                <td />
                <td className="py-2.5 text-right text-slate-200">
                  {(isInr ? fmtINR : fmtUSD)(yearlyStockRows.reduce((a, r) => a + r.cost_basis, 0))}
                </td>
                <td className="py-2.5 text-right text-white">
                  {(isInr ? fmtINR : fmtUSD)(yearlyStockRows.reduce((a, r) => a + r.market_value, 0))}
                </td>
                <td className="py-2.5 text-right text-emerald-400">
                  {(isInr ? fmtINR : fmtUSD)(yearlyStockRows.reduce((a, r) => a + r.gain_loss, 0))}
                </td>
                <td className="py-2.5 text-right text-slate-300">—</td>
              </tr>
            </tfoot>
          </table>
        )}
      </div>
    </section>
  );
}
