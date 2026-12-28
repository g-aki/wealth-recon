import { useMemo, useState } from "react";
import { Building2, FileCheck2, Layers, Search, ShieldCheck, TrendingUp } from "lucide-react";
import AssetAllocationSection, {
  computeAllocation,
  getCurrentHoldings,
} from "../components/AssetAllocationSection";
import ExportCsvButton from "../components/ExportCsvButton";
import IndianCapitalGainsSection from "../components/IndianCapitalGainsSection";
import IndianYearlyPurchasesSection from "../components/IndianYearlyPurchasesSection";
import MultiSelectDropdown from "../components/MultiSelectDropdown";
import { CollapseToggleButton, TablePagination, usePagination } from "../components/TablePagination";
import {
  BrokerTabId,
  ComparisonData,
  FundLedgerRow,
  GrowwStocksAudit,
  Holding,
  HoldingHorizonAnalysis,
  IndianCapitalGainsData,
  PaytmMfAudit,
  PaytmReconciliation,
  Transaction,
  fmtINR,
  fmtNum,
} from "../types";
import { downloadCsv } from "../utils/csvExport";
import CamsPage from "./CamsPage";
import CdslCasPage from "./CdslCasPage";
import GrowwPage from "./GrowwPage";
import PaytmPage from "./PaytmPage";
import ZerodhaPage from "./ZerodhaPage";

interface IndianBrokersHubProps {
  activeBroker: BrokerTabId;
  onSelectBroker: (id: BrokerTabId) => void;
  holdings: Holding[];
  transactions: Transaction[];
  fundLedger: FundLedgerRow[];
  growwCashBalance: number;
  paytmCashBalance: number;
  comparison: ComparisonData | null;
  growwStocksAudit: GrowwStocksAudit | null;
  paytmMfAudit: PaytmMfAudit | null;
  paytmRecon: PaytmReconciliation | null;
  horizon: HoldingHorizonAnalysis | null;
  indianCapGains?: IndianCapitalGainsData | null;
}

interface BrokerDescriptor {
  id: BrokerTabId;
  label: string;
  subtitle: string;
  icon: typeof TrendingUp;
  countFor: (holdings: Holding[]) => number;
}

function countLatestSnapshot(rows: Holding[]): number {
  const dates = rows
    .map((h) => String(h.as_of_date ?? ""))
    .filter(Boolean)
    .sort();
  const latest = dates.pop() ?? "";
  return latest ? rows.filter((h) => String(h.as_of_date ?? "") === latest).length : rows.length;
}

const BROKER_REGISTRY: BrokerDescriptor[] = [
  {
    id: "all",
    label: "All Brokers",
    subtitle: "Consolidated India Broker Holdings",
    icon: Layers,
    countFor: (hs) => getCurrentHoldings(hs).length,
  },
  {
    id: "groww",
    label: "Groww",
    subtitle: "Stocks, ETFs, Bonds & Direct MFs",
    icon: TrendingUp,
    countFor: (hs) => hs.filter((h) => h.source_system === "Groww").length,
  },
  {
    id: "paytm",
    label: "Paytm Money",
    subtitle: "Demat Equity, MFs & 3-Way Audit",
    icon: Building2,
    countFor: (hs) => hs.filter((h) => h.source_system === "Paytm_PDF").length,
  },
  {
    id: "zerodha",
    label: "Zerodha",
    subtitle: "Console Holdings & EQ Tradebook",
    icon: TrendingUp,
    countFor: (hs) => hs.filter((h) => h.source_system === "Zerodha").length,
  },
  {
    id: "cams",
    label: "CAMS (RTA)",
    subtitle: "Registrar MF Holdings & Ledger",
    icon: FileCheck2,
    countFor: (hs) => countLatestSnapshot(hs.filter((h) => h.source_system === "CAMS_PDF")),
  },
  {
    id: "cdsl_cas",
    label: "CDSL CAS",
    subtitle: "Depository Stocks, ETFs & MFs",
    icon: ShieldCheck,
    countFor: (hs) =>
      countLatestSnapshot(
        hs.filter((h) => h.source_system === "CDSL_CAS" && Number(h.quantity) > 0)
      ),
  },
];

