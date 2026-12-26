import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import AssetClassDropdown from "../components/AssetClassDropdown";
import AssetAllocationSection, { computeAllocation } from "../components/AssetAllocationSection";
import ExportCsvButton from "../components/ExportCsvButton";
import HoldingHorizonCard from "../components/HoldingHorizonCard";
import MultiSelectDropdown from "../components/MultiSelectDropdown";
import { CollapseToggleButton, TablePagination, usePagination } from "../components/TablePagination";
import { downloadCsv } from "../utils/csvExport";
import {
  ComparisonData,
  FundLedgerRow,
  GrowwStocksAudit,
  Holding,
  HoldingHorizonAnalysis,
  Transaction,
  fmtINR,
  fmtNum,
} from "../types";

interface GrowwPageProps {
  holdings: Holding[];
  transactions: Transaction[];
  fundLedger: FundLedgerRow[];
  growwCashBalance: number;
  comparison: ComparisonData | null;
  growwStocksAudit: GrowwStocksAudit | null;
  horizon: HoldingHorizonAnalysis | null;
}

export default function GrowwPage({
  holdings,
  transactions,
  fundLedger,
  growwCashBalance,
  comparison,
  growwStocksAudit,
  horizon,
}: GrowwPageProps) {
  const [subTab, setSubTab] = useState<
    "mf" | "stocks" | "orders" | "ledger" | "mf_audit" | "stocks_audit"
  >("mf");
  const [tableExpanded, setTableExpanded] = useState(true);
  const [mfAuditStatusFilter, setMfAuditStatusFilter] = useState<string[]>([
    "MATCHED",
    "UNIT_MISMATCH",
    "ONLY_IN_GROWW",
    "ONLY_IN_CAMS",
  ]);
  const [stocksAuditStatusFilter, setStocksAuditStatusFilter] = useState<string[]>([
    "MATCHED",
    "COST_DIFF",
    "QTY_MISMATCH",
  ]);
  const [originFilter, setOriginFilter] = useState<string[]>(["Groww", "External"]);
  const [orderTypeFilter, setOrderTypeFilter] = useState<string[]>(["BUY", "SELL"]);
  const [stockAssetFilter, setStockAssetFilter] = useState<string[]>(["Equity", "ETF", "Bond"]);
  const [orderAssetFilter, setOrderAssetFilter] = useState<string[]>([
    "Equity",
    "ETF",
    "Bond",
    "Mutual Fund",
  ]);
  const [search, setSearch] = useState("");

  const growwHoldings = useMemo(
    () => holdings.filter((h) => h.source_system === "Groww"),
    [holdings]
  );
  const growwTxs = useMemo(
    () => transactions.filter((t) => t.source_system === "Groww"),
    [transactions]
  );
  const growwLedger = useMemo(
    () => fundLedger.filter((l) => l.source_platform === "Groww"),
    [fundLedger]
  );

  const mfHoldings = useMemo(() => {
    return growwHoldings.filter((h) => {
      if (h.asset_class !== "Mutual Fund") return false;
      const orig = h.source_platform === "External" ? "External" : "Groww";
      if (originFilter.length > 0 && !originFilter.includes(orig)) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        if (!`${h.instrument_name} ${h.folio_no ?? ""}`.toLowerCase().includes(q)) return false;
      }
      return true;
    });
  }, [growwHoldings, originFilter, search]);

  const stockHoldings = useMemo(() => {
    return growwHoldings.filter((h) => {
      if (h.asset_class === "Mutual Fund") return false;
      if (stockAssetFilter.length > 0 && !stockAssetFilter.includes(h.asset_class)) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        if (!`${h.instrument_name} ${h.isin ?? ""}`.toLowerCase().includes(q)) return false;
      }
      return true;
    });
  }, [growwHoldings, stockAssetFilter, search]);

  const filteredOrders = useMemo(() => {
    return growwTxs.filter((t) => {
      if (orderAssetFilter.length > 0 && !orderAssetFilter.includes(t.asset_class)) return false;
      if (orderTypeFilter.length > 0 && !orderTypeFilter.includes(t.transaction_type)) return false;
      if (!search.trim()) return true;
      const q = search.toLowerCase();
      return `${t.instrument_name} ${t.isin ?? ""} ${t.symbol ?? ""}`.toLowerCase().includes(q);
    });
  }, [growwTxs, orderAssetFilter, orderTypeFilter, search]);

  const { totalInv, totalCur, totalPnl, externalMfCount } = useMemo(
    () =>
      growwHoldings.reduce(
        (acc, h) => {
          acc.totalInv += Number(h.invested_value);
          acc.totalCur += Number(h.current_value);
          acc.totalPnl += Number(h.unrealized_pnl);
          if (h.source_platform === "External") acc.externalMfCount += 1;
          return acc;
        },
        { totalInv: 0, totalCur: 0, totalPnl: 0, externalMfCount: 0 }
      ),
    [growwHoldings]
  );
  const growwAllocation = useMemo(() => computeAllocation(growwHoldings), [growwHoldings]);

  const activeListForPager = useMemo<any[]>(() => {
    if (subTab === "mf") return mfHoldings;
    if (subTab === "stocks") return stockHoldings;
    if (subTab === "orders") return filteredOrders;
    if (subTab === "ledger") return growwLedger;
    return [];
  }, [subTab, mfHoldings, stockHoldings, filteredOrders, growwLedger]);

  const pager = usePagination<any>(activeListForPager, 25);

  return (
    <div className="space-y-6">
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">Groww Statement Invested</div>
          <div className="mt-2 text-2xl font-bold text-white">{fmtINR(totalInv)}</div>
          <div className="mt-1 text-xs text-slate-400">
            {growwHoldings.length} holdings (incl. {externalMfCount} External MFs)
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">Groww Current Value</div>
          <div className="mt-2 text-2xl font-bold text-sky-400">{fmtINR(totalCur)}</div>
          <div className="mt-1 text-xs text-slate-400">MF + Equity + ETF + Bond</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">Groww Unrealized P&amp;L</div>
          <div
            className={`mt-2 text-2xl font-bold ${
              totalPnl >= 0 ? "text-emerald-400" : "text-rose-400"
            }`}
          >
            {fmtINR(totalPnl)}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">Groww Cash Balance</div>
          <div className="mt-2 text-2xl font-bold text-emerald-400">{fmtINR(growwCashBalance)}</div>
          <div className="mt-1 text-xs text-slate-400">{growwLedger.length} ledger entries</div>
        </div>
      </section>

      <AssetAllocationSection allocation={growwAllocation} title="Groww Asset Breakdown" />

      {horizon && (
        <HoldingHorizonCard
          title="Groww Holding Horizon (Short-Term < 1 Yr vs Long-Term ≥ 1 Yr)"
          cutoffDate={horizon.cutoff_date}
          bucket={horizon.summary.Groww}
          items={horizon.items.filter((i) => i.platform === "Groww")}
        />
      )}

      <section className="rounded-xl border border-slate-800 bg-slate-900/60">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 px-5 py-4">
          <div className="flex flex-wrap items-center gap-2">
            {[
              { id: "mf", label: `Mutual Funds (${mfHoldings.length})` },
              { id: "stocks", label: `Stocks / ETF / Bond (${stockHoldings.length})` },
              { id: "orders", label: `Order History (${filteredOrders.length})` },
              { id: "ledger", label: `Fund Ledger (${growwLedger.length})` },
              { id: "mf_audit", label: "Mutual Funds Audit" },
              { id: "stocks_audit", label: "Stocks Audit" },
            ].map((t) => (
              <button
                key={t.id}
                onClick={() => setSubTab(t.id as typeof subTab)}
                className={`rounded-lg px-3.5 py-2 text-xs font-medium transition ${
                  subTab === t.id
                    ? "bg-sky-600 text-white shadow-sm"
                    : "border border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700 hover:text-white"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search Groww..."
                className="rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>
            {subTab === "mf" && (
              <MultiSelectDropdown
                label="Origin"
                options={[
                  { value: "Groww", label: "Groww Purchased" },
                  { value: "External", label: "External / Paytm" },
                ]}
                selected={originFilter}
                onChange={setOriginFilter}
              />
            )}
            {subTab === "stocks" && (
              <AssetClassDropdown selected={stockAssetFilter} onChange={setStockAssetFilter} />
            )}
            {subTab === "mf_audit" && (
              <MultiSelectDropdown
                label="Status"
                options={[
                  { value: "MATCHED", label: "Matched" },
                  { value: "UNIT_MISMATCH", label: "Unit Diff" },
                  { value: "ONLY_IN_GROWW", label: "Only in Groww" },
                  { value: "ONLY_IN_CAMS", label: "Only in CAMS" },
                ]}
                selected={mfAuditStatusFilter}
                onChange={setMfAuditStatusFilter}
              />
            )}
            {subTab === "stocks_audit" && (
              <MultiSelectDropdown
                label="Status"
                options={[
                  { value: "MATCHED", label: "Matched" },
                  { value: "COST_DIFF", label: "Cost Diff" },
                  { value: "QTY_MISMATCH", label: "Qty Mismatch" },
                ]}
                selected={stocksAuditStatusFilter}
                onChange={setStocksAuditStatusFilter}
              />
            )}
            {subTab === "orders" && (
              <>
                <AssetClassDropdown
                  options={[
                    { value: "Equity", label: "Stocks" },
                    { value: "ETF", label: "ETF" },
                    { value: "Bond", label: "Bond" },
                    { value: "Mutual Fund", label: "Mutual Fund" },
                  ]}
                  selected={orderAssetFilter}
                  onChange={setOrderAssetFilter}
                />
                <MultiSelectDropdown
                  label="Type"
                  options={[
                    { value: "BUY", label: "BUY" },
                    { value: "SELL", label: "SELL" },
                  ]}
                  selected={orderTypeFilter}
                  onChange={setOrderTypeFilter}
                />
              </>
            )}
            <ExportCsvButton
              count={
                subTab === "mf"
                  ? mfHoldings.length
                  : subTab === "stocks"
                  ? stockHoldings.length
                  : subTab === "orders"
                  ? filteredOrders.length
                  : subTab === "ledger"
                  ? growwLedger.length
                  : subTab === "mf_audit"
                  ? (comparison?.holdings_comparison ?? []).filter(
                      (row) =>
                        (mfAuditStatusFilter.length === 0 || mfAuditStatusFilter.includes(row.status)) &&
                        (!search.trim() ||
                          `${row.groww_scheme ?? ""} ${row.cams_scheme ?? ""} ${row.folio_no}`
                            .toLowerCase()
                            .includes(search.toLowerCase()))
                    ).length
                  : (growwStocksAudit?.items ?? []).filter(
                      (r) =>
                        (stocksAuditStatusFilter.length === 0 || stocksAuditStatusFilter.includes(r.status)) &&
                        (!search.trim() ||
                          `${r.instrument_name} ${r.isin}`.toLowerCase().includes(search.toLowerCase()))
                    ).length
              }
              onClick={() => {
                if (subTab === "mf" || subTab === "stocks") {
                  const rows = subTab === "mf" ? mfHoldings : stockHoldings;
                  downloadCsv(`groww_${subTab}_holdings`, rows, [
                    { header: "Instrument", value: (h) => h.instrument_name },
                    { header: "ISIN", value: (h) => h.isin },
                    { header: "Folio", value: (h) => h.folio_no },
                    { header: "Origin/Asset Class", value: (h) => (subTab === "mf" ? h.source_platform : h.asset_class) },
                    { header: "Quantity", value: (h) => h.quantity },
                    { header: "Avg Price", value: (h) => h.avg_buy_price },
                    { header: "Invested Value", value: (h) => h.invested_value },
                    { header: "Current Value", value: (h) => h.current_value },
                    { header: "Unrealized P&L", value: (h) => h.unrealized_pnl },
                  ]);
                } else if (subTab === "orders") {
                  downloadCsv("groww_orders", filteredOrders, [
                    { header: "Date", value: (t) => t.execution_date },
                    { header: "Instrument", value: (t) => t.instrument_name },
                    { header: "Asset Class", value: (t) => t.asset_class },
                    { header: "Type", value: (t) => t.transaction_type },
                    { header: "Quantity", value: (t) => t.quantity },
                    { header: "Price", value: (t) => t.unit_price },
                    { header: "Amount", value: (t) => t.gross_amount },
                  ]);
                } else if (subTab === "ledger") {
                  downloadCsv("groww_fund_ledger", growwLedger, [
                    { header: "Date", value: (l) => l.transaction_date },
                    { header: "Type", value: (l) => l.transaction_type },
                    { header: "Narration", value: (l) => l.narration },
                    { header: "Debit", value: (l) => l.debit },
                    { header: "Credit", value: (l) => l.credit },
                    { header: "Balance", value: (l) => l.balance },
                  ]);
                } else if (subTab === "mf_audit") {
                  const rows = (comparison?.holdings_comparison ?? []).filter(
                    (row) =>
                      (mfAuditStatusFilter.length === 0 || mfAuditStatusFilter.includes(row.status)) &&
                      (!search.trim() ||
                        `${row.groww_scheme ?? ""} ${row.cams_scheme ?? ""} ${row.folio_no}`
                          .toLowerCase()
                          .includes(search.toLowerCase()))
                  );
                  downloadCsv("groww_mf_audit", rows, [
                    { header: "Status", value: (r) => r.status },
                    { header: "Folio", value: (r) => r.folio_no },
                    { header: "Groww Scheme", value: (r) => r.groww_scheme },
                    { header: "CAMS Scheme", value: (r) => r.cams_scheme },
                    { header: "Groww Units", value: (r) => r.groww_units },
                    { header: "CAMS Units", value: (r) => r.cams_units },
                    { header: "Unit Diff", value: (r) => r.unit_diff },
                    { header: "Groww Value", value: (r) => r.groww_value },
                    { header: "CAMS Value", value: (r) => r.cams_value },
                  ]);
                } else if (subTab === "stocks_audit") {
                  const rows = (growwStocksAudit?.items ?? []).filter(
                    (r) =>
                      (stocksAuditStatusFilter.length === 0 || stocksAuditStatusFilter.includes(r.status)) &&
                      (!search.trim() ||
                        `${r.instrument_name} ${r.isin}`.toLowerCase().includes(search.toLowerCase()))
                  );
                  downloadCsv("groww_stocks_audit", rows, [
                    { header: "Status", value: (r) => r.status },
                    { header: "Instrument", value: (r) => r.instrument_name },
                    { header: "ISIN", value: (r) => r.isin },
                    { header: "Holding Qty", value: (r) => r.holding_qty },
                    { header: "FIFO Qty", value: (r) => r.fifo_qty },
                    { header: "Qty Diff", value: (r) => r.qty_diff },
                    { header: "Reported Cost", value: (r) => r.reported_cost },
                    { header: "FIFO Cost", value: (r) => r.fifo_cost },
                    { header: "Cost Diff", value: (r) => r.cost_diff },
                  ]);
                }
              }}
            />
            <CollapseToggleButton expanded={tableExpanded} onToggle={() => setTableExpanded((v) => !v)} />
          </div>
        </div>

        {tableExpanded && (
        <div className="overflow-x-auto p-5">
          {(subTab === "mf" || subTab === "stocks") && (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-3 font-medium">Instrument</th>
                  <th className="pb-3 font-medium">{subTab === "mf" ? "Origin" : "Asset Class"}</th>
                  <th className="pb-3 text-right font-medium">Units / Qty</th>
                  <th className="pb-3 text-right font-medium">Avg Cost</th>
                  <th className="pb-3 text-right font-medium">Invested</th>
                  <th className="pb-3 text-right font-medium">Current</th>
                  <th className="pb-3 text-right font-medium">P&amp;L</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {(pager.pageItems as typeof mfHoldings).map((h) => {
                  const pnl = Number(h.unrealized_pnl);
                  return (
                    <tr key={h.id} className="hover:bg-slate-800/30">
                      <td className="py-3 pr-4">
                        <div className="font-medium text-white">{h.instrument_name}</div>
                        <div className="text-xs text-slate-400">
                          {h.folio_no ? `Folio: ${h.folio_no}` : h.isin || h.amc_or_exchange}
                        </div>
                      </td>
                      <td className="py-3">
                        {subTab === "mf" ? (
                          <span
                            className={`rounded-md px-2 py-0.5 text-xs ${
                              h.source_platform === "External"
                                ? "bg-amber-500/15 text-amber-300"
                                : "bg-sky-500/15 text-sky-300"
                            }`}
                          >
                            {h.source_platform}
                          </span>
                        ) : (
                          <span className="rounded-md bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                            {h.asset_class}
                          </span>
                        )}
                      </td>
                      <td className="py-3 text-right text-slate-300">{fmtNum(h.quantity, 3)}</td>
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
                    Totals ({(subTab === "mf" ? mfHoldings : stockHoldings).length} rows)
                  </td>
                  <td className="py-3 text-right">
                    {fmtINR(
                      (subTab === "mf" ? mfHoldings : stockHoldings).reduce(
                        (a, h) => a + Number(h.invested_value),
                        0
                      )
                    )}
                  </td>
                  <td className="py-3 text-right">
                    {fmtINR(
                      (subTab === "mf" ? mfHoldings : stockHoldings).reduce(
                        (a, h) => a + Number(h.current_value),
                        0
                      )
                    )}
                  </td>
                  <td className="py-3 text-right text-emerald-400">
                    {fmtINR(
                      (subTab === "mf" ? mfHoldings : stockHoldings).reduce(
                        (a, h) => a + Number(h.unrealized_pnl),
                        0
                      )
                    )}
                  </td>
                </tr>
              </tfoot>
            </table>
          )}

          {subTab === "orders" && (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-3 font-medium">Date</th>
                  <th className="pb-3 font-medium">Instrument</th>
                  <th className="pb-3 font-medium">Asset</th>
                  <th className="pb-3 font-medium">Type</th>
                  <th className="pb-3 text-right font-medium">Qty</th>
                  <th className="pb-3 text-right font-medium">Price</th>
                  <th className="pb-3 text-right font-medium">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {(pager.pageItems as typeof filteredOrders).map((t) => (
                  <tr key={t.id} className="hover:bg-slate-800/30">
                    <td className="py-2.5 pr-4 whitespace-nowrap text-slate-300">{t.execution_date}</td>
                    <td className="py-2.5 pr-4 text-white">{t.instrument_name}</td>
                    <td className="py-2.5 text-xs text-slate-400">{t.asset_class}</td>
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
                    <td className="py-2.5 text-right text-slate-300">{fmtNum(t.quantity, 3)}</td>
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
                    Filtered Total ({filteredOrders.length} orders)
                  </td>
                  <td className="py-3 text-right">
                    {fmtINR(filteredOrders.reduce((a, t) => a + Number(t.gross_amount), 0))}
                  </td>
                </tr>
              </tfoot>
            </table>
          )}

          {subTab === "ledger" && (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-3 font-medium">Date</th>
                  <th className="pb-3 font-medium">Segment</th>
                  <th className="pb-3 font-medium">Voucher</th>
                  <th className="pb-3 text-right font-medium">Debit</th>
                  <th className="pb-3 text-right font-medium">Credit</th>
                  <th className="pb-3 text-right font-medium">Balance</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {(pager.pageItems as typeof growwLedger).map((l) => (
                  <tr key={l.id} className="hover:bg-slate-800/30">
                    <td className="py-2.5 pr-4 whitespace-nowrap text-slate-300">{l.transaction_date}</td>
                    <td className="py-2.5 pr-4 text-xs text-slate-300">{l.segment_type}</td>
                    <td className="py-2.5 pr-4 text-xs text-slate-400">{l.voucher_no || "—"}</td>
                    <td className="py-2.5 text-right text-rose-300">
                      {Number(l.debit) > 0 ? fmtINR(l.debit) : "—"}
                    </td>
                    <td className="py-2.5 text-right text-emerald-300">
                      {Number(l.credit) > 0 ? fmtINR(l.credit) : "—"}
                    </td>
                    <td className="py-2.5 text-right font-medium text-white">{fmtINR(l.balance)}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
                <tr>
                  <td colSpan={3} className="py-3 pr-4 text-right text-xs uppercase text-slate-400">
                    Totals ({growwLedger.length} entries)
                  </td>
                  <td className="py-3 text-right text-rose-300">
                    {fmtINR(growwLedger.reduce((a, l) => a + Number(l.debit), 0))}
                  </td>
                  <td className="py-3 text-right text-emerald-300">
                    {fmtINR(growwLedger.reduce((a, l) => a + Number(l.credit), 0))}
                  </td>
                  <td className="py-3 text-right text-slate-400">—</td>
                </tr>
              </tfoot>
            </table>
          )}

          {subTab === "mf_audit" && comparison && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Groww vs CAMS Holdings Match</div>
                  <div className="mt-2 flex flex-wrap gap-2 text-xs">
                    <span className="rounded-md bg-emerald-500/15 px-2.5 py-1 text-emerald-300">
                      Matched: {comparison.holdings_summary.status_counts.MATCHED ?? 0}
                    </span>
                    <span className="rounded-md bg-amber-500/15 px-2.5 py-1 text-amber-300">
                      Unit Diff: {comparison.holdings_summary.status_counts.UNIT_MISMATCH ?? 0}
                    </span>
                    <span className="rounded-md bg-sky-500/15 px-2.5 py-1 text-sky-300">
                      Only Groww: {comparison.holdings_summary.status_counts.ONLY_IN_GROWW ?? 0}
                    </span>
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Valuation Comparison</div>
                  <div className="mt-2 space-y-1 text-xs">
                    <div className="flex justify-between">
                      <span className="text-slate-400">Groww ({comparison.holdings_summary.groww_count}):</span>
                      <span className="text-white">{fmtINR(comparison.holdings_summary.groww_total_value)}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">CAMS PDF ({comparison.holdings_summary.cams_pdf_count}):</span>
                      <span className="text-white">{fmtINR(comparison.holdings_summary.cams_total_value)}</span>
                    </div>
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">MF Orders Confirmed in CAMS</div>
                  <div className="mt-2 text-lg font-semibold text-emerald-400">
                    {comparison.transactions_overlap.groww_confirmed_in_cams_pdf} /{" "}
                    {comparison.transactions_overlap.groww_mf_orders} Orders
                  </div>
                </div>
              </div>

              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="pb-3 font-medium">Status</th>
                    <th className="pb-3 font-medium">Folio</th>
                    <th className="pb-3 font-medium">Scheme</th>
                    <th className="pb-3 text-right font-medium">Groww Units</th>
                    <th className="pb-3 text-right font-medium">CAMS Units</th>
                    <th className="pb-3 text-right font-medium">Unit Diff</th>
                    <th className="pb-3 text-right font-medium">Groww Value</th>
                    <th className="pb-3 text-right font-medium">CAMS Value</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {comparison.holdings_comparison
                    .filter((row) => {
                      if (mfAuditStatusFilter.length > 0 && !mfAuditStatusFilter.includes(row.status)) {
                        return false;
                      }
                      if (search.trim()) {
                        const q = search.toLowerCase();
                        return `${row.groww_scheme ?? ""} ${row.cams_scheme ?? ""} ${row.folio_no}`.toLowerCase().includes(q);
                      }
                      return true;
                    })
                    .map((row, idx) => (
                    <tr key={idx} className="hover:bg-slate-800/30">
                      <td className="py-2.5 pr-3">
                        <span
                          className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                            row.status === "MATCHED"
                              ? "bg-emerald-500/15 text-emerald-300"
                              : row.status === "UNIT_MISMATCH"
                              ? "bg-amber-500/15 text-amber-300"
                              : "bg-sky-500/15 text-sky-300"
                          }`}
                        >
                          {row.status}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 text-xs text-slate-300">{row.folio_no}</td>
                      <td className="py-2.5 pr-4 text-white">{row.groww_scheme || row.cams_scheme}</td>
                      <td className="py-2.5 text-right text-slate-300">{fmtNum(row.groww_units, 3)}</td>
                      <td className="py-2.5 text-right text-slate-300">{fmtNum(row.cams_units, 3)}</td>
                      <td className="py-2.5 text-right text-slate-400">{fmtNum(row.unit_diff, 3)}</td>
                      <td className="py-2.5 text-right text-white">{fmtINR(row.groww_value)}</td>
                      <td className="py-2.5 text-right text-slate-300">{fmtINR(row.cams_value)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {subTab === "stocks_audit" && growwStocksAudit && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Holdings ↔ Order Qty</div>
                  <div className="mt-1 text-lg font-semibold text-emerald-400">
                    {growwStocksAudit.summary.exact_qty_matches} / {growwStocksAudit.summary.holdings_count} Exact
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Reported Buy Value</div>
                  <div className="mt-1 text-lg font-semibold text-white">
                    {fmtINR(growwStocksAudit.summary.total_reported_cost)}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">FIFO Order History Cost</div>
                  <div className="mt-1 text-lg font-semibold text-sky-400">
                    {fmtINR(growwStocksAudit.summary.total_fifo_cost)}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Cost Match Count</div>
                  <div className="mt-1 text-lg font-semibold text-emerald-400">
                    {growwStocksAudit.summary.exact_cost_matches} / {growwStocksAudit.summary.holdings_count} Matched
                  </div>
                </div>
              </div>

              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="pb-3 font-medium">Status</th>
                    <th className="pb-3 font-medium">Instrument</th>
                    <th className="pb-3 font-medium">Asset</th>
                    <th className="pb-3 text-right font-medium">Holdings Qty</th>
                    <th className="pb-3 text-right font-medium">FIFO Qty</th>
                    <th className="pb-3 text-right font-medium">Reported Cost</th>
                    <th className="pb-3 text-right font-medium">FIFO Cost</th>
                    <th className="pb-3 text-right font-medium">Cost Diff</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {growwStocksAudit.items
                    .filter((r) => {
                      if (stocksAuditStatusFilter.length > 0 && !stocksAuditStatusFilter.includes(r.status)) {
                        return false;
                      }
                      if (search.trim()) {
                        const q = search.toLowerCase();
                        return `${r.instrument_name} ${r.isin}`.toLowerCase().includes(q);
                      }
                      return true;
                    })
                    .map((r) => (
                    <tr key={r.isin} className="hover:bg-slate-800/30">
                      <td className="py-2.5 pr-3">
                        <span
                          className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                            r.status === "MATCHED"
                              ? "bg-emerald-500/15 text-emerald-300"
                              : r.status === "COST_DIFF"
                              ? "bg-amber-500/15 text-amber-300"
                              : "bg-rose-500/15 text-rose-300"
                          }`}
                        >
                          {r.status}
                        </span>
                      </td>
                      <td className="py-2.5 pr-4">
                        <div className="font-medium text-white">{r.instrument_name}</div>
                        <div className="text-xs text-slate-400">{r.isin}</div>
                      </td>
                      <td className="py-2.5 text-xs text-slate-300">{r.asset_class}</td>
                      <td className="py-2.5 text-right text-slate-300">{fmtNum(r.holding_qty, 0)}</td>
                      <td className="py-2.5 text-right text-slate-300">{fmtNum(r.fifo_qty, 0)}</td>
                      <td className="py-2.5 text-right text-white">{fmtINR(r.reported_cost)}</td>
                      <td className="py-2.5 text-right text-sky-300">{fmtINR(r.fifo_cost)}</td>
                      <td className="py-2.5 text-right text-xs text-slate-400">{fmtINR(r.cost_diff)}</td>
                    </tr>
                  ))}
                </tbody>
                <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
                  <tr>
                    <td colSpan={5} className="py-3 pr-4 text-right text-xs uppercase text-slate-400">
                      Totals ({growwStocksAudit.items.length} holdings)
                    </td>
                    <td className="py-3 text-right">{fmtINR(growwStocksAudit.summary.total_reported_cost)}</td>
                    <td className="py-3 text-right text-sky-300">
                      {fmtINR(growwStocksAudit.summary.total_fifo_cost)}
                    </td>
                    <td className="py-3 text-right text-slate-400">
                      {fmtINR(
                        growwStocksAudit.summary.total_reported_cost -
                          growwStocksAudit.summary.total_fifo_cost
                      )}
                    </td>
                  </tr>
                </tfoot>
              </table>
            </div>
          )}
          {(subTab === "mf" || subTab === "stocks" || subTab === "orders" || subTab === "ledger") && (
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
          )}
        </div>
        )}
      </section>
    </div>
  );
}
