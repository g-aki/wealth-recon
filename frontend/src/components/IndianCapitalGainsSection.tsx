import { useMemo, useState } from "react";
import { AlertTriangle, TrendingUp } from "lucide-react";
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
import { BrokerTabId, IndianCapitalGainsData, fmtINR, fmtNum } from "../types";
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

interface IndianCapitalGainsSectionProps {
  activeBroker: BrokerTabId;
  data: IndianCapitalGainsData | null;
}

const BROKER_MAP: Record<BrokerTabId, string | null> = {
  all: null,
  groww: "Groww",
  paytm: "Paytm Money",
  zerodha: "Zerodha",
  cams: null,
  cdsl_cas: null,
};

function formatCompactInr(v: number): string {
  const abs = Math.abs(v);
  if (abs >= 1e7) return `₹${(v / 1e7).toFixed(1)}Cr`;
  if (abs >= 1e5) return `₹${(v / 1e5).toFixed(1)}L`;
  if (abs >= 1e3) return `₹${(v / 1e3).toFixed(0)}k`;
  return `₹${Math.round(v)}`;
}

export default function IndianCapitalGainsSection({
  activeBroker,
  data,
}: IndianCapitalGainsSectionProps) {
  const [fyFilter, setFyFilter] = useState<string[]>([]);
  const [assetFilter, setAssetFilter] = useState<string[]>([]);
  const [termFilter, setTermFilter] = useState<string[]>([]);
  const [lotsExpanded, setLotsExpanded] = useState(false);

  const scopedBroker = BROKER_MAP[activeBroker];

  const { scopedLots, scopedUnmatched, allFys, allAssets } = useMemo(() => {
    if (!data) {
      return { scopedLots: [], scopedUnmatched: [], allFys: [], allAssets: [] };
    }
    const baseLots = scopedBroker
      ? data.realized_lots.filter((l) => l.broker === scopedBroker)
      : data.realized_lots;
    const baseUnmatched = scopedBroker
      ? data.unmatched_sells.filter((u) => u.broker === scopedBroker)
      : data.unmatched_sells;

    return {
      scopedLots: baseLots,
      scopedUnmatched: baseUnmatched,
      allFys: Array.from(new Set(baseLots.map((l) => l.financial_year))).sort(),
      allAssets: Array.from(new Set(baseLots.map((l) => l.asset_class))).sort(),
    };
  }, [data, scopedBroker]);

  const filteredLots = useMemo(
    () =>
      scopedLots.filter((l) => {
        if (fyFilter.length > 0 && !fyFilter.includes(l.financial_year)) return false;
        if (assetFilter.length > 0 && !assetFilter.includes(l.asset_class)) return false;
        if (termFilter.length > 0 && !termFilter.includes(l.term)) return false;
        return true;
      }),
    [scopedLots, fyFilter, assetFilter, termFilter]
  );

  const { fyRows, totals } = useMemo(() => {
    const map = new Map<
      string,
      {
        financial_year: string;
        lots_count: number;
        stcg_gain: number;
        ltcg_gain: number;
        total_gain: number;
        buy_cost: number;
        sell_proceeds: number;
      }
    >();
    let stcg = 0;
    let ltcg = 0;
    let cost = 0;
    let proceeds = 0;

    for (const lot of filteredLots) {
      const row = map.get(lot.financial_year) ?? {
        financial_year: lot.financial_year,
        lots_count: 0,
        stcg_gain: 0,
        ltcg_gain: 0,
        total_gain: 0,
        buy_cost: 0,
        sell_proceeds: 0,
      };
      row.lots_count += 1;
      if (lot.term === "LTCG") {
        row.ltcg_gain += lot.gain;
        ltcg += lot.gain;
      } else {
        row.stcg_gain += lot.gain;
        stcg += lot.gain;
      }
      row.total_gain += lot.gain;
      row.buy_cost += lot.buy_value;
      row.sell_proceeds += lot.sell_value;
      cost += lot.buy_value;
      proceeds += lot.sell_value;
      map.set(lot.financial_year, row);
    }

    const sorted = Array.from(map.values()).sort((a, b) =>
      a.financial_year.localeCompare(b.financial_year)
    );
    return {
      fyRows: sorted,
      totals: {
        stcg,
        ltcg,
        total: stcg + ltcg,
        cost,
        proceeds,
      },
    };
  }, [filteredLots]);

  const lotsPager = usePagination(filteredLots, 25);

  if (!data || activeBroker === "cams" || activeBroker === "cdsl_cas" || (scopedLots.length === 0 && scopedUnmatched.length === 0)) {
    return null;
  }

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <TrendingUp className="h-4 w-4 text-emerald-400" />
            <h2 className="text-sm font-semibold text-white">
              Realized Capital Gains by Financial Year (FIFO)
            </h2>
          </div>
          <p className="mt-0.5 text-xs text-slate-400">
            STCG (&le;1 yr) vs LTCG (&gt;1 yr for Equity/ETF/MF; &gt;2 yrs for Bonds) based on matched buy &amp; sell orders
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <MultiSelectDropdown
            label="FY"
            options={allFys.map((f) => ({ value: f, label: f }))}
            selected={fyFilter}
            onChange={setFyFilter}
          />
          <MultiSelectDropdown
            label="Asset"
            options={allAssets.map((a) => ({ value: a, label: a }))}
            selected={assetFilter}
            onChange={setAssetFilter}
          />
          <MultiSelectDropdown
            label="Term"
            options={[
              { value: "STCG", label: "STCG" },
              { value: "LTCG", label: "LTCG" },
            ]}
            selected={termFilter}
            onChange={setTermFilter}
          />
          <ExportCsvButton
            count={filteredLots.length}
            onClick={() =>
              downloadCsv(`indian_capital_gains_${activeBroker}`, filteredLots, [
                { header: "Financial Year", value: (r) => r.financial_year },
                { header: "Broker", value: (r) => r.broker },
                { header: "Asset Class", value: (r) => r.asset_class },
                { header: "Instrument", value: (r) => r.instrument_name },
                { header: "ISIN", value: (r) => r.isin ?? "" },
                { header: "Buy Date", value: (r) => r.buy_date },
                { header: "Sell Date", value: (r) => r.sell_date },
                { header: "Holding Days", value: (r) => r.holding_days },
                { header: "Term", value: (r) => r.term },
                { header: "Quantity", value: (r) => r.quantity },
                { header: "Buy Value (INR)", value: (r) => r.buy_value.toFixed(2) },
                { header: "Sell Value (INR)", value: (r) => r.sell_value.toFixed(2) },
                { header: "Gain/Loss (INR)", value: (r) => r.gain.toFixed(2) },
              ])
            }
          />
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
          <div className="text-xs font-medium text-slate-400">Total Realized Gain</div>
          <div
            className={`mt-1 text-lg font-bold ${
              totals.total >= 0 ? "text-emerald-400" : "text-rose-400"
            }`}
          >
            {totals.total >= 0 ? `+${fmtINR(totals.total)}` : fmtINR(totals.total)}
          </div>
          <div className="mt-0.5 text-[11px] text-slate-400">
            Proceeds: {fmtINR(totals.proceeds)}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
          <div className="text-xs font-medium text-slate-400">Short-Term (STCG)</div>
          <div
            className={`mt-1 text-lg font-bold ${
              totals.stcg >= 0 ? "text-sky-400" : "text-rose-400"
            }`}
          >
            {totals.stcg >= 0 ? `+${fmtINR(totals.stcg)}` : fmtINR(totals.stcg)}
          </div>
          <div className="mt-0.5 text-[11px] text-slate-400">
            {totals.total !== 0 ? `${((totals.stcg / totals.total) * 100).toFixed(1)}% of total` : "—"}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
          <div className="text-xs font-medium text-slate-400">Long-Term (LTCG)</div>
          <div
            className={`mt-1 text-lg font-bold ${
              totals.ltcg >= 0 ? "text-emerald-400" : "text-rose-400"
            }`}
          >
            {totals.ltcg >= 0 ? `+${fmtINR(totals.ltcg)}` : fmtINR(totals.ltcg)}
          </div>
          <div className="mt-0.5 text-[11px] text-slate-400">
            {totals.total !== 0 ? `${((totals.ltcg / totals.total) * 100).toFixed(1)}% of total` : "—"}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
          <div className="text-xs font-medium text-slate-400">Matched Cost Basis</div>
          <div className="mt-1 text-lg font-bold text-white">{fmtINR(totals.cost)}</div>
          <div className="mt-0.5 text-[11px] text-slate-400">
            {filteredLots.length} realized FIFO lot(s)
          </div>
        </div>
      </div>

      {scopedUnmatched.length > 0 && (
        <div className="flex items-start gap-2.5 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400 mt-0.5" />
          <div>
            <strong>Unmatched Sell Proceeds ({fmtINR(scopedUnmatched.reduce((s, u) => s + u.sell_value, 0))}):</strong>{" "}
            {scopedUnmatched.map((u) => `${u.instrument_name} (${u.unmatched_qty} qty on ${u.sell_date})`).join(", ")}{" "}
            — prior buy/IPO allotment entry not present in uploaded tradebooks, so excluded from realized gain.
          </div>
        </div>
      )}

      {/* STCG vs LTCG Chart */}
      {fyRows.length > 0 && (
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={fyRows} margin={{ top: 10, right: 16, left: 8, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={CHART_GRID_STROKE} />
              <XAxis dataKey="financial_year" stroke={CHART_AXIS_STROKE} fontSize={12} />
              <YAxis
                stroke={CHART_AXIS_STROKE}
                fontSize={12}
                tickFormatter={(v) => formatCompactInr(Number(v))}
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
                    showPercent
                    showTotal
                  />
                )}
              />
              <Legend wrapperStyle={{ fontSize: "12px" }} />
              <Bar dataKey="stcg_gain" name="STCG" stackId="cg" fill="#0ea5e9" />
              <Bar dataKey="ltcg_gain" name="LTCG" stackId="cg" fill="#10b981" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* FY Summary Table */}
      <div className="overflow-x-auto border-t border-slate-800 pt-4">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
            <tr>
              <th className="pb-2.5 font-medium">Financial Year</th>
              <th className="pb-2.5 text-right font-medium">Lots</th>
              <th className="pb-2.5 text-right font-medium">Buy Cost</th>
              <th className="pb-2.5 text-right font-medium">Sell Proceeds</th>
              <th className="pb-2.5 text-right font-medium">STCG</th>
              <th className="pb-2.5 text-right font-medium">LTCG</th>
              <th className="pb-2.5 text-right font-medium">Net Gain / Loss</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {fyRows.map((r) => (
              <tr key={r.financial_year} className="hover:bg-slate-800/30">
                <td className="py-2 pr-3 font-medium text-white">{r.financial_year}</td>
                <td className="py-2 text-right text-slate-300">{r.lots_count}</td>
                <td className="py-2 text-right text-slate-300">{fmtINR(r.buy_cost)}</td>
                <td className="py-2 text-right text-slate-200">{fmtINR(r.sell_proceeds)}</td>
                <td className={`py-2 text-right ${r.stcg_gain >= 0 ? "text-sky-300" : "text-rose-400"}`}>
                  {fmtINR(r.stcg_gain)}
                </td>
                <td className={`py-2 text-right ${r.ltcg_gain >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
                  {fmtINR(r.ltcg_gain)}
                </td>
                <td
                  className={`py-2 text-right font-semibold ${
                    r.total_gain >= 0 ? "text-emerald-400" : "text-rose-400"
                  }`}
                >
                  {r.total_gain >= 0 ? `+${fmtINR(r.total_gain)}` : fmtINR(r.total_gain)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Collapsible Realized Lots Audit Table */}
      <div className="space-y-3 border-t border-slate-800 pt-4">
        <div className="flex items-center justify-between">
          <div className="text-xs font-medium text-slate-400">
            Realized FIFO Lots ({filteredLots.length})
          </div>
          <CollapseToggleButton
            expanded={lotsExpanded}
            onToggle={() => setLotsExpanded((v) => !v)}
          />
        </div>

        {lotsExpanded && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-2.5 font-medium">FY</th>
                  <th className="pb-2.5 font-medium">Instrument</th>
                  <th className="pb-2.5 font-medium">Broker</th>
                  <th className="pb-2.5 font-medium">Buy → Sell</th>
                  <th className="pb-2.5 text-right font-medium">Days</th>
                  <th className="pb-2.5 font-medium pl-3">Term</th>
                  <th className="pb-2.5 text-right font-medium">Qty</th>
                  <th className="pb-2.5 text-right font-medium">Buy Val</th>
                  <th className="pb-2.5 text-right font-medium">Sell Val</th>
                  <th className="pb-2.5 text-right font-medium">Gain / Loss</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {lotsPager.pageItems.map((lot, idx) => (
                  <tr key={`${lot.sell_date}-${lot.instrument_name}-${idx}`} className="hover:bg-slate-800/30">
                    <td className="py-2 pr-3 text-xs text-slate-300">{lot.financial_year}</td>
                    <td className="py-2 pr-3">
                      <div className="font-medium text-white text-xs">{lot.instrument_name}</div>
                      <div className="text-[11px] text-slate-400">{lot.asset_class}</div>
                    </td>
                    <td className="py-2 pr-3 text-xs text-slate-300">{lot.broker}</td>
                    <td className="py-2 pr-3 text-xs text-slate-400">
                      {lot.buy_date} → {lot.sell_date}
                    </td>
                    <td className="py-2 text-right text-xs text-slate-300">{lot.holding_days}d</td>
                    <td className="py-2 pl-3 pr-2">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          lot.term === "LTCG"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "bg-sky-500/15 text-sky-300"
                        }`}
                      >
                        {lot.term}
                      </span>
                    </td>
                    <td className="py-2 text-right text-xs text-slate-300">{fmtNum(lot.quantity, 3)}</td>
                    <td className="py-2 text-right text-xs text-slate-300">{fmtINR(lot.buy_value)}</td>
                    <td className="py-2 text-right text-xs text-slate-200">{fmtINR(lot.sell_value)}</td>
                    <td
                      className={`py-2 text-right text-xs font-medium ${
                        lot.gain >= 0 ? "text-emerald-400" : "text-rose-400"
                      }`}
                    >
                      {lot.gain >= 0 ? `+${fmtINR(lot.gain)}` : fmtINR(lot.gain)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <TablePagination
              page={lotsPager.page}
              pageSize={lotsPager.pageSize}
              totalPages={lotsPager.totalPages}
              totalItems={lotsPager.totalItems}
              startIdx={lotsPager.startIdx}
              endIdx={lotsPager.endIdx}
              onPageChange={lotsPager.setPage}
              onPageSizeChange={lotsPager.setPageSize}
            />
          </div>
        )}
      </div>
    </section>
  );
}
