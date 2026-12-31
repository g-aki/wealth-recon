import { useEffect, useMemo, useState } from "react";
import { ArrowDownRight, ArrowUpRight, Clock, DollarSign, TrendingUp } from "lucide-react";
import { apiGet, apiPost } from "../api/client";
import FxWarningBanner from "../components/FxWarningBanner";
import UsCapitalGainsSection from "../components/UsCapitalGainsSection";
import { usePagination } from "../components/TablePagination";
import { ASSET_COLORS, UsPortfolioData, XirrAnalysis, fmtINR, fmtNum, fmtUSD } from "../types";
import { UsDividendsTab } from "./us_stocks/UsDividendsTab";
import { UsLotsTab } from "./us_stocks/UsLotsTab";
import { UsOverviewTab } from "./us_stocks/UsOverviewTab";
import { UsPurchasesTab } from "./us_stocks/UsPurchasesTab";

interface UsStocksPageProps {
  data: UsPortfolioData | null;
  xirr?: XirrAnalysis | null;
}

const SOURCE_COLORS: Record<string, string> = {
  Schwab: "#38bdf8",
  Fidelity: "#f59e0b",
};

const SYMBOL_BAR_COLORS = ["#38bdf8", "#f59e0b", "#34d399", "#a78bfa", "#fb7185", "#22d3ee"];

