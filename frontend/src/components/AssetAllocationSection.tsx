import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { ASSET_COLORS, AssetAllocation, Holding, fmtINR } from "../types";

const PLATFORM_COLORS: Record<string, string> = {
  Groww: "#38bdf8",
  "Paytm Money": "#14b8a6",
  Zerodha: "#f59e0b",
  CAMS: "#818cf8",
  "CDSL CAS": "#8b5cf6",
};

export function computeAllocation(holdings: Holding[]): AssetAllocation[] {
  const byClass: Record<
    string,
    { count: number; invested: number; current: number; pnl: number }
  > = {};

  let totalCurrent = 0;
  for (const h of holdings) {
    const inv = Number(h.invested_value);
    const cur = Number(h.current_value);
    const pnl = Number(h.unrealized_pnl);
    totalCurrent += cur;
    if (!byClass[h.asset_class]) {
      byClass[h.asset_class] = { count: 0, invested: 0, current: 0, pnl: 0 };
    }
    byClass[h.asset_class].count += 1;
    byClass[h.asset_class].invested += inv;
    byClass[h.asset_class].current += cur;
    byClass[h.asset_class].pnl += pnl;
  }

  return Object.entries(byClass)
    .sort((a, b) => b[1].current - a[1].current)
    .map(([asset_class, d]) => ({
      asset_class,
      holdings_count: d.count,
      invested_value: Number(d.invested.toFixed(2)),
      current_value: Number(d.current.toFixed(2)),
      unrealized_pnl: Number(d.pnl.toFixed(2)),
      pnl_pct: d.invested > 0 ? Number(((d.pnl / d.invested) * 100).toFixed(2)) : 0,
      allocation_pct:
        totalCurrent > 0 ? Number(((d.current / totalCurrent) * 100).toFixed(2)) : 0,
    }));
}

export function getCurrentHoldings(holdings: Holding[]): Holding[] {
  if (holdings.some((h) => typeof h.is_current_holding === "boolean")) {
    return holdings.filter((h) => h.is_current_holding === true);
  }
  const isPrimary = (h: Holding) =>
    h.source_system === "Groww" ||
    h.source_system === "Zerodha" ||
    h.source_system === "Paytm_PDF";

  const hasPrimary = holdings.some(isPrimary);
  if (hasPrimary) {
    return holdings.filter(isPrimary);
  }
  const latestCdslDate =
    holdings
      .filter((h) => h.source_system === "CDSL_CAS" && h.as_of_date)
      .map((h) => String(h.as_of_date))
      .sort()
      .pop() ?? null;
  return holdings.filter(
    (h) =>
      h.source_system === "CDSL_CAS" &&
      (!latestCdslDate || String(h.as_of_date ?? "") === latestCdslDate)
  );
}

export function computePlatformAllocation(holdings: Holding[]): AssetAllocation[] {
  const byPlat: Record<
    string,
    { count: number; invested: number; current: number; pnl: number }
  > = {};

  let totalCurrent = 0;
  for (const h of getCurrentHoldings(holdings)) {

    const plat =
      h.source_system === "CDSL_CAS"
        ? "CDSL CAS"
        : h.source_system === "Zerodha"
        ? "Zerodha"
        : h.source_platform === "Paytm Money" || h.source_platform === "External"
        ? "Paytm Money"
        : "Groww";
    const inv = Number(h.invested_value);
    const cur = Number(h.current_value);
    const pnl = Number(h.unrealized_pnl);
    totalCurrent += cur;
    if (!byPlat[plat]) {
      byPlat[plat] = { count: 0, invested: 0, current: 0, pnl: 0 };
    }
    byPlat[plat].count += 1;
    byPlat[plat].invested += inv;
    byPlat[plat].current += cur;
    byPlat[plat].pnl += pnl;
  }

  return Object.entries(byPlat)
    .sort((a, b) => b[1].current - a[1].current)
    .map(([asset_class, d]) => ({
      asset_class,
      holdings_count: d.count,
      invested_value: Number(d.invested.toFixed(2)),
      current_value: Number(d.current.toFixed(2)),
      unrealized_pnl: Number(d.pnl.toFixed(2)),
      pnl_pct: d.invested > 0 ? Number(((d.pnl / d.invested) * 100).toFixed(2)) : 0,
      allocation_pct:
        totalCurrent > 0 ? Number(((d.current / totalCurrent) * 100).toFixed(2)) : 0,
    }));
}

