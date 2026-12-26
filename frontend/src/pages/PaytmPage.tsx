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
  FundLedgerRow,
  Holding,
  HoldingHorizonAnalysis,
  PaytmMfAudit,
  PaytmReconciliation,
  Transaction,
  fmtINR,
  fmtNum,
} from "../types";

interface PaytmPageProps {
  holdings: Holding[];
  transactions: Transaction[];
  fundLedger: FundLedgerRow[];
  paytmCashBalance: number;
  paytmMfAudit: PaytmMfAudit | null;
  paytmRecon: PaytmReconciliation | null;
  horizon: HoldingHorizonAnalysis | null;
}

export default function PaytmPage({
  holdings,
  transactions,
  fundLedger,
  paytmCashBalance,
  paytmMfAudit,
  paytmRecon,
  horizon,
}: PaytmPageProps) {
  const [subTab, setSubTab] = useState<
    "mf" | "stocks" | "eq_orders" | "ats" | "mf_orders" | "ledger" | "mf_audit" | "stocks_audit"
  >("mf");
  const [tableExpanded, setTableExpanded] = useState(true);
  const [mfAuditStatus, setMfAuditStatus] = useState<string[]>([
    "MATCHED",
    "UNIT_MISMATCH",
    "ONLY_IN_PAYTM",
  ]);
  const [stocksAuditStatus, setStocksAuditStatus] = useState<string[]>([
    "EXACT_MATCH",
    "CORPORATE_ACTION",
    "NO_TRADEBOOK_COST",
    "GAP_MISMATCH",
  ]);
  const [txTypeFilter, setTxTypeFilter] = useState<string[]>(["BUY", "SELL"]);
  const [assetFilter, setAssetFilter] = useState<string[]>(["Equity", "ETF", "Bond"]);
  const [search, setSearch] = useState("");

  const paytmMfHoldings = useMemo(
    () => holdings.filter((h) => h.source_system === "Paytm_PDF" && h.asset_class === "Mutual Fund"),
    [holdings]
  );
  const paytmStockHoldings = useMemo(
    () => holdings.filter((h) => h.source_system === "Paytm_PDF" && h.asset_class !== "Mutual Fund"),
    [holdings]
  );
  const eqOrders = useMemo(() => transactions.filter((t) => t.source_system === "Paytm_EQ"), [transactions]);
  const atsOrders = useMemo(() => transactions.filter((t) => t.source_system === "Paytm_ATS"), [transactions]);
  const mfOrders = useMemo(() => transactions.filter((t) => t.source_system === "Paytm_PDF"), [transactions]);
  const paytmLedger = useMemo(() => fundLedger.filter((l) => l.source_platform === "Paytm Money"), [fundLedger]);

  const { mfInv, mfCur } = useMemo(
    () =>
      paytmMfHoldings.reduce(
        (acc, h) => {
          acc.mfInv += Number(h.invested_value);
          acc.mfCur += Number(h.current_value);
          return acc;
        },
        { mfInv: 0, mfCur: 0 }
      ),
    [paytmMfHoldings]
  );
  const { stInv, stCur } = useMemo(
    () =>
      paytmStockHoldings.reduce(
        (acc, h) => {
          acc.stInv += Number(h.invested_value);
          acc.stCur += Number(h.current_value);
          return acc;
        },
        { stInv: 0, stCur: 0 }
      ),
    [paytmStockHoldings]
  );
  const paytmAllocation = useMemo(
    () => computeAllocation([...paytmMfHoldings, ...paytmStockHoldings]),
    [paytmMfHoldings, paytmStockHoldings]
  );

  const assetFilterSet = useMemo(() => new Set(assetFilter), [assetFilter]);
  const txTypeFilterSet = useMemo(() => new Set(txTypeFilter), [txTypeFilter]);
  const searchLower = search.trim().toLowerCase();

  const activeHoldings = useMemo(() => {
    const list = subTab === "mf" ? paytmMfHoldings : paytmStockHoldings;
    const applyAssetFilter = subTab !== "mf";
    return list.filter((x) => {
      if (applyAssetFilter && x.asset_class && assetFilterSet.size > 0 && !assetFilterSet.has(x.asset_class)) {
        return false;
      }
      if (searchLower && !x.instrument_name.toLowerCase().includes(searchLower)) {
        return false;
      }
      return true;
    });
  }, [subTab, paytmMfHoldings, paytmStockHoldings, assetFilterSet, searchLower]);

  const activeOrders = useMemo(() => {
    const list = subTab === "eq_orders" ? eqOrders : subTab === "ats" ? atsOrders : mfOrders;
    const applyAssetFilter = subTab === "eq_orders" || subTab === "ats";
    return list.filter((t) => {
      if (applyAssetFilter && assetFilterSet.size > 0 && !assetFilterSet.has(t.asset_class)) {
        return false;
      }
      if (txTypeFilterSet.size > 0 && !txTypeFilterSet.has(t.transaction_type)) {
        return false;
      }
      if (searchLower) {
        if (!`${t.instrument_name} ${t.isin ?? ""} ${t.folio_no ?? ""}`.toLowerCase().includes(searchLower)) {
          return false;
        }
      }
      return true;
    });
  }, [subTab, eqOrders, atsOrders, mfOrders, assetFilterSet, txTypeFilterSet, searchLower]);

  const activeListForPager = useMemo<any[]>(() => {
    if (subTab === "mf" || subTab === "stocks") return activeHoldings;
    if (subTab === "eq_orders" || subTab === "ats" || subTab === "mf_orders") return activeOrders;
    if (subTab === "ledger") return paytmLedger;
    return [];
  }, [subTab, activeHoldings, activeOrders, paytmLedger]);

  const pager = usePagination<any>(activeListForPager, 25);

  return (
    <div className="space-y-6">
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">Paytm Mutual Funds</div>
          <div className="mt-2 text-2xl font-bold text-white">{fmtINR(mfCur)}</div>
          <div className="mt-1 text-xs text-slate-400">
            Invested: {fmtINR(mfInv)} ({paytmMfHoldings.length} schemes)
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">Paytm Demat Stocks/ETF</div>
          <div className="mt-2 text-2xl font-bold text-sky-400">{fmtINR(stCur)}</div>
          <div className="mt-1 text-xs text-slate-400">
            Derived FIFO: {fmtINR(stInv)} ({paytmStockHoldings.length} scrips)
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">Total Paytm Portfolio</div>
          <div className="mt-2 text-2xl font-bold text-emerald-400">{fmtINR(mfCur + stCur)}</div>
          <div className="mt-1 text-xs text-slate-400">Total Invested: {fmtINR(mfInv + stInv)}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">Paytm Cash Balance</div>
          <div className="mt-2 text-2xl font-bold text-white">{fmtINR(paytmCashBalance)}</div>
          <div className="mt-1 text-xs text-slate-400">{paytmLedger.length} ledger entries</div>
        </div>
      </section>

      <AssetAllocationSection allocation={paytmAllocation} title="Paytm Money Asset Breakdown" />

      {horizon && (
        <HoldingHorizonCard
          title="Paytm Money Holding Horizon (Short-Term < 1 Yr vs Long-Term ≥ 1 Yr)"
          cutoffDate={horizon.cutoff_date}
          bucket={horizon.summary["Paytm Money"]}
          items={horizon.items.filter((i) => i.platform === "Paytm Money")}
        />
      )}

      <section className="rounded-xl border border-slate-800 bg-slate-900/60">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 px-5 py-4">
          <div className="flex flex-wrap items-center gap-2">
            {[
              { id: "mf", label: `MF Holdings (${paytmMfHoldings.length})` },
              { id: "stocks", label: `Demat Stocks/ETF (${paytmStockHoldings.length})` },
              { id: "eq_orders", label: `Tradebook EQ (${eqOrders.length})` },
              { id: "ats", label: `ATS Statements (${atsOrders.length})` },
              { id: "mf_orders", label: `MF Orders (${mfOrders.length})` },
              { id: "ledger", label: `Fund Ledger (${paytmLedger.length})` },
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
                placeholder="Search Paytm Money..."
                className="rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>

            {(subTab === "stocks" || subTab === "eq_orders" || subTab === "ats") && (
              <AssetClassDropdown selected={assetFilter} onChange={setAssetFilter} />
            )}

            {(subTab === "eq_orders" || subTab === "ats" || subTab === "mf_orders") && (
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

            {subTab === "mf_audit" && (
              <MultiSelectDropdown
                label="Status"
                options={[
                  { value: "MATCHED", label: "Matched" },
                  { value: "UNIT_MISMATCH", label: "Unit Diff" },
                  { value: "ONLY_IN_PAYTM", label: "Only in Paytm" },
                ]}
                selected={mfAuditStatus}
                onChange={setMfAuditStatus}
              />
            )}

            {subTab === "stocks_audit" && (
              <MultiSelectDropdown
                label="Status"
                options={[
                  { value: "EXACT_MATCH", label: "Exact Match" },
                  { value: "CORPORATE_ACTION", label: "Corporate Action" },
                  { value: "NO_TRADEBOOK_COST", label: "No Tradebook Cost (IPO/Demerger)" },
                  { value: "GAP_MISMATCH", label: "Gap Mismatch" },
                ]}
                selected={stocksAuditStatus}
                onChange={setStocksAuditStatus}
              />
            )}

            <ExportCsvButton
              count={
                subTab === "mf" || subTab === "stocks"
                  ? activeHoldings.length
                  : subTab === "eq_orders" || subTab === "ats" || subTab === "mf_orders"
                  ? activeOrders.length
                  : subTab === "ledger"
                  ? paytmLedger.length
                  : subTab === "mf_audit"
                  ? (paytmMfAudit?.items ?? []).filter(
                      (r) =>
                        (mfAuditStatus.length === 0 || mfAuditStatus.includes(r.status)) &&
                        (!search.trim() ||
                          `${r.paytm_scheme} ${r.folio_no} ${r.isin ?? ""}`.toLowerCase().includes(search.toLowerCase()))
                    ).length
                  : (paytmRecon?.holdings_audit ?? []).filter(
                      (r) =>
                        (stocksAuditStatus.length === 0 || stocksAuditStatus.includes(r.status)) &&
                        (!search.trim() ||
                          `${r.instrument_name} ${r.isin}`.toLowerCase().includes(search.toLowerCase()))
                    ).length
              }
              onClick={() => {
                if (subTab === "mf" || subTab === "stocks") {
                  downloadCsv(`paytm_${subTab}_holdings`, activeHoldings, [
                    { header: "Instrument", value: (h) => h.instrument_name },
                    { header: "ISIN", value: (h) => h.isin },
                    { header: "Folio", value: (h) => h.folio_no },
                    { header: "Asset Class", value: (h) => h.asset_class },
                    { header: "Quantity", value: (h) => h.quantity },
                    { header: "Avg Cost", value: (h) => h.avg_buy_price },
                    { header: "Invested Value", value: (h) => h.invested_value },
                    { header: "Current Value", value: (h) => h.current_value },
                    { header: "Unrealized P&L", value: (h) => h.unrealized_pnl },
                  ]);
                } else if (subTab === "eq_orders" || subTab === "ats" || subTab === "mf_orders") {
                  downloadCsv(`paytm_${subTab}`, activeOrders, [
                    { header: "Date", value: (t) => t.execution_date },
                    { header: "Instrument", value: (t) => t.instrument_name },
                    { header: "ISIN", value: (t) => t.isin },
                    { header: "Folio", value: (t) => t.folio_no },
                    { header: "Asset Class", value: (t) => t.asset_class },
                    { header: "Type", value: (t) => t.transaction_type },
                    { header: "Quantity", value: (t) => t.quantity },
                    { header: "Price", value: (t) => t.unit_price },
                    { header: "Amount", value: (t) => t.gross_amount },
                  ]);
                } else if (subTab === "ledger") {
                  downloadCsv("paytm_fund_ledger", paytmLedger, [
                    { header: "Date", value: (l) => l.transaction_date },
                    { header: "Segment", value: (l) => l.segment_type },
                    { header: "Narration", value: (l) => l.narration },
                    { header: "Debit", value: (l) => l.debit },
                    { header: "Credit", value: (l) => l.credit },
                    { header: "Balance", value: (l) => l.balance },
                  ]);
                } else if (subTab === "mf_audit") {
                  const rows = (paytmMfAudit?.items ?? []).filter(
                    (r) =>
                      (mfAuditStatus.length === 0 || mfAuditStatus.includes(r.status)) &&
                      (!search.trim() ||
                        `${r.paytm_scheme} ${r.folio_no} ${r.isin ?? ""}`.toLowerCase().includes(search.toLowerCase()))
                  );
                  downloadCsv("paytm_mf_audit", rows, [
                    { header: "Status", value: (r) => r.status },
                    { header: "Folio", value: (r) => r.folio_no },
                    { header: "Paytm Scheme", value: (r) => r.paytm_scheme },
                    { header: "CAMS Scheme", value: (r) => r.cams_scheme },
                    { header: "Paytm Units", value: (r) => r.paytm_units },
                    { header: "CAMS Units", value: (r) => r.cams_units },
                    { header: "Unit Diff", value: (r) => r.unit_diff },
                    { header: "Paytm Value", value: (r) => r.paytm_value },
                    { header: "CAMS Value", value: (r) => r.cams_value },
                  ]);
                } else if (subTab === "stocks_audit") {
                  const rows = (paytmRecon?.holdings_audit ?? []).filter(
                    (r) =>
                      (stocksAuditStatus.length === 0 || stocksAuditStatus.includes(r.status)) &&
                      (!search.trim() ||
                        `${r.instrument_name} ${r.isin}`.toLowerCase().includes(search.toLowerCase()))
                  );
                  downloadCsv("paytm_stocks_audit", rows, [
                    { header: "Status", value: (r) => r.status },
                    { header: "Instrument", value: (r) => r.instrument_name },
                    { header: "ISIN", value: (r) => r.isin },
                    { header: "Demat Qty", value: (r) => r.demat_qty },
                    { header: "FIFO Qty", value: (r) => r.fifo_qty },
                    { header: "Qty Diff", value: (r) => r.qty_diff },
                    { header: "Derived Cost", value: (r) => r.derived_invested },
                    { header: "Current Value", value: (r) => r.current_value },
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
                  <th className="pb-3 font-medium">Asset Class</th>
                  <th className="pb-3 text-right font-medium">Units / Qty</th>
                  <th className="pb-3 text-right font-medium">Avg Cost</th>
                  <th className="pb-3 text-right font-medium">Invested</th>
                  <th className="pb-3 text-right font-medium">Current</th>
                  <th className="pb-3 text-right font-medium">P&amp;L</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {(pager.pageItems as typeof activeHoldings).map((h) => {
                  const pnl = Number(h.unrealized_pnl);
                  return (
                    <tr key={h.id} className="hover:bg-slate-800/30">
                      <td className="py-3 pr-4">
                        <div className="font-medium text-white">{h.instrument_name}</div>
                        <div className="text-xs text-slate-400">{h.isin || h.category || "—"}</div>
                      </td>
                      <td className="py-3">
                        <span className="rounded-md bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                          {h.asset_class}
                        </span>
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
                    Totals ({activeHoldings.length} rows)
                  </td>
                  <td className="py-3 text-right">
                    {fmtINR(activeHoldings.reduce((a, h) => a + Number(h.invested_value), 0))}
                  </td>
                  <td className="py-3 text-right">
                    {fmtINR(activeHoldings.reduce((a, h) => a + Number(h.current_value), 0))}
                  </td>
                  <td className="py-3 text-right text-emerald-400">
                    {fmtINR(activeHoldings.reduce((a, h) => a + Number(h.unrealized_pnl), 0))}
                  </td>
                </tr>
              </tfoot>
            </table>
          )}

          {(subTab === "eq_orders" || subTab === "ats" || subTab === "mf_orders") && (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-3 font-medium">Date</th>
                  <th className="pb-3 font-medium">Instrument</th>
                  <th className="pb-3 font-medium">ISIN / Folio</th>
                  <th className="pb-3 font-medium">Type</th>
                  <th className="pb-3 text-right font-medium">Qty / Units</th>
                  <th className="pb-3 text-right font-medium">Price / NAV</th>
                  <th className="pb-3 text-right font-medium">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {(pager.pageItems as typeof activeOrders).map((t) => (
                  <tr key={t.id} className="hover:bg-slate-800/30">
                    <td className="py-2.5 pr-4 whitespace-nowrap text-slate-300">{t.execution_date}</td>
                    <td className="py-2.5 pr-4 text-white">{t.instrument_name}</td>
                    <td className="py-2.5 text-xs text-slate-400">{t.isin || t.folio_no || "—"}</td>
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
                    Filtered Total ({activeOrders.length} rows)
                  </td>
                  <td className="py-3 text-right">
                    {fmtINR(activeOrders.reduce((a, t) => a + Number(t.gross_amount), 0))}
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
                  <th className="pb-3 font-medium">Description</th>
                  <th className="pb-3 text-right font-medium">Debit</th>
                  <th className="pb-3 text-right font-medium">Credit</th>
                  <th className="pb-3 text-right font-medium">Balance</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {(pager.pageItems as typeof paytmLedger).map((l) => (
                  <tr key={l.id} className="hover:bg-slate-800/30">
                    <td className="py-2.5 pr-4 whitespace-nowrap text-slate-300">{l.transaction_date}</td>
                    <td className="py-2.5 pr-4 text-xs text-slate-300">{l.segment_type}</td>
                    <td className="py-2.5 pr-4 text-xs text-slate-400">{l.narration || "—"}</td>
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
                    Totals ({paytmLedger.length} entries)
                  </td>
                  <td className="py-3 text-right text-rose-300">
                    {fmtINR(paytmLedger.reduce((a, l) => a + Number(l.debit), 0))}
                  </td>
                  <td className="py-3 text-right text-emerald-300">
                    {fmtINR(paytmLedger.reduce((a, l) => a + Number(l.credit), 0))}
                  </td>
                  <td className="py-3 text-right text-slate-400">—</td>
                </tr>
              </tfoot>
            </table>
          )}

          {subTab === "mf_audit" && paytmMfAudit && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Paytm vs CAMS MF Match</div>
                  <div className="mt-2 flex flex-wrap gap-2 text-xs">
                    <span className="rounded-md bg-emerald-500/15 px-2.5 py-1 text-emerald-300">
                      Matched: {paytmMfAudit.summary.status_counts.MATCHED ?? 0}
                    </span>
                    <span className="rounded-md bg-amber-500/15 px-2.5 py-1 text-amber-300">
                      Unit Diff: {paytmMfAudit.summary.status_counts.UNIT_MISMATCH ?? 0}
                    </span>
                    <span className="rounded-md bg-sky-500/15 px-2.5 py-1 text-sky-300">
                      Only Paytm: {paytmMfAudit.summary.status_counts.ONLY_IN_PAYTM ?? 0}
                    </span>
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Paytm MF Portfolio</div>
                  <div className="mt-2 text-lg font-semibold text-white">
                    {fmtINR(paytmMfAudit.summary.paytm_total_value)}
                  </div>
                  <div className="text-xs text-slate-400">
                    Invested: {fmtINR(paytmMfAudit.summary.paytm_total_invested)}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">MF Orders Confirmed in CAMS</div>
                  <div className="mt-2 text-lg font-semibold text-emerald-400">
                    {paytmMfAudit.summary.paytm_confirmed_in_cams} /{" "}
                    {paytmMfAudit.summary.paytm_orders_count} Orders
                  </div>
                </div>
              </div>

              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="pb-3 font-medium">Status</th>
                    <th className="pb-3 font-medium">Folio</th>
                    <th className="pb-3 font-medium">Scheme</th>
                    <th className="pb-3 text-right font-medium">Paytm Units</th>
                    <th className="pb-3 text-right font-medium">CAMS Units</th>
                    <th className="pb-3 text-right font-medium">Unit Diff</th>
                    <th className="pb-3 text-right font-medium">Paytm Value</th>
                    <th className="pb-3 text-right font-medium">CAMS Value</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {paytmMfAudit.items
                    .filter((r) => {
                      if (mfAuditStatus.length > 0 && !mfAuditStatus.includes(r.status)) return false;
                      if (search.trim()) {
                        const q = search.toLowerCase();
                        return `${r.paytm_scheme} ${r.folio_no} ${r.isin ?? ""}`.toLowerCase().includes(q);
                      }
                      return true;
                    })
                    .map((r, idx) => (
                      <tr key={idx} className="hover:bg-slate-800/30">
                        <td className="py-2.5 pr-3">
                          <span
                            className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                              r.status === "MATCHED"
                                ? "bg-emerald-500/15 text-emerald-300"
                                : r.status === "UNIT_MISMATCH"
                                ? "bg-amber-500/15 text-amber-300"
                                : "bg-sky-500/15 text-sky-300"
                            }`}
                          >
                            {r.status}
                          </span>
                        </td>
                        <td className="py-2.5 pr-3 text-xs text-slate-300">{r.folio_no}</td>
                        <td className="py-2.5 pr-4">
                          <div className="font-medium text-white">{r.paytm_scheme}</div>
                          {r.isin && <div className="text-xs text-slate-400">ISIN: {r.isin}</div>}
                        </td>
                        <td className="py-2.5 text-right text-slate-300">{fmtNum(r.paytm_units, 3)}</td>
                        <td className="py-2.5 text-right text-slate-300">{fmtNum(r.cams_units, 3)}</td>
                        <td className="py-2.5 text-right text-slate-400">{fmtNum(r.unit_diff, 3)}</td>
                        <td className="py-2.5 text-right text-white">{fmtINR(r.paytm_value)}</td>
                        <td className="py-2.5 text-right text-slate-300">{fmtINR(r.cams_value)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          )}

          {subTab === "stocks_audit" && paytmRecon && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Demat ↔ Tradebook+ATS</div>
                  <div className="mt-1 text-lg font-semibold text-emerald-400">
                    {paytmRecon.summary.exact_qty_matches} / {paytmRecon.summary.demat_holdings_count} Exact
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Derived FIFO Invested</div>
                  <div className="mt-1 text-lg font-semibold text-white">
                    {fmtINR(paytmRecon.summary.total_derived_invested)}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Demat Current Value</div>
                  <div className="mt-1 text-lg font-semibold text-sky-400">
                    {fmtINR(paytmRecon.summary.total_current_value)}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Trades ↔ Ledger Days</div>
                  <div className="mt-1 text-lg font-semibold text-emerald-400">
                    {paytmRecon.summary.trade_days_matched_to_ledger} / {paytmRecon.summary.trade_days_total} Matched
                  </div>
                </div>
              </div>

              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="pb-3 font-medium">Status</th>
                    <th className="pb-3 font-medium">Instrument</th>
                    <th className="pb-3 text-right font-medium">Demat Qty</th>
                    <th className="pb-3 text-right font-medium">FIFO Qty</th>
                    <th className="pb-3 text-right font-medium">Derived Invested</th>
                    <th className="pb-3 text-right font-medium">Current Value</th>
                    <th className="pb-3 text-right font-medium">P&amp;L</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {paytmRecon.holdings_audit
                    .filter((r) => {
                      if (stocksAuditStatus.length > 0 && !stocksAuditStatus.includes(r.status)) return false;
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
                              r.status === "EXACT_MATCH"
                                ? "bg-emerald-500/15 text-emerald-300"
                                : r.status === "CORPORATE_ACTION"
                                ? "bg-sky-500/15 text-sky-300"
                                : r.status === "GAP_MISMATCH"
                                ? "bg-amber-500/15 text-amber-300"
                                : "bg-slate-700 text-slate-300"
                            }`}
                          >
                            {r.status}
                          </span>
                        </td>
                        <td className="py-2.5 pr-4">
                          <div className="font-medium text-white">{r.instrument_name}</div>
                          <div className="text-xs text-slate-400">
                            {r.isin} • {r.note}
                          </div>
                        </td>
                        <td className="py-2.5 text-right text-slate-300">{fmtNum(r.demat_qty, 0)}</td>
                        <td className="py-2.5 text-right text-slate-300">{fmtNum(r.fifo_qty, 0)}</td>
                        <td className="py-2.5 text-right text-slate-200">{fmtINR(r.derived_invested)}</td>
                        <td className="py-2.5 text-right font-medium text-white">{fmtINR(r.current_value)}</td>
                        <td
                          className={`py-2.5 text-right font-medium ${
                            r.unrealized_pnl >= 0 ? "text-emerald-400" : "text-rose-400"
                          }`}
                        >
                          {fmtINR(r.unrealized_pnl)}
                        </td>
                      </tr>
                    ))}
                </tbody>
                <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
                  <tr>
                    <td colSpan={4} className="py-3 pr-4 text-right text-xs uppercase text-slate-400">
                      Filtered Totals
                    </td>
                    <td className="py-3 text-right">
                      {fmtINR(
                        paytmRecon.holdings_audit
                          .filter((r) => {
                            if (stocksAuditStatus.length > 0 && !stocksAuditStatus.includes(r.status)) return false;
                            if (search.trim()) {
                              const q = search.toLowerCase();
                              return `${r.instrument_name} ${r.isin}`.toLowerCase().includes(q);
                            }
                            return true;
                          })
                          .reduce((a, r) => a + r.derived_invested, 0)
                      )}
                    </td>
                    <td className="py-3 text-right">
                      {fmtINR(
                        paytmRecon.holdings_audit
                          .filter((r) => {
                            if (stocksAuditStatus.length > 0 && !stocksAuditStatus.includes(r.status)) return false;
                            if (search.trim()) {
                              const q = search.toLowerCase();
                              return `${r.instrument_name} ${r.isin}`.toLowerCase().includes(q);
                            }
                            return true;
                          })
                          .reduce((a, r) => a + r.current_value, 0)
                      )}
                    </td>
                    <td className="py-3 text-right text-rose-400">
                      {fmtINR(
                        paytmRecon.holdings_audit
                          .filter((r) => {
                            if (stocksAuditStatus.length > 0 && !stocksAuditStatus.includes(r.status)) return false;
                            if (search.trim()) {
                              const q = search.toLowerCase();
                              return `${r.instrument_name} ${r.isin}`.toLowerCase().includes(q);
                            }
                            return true;
                          })
                          .reduce((a, r) => a + r.unrealized_pnl, 0)
                      )}
                    </td>
                  </tr>
                </tfoot>
              </table>
            </div>
          )}
          {(subTab === "mf" ||
            subTab === "stocks" ||
            subTab === "eq_orders" ||
            subTab === "ats" ||
            subTab === "mf_orders" ||
            subTab === "ledger") && (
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
