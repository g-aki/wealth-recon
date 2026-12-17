import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import AssetAllocationSection, { computeAllocation } from "../components/AssetAllocationSection";
import ExportCsvButton from "../components/ExportCsvButton";
import HoldingHorizonCard from "../components/HoldingHorizonCard";
import MultiSelectDropdown from "../components/MultiSelectDropdown";
import { CollapseToggleButton, TablePagination, usePagination } from "../components/TablePagination";
import { Holding, HoldingHorizonAnalysis, Transaction, fmtINR, fmtNum } from "../types";
import { downloadCsv } from "../utils/csvExport";

interface ZerodhaPageProps {
  holdings: Holding[];
  transactions: Transaction[];
  horizon: HoldingHorizonAnalysis | null;
}

export default function ZerodhaPage({ holdings, transactions, horizon }: ZerodhaPageProps) {
  const [subTab, setSubTab] = useState<"holdings" | "orders">("holdings");
  const [tableExpanded, setTableExpanded] = useState(true);
  const [assetFilter, setAssetFilter] = useState<string[]>(["Equity", "ETF", "Bond"]);
  const [txTypeFilter, setTxTypeFilter] = useState<string[]>(["BUY", "SELL"]);
  const [search, setSearch] = useState("");

  const zHoldings = useMemo(
    () =>
      holdings.filter((h) => {
        if (h.source_system !== "Zerodha") return false;
        if (assetFilter.length > 0 && !assetFilter.includes(h.asset_class)) return false;
        if (search.trim()) {
          const q = search.toLowerCase();
          if (!`${h.instrument_name} ${h.isin ?? ""}`.toLowerCase().includes(q)) return false;
        }
        return true;
      }),
    [holdings, assetFilter, search]
  );

  const zOrders = useMemo(
    () =>
      transactions.filter((t) => {
        if (t.source_system !== "Zerodha") return false;
        if (assetFilter.length > 0 && !assetFilter.includes(t.asset_class)) return false;
        if (txTypeFilter.length > 0 && !txTypeFilter.includes(t.transaction_type)) return false;
        if (search.trim()) {
          const q = search.toLowerCase();
          if (!`${t.instrument_name} ${t.isin ?? ""}`.toLowerCase().includes(q)) return false;
        }
        return true;
      }),
    [transactions, assetFilter, txTypeFilter, search]
  );

  const allZHoldings = useMemo(() => holdings.filter((h) => h.source_system === "Zerodha"), [holdings]);
  const zAllocation = useMemo(() => computeAllocation(allZHoldings), [allZHoldings]);
  const holdingsPager = usePagination(zHoldings, 25);
  const ordersPager = usePagination(zOrders, 25);

  const totalInv = allZHoldings.reduce((a, h) => a + Number(h.invested_value), 0);
  const totalCur = allZHoldings.reduce((a, h) => a + Number(h.current_value), 0);
  const totalPnl = allZHoldings.reduce((a, h) => a + Number(h.unrealized_pnl), 0);

  return (
    <div className="space-y-6">
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">Zerodha Invested</div>
          <div className="mt-2 text-2xl font-bold text-white">{fmtINR(totalInv)}</div>
          <div className="mt-1 text-xs text-slate-400">{allZHoldings.length} holdings</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">Zerodha Current Value</div>
          <div className="mt-2 text-2xl font-bold text-sky-400">{fmtINR(totalCur)}</div>
          <div className="mt-1 text-xs text-slate-400">
            {allZHoldings[0]?.as_of_date ? `As of ${allZHoldings[0].as_of_date}` : "Latest statement"}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">Zerodha Unrealized P&amp;L</div>
          <div
            className={`mt-2 text-2xl font-bold ${
              totalPnl >= 0 ? "text-emerald-400" : "text-rose-400"
            }`}
          >
            {fmtINR(totalPnl)}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">Zerodha Tradebook</div>
          <div className="mt-2 text-2xl font-bold text-white">
            {transactions.filter((t) => t.source_system === "Zerodha").length}
          </div>
          <div className="mt-1 text-xs text-slate-400">Equity trades imported</div>
        </div>
      </section>

      <AssetAllocationSection allocation={zAllocation} title="Zerodha Asset Breakdown" />

      {horizon && horizon.summary.Zerodha && (
        <HoldingHorizonCard
          title="Zerodha Holding Horizon (Short-Term < 1 Yr vs Long-Term ≥ 1 Yr)"
          cutoffDate={horizon.cutoff_date}
          bucket={horizon.summary.Zerodha}
          items={horizon.items.filter((i) => i.platform === "Zerodha")}
        />
      )}

      <section className="rounded-xl border border-slate-800 bg-slate-900/60">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 px-5 py-4">
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => setSubTab("holdings")}
              className={`rounded-lg px-3.5 py-2 text-xs font-medium transition ${
                subTab === "holdings"
                  ? "bg-sky-600 text-white shadow-sm"
                  : "border border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700 hover:text-white"
              }`}
            >
              Holdings ({zHoldings.length})
            </button>
            <button
              onClick={() => setSubTab("orders")}
              className={`rounded-lg px-3.5 py-2 text-xs font-medium transition ${
                subTab === "orders"
                  ? "bg-sky-600 text-white shadow-sm"
                  : "border border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700 hover:text-white"
              }`}
            >
              Tradebook ({zOrders.length})
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search symbol or ISIN..."
                className="rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>
            <MultiSelectDropdown
              label="Asset Class"
              options={[
                { value: "Equity", label: "Stocks" },
                { value: "ETF", label: "ETF" },
                { value: "Bond", label: "Bond" },
              ]}
              selected={assetFilter}
              onChange={setAssetFilter}
            />
            {subTab === "orders" && (
              <MultiSelectDropdown
                label="Type"
                options={[
                  { value: "BUY", label: "BUY" },
                  { value: "SELL", label: "SELL" },
                ]}
                selected={txTypeFilter}
                onChange={setTxTypeFilter}
              />
            )}
            <ExportCsvButton
              count={subTab === "holdings" ? zHoldings.length : zOrders.length}
              onClick={() =>
                subTab === "holdings"
                  ? downloadCsv("zerodha_holdings", zHoldings, [
                      { header: "Symbol", value: (h) => h.instrument_name },
                      { header: "ISIN", value: (h) => h.isin },
                      { header: "Asset Class", value: (h) => h.asset_class },
                      { header: "Sector", value: (h) => h.category },
                      { header: "Quantity", value: (h) => h.quantity },
                      { header: "Avg Price", value: (h) => h.avg_buy_price },
                      { header: "Invested Value", value: (h) => h.invested_value },
                      { header: "Current Value", value: (h) => h.current_value },
                      { header: "Unrealized P&L", value: (h) => h.unrealized_pnl },
                    ])
                  : downloadCsv("zerodha_tradebook", zOrders, [
                      { header: "Date", value: (t) => t.execution_date },
                      { header: "Symbol", value: (t) => t.instrument_name },
                      { header: "ISIN", value: (t) => t.isin },
                      { header: "Exchange", value: (t) => t.exchange },
                      { header: "Type", value: (t) => t.transaction_type },
                      { header: "Quantity", value: (t) => t.quantity },
                      { header: "Price", value: (t) => t.unit_price },
                      { header: "Gross Amount", value: (t) => t.gross_amount },
                      { header: "Order ID", value: (t) => t.external_order_id },
                    ])
              }
            />
            <CollapseToggleButton expanded={tableExpanded} onToggle={() => setTableExpanded((v) => !v)} />
          </div>
        </div>

        {tableExpanded && (
        <div className="overflow-x-auto p-5">
          {subTab === "holdings" ? (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-3 font-medium">Symbol</th>
                  <th className="pb-3 font-medium">Asset Class</th>
                  <th className="pb-3 text-right font-medium">Qty</th>
                  <th className="pb-3 text-right font-medium">Avg Price</th>
                  <th className="pb-3 text-right font-medium">Invested</th>
                  <th className="pb-3 text-right font-medium">Current</th>
                  <th className="pb-3 text-right font-medium">P&amp;L</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {holdingsPager.pageItems.map((h) => {
                  const pnl = Number(h.unrealized_pnl);
                  return (
                    <tr key={h.id} className="hover:bg-slate-800/30">
                      <td className="py-3 pr-4">
                        <div className="font-medium text-white">{h.instrument_name}</div>
                        <div className="text-xs text-slate-400">
                          {h.isin} {h.category ? `• ${h.category}` : ""}
                        </div>
                      </td>
                      <td className="py-3">
                        <span className="rounded-md bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                          {h.asset_class}
                        </span>
                      </td>
                      <td className="py-3 text-right text-slate-300">{fmtNum(h.quantity, 0)}</td>
                      <td className="py-3 text-right text-slate-300">{fmtINR(h.avg_buy_price)}</td>
                      <td className="py-3 text-right text-slate-300">{fmtINR(h.invested_value)}</td>
                      <td className="py-3 text-right font-medium text-white">
                        {fmtINR(h.current_value)}
                      </td>
                      <td
                        className={`py-3 text-right font-medium ${
                          pnl >= 0 ? "text-emerald-400" : "text-rose-400"
                        }`}
                      >
                        {fmtINR(pnl)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
              <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
                <tr>
                  <td colSpan={4} className="py-3 pr-4 text-right text-xs uppercase text-slate-400">
                    Totals ({zHoldings.length} rows)
                  </td>
                  <td className="py-3 text-right">
                    {fmtINR(zHoldings.reduce((a, h) => a + Number(h.invested_value), 0))}
                  </td>
                  <td className="py-3 text-right">
                    {fmtINR(zHoldings.reduce((a, h) => a + Number(h.current_value), 0))}
                  </td>
                  <td className="py-3 text-right text-rose-400">
                    {fmtINR(zHoldings.reduce((a, h) => a + Number(h.unrealized_pnl), 0))}
                  </td>
                </tr>
              </tfoot>
            </table>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-3 font-medium">Date</th>
                  <th className="pb-3 font-medium">Symbol</th>
                  <th className="pb-3 font-medium">ISIN</th>
                  <th className="pb-3 font-medium">Type</th>
                  <th className="pb-3 text-right font-medium">Qty</th>
                  <th className="pb-3 text-right font-medium">Price</th>
                  <th className="pb-3 text-right font-medium">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {ordersPager.pageItems.map((t) => (
                  <tr key={t.id} className="hover:bg-slate-800/30">
                    <td className="py-2.5 pr-4 whitespace-nowrap text-slate-300">{t.execution_date}</td>
                    <td className="py-2.5 pr-4 font-medium text-white">{t.instrument_name}</td>
                    <td className="py-2.5 text-xs text-slate-400">{t.isin}</td>
                    <td className="py-2.5">
                      <span
                        className={`rounded px-2 py-0.5 text-xs ${
                          t.transaction_type === "BUY"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "bg-amber-500/15 text-amber-300"
                        }`}
                      >
                        {t.transaction_type}
                      </span>
                    </td>
                    <td className="py-2.5 text-right text-slate-300">{fmtNum(t.quantity, 0)}</td>
                    <td className="py-2.5 text-right text-slate-300">{fmtINR(t.unit_price)}</td>
                    <td className="py-2.5 text-right font-medium text-white">
                      {fmtINR(t.gross_amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
                <tr>
                  <td colSpan={6} className="py-3 pr-4 text-right text-xs uppercase text-slate-400">
                    Filtered Total ({zOrders.length} trades)
                  </td>
                  <td className="py-3 text-right">
                    {fmtINR(zOrders.reduce((a, t) => a + Number(t.gross_amount), 0))}
                  </td>
                </tr>
              </tfoot>
            </table>
          )}
          <TablePagination
            page={subTab === "holdings" ? holdingsPager.page : ordersPager.page}
            pageSize={subTab === "holdings" ? holdingsPager.pageSize : ordersPager.pageSize}
            totalPages={subTab === "holdings" ? holdingsPager.totalPages : ordersPager.totalPages}
            totalItems={subTab === "holdings" ? holdingsPager.totalItems : ordersPager.totalItems}
            startIdx={subTab === "holdings" ? holdingsPager.startIdx : ordersPager.startIdx}
            endIdx={subTab === "holdings" ? holdingsPager.endIdx : ordersPager.endIdx}
            onPageChange={subTab === "holdings" ? holdingsPager.setPage : ordersPager.setPage}
            onPageSizeChange={subTab === "holdings" ? holdingsPager.setPageSize : ordersPager.setPageSize}
          />
        </div>
        )}
      </section>
    </div>
  );
}
