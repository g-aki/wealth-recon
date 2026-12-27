import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Building2,
  Calendar,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Database,
  DollarSign,
  Landmark,
  Search,
  TrendingUp,
  Wallet,
} from "lucide-react";
import AssetAllocationSection, { computePlatformAllocation } from "../components/AssetAllocationSection";
import ExportCsvButton from "../components/ExportCsvButton";
import HoldingHorizonCard from "../components/HoldingHorizonCard";
import MultiSelectDropdown from "../components/MultiSelectDropdown";
import { TablePagination, usePagination } from "../components/TablePagination";
import { downloadCsv } from "../utils/csvExport";
import {
  AssetAllocation,
  BrokerTabId,
  EpfSummaryData,
  Holding,
  HoldingHorizonAnalysis,
  KPIs,
  PageId,
  SourceFile,
  TimelineCoverage,
  UsPortfolioData,
  XirrAnalysis,
  fmtINR,
  fmtNum,
  fmtUSD,
} from "../types";

interface OverviewPageProps {
  kpis: KPIs | null;
  allocation: AssetAllocation[];
  holdings: Holding[];
  sourceFiles: SourceFile[];
  timeline: TimelineCoverage | null;
  horizon: HoldingHorizonAnalysis | null;
  xirr?: XirrAnalysis | null;
  usPortfolio?: UsPortfolioData | null;
  epfSummary?: EpfSummaryData | null;
  onNavigate?: (page: PageId, brokerId?: BrokerTabId) => void;
  loading: boolean;
}