export default function UsStocksPage({ data, xirr }: UsStocksPageProps) {
  const [displayCurrency, setDisplayCurrency] = useState<"USD" | "INR">("USD");
  const [rateType, setRateType] = useState<"tt_buy" | "tt_sell">("tt_buy");
  const [fxOverrideData, setFxOverrideData] = useState<UsPortfolioData | null>(null);
  const [fxEditorOpen, setFxEditorOpen] = useState(false);
  const [fxDateInput, setFxDateInput] = useState(() => new Date().toISOString().slice(0, 10));
  const [fxBuyInput, setFxBuyInput] = useState("92.00");
  const [fxSellInput, setFxSellInput] = useState("92.85");
  const [fxSaving, setFxSaving] = useState(false);
  const [usTab, setUsTab] = useState<"overview" | "purchases" | "lots" | "capgains" | "dividends">("overview");
  const [subTab, setSubTab] = useState<"positions" | "lots">("positions");
  const [groupBySymbol, setGroupBySymbol] = useState(false);
  const [tableExpanded, setTableExpanded] = useState(true);
  const [divPeriodMode, setDivPeriodMode] = useState<"calendar" | "fy">("calendar");
  const [divSymbolFilter, setDivSymbolFilter] = useState<string[]>([]);
  const [divExpanded, setDivExpanded] = useState(true);
  const [allocView, setAllocView] = useState<"source" | "symbol" | "asset">("source");
  const [yearlyView, setYearlyView] = useState<"stock" | "total">("stock");
  const [yearlyPeriodMode, setYearlyPeriodMode] = useState<"calendar" | "fy">("calendar");
  const [yearlyMetric, setYearlyMetric] = useState<"cost" | "market">("cost");
  const [yearlySymbolFilter, setYearlySymbolFilter] = useState<string[]>([]);
  const [assetFilter, setAssetFilter] = useState<string[]>(["Equity", "ETF"]);
  const [sourceFilter, setSourceFilter] = useState<string[]>(["Schwab", "Fidelity"]);
  const [hpFilter, setHpFilter] = useState<string[]>(["Short Term", "Long Term"]);
  const [search, setSearch] = useState("");

  const activeData = fxOverrideData ?? data;

  const refreshUsPortfolio = async (rt: "tt_buy" | "tt_sell") => {
    const uid = localStorage.getItem("wealth_recon_user_id") || "1";
    try {
      const json = await apiGet<UsPortfolioData>(`/api/us/portfolio?user_id=${uid}&rate_type=${rt}`);
      setFxOverrideData(json);
    } catch {
      // ignore transient refresh failure
    }
  };

  useEffect(() => {
    if (displayCurrency !== "INR") return;
    if (rateType === "tt_buy" && !fxOverrideData) return;
    const controller = new AbortController();
    const uid = localStorage.getItem("wealth_recon_user_id") || "1";
    apiGet<UsPortfolioData>(`/api/us/portfolio?user_id=${uid}&rate_type=${rateType}`, controller.signal)
      .then((j) => setFxOverrideData(j))
      .catch(() => {});
    return () => {
      controller.abort();
    };
  }, [displayCurrency, rateType]);

  const handleSaveFxRate = async () => {
    const buyVal = Number(fxBuyInput);
    const sellVal = Number(fxSellInput);
    if (!fxDateInput || !buyVal || !sellVal) return;
    setFxSaving(true);
    try {
      await apiPost("/api/fx/rates", {
        currency: "USD",
        source: "SBI_TT",
        rates: [{ rate_date: fxDateInput, tt_buy: buyVal, tt_sell: sellVal }],
      });
      await refreshUsPortfolio(rateType);
      setFxEditorOpen(false);
    } catch {
      // keep editor open on failure
    } finally {
      setFxSaving(false);
    }
  };

  const positions = activeData?.positions ?? [];
  const lots = activeData?.lots ?? [];
  const s = activeData?.summary;
  const curFxRate = s?.current_fx_rate ?? 85;
  const isInr = displayCurrency === "INR";
  const fmtVal = (usd: number, inr?: number | null) => (isInr ? fmtINR(inr ?? usd * curFxRate) : fmtUSD(usd));

  const filteredPositions = useMemo(() => {
    return positions.filter((p) => {
      if (assetFilter.length > 0 && !assetFilter.includes(p.asset_class)) return false;
      if (sourceFilter.length > 0 && !sourceFilter.includes(p.broker_platform)) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        if (!`${p.symbol} ${p.broker_platform} ${p.asset_class}`.toLowerCase().includes(q)) return false;
      }
      return true;
    });
  }, [positions, assetFilter, sourceFilter, search]);

  const consolidatedPositions = useMemo(() => {
    if (!groupBySymbol) return filteredPositions;
    const bySym = new Map<string, (typeof filteredPositions)[number] & { brokers: Set<string> }>();
    for (const p of filteredPositions) {
      const ex = bySym.get(p.symbol);
      if (!ex) {
        bySym.set(p.symbol, { ...p, brokers: new Set([p.broker_platform]) });
      } else {
        ex.brokers.add(p.broker_platform);
        ex.lots_count += p.lots_count;
        ex.quantity += p.quantity;
        ex.cost_basis_usd += p.cost_basis_usd;
        ex.market_value_usd += p.market_value_usd;
        ex.gain_loss_usd += p.gain_loss_usd;
        ex.avg_cost_usd = ex.quantity > 0 ? ex.cost_basis_usd / ex.quantity : 0;
        ex.gain_loss_pct = ex.cost_basis_usd > 0 ? (ex.gain_loss_usd / ex.cost_basis_usd) * 100 : 0;
      }
    }
    return Array.from(bySym.values())
      .map((x) => ({
        ...x,
        broker_platform: Array.from(x.brokers).sort().join(" + "),
      }))
      .sort((a, b) => b.market_value_usd - a.market_value_usd);
  }, [filteredPositions, groupBySymbol]);

  const posPager = usePagination(consolidatedPositions, 25);
  const dividends = activeData?.dividends ?? [];
  const divSymbolOptions = useMemo(() => {
    const syms = Array.from(new Set(dividends.map((d) => d.symbol).filter(Boolean))).sort();
    return syms.map((sym) => ({ value: sym, label: sym }));
  }, [dividends]);

  const filteredDividends = useMemo(() => {
    if (divSymbolFilter.length === 0) return dividends;
    return dividends.filter((d) => divSymbolFilter.includes(d.symbol));
  }, [dividends, divSymbolFilter]);

  const divSummary = useMemo(() => {
    let grossUsd = 0;
    let taxUsd = 0;
    let grossInr = 0;
    let taxInr = 0;
    let count = 0;
    let taxCount = 0;
    for (const d of filteredDividends) {
      if (d.transaction_type === "DIVIDEND") {
        grossUsd += Number(d.amount_usd);
        grossInr += Number(d.amount_inr);
        count += 1;
      } else {
        taxUsd += Number(d.amount_usd);
        taxInr += Number(d.amount_inr);
        taxCount += 1;
      }
    }
    return {
      gross_usd: grossUsd,
      tax_withheld_usd: taxUsd,
      net_usd: grossUsd - taxUsd,
      gross_inr: grossInr,
      tax_withheld_inr: taxInr,
      net_inr: grossInr - taxInr,
      count,
      tax_count: taxCount,
    };
  }, [filteredDividends]);

  const divPager = usePagination(filteredDividends, 25);

  const yearlyDividends = useMemo(() => {
    const map: Record<string, { year: string; gross: number; tax: number; net: number; count: number }> = {};
    for (const d of filteredDividends) {
      const dt = String(d.execution_date || "");
      if (dt.length < 7) continue;
      const yrNum = Number(dt.slice(0, 4));
      const moNum = Number(dt.slice(5, 7));
      const year =
        divPeriodMode === "fy"
          ? `FY ${moNum >= 4 ? yrNum : yrNum - 1}-${String((moNum >= 4 ? yrNum + 1 : yrNum) % 100).padStart(2, "0")}`
          : String(yrNum);
      const b = (map[year] ??= { year, gross: 0, tax: 0, net: 0, count: 0 });
      const amt = isInr ? Number(d.amount_inr) : Number(d.amount_usd);
      if (d.transaction_type === "DIVIDEND") {
        b.gross += amt;
        b.count += 1;
      } else {
        b.tax += amt;
      }
      b.net = b.gross - b.tax;
    }
    return Object.values(map).sort((a, b) => a.year.localeCompare(b.year));
  }, [filteredDividends, divPeriodMode, isInr]);

  const filteredLots = useMemo(() => {
    return lots.filter((l) => {
      if (assetFilter.length > 0 && !assetFilter.includes(l.asset_class)) return false;
      if (sourceFilter.length > 0 && !sourceFilter.includes(l.broker_platform)) return false;
      if (hpFilter.length > 0 && !hpFilter.includes(l.holding_period)) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        const hay = `${l.symbol} ${l.broker_platform} ${l.plan_id ?? ""} ${l.share_source ?? ""} ${l.acquired_date}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [lots, assetFilter, sourceFilter, hpFilter, search]);

  const lotsPager = usePagination(filteredLots, 25);

  const chartData = useMemo(() => {
    if (!activeData) return [];
    if (allocView === "source") {
      return activeData.by_source.map((x) => ({
        name: x.source,
        value: x.current_usd,
        invested: x.invested_usd,
        pnl: x.pnl_usd,
        pct: x.pct_of_portfolio,
        lots: x.lots_count,
        color: SOURCE_COLORS[x.source] ?? "#64748b",
      }));
    }
    if (allocView === "symbol") {
      const totalVal = activeData.summary.current_value_usd || 0;
      const bySym: Record<
        string,
        { name: string; value: number; invested: number; pnl: number; lots: number; shares: number }
      > = {};
      for (const p of activeData.positions) {
        const b = (bySym[p.symbol] ??= { name: p.symbol, value: 0, invested: 0, pnl: 0, lots: 0, shares: 0 });
        b.value += p.market_value_usd;
        b.invested += p.cost_basis_usd;
        b.pnl += p.gain_loss_usd;
        b.lots += p.lots_count;
        b.shares += p.quantity;
      }
      return Object.values(bySym)
        .sort((a, b) => b.value - a.value)
        .map((x, idx) => ({
          ...x,
          pct: totalVal > 0 ? Number(((x.value / totalVal) * 100).toFixed(2)) : 0,
          color: SYMBOL_BAR_COLORS[idx % SYMBOL_BAR_COLORS.length],
        }));
    }
    return activeData.by_asset_class.map((x) => ({
      name: x.asset_class,
      value: x.current_usd,
      invested: x.invested_usd,
      pnl: x.pnl_usd,
      pct: x.pct_of_portfolio,
      lots: x.lots_count,
      color: ASSET_COLORS[x.asset_class] ?? "#64748b",
    }));
  }, [activeData, allocView]);

  const allSymbols = useMemo(() => {
    const set = new Set<string>();
    for (const l of lots) {
      if (l.symbol) set.add(l.symbol);
    }
    return Array.from(set).sort();
  }, [lots]);

  const { yearlyTotalRows, yearlyStockRows, yearlyChartData } = useMemo(() => {
    const activeSyms = yearlySymbolFilter.length > 0 ? yearlySymbolFilter : allSymbols;
    const byYear: Record<
      string,
      {
        year: string;
        lots_count: number;
        shares: number;
        cost_basis: number;
        market_value: number;
        gain_loss: number;
        bySymCost: Record<string, number>;
        bySymMarket: Record<string, number>;
      }
    > = {};
    const byYearSym: Record<
      string,
      {
        year: string;
        symbol: string;
        lots_count: number;
        shares: number;
        cost_basis: number;
        market_value: number;
        gain_loss: number;
      }
    > = {};

    for (const l of lots) {
      if (yearlySymbolFilter.length > 0 && !yearlySymbolFilter.includes(l.symbol)) continue;
      const dt = String(l.acquired_date || "");
      if (dt.length < 7) continue;
      const yrNum = Number(dt.slice(0, 4));
      const moNum = Number(dt.slice(5, 7));
      if (!yrNum || !moNum) continue;
      const year =
        yearlyPeriodMode === "fy"
          ? `FY ${moNum >= 4 ? yrNum : yrNum - 1}-${String((moNum >= 4 ? yrNum + 1 : yrNum) % 100).padStart(2, "0")}`
          : String(yrNum);

      const qty = Number(l.quantity) || 0;
      const cb = isInr ? Number(l.cost_basis_inr ?? Number(l.cost_basis) * curFxRate) : Number(l.cost_basis) || 0;
      const mv = isInr ? Number(l.market_value_inr ?? Number(l.market_value) * curFxRate) : Number(l.market_value) || 0;
      const gl = mv - cb;

      const yBucket = (byYear[year] ??= {
        year,
        lots_count: 0,
        shares: 0,
        cost_basis: 0,
        market_value: 0,
        gain_loss: 0,
        bySymCost: {},
        bySymMarket: {},
      });
      yBucket.lots_count += 1;
      yBucket.shares += qty;
      yBucket.cost_basis += cb;
      yBucket.market_value += mv;
      yBucket.gain_loss += gl;
      yBucket.bySymCost[l.symbol] = (yBucket.bySymCost[l.symbol] ?? 0) + cb;
      yBucket.bySymMarket[l.symbol] = (yBucket.bySymMarket[l.symbol] ?? 0) + mv;

      const sk = `${year}__${l.symbol}`;
      const sBucket = (byYearSym[sk] ??= {
        year,
        symbol: l.symbol,
        lots_count: 0,
        shares: 0,
        cost_basis: 0,
        market_value: 0,
        gain_loss: 0,
      });
      sBucket.lots_count += 1;
      sBucket.shares += qty;
      sBucket.cost_basis += cb;
      sBucket.market_value += mv;
      sBucket.gain_loss += gl;
    }

    const totalRows = Object.values(byYear)
      .sort((a, b) => a.year.localeCompare(b.year))
      .map((y) => ({
        ...y,
        return_pct: y.cost_basis > 0 ? (y.gain_loss / y.cost_basis) * 100 : 0,
      }));

    const stockRows = Object.values(byYearSym)
      .sort((a, b) => a.year.localeCompare(b.year) || b.cost_basis - a.cost_basis)
      .map((r) => ({
        ...r,
        avg_cost: r.shares > 0 ? r.cost_basis / r.shares : 0,
        return_pct: r.cost_basis > 0 ? (r.gain_loss / r.cost_basis) * 100 : 0,
      }));

    const chartRows = totalRows.map((y) => {
      const entry: Record<string, string | number> = {
        year: y.year,
        "Cost Basis": Number(y.cost_basis.toFixed(2)),
        "Market Value": Number(y.market_value.toFixed(2)),
      };
      for (const sym of activeSyms) {
        const val = yearlyMetric === "cost" ? y.bySymCost[sym] ?? 0 : y.bySymMarket[sym] ?? 0;
        entry[sym] = Number(val.toFixed(2));
      }
      return entry;
    });

    return { yearlyTotalRows: totalRows, yearlyStockRows: stockRows, yearlyChartData: chartRows };
  }, [lots, allSymbols, yearlySymbolFilter, yearlyMetric, yearlyPeriodMode, isInr, curFxRate]);

  return (
    <div className="space-y-6">
      <FxWarningBanner fxWarnings={activeData?.fx_warnings ?? activeData?.realized_capital_gains?.fx_warnings} />
      {/* Currency & SBI TT Rate Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3">
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-300">
          <span className="font-semibold text-white">Display Currency:</span>
          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1">
            {(["USD", "INR"] as const).map((cur) => (
              <button
                key={cur}
                type="button"
                onClick={() => setDisplayCurrency(cur)}
                className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                  displayCurrency === cur ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
                }`}
              >
                {cur === "USD" ? "USD ($)" : "INR (₹ SBI TT)"}
              </button>
            ))}
          </div>
          {isInr && (
            <select
              value={rateType}
              onChange={(e) => setRateType(e.target.value as "tt_buy" | "tt_sell")}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white focus:border-sky-500 focus:outline-none"
            >
              <option value="tt_buy">SBI TT Buy (Tax / Acq &amp; Val)</option>
              <option value="tt_sell">SBI TT Sell</option>
            </select>
          )}
        </div>
        {s?.current_fx_rate && (
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
            <span>
              Latest SBI {rateType === "tt_sell" ? "TT Sell" : "TT Buy"}:{" "}
              <strong className="text-sky-300">₹{s.current_fx_rate.toFixed(2)}</strong>
              {s.current_fx_date ? ` (${s.current_fx_date})` : ""} •{" "}
              <span className="text-slate-500">All buys/cost basis use historical SBI TT Buy</span>
            </span>
            <button
              type="button"
              onClick={() => setFxEditorOpen((v) => !v)}
              className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs font-medium text-sky-300 hover:border-sky-500"
            >
              {fxEditorOpen ? "Close" : "+ Update SBI Rate"}
            </button>
          </div>
        )}
      </div>

      {fxEditorOpen && (
        <div className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-800 bg-slate-950/70 p-4 text-xs">
          <label className="space-y-1">
            <span className="block text-slate-400">Rate Date</span>
            <input
              type="date"
              value={fxDateInput}
              onChange={(e) => setFxDateInput(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-white"
            />
          </label>
          <label className="space-y-1">
            <span className="block text-slate-400">SBI TT Buy (₹)</span>
            <input
              type="number"
              step="0.01"
              value={fxBuyInput}
              onChange={(e) => setFxBuyInput(e.target.value)}
              className="w-24 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-white"
            />
          </label>
          <label className="space-y-1">
            <span className="block text-slate-400">SBI TT Sell (₹)</span>
            <input
              type="number"
              step="0.01"
              value={fxSellInput}
              onChange={(e) => setFxSellInput(e.target.value)}
              className="w-24 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-white"
            />
          </label>
          <button
            type="button"
            disabled={fxSaving}
            onClick={handleSaveFxRate}
            className="rounded-lg bg-sky-600 px-3.5 py-1.5 font-medium text-white hover:bg-sky-500 disabled:opacity-50"
          >
            {fxSaving ? "Saving..." : "Save SBI Rate"}
          </button>
        </div>
      )}

      {/* KPI Cards */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-slate-400">
            <span>US Cost Basis ({displayCurrency})</span>
            <DollarSign className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {fmtVal(s?.total_invested_usd ?? 0, s?.total_invested_inr)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            {s?.positions_count ?? 0} positions • {s?.lots_count ?? 0} tax lots
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-slate-400">
            <span>US Market Value ({displayCurrency})</span>
            <TrendingUp className="h-4 w-4 text-sky-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-sky-400">
            {fmtVal(s?.current_value_usd ?? 0, s?.current_value_inr)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Total shares: {fmtNum(s?.total_shares ?? 0, 4)}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-slate-400">
            <span>Unrealized Gain / Loss ({displayCurrency})</span>
            {(isInr ? (s?.unrealized_pnl_inr ?? 0) : (s?.unrealized_pnl_usd ?? 0)) >= 0 ? (
              <ArrowUpRight className="h-4 w-4 text-emerald-400" />
            ) : (
              <ArrowDownRight className="h-4 w-4 text-rose-400" />
            )}
          </div>
          <div
            className={`mt-2 text-2xl font-bold ${
              (isInr ? (s?.unrealized_pnl_inr ?? 0) : (s?.unrealized_pnl_usd ?? 0)) >= 0
                ? "text-emerald-400"
                : "text-rose-400"
            }`}
          >
            {fmtVal(s?.unrealized_pnl_usd ?? 0, s?.unrealized_pnl_inr)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Abs:{" "}
            <span className={(s?.pnl_pct ?? 0) >= 0 ? "text-emerald-400" : "text-rose-400"}>
              {(s?.pnl_pct ?? 0) >= 0 ? "+" : ""}
              {s?.pnl_pct ?? 0}%
            </span>
            {xirr?.portfolio_us.xirr_pct !== null && xirr?.portfolio_us.xirr_pct !== undefined && (
              <>
                {" "}
                • XIRR:{" "}
                <span className={xirr.portfolio_us.xirr_pct >= 0 ? "text-sky-400 font-medium" : "text-rose-400 font-medium"}>
                  {xirr.portfolio_us.xirr_pct >= 0 ? "+" : ""}
                  {xirr.portfolio_us.xirr_pct}%
                </span>
              </>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wider text-slate-400">
              <span>Horizon Split (2-Yr Rule)</span>
              <Clock className="h-4 w-4 text-sky-400" />
            </div>
            <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-800 flex">
              <div
                className="bg-emerald-500 transition-all"
                style={{ width: `${Math.min(100, Math.max(0, s?.lt_pct ?? 0))}%` }}
              />
              <div
                className="bg-amber-500 transition-all"
                style={{ width: `${Math.min(100, Math.max(0, s?.st_pct ?? 0))}%` }}
              />
            </div>
          </div>
          <div className="mt-3 space-y-1 text-xs">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-slate-300">
                <span className="h-2 w-2 rounded-full bg-emerald-500" />
                LT (&gt;2y) • {s?.lt_pct ?? 0}%
              </span>
              <span className="font-semibold text-white tabular-nums">
                {fmtVal(s?.lt_current_usd ?? 0, s?.lt_current_inr)}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-slate-300">
                <span className="h-2 w-2 rounded-full bg-amber-500" />
                ST (≤2y) • {s?.st_pct ?? 0}%
              </span>
              <span className="font-semibold text-white tabular-nums">
                {fmtVal(s?.st_current_usd ?? 0, s?.st_current_inr)}
              </span>
            </div>
            {s?.cutoff_date && (
              <div className="pt-0.5 text-[11px] text-slate-500">2-Yr Cutoff: {s.cutoff_date}</div>
            )}
          </div>
        </div>
      </section>

      {/* Foreign Stocks Sub-Navigation Tabs */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 pb-3">
        {[
          { id: "overview", label: "Overview & Allocation" },
          { id: "purchases", label: "Yearly Purchases" },
          { id: "lots", label: `Holdings & Tax Lots (${lots.length})` },
          { id: "capgains", label: "Capital Gains" },
          { id: "dividends", label: "Dividends & Tax" },
        ].map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => {
              const next = tab.id as typeof usTab;
              setUsTab(next);
              if (next === "lots") setSubTab("lots");
            }}
            className={`rounded-lg px-3.5 py-2 text-xs font-medium transition ${
              usTab === tab.id
                ? "bg-sky-600 text-white shadow-sm"
                : "border border-slate-800 bg-slate-900/60 text-slate-300 hover:border-slate-700 hover:text-white"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Allocation Chart & Breakdown (USD) */}
      {usTab === "overview" && (
        <UsOverviewTab allocView={allocView} setAllocView={setAllocView} chartData={chartData} />
      )}

      {usTab === "purchases" && (
        <UsPurchasesTab
          displayCurrency={displayCurrency}
          isInr={isInr}
          subTab={subTab}
          groupBySymbol={groupBySymbol}
          setGroupBySymbol={setGroupBySymbol}
          yearlyPeriodMode={yearlyPeriodMode}
          setYearlyPeriodMode={setYearlyPeriodMode}
          yearlyView={yearlyView}
          setYearlyView={setYearlyView}
          yearlyMetric={yearlyMetric}
          setYearlyMetric={setYearlyMetric}
          allSymbols={allSymbols}
          yearlySymbolFilter={yearlySymbolFilter}
          setYearlySymbolFilter={setYearlySymbolFilter}
          yearlyTotalRows={yearlyTotalRows}
          yearlyStockRows={yearlyStockRows}
          yearlyChartData={yearlyChartData}
        />
      )}

      {usTab === "lots" && (
        <UsLotsTab
          subTab={subTab}
          setSubTab={setSubTab}
          groupBySymbol={groupBySymbol}
          setGroupBySymbol={setGroupBySymbol}
          tableExpanded={tableExpanded}
          setTableExpanded={setTableExpanded}
          search={search}
          setSearch={setSearch}
          assetFilter={assetFilter}
          setAssetFilter={setAssetFilter}
          sourceFilter={sourceFilter}
          setSourceFilter={setSourceFilter}
          hpFilter={hpFilter}
          setHpFilter={setHpFilter}
          consolidatedPositions={consolidatedPositions}
          filteredLots={filteredLots}
          lotsCount={lots.length}
          posPager={posPager}
          lotsPager={lotsPager}
          isInr={isInr}
          fmtVal={fmtVal}
        />
      )}

      {usTab === "capgains" && activeData && (
        <UsCapitalGainsSection data={activeData} displayCurrency={displayCurrency} />
      )}

      {usTab === "dividends" && (
        <UsDividendsTab
          displayCurrency={displayCurrency}
          isInr={isInr}
          divSymbolOptions={divSymbolOptions}
          divSymbolFilter={divSymbolFilter}
          setDivSymbolFilter={setDivSymbolFilter}
          divPeriodMode={divPeriodMode}
          setDivPeriodMode={setDivPeriodMode}
          divExpanded={divExpanded}
          setDivExpanded={setDivExpanded}
          divSummary={divSummary}
          dividendsCount={dividends.length}
          filteredDividends={filteredDividends}
          yearlyDividends={yearlyDividends}
          divPager={divPager}
          fmtVal={fmtVal}
        />
      )}
    </div>
  );
}