export default function IndianBrokersHub({
  activeBroker,
  onSelectBroker,
  holdings,
  transactions,
  fundLedger,
  growwCashBalance,
  paytmCashBalance,
  comparison,
  growwStocksAudit,
  paytmMfAudit,
  paytmRecon,
  horizon,
  indianCapGains = null,
}: IndianBrokersHubProps) {
  const [search, setSearch] = useState("");
  const [platformFilter, setPlatformFilter] = useState<string[]>([]);
  const [assetFilter, setAssetFilter] = useState<string[]>([]);
  const [holdingsExpanded, setHoldingsExpanded] = useState(true);
  const [brokerSectionTab, setBrokerSectionTab] = useState<"overview" | "purchases" | "capgains">("overview");

  const allPrimaryHoldings = useMemo(() => {
    const q = search.trim().toLowerCase();
    return getCurrentHoldings(holdings).filter((h) => {
      const plat =
        h.source_platform === "Paytm Money" || h.source_platform === "External"
          ? "Paytm Money"
          : h.source_platform;
      if (platformFilter.length > 0 && !platformFilter.includes(plat)) return false;
      if (assetFilter.length > 0 && !assetFilter.includes(h.asset_class)) return false;
      if (q && !`${h.instrument_name} ${h.isin ?? ""} ${h.folio_no ?? ""} ${plat}`.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [holdings, platformFilter, assetFilter, search]);

  const totalInv = useMemo(
    () => allPrimaryHoldings.reduce((acc, h) => acc + Number(h.invested_value || 0), 0),
    [allPrimaryHoldings]
  );
  const totalCur = useMemo(
    () => allPrimaryHoldings.reduce((acc, h) => acc + Number(h.current_value || 0), 0),
    [allPrimaryHoldings]
  );
  const totalPnl = totalCur - totalInv;
  const allBrokerAllocation = useMemo(
    () => computeAllocation(allPrimaryHoldings),
    [allPrimaryHoldings]
  );
  const holdingsPager = usePagination(allPrimaryHoldings, 25);

  return (
    <div className="space-y-6">
      {/* Scalable Broker Selector Bar */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        {BROKER_REGISTRY.map((b) => {
          const Icon = b.icon;
          const count = b.countFor(holdings);
          const selected = activeBroker === b.id;
          return (
            <button
              key={b.id}
              type="button"
              onClick={() => onSelectBroker(b.id)}
              className={`flex items-start justify-between rounded-xl border p-4 text-left transition ${
                selected
                  ? "border-sky-500/60 bg-sky-500/10 shadow-sm"
                  : "border-slate-800 bg-slate-900/60 hover:border-slate-700 hover:bg-slate-900"
              }`}
            >
              <div className="space-y-1 min-w-0 pr-2">
                <div className="flex items-center gap-2">
                  <Icon className={`h-4 w-4 shrink-0 ${selected ? "text-sky-400" : "text-slate-400"}`} />
                  <span className={`truncate text-sm font-semibold ${selected ? "text-white" : "text-slate-200"}`}>
                    {b.label}
                  </span>
                </div>
                <div className="text-xs text-slate-400 line-clamp-1">{b.subtitle}</div>
              </div>
              <span
                className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${
                  selected ? "bg-sky-600 text-white" : "bg-slate-800 text-slate-300"
                }`}
              >
                {count}
              </span>
            </button>
          );
        })}
      </div>

      {/* Indian Brokers Section Sub-Tabs */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 pb-3">
        {[
          { id: "overview", label: "Holdings & Overview" },
          { id: "purchases", label: "Yearly Purchases" },
          ...(activeBroker !== "cams" && activeBroker !== "cdsl_cas"
            ? [{ id: "capgains", label: "Capital Gains (FIFO)" }]
            : []),
        ].map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setBrokerSectionTab(tab.id as typeof brokerSectionTab)}
            className={`rounded-lg px-3.5 py-2 text-xs font-medium transition ${
              brokerSectionTab === tab.id
                ? "bg-sky-600 text-white shadow-sm"
                : "border border-slate-800 bg-slate-900/60 text-slate-300 hover:border-slate-700 hover:text-white"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {brokerSectionTab === "overview" && activeBroker === "all" && (
        <div className="space-y-6">
          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
              <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
                Total Invested (India Brokers)
              </div>
              <div className="mt-2 text-2xl font-bold text-white">{fmtINR(totalInv)}</div>
              <div className="mt-1 text-xs text-slate-400">{allPrimaryHoldings.length} deduplicated holdings</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
              <div className="text-xs font-medium uppercase tracking-wider text-slate-400">Current Value</div>
              <div className="mt-2 text-2xl font-bold text-sky-400">{fmtINR(totalCur)}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
              <div className="text-xs font-medium uppercase tracking-wider text-slate-400">Unrealized P&amp;L</div>
              <div className={`mt-2 text-2xl font-bold ${totalPnl >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
                {fmtINR(totalPnl)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
              <div className="text-xs font-medium uppercase tracking-wider text-slate-400">Broker Cash Balance</div>
              <div className="mt-2 text-2xl font-bold text-white">
                {fmtINR(growwCashBalance + paytmCashBalance)}
              </div>
              <div className="mt-1 text-xs text-slate-400">
                Groww: {fmtINR(growwCashBalance)} • Paytm: {fmtINR(paytmCashBalance)}
              </div>
            </div>
          </section>

          <AssetAllocationSection
            allocation={allBrokerAllocation}
            title="All Indian Brokers Asset Breakdown"
          />

          <section className="rounded-xl border border-slate-800 bg-slate-900/60">
            <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 px-5 py-4">
              <h2 className="text-sm font-semibold text-white">
                All Indian Broker Holdings ({allPrimaryHoldings.length})
              </h2>
              <div className="flex flex-wrap items-center gap-3">
                <div className="relative">
                  <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                  <input
                    type="text"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search scheme, stock, ISIN..."
                    className="rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
                  />
                </div>
                <MultiSelectDropdown
                  label="Platform"
                  options={[
                    { value: "Groww", label: "Groww" },
                    { value: "Paytm Money", label: "Paytm Money" },
                    { value: "Zerodha", label: "Zerodha" },
                  ]}
                  selected={platformFilter}
                  onChange={setPlatformFilter}
                />
                <MultiSelectDropdown
                  label="Asset Class"
                  options={[
                    { value: "Equity", label: "Equity" },
                    { value: "ETF", label: "ETF" },
                    { value: "Bond", label: "Bond" },
                    { value: "Mutual Fund", label: "Mutual Fund" },
                  ]}
                  selected={assetFilter}
                  onChange={setAssetFilter}
                />
                <ExportCsvButton
                  count={allPrimaryHoldings.length}
                  onClick={() =>
                    downloadCsv("all_indian_brokers_holdings", allPrimaryHoldings, [
                      { header: "Instrument", value: (h) => h.instrument_name },
                      { header: "Platform", value: (h) => (h.source_platform === "External" ? "Paytm Money" : h.source_platform) },
                      { header: "Asset Class", value: (h) => h.asset_class },
                      { header: "Quantity", value: (h) => h.quantity },
                      { header: "Avg Price", value: (h) => h.avg_buy_price },
                      { header: "Invested", value: (h) => h.invested_value },
                      { header: "Current Value", value: (h) => h.current_value },
                      { header: "Unrealized P&L", value: (h) => h.unrealized_pnl },
                    ])
                  }
                />
                <CollapseToggleButton expanded={holdingsExpanded} onToggle={() => setHoldingsExpanded((v) => !v)} />
              </div>
            </div>

            {holdingsExpanded && (
            <div className="overflow-x-auto p-5">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="pb-3 font-medium">Instrument</th>
                    <th className="pb-3 font-medium">Platform</th>
                    <th className="pb-3 font-medium">Asset Class</th>
                    <th className="pb-3 text-right font-medium">Qty / Units</th>
                    <th className="pb-3 text-right font-medium">Invested</th>
                    <th className="pb-3 text-right font-medium">Current Value</th>
                    <th className="pb-3 text-right font-medium">P&amp;L</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {holdingsPager.pageItems.map((h) => (
                    <tr key={h.id} className="hover:bg-slate-800/30">
                      <td className="py-2.5 pr-4">
                        <div className="font-medium text-white">{h.instrument_name}</div>
                        <div className="text-xs text-slate-400">{h.isin || h.folio_no || "—"}</div>
                      </td>
                      <td className="py-2.5 pr-3">
                        <span className="rounded-md bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                          {h.source_platform === "External" ? "Paytm Money" : h.source_platform}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 text-xs text-slate-300">{h.asset_class}</td>
                      <td className="py-2.5 text-right text-slate-300">{fmtNum(h.quantity, 3)}</td>
                      <td className="py-2.5 text-right text-slate-200">{fmtINR(h.invested_value)}</td>
                      <td className="py-2.5 text-right font-medium text-white">{fmtINR(h.current_value)}</td>
                      <td
                        className={`py-2.5 text-right font-medium ${
                          Number(h.unrealized_pnl) >= 0 ? "text-emerald-400" : "text-rose-400"
                        }`}
                      >
                        {fmtINR(h.unrealized_pnl)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <TablePagination
                page={holdingsPager.page}
                pageSize={holdingsPager.pageSize}
                totalPages={holdingsPager.totalPages}
                totalItems={holdingsPager.totalItems}
                startIdx={holdingsPager.startIdx}
                endIdx={holdingsPager.endIdx}
                onPageChange={holdingsPager.setPage}
                onPageSizeChange={holdingsPager.setPageSize}
              />
            </div>
            )}
          </section>
        </div>
      )}

      {brokerSectionTab === "overview" && activeBroker === "groww" && (
        <GrowwPage
          holdings={holdings}
          transactions={transactions}
          fundLedger={fundLedger}
          growwCashBalance={growwCashBalance}
          comparison={comparison}
          growwStocksAudit={growwStocksAudit}
          horizon={horizon}
        />
      )}

      {brokerSectionTab === "overview" && activeBroker === "paytm" && (
        <PaytmPage
          holdings={holdings}
          transactions={transactions}
          fundLedger={fundLedger}
          paytmCashBalance={paytmCashBalance}
          paytmMfAudit={paytmMfAudit}
          paytmRecon={paytmRecon}
          horizon={horizon}
        />
      )}

      {brokerSectionTab === "overview" && activeBroker === "zerodha" && (
        <ZerodhaPage holdings={holdings} transactions={transactions} horizon={horizon} />
      )}

      {brokerSectionTab === "overview" && activeBroker === "cams" && (
        <CamsPage holdings={holdings} transactions={transactions} />
      )}

      {brokerSectionTab === "overview" && activeBroker === "cdsl_cas" && (
        <CdslCasPage holdings={holdings} transactions={transactions} />
      )}

      {brokerSectionTab === "purchases" && (
        <IndianYearlyPurchasesSection activeBroker={activeBroker} transactions={transactions} />
      )}

      {brokerSectionTab === "capgains" && activeBroker !== "cams" && activeBroker !== "cdsl_cas" && (
        <IndianCapitalGainsSection activeBroker={activeBroker} data={indianCapGains} />
      )}
    </div>
  );
}
