import { useMemo, useState } from "react";
import { Info, TrendingUp } from "lucide-react";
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
import { UsPortfolioData, fmtINR, fmtNum, fmtUSD } from "../types";
import { downloadCsv } from "../utils/csvExport";
import {
  CHART_AXIS_STROKE,
  CHART_CURSOR_FILL,
  CHART_GRID_STROKE,
  ChartTooltip,
} from "./ChartTooltip";
import ExportCsvButton from "./ExportCsvButton";
import MultiSelectDropdown from "./MultiSelectDropdown";

interface UsCapitalGainsSectionProps {
  data: UsPortfolioData;
  displayCurrency: "USD" | "INR";
}

function toIndianFy(dateStr: string): string {
  const y = Number(dateStr.slice(0, 4));
  const m = Number(dateStr.slice(5, 7));
  if (!y || !m) return "Unknown";
  const fyStart = m >= 4 ? y : y - 1;
  return `FY ${fyStart}-${String(fyStart + 1).slice(-2)}`;
}

export default function UsCapitalGainsSection({
  data,
  displayCurrency,
}: UsCapitalGainsSectionProps) {
  const isInr = displayCurrency === "INR";
  const fmtMoney = (usd: number, inr: number) => (isInr ? fmtINR(inr) : fmtUSD(usd));
  const fmtCur = (v: number) => (isInr ? fmtINR(v) : fmtUSD(v));

  const [symbolFilter, setSymbolFilter] = useState<string[]>([]);
  const [termFilter, setTermFilter] = useState<string[]>([]);

  const lots = data.lots ?? [];
  const allSymbols = useMemo(
    () => Array.from(new Set(lots.map((l) => l.symbol))).sort(),
    [lots]
  );

  const filteredLots = useMemo(
    () =>
      lots.filter((l) => {
        const term = l.india_holding_period === "Long Term" ? "LTCG" : "STCG";
        if (symbolFilter.length > 0 && !symbolFilter.includes(l.symbol)) return false;
        if (termFilter.length > 0 && !termFilter.includes(term)) return false;
        return true;
      }),
    [lots, symbolFilter, termFilter]
  );

  const { unrealizedSummary, unrealizedByFy, unrealizedBySymbol } = useMemo(() => {
    const fyMap = new Map<
      string,
      {
        financial_year: string;
        lots_count: number;
        shares: number;
        cost: number;
        market: number;
        stcg: number;
        ltcg: number;
        total: number;
      }
    >();
    const symMap = new Map<
      string,
      {
        symbol: string;
        lots_count: number;
        shares: number;
        stcg: number;
        ltcg: number;
        total: number;
      }
    >();

    let stcg = 0;
    let ltcg = 0;
    let cost = 0;
    let market = 0;

    for (const l of filteredLots) {
      const fy = toIndianFy(l.acquired_date);
      const isLt = l.india_holding_period === "Long Term";
      const c = isInr ? Number(l.cost_basis_inr ?? 0) : Number(l.cost_basis ?? 0);
      const m = isInr ? Number(l.market_value_inr ?? 0) : Number(l.market_value ?? 0);
      const g = isInr ? Number(l.gain_loss_inr ?? m - c) : Number(l.gain_loss ?? m - c);
      const sh = Number(l.quantity ?? 0);

      cost += c;
      market += m;
      if (isLt) ltcg += g;
      else stcg += g;

      const fRow = fyMap.get(fy) ?? {
        financial_year: fy,
        lots_count: 0,
        shares: 0,
        cost: 0,
        market: 0,
        stcg: 0,
        ltcg: 0,
        total: 0,
      };
      fRow.lots_count += 1;
      fRow.shares += sh;
      fRow.cost += c;
      fRow.market += m;
      if (isLt) fRow.ltcg += g;
      else fRow.stcg += g;
      fRow.total += g;
      fyMap.set(fy, fRow);

      const sRow = symMap.get(l.symbol) ?? {
        symbol: l.symbol,
        lots_count: 0,
        shares: 0,
        stcg: 0,
        ltcg: 0,
        total: 0,
      };
      sRow.lots_count += 1;
      sRow.shares += sh;
      if (isLt) sRow.ltcg += g;
      else sRow.stcg += g;
      sRow.total += g;
      symMap.set(l.symbol, sRow);
    }

    return {
      unrealizedSummary: { stcg, ltcg, total: stcg + ltcg, cost, market },
      unrealizedByFy: Array.from(fyMap.values()).sort((a, b) =>
        a.financial_year.localeCompare(b.financial_year)
      ),
      unrealizedBySymbol: Array.from(symMap.values()).sort((a, b) => b.total - a.total),
    };
  }, [filteredLots, isInr]);

  const realized = data.realized_capital_gains;
  const realizedLots = realized?.realized_lots ?? [];
  const realizedByFy = realized?.by_fy ?? [];
  const rSum = realized?.summary;

  return (
    <div className="space-y-6">
      {/* Unrealized STCG vs LTCG Section */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <TrendingUp className="h-4 w-4 text-emerald-400" />
              <h2 className="text-sm font-semibold text-white">
                Unrealized Capital Gains by Acquisition Financial Year ({displayCurrency})
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              India Foreign Equity Tax Rule: LTCG (&gt;24 months from acquisition) vs STCG (&le;24 months)
              {isInr ? " • Cost uses acquisition-date SBI TT Buy; Current uses latest SBI TT rate" : ""}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <MultiSelectDropdown
              label="Symbol"
              options={allSymbols.map((s) => ({ value: s, label: s }))}
              selected={symbolFilter}
              onChange={setSymbolFilter}
            />
            <MultiSelectDropdown
              label="Term"
              options={[
                { value: "LTCG", label: "LTCG (>2y)" },
                { value: "STCG", label: "STCG (≤2y)" },
              ]}
              selected={termFilter}
              onChange={setTermFilter}
            />
            <ExportCsvButton
              count={unrealizedByFy.length}
              onClick={() =>
                downloadCsv(`us_unrealized_capital_gains_${displayCurrency}`, unrealizedByFy, [
                  { header: "Acquisition FY", value: (r) => r.financial_year },
                  { header: "Lots", value: (r) => r.lots_count },
                  { header: "Shares", value: (r) => r.shares.toFixed(4) },
                  { header: `Cost Basis (${displayCurrency})`, value: (r) => r.cost.toFixed(2) },
                  { header: `Market Value (${displayCurrency})`, value: (r) => r.market.toFixed(2) },
                  { header: `STCG (${displayCurrency})`, value: (r) => r.stcg.toFixed(2) },
                  { header: `LTCG (${displayCurrency})`, value: (r) => r.ltcg.toFixed(2) },
                  { header: `Total Gain (${displayCurrency})`, value: (r) => r.total.toFixed(2) },
                ])
              }
            />
          </div>
        </div>

        {/* KPI Cards */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
            <div className="text-xs font-medium text-slate-400">Total Unrealized Gain</div>
            <div
              className={`mt-1 text-lg font-bold ${
                unrealizedSummary.total >= 0 ? "text-emerald-400" : "text-rose-400"
              }`}
            >
              {unrealizedSummary.total >= 0
                ? `+${fmtCur(unrealizedSummary.total)}`
                : fmtCur(unrealizedSummary.total)}
            </div>
            <div className="mt-0.5 text-[11px] text-slate-400">
              {filteredLots.length} open lots
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
            <div className="text-xs font-medium text-slate-400">Long-Term Unrealized (&gt;2y)</div>
            <div
              className={`mt-1 text-lg font-bold ${
                unrealizedSummary.ltcg >= 0 ? "text-emerald-400" : "text-rose-400"
              }`}
            >
              {unrealizedSummary.ltcg >= 0
                ? `+${fmtCur(unrealizedSummary.ltcg)}`
                : fmtCur(unrealizedSummary.ltcg)}
            </div>
            <div className="mt-0.5 text-[11px] text-slate-400">
              {unrealizedSummary.total !== 0
                ? `${((unrealizedSummary.ltcg / unrealizedSummary.total) * 100).toFixed(1)}% of unrealized gain`
                : "—"}
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
            <div className="text-xs font-medium text-slate-400">Short-Term Unrealized (&le;2y)</div>
            <div
              className={`mt-1 text-lg font-bold ${
                unrealizedSummary.stcg >= 0 ? "text-sky-400" : "text-rose-400"
              }`}
            >
              {unrealizedSummary.stcg >= 0
                ? `+${fmtCur(unrealizedSummary.stcg)}`
                : fmtCur(unrealizedSummary.stcg)}
            </div>
            <div className="mt-0.5 text-[11px] text-slate-400">
              {unrealizedSummary.total !== 0
                ? `${((unrealizedSummary.stcg / unrealizedSummary.total) * 100).toFixed(1)}% of unrealized gain`
                : "—"}
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
            <div className="text-xs font-medium text-slate-400">Realized Gain (Sold Lots)</div>
            <div className="mt-1 text-lg font-bold text-white">
              {fmtMoney(rSum?.total_gain_usd ?? 0, rSum?.total_gain_inr ?? 0)}
            </div>
            <div className="mt-0.5 text-[11px] text-slate-400">
              {rSum?.lots_count ?? 0} realized FIFO lot(s)
            </div>
          </div>
        </div>

        {/* Chart */}
        {unrealizedByFy.length > 0 && (
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={unrealizedByFy} margin={{ top: 10, right: 16, left: 8, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={CHART_GRID_STROKE} />
                <XAxis dataKey="financial_year" stroke={CHART_AXIS_STROKE} fontSize={12} />
                <YAxis
                  stroke={CHART_AXIS_STROKE}
                  fontSize={12}
                  tickFormatter={(v) => {
                    const n = Number(v);
                    if (isInr) {
                      return Math.abs(n) >= 1e5
                        ? `₹${(n / 1e5).toFixed(1)}L`
                        : `₹${Math.round(n / 1000)}k`;
                    }
                    return `$${Math.round(n / 1000)}k`;
                  }}
                />
                <ReferenceLine y={0} stroke="rgba(148, 163, 184, 0.45)" />
                <Tooltip
                  cursor={{ fill: CHART_CURSOR_FILL }}
                  content={({ active, payload, label }) => (
                    <ChartTooltip
                      active={active}
                      payload={payload as never}
                      label={label}
                      formatValue={fmtCur}
                      showPercent
                      showTotal
                    />
                  )}
                />
                <Legend wrapperStyle={{ fontSize: "12px" }} />
                <Bar dataKey="ltcg" name="LTCG (>2y)" stackId="uscg" fill="#10b981" />
                <Bar dataKey="stcg" name="STCG (≤2y)" stackId="uscg" fill="#0ea5e9" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}

        {/* FY Table */}
        <div className="overflow-x-auto border-t border-slate-800 pt-4">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="pb-2.5 font-medium">Acquisition FY</th>
                <th className="pb-2.5 text-right font-medium">Lots</th>
                <th className="pb-2.5 text-right font-medium">Shares</th>
                <th className="pb-2.5 text-right font-medium">Cost Basis</th>
                <th className="pb-2.5 text-right font-medium">Market Value</th>
                <th className="pb-2.5 text-right font-medium">LTCG (&gt;2y)</th>
                <th className="pb-2.5 text-right font-medium">STCG (&le;2y)</th>
                <th className="pb-2.5 text-right font-medium">Total Gain</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {unrealizedByFy.map((r) => (
                <tr key={r.financial_year} className="hover:bg-slate-800/30">
                  <td className="py-2 pr-3 font-medium text-white">{r.financial_year}</td>
                  <td className="py-2 text-right text-slate-300">{r.lots_count}</td>
                  <td className="py-2 text-right text-slate-300">{fmtNum(r.shares, 3)}</td>
                  <td className="py-2 text-right text-slate-300">{fmtCur(r.cost)}</td>
                  <td className="py-2 text-right text-slate-200">{fmtCur(r.market)}</td>
                  <td className={`py-2 text-right ${r.ltcg >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
                    {fmtCur(r.ltcg)}
                  </td>
                  <td className={`py-2 text-right ${r.stcg >= 0 ? "text-sky-300" : "text-rose-400"}`}>
                    {fmtCur(r.stcg)}
                  </td>
                  <td
                    className={`py-2 text-right font-semibold ${
                      r.total >= 0 ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {r.total >= 0 ? `+${fmtCur(r.total)}` : fmtCur(r.total)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Symbol Breakdown */}
        {unrealizedBySymbol.length > 0 && (
          <div className="border-t border-slate-800 pt-4">
            <h3 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Unrealized STCG / LTCG by Symbol
            </h3>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              {unrealizedBySymbol.map((s) => (
                <div
                  key={s.symbol}
                  className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs space-y-1.5"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-white">{s.symbol}</span>
                    <span className="text-slate-400">
                      {s.lots_count} lots • {fmtNum(s.shares, 2)} sh
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">LTCG (&gt;2y):</span>
                    <span className="font-medium text-emerald-400">{fmtCur(s.ltcg)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">STCG (&le;2y):</span>
                    <span className="font-medium text-sky-300">{fmtCur(s.stcg)}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* Realized FIFO Capital Gains Section */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-white">
              Realized Capital Gains by Financial Year (FIFO)
            </h2>
            <p className="text-xs text-slate-400">
              Computed from matched US stock BUY &amp; SELL transactions
            </p>
          </div>
        </div>

        {realizedLots.length === 0 ? (
          <div className="flex items-start gap-2.5 rounded-lg border border-slate-800 bg-slate-950/60 px-4 py-3 text-xs text-slate-300">
            <Info className="h-4 w-4 shrink-0 text-sky-400 mt-0.5" />
            <div>
              No realized US stock <strong>SELL</strong> transactions have been uploaded yet (your current Schwab &amp; Fidelity CSVs track open unsold lots). Upload a realized gains / trade history statement to populate FY-wise realized STCG/LTCG here.
            </div>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-2.5 font-medium">Sell FY</th>
                  <th className="pb-2.5 text-right font-medium">Lots</th>
                  <th className="pb-2.5 text-right font-medium">STCG</th>
                  <th className="pb-2.5 text-right font-medium">LTCG</th>
                  <th className="pb-2.5 text-right font-medium">Total Realized</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {realizedByFy.map((r) => (
                  <tr key={r.financial_year} className="hover:bg-slate-800/30">
                    <td className="py-2 pr-3 font-medium text-white">{r.financial_year}</td>
                    <td className="py-2 text-right text-slate-300">{r.lots_count}</td>
                    <td className="py-2 text-right text-sky-300">
                      {fmtMoney(r.stcg_usd, r.stcg_inr)}
                    </td>
                    <td className="py-2 text-right text-emerald-400">
                      {fmtMoney(r.ltcg_usd, r.ltcg_inr)}
                    </td>
                    <td className="py-2 text-right font-semibold text-white">
                      {fmtMoney(r.total_usd, r.total_inr)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