export default function OverviewPage({
  kpis,
  allocation,
  holdings,
  sourceFiles,
  timeline,
  horizon,
  xirr,
  usPortfolio,
  epfSummary,
  onNavigate,
  loading,
}: OverviewPageProps) {
  const [allocationView, setAllocationView] = useState<"asset" | "platform">("asset");
  const [usdInrRate, setUsdInrRate] = useState<number>(() => usPortfolio?.summary?.current_fx_rate ?? 91.9);
  const [holdingsExpanded, setHoldingsExpanded] = useState(false);

  useEffect(() => {
    if (usPortfolio?.summary?.current_fx_rate) {
      setUsdInrRate(usPortfolio.summary.current_fx_rate);
    }
  }, [usPortfolio?.summary?.current_fx_rate]);
  const [assetFilter, setAssetFilter] = useState<string[]>(["Equity", "ETF", "Bond", "Mutual Fund"]);
  const [platformFilter, setPlatformFilter] = useState<string[]>(["Groww", "Paytm", "Zerodha"]);
  const [search, setSearch] = useState("");

  const platformAllocation = useMemo(() => computePlatformAllocation(holdings), [holdings]);

  const isPrimaryHolding = (h: Holding) =>
    h.source_system === "Groww" ||
    h.source_system === "Zerodha" ||
    (h.source_system === "Paytm_PDF" && (h.asset_class === "Equity" || h.asset_class === "ETF"));

  const hasPrimaryHoldings = useMemo(() => holdings.some(isPrimaryHolding), [holdings]);
  const latestCdslAsOfDate = useMemo(() => {
    if (hasPrimaryHoldings) return null;
    return (
      holdings
        .filter((h) => h.source_system === "CDSL_CAS" && h.as_of_date)
        .map((h) => String(h.as_of_date))
        .sort()
        .pop() ?? null
    );
  }, [holdings, hasPrimaryHoldings]);

  // Deduplicated primary consolidated holdings (Groww all + Paytm Demat Equity/ETF + Zerodha),
  // falling back to the latest CDSL_CAS snapshot only when no primary broker holdings exist.
  const consolidatedHoldings = useMemo(() => {
    return holdings.filter((h) => {
      if (hasPrimaryHoldings) {
        if (!isPrimaryHolding(h)) return false;
      } else {
        if (h.source_system !== "CDSL_CAS") return false;
        if (latestCdslAsOfDate && String(h.as_of_date ?? "") !== latestCdslAsOfDate) return false;
      }
      if (assetFilter.length > 0 && !assetFilter.includes(h.asset_class)) return false;
      if (hasPrimaryHoldings) {
        const plat =
          h.source_platform === "Paytm Money" || h.source_platform === "External"
            ? "Paytm"
            : h.source_platform === "Zerodha"
            ? "Zerodha"
            : "Groww";
        if (platformFilter.length > 0 && !platformFilter.includes(plat)) return false;
      }
      if (search.trim()) {
        const q = search.toLowerCase();
        const hay = `${h.instrument_name} ${h.isin ?? ""} ${h.folio_no ?? ""} ${h.source_platform}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [holdings, hasPrimaryHoldings, latestCdslAsOfDate, assetFilter, platformFilter, search]);

  const holdingsPager = usePagination(consolidatedHoldings, 25);

  const cashTotal = (kpis?.groww_cash_balance ?? 0) + (kpis?.paytm_cash_balance ?? 0);
  const indiaMarketVal = (kpis?.current_value ?? 0) + cashTotal;
  const epfBal = epfSummary?.has_epf ? epfSummary.summary.net_epf_balance : 0;
  const totalIndiaWealth = indiaMarketVal + epfBal;
  const usSummary = usPortfolio?.summary;
  const usingLiveSbiRate = Boolean(usSummary?.current_fx_rate && Math.abs(usdInrRate - usSummary.current_fx_rate) < 0.001);
  const usValInr = usingLiveSbiRate && usSummary?.current_value_inr !== undefined
    ? usSummary.current_value_inr
    : (usSummary?.current_value_usd ?? 0) * usdInrRate;
  const usInvInr = usingLiveSbiRate && usSummary?.total_invested_inr !== undefined
    ? usSummary.total_invested_inr
    : (usSummary?.total_invested_usd ?? 0) * usdInrRate;
  const usPnlInr = usValInr - usInvInr;
  const totalGlobalWealth = totalIndiaWealth + usValInr;

  const totalAssetAllocation = useMemo<AssetAllocation[]>(() => {
    const base = allocation.map((a) => ({ ...a }));
    if (epfSummary?.has_epf && epfBal > 0) {
      const epfInv = epfSummary.summary.total_ee_contrib + epfSummary.summary.total_er_contrib;
      const epfPnl = epfSummary.summary.total_interest;
      base.push({
        asset_class: "EPF & Retirement",
        holdings_count: epfSummary.summary.companies_count,
        invested_value: epfInv,
        current_value: epfBal,
        unrealized_pnl: epfPnl,
        pnl_pct: epfInv > 0 ? Number(((epfPnl / epfInv) * 100).toFixed(2)) : 0,
        allocation_pct: 0,
      });
    }
    if (usSummary && usSummary.current_value_usd > 0) {
      base.push({
        asset_class: "US Equities & ESPP",
        holdings_count: usSummary.positions_count,
        invested_value: usInvInr,
        current_value: usValInr,
        unrealized_pnl: usPnlInr,
        pnl_pct: usInvInr > 0 ? Number(((usPnlInr / usInvInr) * 100).toFixed(2)) : usSummary.pnl_pct,
        allocation_pct: 0,
      });
    }
    const grandTotal = base.reduce((acc, r) => acc + r.current_value, 0);
    return base
      .map((r) => ({
        ...r,
        allocation_pct: grandTotal > 0 ? Number(((r.current_value / grandTotal) * 100).toFixed(2)) : 0,
      }))
      .sort((a, b) => b.current_value - a.current_value);
  }, [allocation, epfSummary, epfBal, usSummary, usValInr, usInvInr, usPnlInr]);

  const totalPlatformAllocation = useMemo<AssetAllocation[]>(() => {
    const base = platformAllocation.map((a) => ({ ...a }));
    if (epfSummary?.has_epf && epfBal > 0) {
      const epfInv = epfSummary.summary.total_ee_contrib + epfSummary.summary.total_er_contrib;
      const epfPnl = epfSummary.summary.total_interest;
      base.push({
        asset_class: "EPF (EPFO)",
        holdings_count: epfSummary.summary.companies_count,
        invested_value: epfInv,
        current_value: epfBal,
        unrealized_pnl: epfPnl,
        pnl_pct: epfInv > 0 ? Number(((epfPnl / epfInv) * 100).toFixed(2)) : 0,
        allocation_pct: 0,
      });
    }
    if (usSummary && usSummary.current_value_usd > 0) {
      base.push({
        asset_class: "US Brokers (Schwab/Fidelity)",
        holdings_count: usSummary.positions_count,
        invested_value: usInvInr,
        current_value: usValInr,
        unrealized_pnl: usPnlInr,
        pnl_pct: usInvInr > 0 ? Number(((usPnlInr / usInvInr) * 100).toFixed(2)) : usSummary.pnl_pct,
        allocation_pct: 0,
      });
    }
    const grandTotal = base.reduce((acc, r) => acc + r.current_value, 0);
    return base
      .map((r) => ({
        ...r,
        allocation_pct: grandTotal > 0 ? Number(((r.current_value / grandTotal) * 100).toFixed(2)) : 0,
      }))
      .sort((a, b) => b.current_value - a.current_value);
  }, [platformAllocation, epfSummary, epfBal, usSummary, usValInr, usInvInr, usPnlInr]);

  return (
    <div className="space-y-6">
      {/* Global Wealth Pillars (India Market + EPF + US Equities) */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-white">Total Wealth Pillars (India INR + US USD)</h2>
            <p className="text-xs text-slate-400">
              Consolidated view across Indian Brokers, Retirement (EPF), and US Equities — click any pillar to drill down
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-4">
            <label className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-400">
              <span>
                SBI TT Buy{usSummary?.current_fx_date ? ` (${usSummary.current_fx_date})` : ""}:
              </span>
              <input
                type="number"
                step="0.01"
                min="1"
                value={usdInrRate}
                onChange={(e) => setUsdInrRate(Math.max(1, Number(e.target.value) || 91.9))}
                className="w-16 bg-transparent font-medium text-white focus:outline-none"
              />
            </label>
            <div className="text-right">
              <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
                Total Net Worth (INR Eq.)
              </div>
              <div className="text-2xl font-bold text-emerald-400">{loading ? "—" : fmtINR(totalGlobalWealth)}</div>
            </div>
          </div>
        </div>

        {kpis?.using_cdsl_cas_fallback && (
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-sky-500/30 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">
            <Database className="h-4 w-4 shrink-0 text-sky-400" />
            <span>
              Showing Indian holdings from your latest <strong>CDSL CAS</strong> snapshot
              {kpis.cdsl_cas_as_of_date ? ` (${kpis.cdsl_cas_as_of_date})` : ""} as a fallback
              because no primary broker holdings (Groww / Paytm / Zerodha) are uploaded yet.
            </span>
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <button
            type="button"
            onClick={() => onNavigate?.("brokers")}
            className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-left transition hover:border-sky-500/50 hover:bg-slate-950"
          >
            <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-slate-400">
              <span>Indian Brokers (INR)</span>
              <Building2 className="h-4 w-4 text-sky-400" />
            </div>
            <div className="mt-1.5 text-2xl font-bold text-white">{loading ? "—" : fmtINR(indiaMarketVal)}</div>
            <div className="mt-1 text-xs text-slate-400">
              Invested: {fmtINR(kpis?.total_invested)} • Cash: {fmtINR(cashTotal)}
            </div>
          </button>

          <button
            type="button"
            onClick={() => onNavigate?.("epf")}
            className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-left transition hover:border-emerald-500/50 hover:bg-slate-950"
          >
            <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-slate-400">
              <span>EPF &amp; Retirement (INR)</span>
              <Landmark className="h-4 w-4 text-emerald-400" />
            </div>
            <div className="mt-1.5 text-2xl font-bold text-emerald-400">
              {epfSummary?.has_epf ? fmtINR(epfBal) : "—"}
            </div>
            <div className="mt-1 text-xs text-slate-400">
              {epfSummary?.has_epf
                ? `${epfSummary.summary.companies_count} employers • Interest: ${fmtINR(epfSummary.summary.total_interest)}`
                : "Upload EPF passbooks to track"}
            </div>
          </button>

          <button
            type="button"
            onClick={() => onNavigate?.("us_stocks")}
            className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-left transition hover:border-sky-500/50 hover:bg-slate-950"
          >
            <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-slate-400">
              <span>Foreign Stocks &amp; ESPP</span>
              <DollarSign className="h-4 w-4 text-sky-400" />
            </div>
            <div className="mt-1.5 text-2xl font-bold text-sky-400">
              {usSummary && usSummary.lots_count > 0 ? fmtUSD(usSummary.current_value_usd) : "—"}
            </div>
            <div className="mt-1 text-xs text-slate-400">
              {usSummary && usSummary.lots_count > 0
                ? `≈ ${fmtINR(usValInr)} • ${usSummary.positions_count} symbols • ${usSummary.lots_count} lots`
                : "Upload Schwab / Fidelity CSVs"}
            </div>
          </button>
        </div>
      </section>

      {/* KPI Cards */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-slate-400">
            <span>Total Invested (Deduplicated)</span>
            <Wallet className="h-4 w-4 text-slate-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {loading ? "—" : fmtINR(kpis?.total_invested)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            {kpis?.groww_direct_count ?? 0} Groww ({fmtINR(kpis?.groww_direct_invested)}) +{" "}
            {kpis?.paytm_external_count ?? 0} Paytm MF ({fmtINR(kpis?.paytm_external_invested)})
          </div>
          <div className="mt-0.5 text-xs text-slate-500">
            + {kpis?.paytm_stocks_count ?? 0} Paytm Stocks FIFO ({fmtINR(kpis?.paytm_stocks_invested)}) •{" "}
            {kpis?.zerodha_count ?? 0} Zerodha ({fmtINR(kpis?.zerodha_invested)})
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-slate-400">
            <span>Current Portfolio Value</span>
            <TrendingUp className="h-4 w-4 text-sky-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {loading ? "—" : fmtINR(kpis?.current_value)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Incl. {kpis?.paytm_stocks_count ?? 0} Paytm Demat ({fmtINR(kpis?.paytm_stocks_value)}) •{" "}
            {kpis?.zerodha_count ?? 0} Zerodha ({fmtINR(kpis?.zerodha_value)})
          </div>
          <div className="mt-0.5 text-xs text-slate-500">
            Cash: Groww {fmtINR(kpis?.groww_cash_balance)} • Paytm {fmtINR(kpis?.paytm_cash_balance)}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-slate-400">
            <span>Unrealized P&amp;L</span>
            {(kpis?.unrealized_pnl ?? 0) >= 0 ? (
              <ArrowUpRight className="h-4 w-4 text-emerald-400" />
            ) : (
              <ArrowDownRight className="h-4 w-4 text-rose-400" />
            )}
          </div>
          <div
            className={`mt-2 text-2xl font-bold ${
              (kpis?.unrealized_pnl ?? 0) >= 0 ? "text-emerald-400" : "text-rose-400"
            }`}
          >
            {loading ? "—" : fmtINR(kpis?.unrealized_pnl)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Abs:{" "}
            <span className={(kpis?.pnl_pct ?? 0) >= 0 ? "text-emerald-400" : "text-rose-400"}>
              {(kpis?.pnl_pct ?? 0) >= 0 ? "+" : ""}
              {kpis?.pnl_pct ?? 0}%
            </span>
            {xirr?.portfolio_in.xirr_pct !== null && xirr?.portfolio_in.xirr_pct !== undefined && (
              <>
                {" "}
                • XIRR:{" "}
                <span className={xirr.portfolio_in.xirr_pct >= 0 ? "text-sky-400 font-medium" : "text-rose-400 font-medium"}>
                  {xirr.portfolio_in.xirr_pct >= 0 ? "+" : ""}
                  {xirr.portfolio_in.xirr_pct}%
                </span>
              </>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-slate-400">
            <span>Multi-Source Records</span>
            <Database className="h-4 w-4 text-indigo-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {loading ? "—" : kpis?.total_tx_all_sources ?? 0}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            {kpis?.transactions_count ?? 0} Groww + {kpis?.paytm_tx_count ?? 0} Paytm +{" "}
            {kpis?.cams_tx_count ?? 0} CAMS + {kpis?.zerodha_tx_count ?? 0} Zerodha across {sourceFiles.length} files
          </div>
        </div>
      </section>

      {/* Timeline Status Banner */}
      {timeline && timeline.paytm_eq_tradebook.missing_gaps.length > 0 ? (
        <section className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <AlertTriangle className="h-5 w-5 text-amber-400" />
              <div>
                <h2 className="text-sm font-semibold text-amber-200">
                  Missing Statement Timelines Detected
                </h2>
                <p className="text-xs text-amber-300/80">
                  {timeline.paytm_eq_tradebook.missing_gaps.length} gap(s) detected in Paytm Equity coverage.
                </p>
              </div>
            </div>
          </div>
        </section>
      ) : timeline ? (
        <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-5 py-3 text-xs text-emerald-300">
          <span className="inline-flex items-center gap-2 font-medium">
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            {sourceFiles.length === 0
              ? "No statements uploaded yet for this portfolio"
              : timeline.paytm_eq_tradebook.expected_window.start
              ? `Statement Timeline Coverage Complete (${timeline.paytm_eq_tradebook.expected_window.start} → ${timeline.paytm_eq_tradebook.expected_window.end}) — 0 missing gaps`
              : "Statement Timeline Coverage Complete — 0 missing gaps"}
          </span>
          <span className="inline-flex items-center gap-1 text-emerald-400/80">
            <Calendar className="h-3.5 w-3.5" />
            {sourceFiles.length} files verified
          </span>
        </section>
      ) : null}

      {/* Allocation Section */}
      <div className="space-y-3">
        <div className="flex items-center justify-end">
          <div className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900/70 p-1">
            <button
              onClick={() => setAllocationView("asset")}
              className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                allocationView === "asset"
                  ? "bg-sky-600 text-white"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              By Asset Class
            </button>
            <button
              onClick={() => setAllocationView("platform")}
              className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                allocationView === "platform"
                  ? "bg-sky-600 text-white"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              By Platform
            </button>
          </div>
        </div>
        {allocationView === "asset" ? (
          <AssetAllocationSection
            allocation={totalAssetAllocation}
            chartTitle="Total Wealth Asset Allocation (INR Eq.)"
            title="Consolidated Asset Class Breakdown (India + US + EPF)"
          />
        ) : (
          <AssetAllocationSection
            allocation={totalPlatformAllocation}
            chartTitle="Total Platform Allocation (INR Eq.)"
            title="Consolidated Platform Breakdown (India + US + EPF)"
            dimensionLabel="Platform"
          />
        )}
      </div>

      {horizon && (
        <HoldingHorizonCard
          cutoffDate={horizon.cutoff_date}
          bucket={horizon.summary.All}
          items={horizon.items}
        />
      )}

      {/* Consolidated Holdings Table (Collapsible) */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/60">
        <div className="flex flex-wrap items-center justify-between gap-4 px-5 py-4">
          <button
            type="button"
            onClick={() => setHoldingsExpanded((v) => !v)}
            className="flex items-center gap-2.5 text-left group"
          >
            <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-slate-700 bg-slate-950 text-slate-300 group-hover:border-sky-500 group-hover:text-white">
              {holdingsExpanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            </span>
            <div>
              <h2 className="text-sm font-semibold text-white">
                Consolidated Holdings — All Indian Platforms ({consolidatedHoldings.length})
              </h2>
              <p className="text-xs text-slate-400">
                {holdingsExpanded
                  ? "Click to collapse holdings table"
                  : `Click to expand ${consolidatedHoldings.length} deduplicated Groww, Paytm Money & Zerodha holdings`}
              </p>
            </div>
          </button>
          <div className="flex flex-wrap items-center gap-3">
            {holdingsExpanded && (
              <>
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
                {hasPrimaryHoldings && (
                <MultiSelectDropdown
                  label="Platform"
                  options={[
                    { value: "Groww", label: "Groww" },
                    { value: "Paytm", label: "Paytm Money" },
                    { value: "Zerodha", label: "Zerodha" },
                  ]}
                  selected={platformFilter}
                  onChange={setPlatformFilter}
                />
                )}
                <MultiSelectDropdown
                  label="Asset Class"
                  options={[
                    { value: "Equity", label: "Stocks" },
                    { value: "ETF", label: "ETF" },
                    { value: "Bond", label: "Bond" },
                    { value: "Mutual Fund", label: "Mutual Fund" },
                  ]}
                  selected={assetFilter}
                  onChange={setAssetFilter}
                />
              </>
            )}
            <ExportCsvButton
              count={consolidatedHoldings.length}
              onClick={() =>
                downloadCsv("consolidated_holdings", consolidatedHoldings, [
                  { header: "Instrument", value: (h) => h.instrument_name },
                  { header: "ISIN", value: (h) => h.isin },
                  { header: "Folio", value: (h) => h.folio_no },
                  { header: "Platform", value: (h) => (h.source_platform === "External" ? "Paytm (via Groww)" : h.source_platform) },
                  { header: "Asset Class", value: (h) => h.asset_class },
                  { header: "Quantity", value: (h) => h.quantity },
                  { header: "Avg Price", value: (h) => h.avg_buy_price },
                  { header: "Invested Value", value: (h) => h.invested_value },
                  { header: "Current Value", value: (h) => h.current_value },
                  { header: "Unrealized P&L", value: (h) => h.unrealized_pnl },
                ])
              }
            />
          </div>
        </div>

        {holdingsExpanded && (
        <div className="overflow-x-auto border-t border-slate-800 p-5">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="pb-3 font-medium">Instrument</th>
                <th className="pb-3 font-medium">Platform</th>
                <th className="pb-3 font-medium">Asset Class</th>
                <th className="pb-3 text-right font-medium">Units / Qty</th>
                <th className="pb-3 text-right font-medium">Avg Cost</th>
                <th className="pb-3 text-right font-medium">Invested</th>
                <th className="pb-3 text-right font-medium">Current</th>
                <th className="pb-3 text-right font-medium">Unrealized P&amp;L</th>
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
                        {h.isin ? `ISIN: ${h.isin} ` : ""}
                        {h.folio_no ? `Folio: ${h.folio_no} ` : ""}
                      </div>
                    </td>
                    <td className="py-3">
                      <span
                        className={`rounded-md px-2 py-0.5 text-xs ${
                          h.source_platform === "Paytm Money" || h.source_platform === "External"
                            ? "bg-teal-500/15 text-teal-300"
                            : h.source_platform === "Zerodha"
                            ? "bg-indigo-500/15 text-indigo-300"
                            : "bg-sky-500/15 text-sky-300"
                        }`}
                      >
                        {h.source_platform === "External" ? "Paytm (via Groww)" : h.source_platform}
                      </span>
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
                <td colSpan={5} className="py-3 pr-4 text-right text-xs uppercase tracking-wider text-slate-400">
                  Filtered Totals ({consolidatedHoldings.length} rows)
                </td>
                <td className="py-3 text-right text-slate-200">
                  {fmtINR(consolidatedHoldings.reduce((a, h) => a + Number(h.invested_value), 0))}
                </td>
                <td className="py-3 text-right text-white">
                  {fmtINR(consolidatedHoldings.reduce((a, h) => a + Number(h.current_value), 0))}
                </td>
                <td
                  className={`py-3 text-right ${
                    consolidatedHoldings.reduce((a, h) => a + Number(h.unrealized_pnl), 0) >= 0
                      ? "text-emerald-400"
                      : "text-rose-400"
                  }`}
                >
                  {fmtINR(consolidatedHoldings.reduce((a, h) => a + Number(h.unrealized_pnl), 0))}
                </td>
              </tr>
            </tfoot>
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
  );
}
