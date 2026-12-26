import { Layers } from "lucide-react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { ChartTooltip } from "../../components/ChartTooltip";
import { fmtUSD } from "../../types";

export interface UsAllocChartItem {
  name: string;
  value: number;
  invested: number;
  pnl: number;
  pct: number;
  lots: number;
  shares?: number;
  color: string;
}

export function UsOverviewTab({
  allocView,
  setAllocView,
  chartData,
}: {
  allocView: "source" | "symbol" | "asset";
  setAllocView: (v: "source" | "symbol" | "asset") => void;
  chartData: UsAllocChartItem[];
}) {
  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-sky-400" />
          <h2 className="text-sm font-semibold text-white">US Portfolio Allocation (USD)</h2>
        </div>
        <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1">
          <button
            onClick={() => setAllocView("source")}
            className={`rounded-md px-3 py-1 text-xs font-medium transition ${
              allocView === "source" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            By Source
          </button>
          <button
            onClick={() => setAllocView("symbol")}
            className={`rounded-md px-3 py-1 text-xs font-medium transition ${
              allocView === "symbol" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            By Symbol
          </button>
          <button
            onClick={() => setAllocView("asset")}
            className={`rounded-md px-3 py-1 text-xs font-medium transition ${
              allocView === "asset" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            By Asset Class
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={chartData}
                dataKey="value"
                nameKey="name"
                innerRadius={55}
                outerRadius={90}
                paddingAngle={2}
              >
                {chartData.map((entry, idx) => (
                  <Cell key={idx} fill={entry.color} />
                ))}
              </Pie>
              <Tooltip
                content={({ active, payload }) => (
                  <ChartTooltip
                    active={active}
                    payload={payload as never}
                    formatValue={fmtUSD}
                    showTotal={false}
                    headerRight={(items) => {
                      const pct = (items[0]?.payload as { pct?: number } | undefined)?.pct;
                      return pct !== undefined ? `${pct}%` : null;
                    }}
                  />
                )}
              />
            </PieChart>
          </ResponsiveContainer>
        </div>

        <div className="lg:col-span-2 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="pb-2.5 font-medium">
                  {allocView === "source" ? "Source" : allocView === "symbol" ? "Symbol" : "Asset Class"}
                </th>
                {allocView === "symbol" && <th className="pb-2.5 text-right font-medium">Shares</th>}
                <th className="pb-2.5 text-right font-medium">Lots</th>
                <th className="pb-2.5 text-right font-medium">Cost Basis (USD)</th>
                <th className="pb-2.5 text-right font-medium">Market Value (USD)</th>
                <th className="pb-2.5 text-right font-medium">Gain / Loss</th>
                <th className="pb-2.5 text-right font-medium">Share %</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {chartData.map((row) => (
                <tr key={row.name} className="hover:bg-slate-800/30">
                  <td className="py-2.5 font-medium text-white flex items-center gap-2">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: row.color }} />
                    {row.name}
                  </td>
                  {allocView === "symbol" && (
                    <td className="py-2.5 text-right text-slate-200">
                      {Number((row.shares ?? 0).toFixed(4)).toLocaleString()}
                    </td>
                  )}
                  <td className="py-2.5 text-right text-slate-300">{row.lots}</td>
                  <td className="py-2.5 text-right text-slate-300">{fmtUSD(row.invested)}</td>
                  <td className="py-2.5 text-right font-medium text-white">{fmtUSD(row.value)}</td>
                  <td
                    className={`py-2.5 text-right font-medium ${
                      row.pnl >= 0 ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {fmtUSD(row.pnl)}
                  </td>
                  <td className="py-2.5 text-right text-sky-300">{row.pct}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