interface CustomTooltipProps {
  active?: boolean;
  payload?: { payload: AssetAllocation }[];
}

function CustomPieTooltip({ active, payload }: CustomTooltipProps) {
  if (!active || !payload || !payload.length) return null;
  const item = payload[0].payload;
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs shadow-xl">
      <div className="font-semibold text-white">{item.asset_class}</div>
      <div className="mt-1 text-sky-300">Value: {fmtINR(item.current_value)}</div>
      <div className="text-slate-300">Weight: {item.allocation_pct}%</div>
    </div>
  );
}

interface AssetAllocationSectionProps {
  allocation: AssetAllocation[];
  title?: string;
  chartTitle?: string;
  dimensionLabel?: string;
}

export default function AssetAllocationSection({
  allocation,
  title = "Consolidated Asset Breakdown",
  chartTitle = "Asset Class Allocation",
  dimensionLabel = "Asset Class",
}: AssetAllocationSectionProps) {
  return (
    <section className="grid grid-cols-1 gap-6 lg:grid-cols-3">
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <h2 className="text-sm font-semibold text-white">{chartTitle}</h2>
        <div className="mt-4 h-56">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={allocation}
                dataKey="current_value"
                nameKey="asset_class"
                innerRadius={55}
                outerRadius={85}
                paddingAngle={3}
              >
                {allocation.map((entry) => (
                  <Cell
                    key={entry.asset_class}
                    fill={
                      ASSET_COLORS[entry.asset_class] ??
                      PLATFORM_COLORS[entry.asset_class] ??
                      "#94a3b8"
                    }
                  />
                ))}
              </Pie>
              <Tooltip content={<CustomPieTooltip />} />
            </PieChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 lg:col-span-2">
        <h2 className="text-sm font-semibold text-white">{title}</h2>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="pb-3 font-medium">{dimensionLabel}</th>
                <th className="pb-3 text-right font-medium">Holdings</th>
                <th className="pb-3 text-right font-medium">Invested</th>
                <th className="pb-3 text-right font-medium">Current Value</th>
                <th className="pb-3 text-right font-medium">P&amp;L</th>
                <th className="pb-3 text-right font-medium">Weight</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {allocation.map((row) => (
                <tr key={row.asset_class} className="hover:bg-slate-800/30">
                  <td className="py-3 font-medium text-white">
                    <span className="inline-flex items-center gap-2">
                      <span
                        className="h-2.5 w-2.5 rounded-full"
                        style={{
                          backgroundColor:
                            ASSET_COLORS[row.asset_class] ??
                            PLATFORM_COLORS[row.asset_class] ??
                            "#94a3b8",
                        }}
                      />
                      {row.asset_class}
                    </span>
                  </td>
                  <td className="py-3 text-right text-slate-300">{row.holdings_count}</td>
                  <td className="py-3 text-right text-slate-300">{fmtINR(row.invested_value)}</td>
                  <td className="py-3 text-right font-medium text-white">
                    {fmtINR(row.current_value)}
                  </td>
                  <td
                    className={`py-3 text-right font-medium ${
                      row.unrealized_pnl >= 0 ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {fmtINR(row.unrealized_pnl)} ({row.pnl_pct >= 0 ? "+" : ""}
                    {row.pnl_pct}%)
                  </td>
                  <td className="py-3 text-right text-slate-300">{row.allocation_pct}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
