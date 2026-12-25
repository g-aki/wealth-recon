import { useEffect, useMemo, useState } from "react";
import { ArrowDownRight, ArrowUpRight, BarChart3, Clock, DollarSign, Layers, Search, TrendingUp } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  CHART_AXIS_STROKE,
  CHART_CURSOR_FILL,
  CHART_GRID_STROKE,
  ChartTooltip,
} from "../components/ChartTooltip";
import ExportCsvButton from "../components/ExportCsvButton";
import UsCapitalGainsSection from "../components/UsCapitalGainsSection";
import MultiSelectDropdown from "../components/MultiSelectDropdown";
import { CollapseToggleButton, TablePagination, usePagination } from "../components/TablePagination";
import { ASSET_COLORS, UsPortfolioData, XirrAnalysis, fmtINR, fmtNum, fmtUSD } from "../types";
import { downloadCsv } from "../utils/csvExport";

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
    const resp = await fetch(`/api/us/portfolio?user_id=${uid}&rate_type=${rt}`);
    if (resp.ok) {
      setFxOverrideData(await resp.json());
    }
  };

  useEffect(() => {
    if (displayCurrency !== "INR") return;
    if (rateType === "tt_buy" && !fxOverrideData) return;
    let cancelled = false;
    const uid = localStorage.getItem("wealth_recon_user_id") || "1";
    fetch(`/api/us/portfolio?user_id=${uid}&rate_type=${rateType}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => {
        if (!cancelled && j) setFxOverrideData(j);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [displayCurrency, rateType]);

  const handleSaveFxRate = async () => {
    const buyVal = Number(fxBuyInput);
    const sellVal = Number(fxSellInput);
    if (!fxDateInput || !buyVal || !sellVal) return;
    setFxSaving(true);
    try {
      const resp = await fetch("/api/fx/rates", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          currency: "USD",
          source: "SBI_TT",
          rates: [{ rate_date: fxDateInput, tt_buy: buyVal, tt_sell: sellVal }],
        }),
      });
      if (resp.ok) {
        await refreshUsPortfolio(rateType);
        setFxEditorOpen(false);
      }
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
    if (!data) return [];
    if (allocView === "source") {
      return data.by_source.map((x) => ({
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
      const totalVal = data.summary.current_value_usd || 0;
      const bySym: Record<
        string,
        { name: string; value: number; invested: number; pnl: number; lots: number; shares: number }
      > = {};
      for (const p of data.positions) {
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
    return data.by_asset_class.map((x) => ({
      name: x.asset_class,
      value: x.current_usd,
      invested: x.invested_usd,
      pnl: x.pnl_usd,
      pct: x.pct_of_portfolio,
      lots: x.lots_count,
      color: ASSET_COLORS[x.asset_class] ?? "#64748b",
    }));
  }, [data, allocView]);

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
                        {Number(((row as { shares?: number }).shares ?? 0).toFixed(4)).toLocaleString()}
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
      )}

      {/* Year-Wise US Stock Purchases (Bar Chart + Table) */}
      {usTab === "purchases" && (
      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <BarChart3 className="h-4 w-4 text-sky-400" />
            <h2 className="text-sm font-semibold text-white">
              Year-Wise US Stock Purchases (Based on Lot Acquisition Date)
            </h2>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {subTab === "positions" && (
              <button
                type="button"
                onClick={() => setGroupBySymbol((v) => !v)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                  groupBySymbol
                    ? "border-sky-500/60 bg-sky-500/15 text-sky-300"
                    : "border-slate-700 bg-slate-950 text-slate-300 hover:text-white"
                }`}
              >
                {groupBySymbol ? "Grouped by Symbol" : "Group by Symbol"}
              </button>
            )}
            <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1">
              <button
                onClick={() => setYearlyPeriodMode("calendar")}
                className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                  yearlyPeriodMode === "calendar" ? "bg-emerald-600 text-white" : "text-slate-400 hover:text-white"
                }`}
              >
                Calendar Year
              </button>
              <button
                onClick={() => setYearlyPeriodMode("fy")}
                className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                  yearlyPeriodMode === "fy" ? "bg-emerald-600 text-white" : "text-slate-400 hover:text-white"
                }`}
              >
                FY (Apr–Mar)
              </button>
            </div>

            <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1">
              <button
                onClick={() => setYearlyView("stock")}
                className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                  yearlyView === "stock" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
                }`}
              >
                Stock-Wise
              </button>
              <button
                onClick={() => setYearlyView("total")}
                className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                  yearlyView === "total" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
                }`}
              >
                Total by Year
              </button>
            </div>

            {yearlyView === "stock" && (
              <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1">
                <button
                  onClick={() => setYearlyMetric("cost")}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                    yearlyMetric === "cost" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
                  }`}
                >
                  Cost Basis
                </button>
                <button
                  onClick={() => setYearlyMetric("market")}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                    yearlyMetric === "market" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
                  }`}
                >
                  Market Value
                </button>
              </div>
            )}

            <MultiSelectDropdown
              label="Stock"
              options={allSymbols.map((sym) => ({ value: sym, label: sym }))}
              selected={yearlySymbolFilter}
              onChange={setYearlySymbolFilter}
            />

            <ExportCsvButton
              count={yearlyView === "total" ? yearlyTotalRows.length : yearlyStockRows.length}
              onClick={() =>
                yearlyView === "total"
                  ? downloadCsv(
                      yearlyPeriodMode === "fy" ? "us_fy_purchases_total" : "us_yearly_purchases_total",
                      yearlyTotalRows,
                      [
                        { header: yearlyPeriodMode === "fy" ? "Financial Year" : "Year", value: (r) => r.year },
                      { header: "Lots", value: (r) => r.lots_count },
                      { header: "Shares", value: (r) => r.shares.toFixed(4) },
                      { header: `Cost Basis (${displayCurrency})`, value: (r) => r.cost_basis.toFixed(2) },
                      { header: `Market Value (${displayCurrency})`, value: (r) => r.market_value.toFixed(2) },
                      { header: `Gain/Loss (${displayCurrency})`, value: (r) => r.gain_loss.toFixed(2) },
                      { header: "Return (%)", value: (r) => r.return_pct.toFixed(2) },
                    ])
                  : downloadCsv(
                      yearlyPeriodMode === "fy" ? "us_fy_purchases_stock_wise" : "us_yearly_purchases_stock_wise",
                      yearlyStockRows,
                      [
                        { header: yearlyPeriodMode === "fy" ? "Financial Year" : "Year", value: (r) => r.year },
                      { header: "Symbol", value: (r) => r.symbol },
                      { header: "Lots", value: (r) => r.lots_count },
                      { header: "Shares", value: (r) => r.shares.toFixed(4) },
                      { header: `Avg Cost/Sh (${displayCurrency})`, value: (r) => r.avg_cost.toFixed(4) },
                      { header: `Cost Basis (${displayCurrency})`, value: (r) => r.cost_basis.toFixed(2) },
                      { header: `Market Value (${displayCurrency})`, value: (r) => r.market_value.toFixed(2) },
                      { header: `Gain/Loss (${displayCurrency})`, value: (r) => r.gain_loss.toFixed(2) },
                      { header: "Return (%)", value: (r) => r.return_pct.toFixed(2) },
                    ])
              }
            />
          </div>
        </div>

        {/* Bar Chart */}
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={yearlyChartData} margin={{ top: 10, right: 16, left: 8, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={CHART_GRID_STROKE} />
              <XAxis dataKey="year" stroke={CHART_AXIS_STROKE} fontSize={12} />
              <YAxis
                stroke={CHART_AXIS_STROKE}
                fontSize={12}
                tickFormatter={(v) => {
                  const n = Number(v);
                  if (isInr) {
                    return n >= 100000 ? `₹${(n / 100000).toFixed(1)}L` : `₹${Math.round(n / 1000)}k`;
                  }
                  return `$${Math.round(n / 1000)}k`;
                }}
              />
              <Tooltip
                cursor={{ fill: CHART_CURSOR_FILL }}
                content={({ active, payload, label }) => (
                  <ChartTooltip
                    active={active}
                    payload={payload as never}
                    label={label}
                    formatValue={(v) => (isInr ? fmtINR(v) : fmtUSD(v))}
                    showPercent={yearlyView !== "total"}
                    showTotal={yearlyView !== "total"}
                  />
                )}
              />
              <Legend wrapperStyle={{ fontSize: "12px" }} />
              {yearlyView === "total" ? (
                <>
                  <Bar dataKey="Cost Basis" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Market Value" fill="#34d399" radius={[4, 4, 0, 0]} />
                </>
              ) : (
                (yearlySymbolFilter.length > 0 ? yearlySymbolFilter : allSymbols).map((sym, idx) => (
                  <Bar
                    key={sym}
                    dataKey={sym}
                    stackId="a"
                    fill={SYMBOL_BAR_COLORS[idx % SYMBOL_BAR_COLORS.length]}
                    radius={
                      idx === (yearlySymbolFilter.length > 0 ? yearlySymbolFilter : allSymbols).length - 1
                        ? [4, 4, 0, 0]
                        : [0, 0, 0, 0]
                    }
                  />
                ))
              )}
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Year-Wise Table */}
        <div className="overflow-x-auto">
          {yearlyView === "total" ? (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-2.5 font-medium">Year</th>
                  <th className="pb-2.5 text-right font-medium">Lots</th>
                  <th className="pb-2.5 text-right font-medium">Shares Purchased</th>
                  <th className="pb-2.5 text-right font-medium">Cost Basis ({displayCurrency})</th>
                  <th className="pb-2.5 text-right font-medium">Market Value ({displayCurrency})</th>
                  <th className="pb-2.5 text-right font-medium">Gain / Loss</th>
                  <th className="pb-2.5 text-right font-medium">Return %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {yearlyTotalRows.map((r) => (
                  <tr key={r.year} className="hover:bg-slate-800/30">
                    <td className="py-2.5 font-semibold text-white">{r.year}</td>
                    <td className="py-2.5 text-right text-slate-300">{r.lots_count}</td>
                    <td className="py-2.5 text-right text-slate-300">{fmtNum(r.shares, 4)}</td>
                    <td className="py-2.5 text-right text-slate-300">{isInr ? fmtINR(r.cost_basis) : fmtUSD(r.cost_basis)}</td>
                    <td className="py-2.5 text-right font-medium text-white">{isInr ? fmtINR(r.market_value) : fmtUSD(r.market_value)}</td>
                    <td
                      className={`py-2.5 text-right font-medium ${
                        r.gain_loss >= 0 ? "text-emerald-400" : "text-rose-400"
                      }`}
                    >
                      {isInr ? fmtINR(r.gain_loss) : fmtUSD(r.gain_loss)}
                    </td>
                    <td
                      className={`py-2.5 text-right font-medium ${
                        r.return_pct >= 0 ? "text-emerald-400" : "text-rose-400"
                      }`}
                    >
                      {r.return_pct >= 0 ? "+" : ""}
                      {r.return_pct.toFixed(2)}%
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
                <tr>
                  <td className="py-2.5 text-xs uppercase text-slate-400">
                    Total ({yearlyTotalRows.length} yrs)
                  </td>
                  <td className="py-2.5 text-right text-slate-200">
                    {yearlyTotalRows.reduce((a, r) => a + r.lots_count, 0)}
                  </td>
                  <td className="py-2.5 text-right text-slate-200">
                    {fmtNum(yearlyTotalRows.reduce((a, r) => a + r.shares, 0), 4)}
                  </td>
                  <td className="py-2.5 text-right text-slate-200">
                    {(isInr ? fmtINR : fmtUSD)(yearlyTotalRows.reduce((a, r) => a + r.cost_basis, 0))}
                  </td>
                  <td className="py-2.5 text-right text-white">
                    {(isInr ? fmtINR : fmtUSD)(yearlyTotalRows.reduce((a, r) => a + r.market_value, 0))}
                  </td>
                  <td className="py-2.5 text-right text-emerald-400">
                    {(isInr ? fmtINR : fmtUSD)(yearlyTotalRows.reduce((a, r) => a + r.gain_loss, 0))}
                  </td>
                  <td className="py-2.5 text-right text-slate-300">—</td>
                </tr>
              </tfoot>
            </table>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-2.5 font-medium">Year</th>
                  <th className="pb-2.5 font-medium">Symbol</th>
                  <th className="pb-2.5 text-right font-medium">Lots</th>
                  <th className="pb-2.5 text-right font-medium">Shares</th>
                  <th className="pb-2.5 text-right font-medium">Avg Cost/Sh</th>
                  <th className="pb-2.5 text-right font-medium">Cost Basis ({displayCurrency})</th>
                  <th className="pb-2.5 text-right font-medium">Market Value ({displayCurrency})</th>
                  <th className="pb-2.5 text-right font-medium">Gain / Loss</th>
                  <th className="pb-2.5 text-right font-medium">Return %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {yearlyStockRows.map((r) => (
                  <tr key={`${r.year}-${r.symbol}`} className="hover:bg-slate-800/30">
                    <td className="py-2.5 font-medium text-slate-300">{r.year}</td>
                    <td className="py-2.5 font-semibold text-white">{r.symbol}</td>
                    <td className="py-2.5 text-right text-slate-300">{r.lots_count}</td>
                    <td className="py-2.5 text-right text-slate-300">{fmtNum(r.shares, 4)}</td>
                    <td className="py-2.5 text-right text-slate-300">{(isInr ? fmtINR : fmtUSD)(r.avg_cost)}</td>
                    <td className="py-2.5 text-right text-slate-300">{(isInr ? fmtINR : fmtUSD)(r.cost_basis)}</td>
                    <td className="py-2.5 text-right font-medium text-white">{(isInr ? fmtINR : fmtUSD)(r.market_value)}</td>
                    <td
                      className={`py-2.5 text-right font-medium ${
                        r.gain_loss >= 0 ? "text-emerald-400" : "text-rose-400"
                      }`}
                    >
                      {(isInr ? fmtINR : fmtUSD)(r.gain_loss)}
                    </td>
                    <td
                      className={`py-2.5 text-right font-medium ${
                        r.return_pct >= 0 ? "text-emerald-400" : "text-rose-400"
                      }`}
                    >
                      {r.return_pct >= 0 ? "+" : ""}
                      {r.return_pct.toFixed(2)}%
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
                <tr>
                  <td colSpan={2} className="py-2.5 text-xs uppercase text-slate-400">
                    Total ({yearlyStockRows.length} rows)
                  </td>
                  <td className="py-2.5 text-right text-slate-200">
                    {yearlyStockRows.reduce((a, r) => a + r.lots_count, 0)}
                  </td>
                  <td className="py-2.5 text-right text-slate-200">
                    {fmtNum(yearlyStockRows.reduce((a, r) => a + r.shares, 0), 4)}
                  </td>
                  <td />
                  <td className="py-2.5 text-right text-slate-200">
                    {(isInr ? fmtINR : fmtUSD)(yearlyStockRows.reduce((a, r) => a + r.cost_basis, 0))}
                  </td>
                  <td className="py-2.5 text-right text-white">
                    {(isInr ? fmtINR : fmtUSD)(yearlyStockRows.reduce((a, r) => a + r.market_value, 0))}
                  </td>
                  <td className="py-2.5 text-right text-emerald-400">
                    {(isInr ? fmtINR : fmtUSD)(yearlyStockRows.reduce((a, r) => a + r.gain_loss, 0))}
                  </td>
                  <td className="py-2.5 text-right text-slate-300">—</td>
                </tr>
              </tfoot>
            </table>
          )}
        </div>
      </section>
      )}

      {/* Positions & Tax Lots Section */}
      {usTab === "lots" && (
      <section className="rounded-xl border border-slate-800 bg-slate-900/60">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 px-5 py-4">
          <div className="flex items-center gap-2">
            {[
              { id: "positions", label: `Holdings Summary (${consolidatedPositions.length})` },
              { id: "lots", label: `Tax Lots & Vesting History (${lots.length})` },
            ].map((t) => (
              <button
                key={t.id}
                onClick={() => setSubTab(t.id as "positions" | "lots")}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  subTab === t.id
                    ? "bg-sky-600 text-white"
                    : "bg-slate-950 text-slate-400 hover:text-white"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {subTab === "positions" && (
              <button
                type="button"
                onClick={() => setGroupBySymbol((v) => !v)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                  groupBySymbol
                    ? "border-sky-500/60 bg-sky-500/15 text-sky-300"
                    : "border-slate-700 bg-slate-950 text-slate-300 hover:text-white"
                }`}
              >
                {groupBySymbol ? "Grouped by Symbol" : "Group by Symbol"}
              </button>
            )}
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search symbol, plan, source..."
                className="rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>
            <MultiSelectDropdown
              label="Asset Class"
              options={[
                { value: "Equity", label: "US Equity" },
                { value: "ETF", label: "US ETF" },
              ]}
              selected={assetFilter}
              onChange={setAssetFilter}
            />
            <MultiSelectDropdown
              label="Broker"
              options={[
                { value: "Schwab", label: "Charles Schwab" },
                { value: "Fidelity", label: "Fidelity" },
              ]}
              selected={sourceFilter}
              onChange={setSourceFilter}
            />
            {subTab === "lots" && (
              <MultiSelectDropdown
                label="Horizon"
                options={[
                  { value: "Short Term", label: "Short Term" },
                  { value: "Long Term", label: "Long Term" },
                ]}
                selected={hpFilter}
                onChange={setHpFilter}
              />
            )}
            <ExportCsvButton
              count={subTab === "positions" ? consolidatedPositions.length : filteredLots.length}
              onClick={() =>
                subTab === "positions"
                  ? downloadCsv("us_positions_usd", consolidatedPositions, [
                      { header: "Symbol", value: (p) => p.symbol },
                      { header: "Asset Class", value: (p) => p.asset_class },
                      { header: "Source", value: (p) => p.broker_platform },
                      { header: "Lots", value: (p) => p.lots_count },
                      { header: "Shares", value: (p) => p.quantity },
                      { header: "Avg Cost (USD)", value: (p) => p.avg_cost_usd },
                      { header: "Current Price (USD)", value: (p) => p.current_price_usd },
                      { header: "Cost Basis (USD)", value: (p) => p.cost_basis_usd },
                      { header: "Market Value (USD)", value: (p) => p.market_value_usd },
                      { header: "Gain/Loss (USD)", value: (p) => p.gain_loss_usd },
                      { header: "Gain/Loss (%)", value: (p) => p.gain_loss_pct },
                    ])
                  : downloadCsv("us_tax_lots_usd", filteredLots, [
                      { header: "Acquired Date", value: (l) => l.acquired_date },
                      { header: "Symbol", value: (l) => l.symbol },
                      { header: "Asset Class", value: (l) => l.asset_class },
                      { header: "Broker / Source", value: (l) => l.broker_platform },
                      { header: "Share Source", value: (l) => l.share_source },
                      { header: "Plan ID", value: (l) => l.plan_id },
                      { header: "Holding Period", value: (l) => l.holding_period },
                      { header: "Shares", value: (l) => l.quantity },
                      { header: "Cost/Share (USD)", value: (l) => l.cost_per_share },
                      { header: "Cost Basis (USD)", value: (l) => l.cost_basis },
                      { header: "Price (USD)", value: (l) => l.current_price },
                      { header: "Market Value (USD)", value: (l) => l.market_value },
                      { header: "Gain/Loss (USD)", value: (l) => l.gain_loss },
                      { header: "Holding Period Met Date", value: (l) => l.holding_period_met_date },
                    ])
              }
            />
            <CollapseToggleButton expanded={tableExpanded} onToggle={() => setTableExpanded((v) => !v)} />
          </div>
        </div>

        {tableExpanded && (
        <div className="overflow-x-auto p-5">
          {subTab === "positions" ? (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-3 font-medium">Symbol</th>
                  <th className="pb-3 font-medium">Source</th>
                  <th className="pb-3 font-medium">Asset</th>
                  <th className="pb-3 text-right font-medium">Lots</th>
                  <th className="pb-3 text-right font-medium">Shares</th>
                  <th className="pb-3 text-right font-medium">Avg Cost</th>
                  <th className="pb-3 text-right font-medium">Price</th>
                  <th className="pb-3 text-right font-medium">Cost Basis</th>
                  <th className="pb-3 text-right font-medium">Market Value</th>
                  <th className="pb-3 text-right font-medium">Gain / Loss</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {posPager.pageItems.map((p) => (
                  <tr key={`${p.symbol}-${p.broker_platform}`} className="hover:bg-slate-800/30">
                    <td className="py-3 font-semibold text-white">{p.symbol}</td>
                    <td className="py-3">
                      <span className="rounded-md bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                        {p.broker_platform}
                      </span>
                    </td>
                    <td className="py-3">
                      <span className="rounded-md bg-sky-500/15 px-2 py-0.5 text-xs text-sky-300">
                        {p.asset_class}
                      </span>
                    </td>
                    <td className="py-3 text-right text-slate-300">{p.lots_count}</td>
                    <td className="py-3 text-right text-slate-300">{fmtNum(p.quantity, 4)}</td>
                    <td className="py-3 text-right text-slate-300">
                      {fmtVal(p.avg_cost_usd, p.avg_cost_inr)}
                    </td>
                    <td className="py-3 text-right text-slate-300">
                      {fmtVal(p.current_price_usd, p.current_price_inr)}
                    </td>
                    <td className="py-3 text-right text-slate-300">
                      {fmtVal(p.cost_basis_usd, p.cost_basis_inr)}
                    </td>
                    <td className="py-3 text-right font-medium text-white">
                      {fmtVal(p.market_value_usd, p.market_value_inr)}
                    </td>
                    <td
                      className={`py-3 text-right font-medium ${
                        (isInr ? (p.gain_loss_inr ?? p.gain_loss_usd) : p.gain_loss_usd) >= 0
                          ? "text-emerald-400"
                          : "text-rose-400"
                      }`}
                    >
                      {fmtVal(p.gain_loss_usd, p.gain_loss_inr)} ({p.gain_loss_pct >= 0 ? "+" : ""}
                      {Number(p.gain_loss_pct).toFixed(2)}%)
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
                <tr>
                  <td colSpan={4} className="py-3 pr-4 text-right text-xs uppercase text-slate-400">
                    Filtered Totals ({consolidatedPositions.length} positions)
                  </td>
                  <td className="py-3 text-right text-slate-200">
                    {fmtNum(consolidatedPositions.reduce((a, p) => a + p.quantity, 0), 4)}
                  </td>
                  <td colSpan={2} />
                  <td className="py-3 text-right text-slate-200">
                    {fmtUSD(consolidatedPositions.reduce((a, p) => a + p.cost_basis_usd, 0))}
                  </td>
                  <td className="py-3 text-right text-white">
                    {fmtUSD(consolidatedPositions.reduce((a, p) => a + p.market_value_usd, 0))}
                  </td>
                  <td
                    className={`py-3 text-right ${
                      consolidatedPositions.reduce((a, p) => a + p.gain_loss_usd, 0) >= 0
                        ? "text-emerald-400"
                        : "text-rose-400"
                    }`}
                  >
                    {fmtUSD(consolidatedPositions.reduce((a, p) => a + p.gain_loss_usd, 0))}
                  </td>
                </tr>
              </tfoot>
            </table>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-3 font-medium">Acquired</th>
                  <th className="pb-3 font-medium">Symbol</th>
                  <th className="pb-3 font-medium">Source / Plan</th>
                  <th className="pb-3 font-medium">Horizon</th>
                  <th className="pb-3 text-right font-medium">Shares</th>
                  <th className="pb-3 text-right font-medium">Cost/Sh</th>
                  <th className="pb-3 text-right font-medium">Cost Basis</th>
                  <th className="pb-3 text-right font-medium">Market Value</th>
                  <th className="pb-3 text-right font-medium">Gain / Loss</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {lotsPager.pageItems.map((l) => {
                  const gl = Number(l.gain_loss);
                  return (
                    <tr key={l.id} className="hover:bg-slate-800/30">
                      <td className="py-2.5 text-slate-300">{l.acquired_date}</td>
                      <td className="py-2.5 font-medium text-white">
                        {l.symbol}{" "}
                        <span className="text-xs text-slate-400">({l.asset_class})</span>
                      </td>
                      <td className="py-2.5 text-xs text-slate-300">
                        <div>{l.broker_platform}</div>
                        <div className="text-slate-500">
                          {l.plan_id || l.share_source || ""}
                          {l.holding_period_met_date ? ` • Met: ${l.holding_period_met_date}` : ""}
                        </div>
                      </td>
                      <td className="py-2.5">
                        <span
                          className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                            l.holding_period.toLowerCase().includes("long")
                              ? "bg-emerald-500/15 text-emerald-300"
                              : "bg-amber-500/15 text-amber-300"
                          }`}
                        >
                          {l.holding_period}
                        </span>
                      </td>
                      <td className="py-2.5 text-right text-slate-300">{fmtNum(l.quantity, 4)}</td>
                      <td className="py-2.5 text-right text-slate-300">
                        {fmtVal(Number(l.cost_per_share), l.acq_fx_rate ? Number(l.cost_per_share) * l.acq_fx_rate : undefined)}
                      </td>
                      <td className="py-2.5 text-right text-slate-300">
                        <div>{fmtVal(Number(l.cost_basis), l.cost_basis_inr)}</div>
                        {isInr && l.acq_fx_rate && (
                          <div className="text-[10px] text-slate-500">@ ₹{l.acq_fx_rate.toFixed(2)}</div>
                        )}
                      </td>
                      <td className="py-2.5 text-right font-medium text-white">
                        {fmtVal(Number(l.market_value), l.market_value_inr)}
                      </td>
                      <td
                        className={`py-2.5 text-right font-medium ${
                          (isInr ? (l.gain_loss_inr ?? gl) : gl) >= 0 ? "text-emerald-400" : "text-rose-400"
                        }`}
                      >
                        {fmtVal(gl, l.gain_loss_inr)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
              <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
                <tr>
                  <td colSpan={4} className="py-3 pr-4 text-right text-xs uppercase text-slate-400">
                    Filtered Totals ({filteredLots.length} lots)
                  </td>
                  <td className="py-3 text-right text-slate-200">
                    {fmtNum(filteredLots.reduce((a, l) => a + Number(l.quantity), 0), 4)}
                  </td>
                  <td />
                  <td className="py-3 text-right text-slate-200">
                    {fmtUSD(filteredLots.reduce((a, l) => a + Number(l.cost_basis), 0))}
                  </td>
                  <td className="py-3 text-right text-white">
                    {fmtUSD(filteredLots.reduce((a, l) => a + Number(l.market_value), 0))}
                  </td>
                  <td
                    className={`py-3 text-right ${
                      filteredLots.reduce((a, l) => a + Number(l.gain_loss), 0) >= 0
                        ? "text-emerald-400"
                        : "text-rose-400"
                    }`}
                  >
                    {fmtUSD(filteredLots.reduce((a, l) => a + Number(l.gain_loss), 0))}
                  </td>
                </tr>
              </tfoot>
            </table>
          )}
          <TablePagination
            page={subTab === "positions" ? posPager.page : lotsPager.page}
            pageSize={subTab === "positions" ? posPager.pageSize : lotsPager.pageSize}
            totalPages={subTab === "positions" ? posPager.totalPages : lotsPager.totalPages}
            totalItems={subTab === "positions" ? posPager.totalItems : lotsPager.totalItems}
            startIdx={subTab === "positions" ? posPager.startIdx : lotsPager.startIdx}
            endIdx={subTab === "positions" ? posPager.endIdx : lotsPager.endIdx}
            onPageChange={subTab === "positions" ? posPager.setPage : lotsPager.setPage}
            onPageSizeChange={subTab === "positions" ? posPager.setPageSize : lotsPager.setPageSize}
          />
        </div>
        )}
      </section>
      )}

      {/* Capital Gains Section */}
      {usTab === "capgains" && data && (
        <UsCapitalGainsSection data={data} displayCurrency={displayCurrency} />
      )}

      {/* Fidelity Dividends & Withholding Tax Section */}
      {usTab === "dividends" && (
      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-white">
              Fidelity Dividends &amp; NRA Withholding Tax ({displayCurrency})
            </h2>
            <p className="text-xs text-slate-400">
              Year-wise dividend income &amp; US nonresident alien tax withheld (INR uses historical SBI TT Buy on payout date)
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            {divSymbolOptions.length > 0 && (
              <MultiSelectDropdown
                label="Symbol"
                options={divSymbolOptions}
                selected={divSymbolFilter}
                onChange={setDivSymbolFilter}
              />
            )}
            <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1">
              <button
                type="button"
                onClick={() => setDivPeriodMode("calendar")}
                className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                  divPeriodMode === "calendar" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
                }`}
              >
                Calendar Year
              </button>
              <button
                type="button"
                onClick={() => setDivPeriodMode("fy")}
                className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                  divPeriodMode === "fy" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
                }`}
              >
                FY (Apr–Mar)
              </button>
            </div>
            <ExportCsvButton
              count={filteredDividends.length}
              onClick={() =>
                downloadCsv("fidelity_dividends", filteredDividends, [
                  { header: "Date", value: (d) => d.execution_date },
                  { header: "Symbol", value: (d) => d.symbol },
                  { header: "Type", value: (d) => d.transaction_type },
                  { header: "Amount (USD)", value: (d) => d.amount_usd },
                  { header: "SBI TT Buy", value: (d) => d.fx_rate },
                  { header: "Amount (INR)", value: (d) => d.amount_inr },
                ])
              }
            />
            <CollapseToggleButton expanded={divExpanded} onToggle={() => setDivExpanded((v) => !v)} />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Gross Dividends Received
            </div>
            <div className="mt-1.5 text-2xl font-bold text-emerald-400">
              {fmtVal(divSummary?.gross_usd ?? 0, divSummary?.gross_inr)}
            </div>
            <div className="mt-1 text-xs text-slate-400">{divSummary?.count ?? 0} dividend payouts</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
              US NRA Tax Withheld
            </div>
            <div className="mt-1.5 text-2xl font-bold text-amber-300">
              {fmtVal(divSummary?.tax_withheld_usd ?? 0, divSummary?.tax_withheld_inr)}
            </div>
            <div className="mt-1 text-xs text-slate-400">
              {divSummary?.tax_count ?? 0} tax deductions
              {(divSummary?.gross_usd ?? 0) > 0 && (
                <> • {(((divSummary?.tax_withheld_usd ?? 0) / (divSummary?.gross_usd ?? 1)) * 100).toFixed(2)}% of Gross</>
              )}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Net Dividend Received
            </div>
            <div className="mt-1.5 text-2xl font-bold text-sky-400">
              {fmtVal(divSummary?.net_usd ?? 0, divSummary?.net_inr)}
            </div>
            <div className="mt-1 text-xs text-slate-400">
              After US withholding
              {(divSummary?.gross_usd ?? 0) > 0 && (
                <> • {(((divSummary?.net_usd ?? 0) / (divSummary?.gross_usd ?? 1)) * 100).toFixed(2)}% retained</>
              )}
            </div>
          </div>
        </div>

        {dividends.length === 0 ? (
          <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-6 text-center text-xs text-slate-400">
            No Fidelity dividend statements uploaded yet. Upload your Fidelity NetBenefits Custom Transaction Summary PDF under <strong>US Stocks</strong> or <strong>Auto-detect</strong>.
          </div>
        ) : (
          <>
            {yearlyDividends.length > 0 && (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                <div className="h-60 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={yearlyDividends} margin={{ top: 10, right: 16, left: 8, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke={CHART_GRID_STROKE} />
                      <XAxis dataKey="year" stroke={CHART_AXIS_STROKE} fontSize={12} />
                      <YAxis
                        stroke={CHART_AXIS_STROKE}
                        fontSize={12}
                        tickFormatter={(v) => (isInr ? `₹${Math.round(Number(v) / 1000)}k` : `$${Number(v)}`)}
                      />
                      <Tooltip
                        cursor={{ fill: CHART_CURSOR_FILL }}
                        content={({ active, payload, label }) => (
                          <ChartTooltip
                            active={active}
                            payload={payload as never}
                            label={label}
                            formatValue={(v) => (isInr ? fmtINR(v) : fmtUSD(v))}
                            showPercent={false}
                            showTotal={false}
                          />
                        )}
                      />
                      <Legend wrapperStyle={{ fontSize: "12px" }} />
                      <Bar dataKey="gross" name="Gross Dividend" fill="#10b981" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="tax" name="Tax Withheld" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="net" name="Net Received" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                      <tr>
                        <th className="pb-2.5 font-medium">Year</th>
                        <th className="pb-2.5 text-right font-medium">Payouts</th>
                        <th className="pb-2.5 text-right font-medium">Gross</th>
                        <th className="pb-2.5 text-right font-medium">NRA Tax</th>
                        <th className="pb-2.5 text-right font-medium">Tax %</th>
                        <th className="pb-2.5 text-right font-medium">Net</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {yearlyDividends.map((y) => (
                        <tr key={y.year} className="hover:bg-slate-800/30">
                          <td className="py-2 font-medium text-white">{y.year}</td>
                          <td className="py-2 text-right text-slate-300">{y.count}</td>
                          <td className="py-2 text-right text-emerald-400">
                            {isInr ? fmtINR(y.gross) : fmtUSD(y.gross)}
                          </td>
                          <td className="py-2 text-right text-amber-300">
                            {isInr ? fmtINR(y.tax) : fmtUSD(y.tax)}
                          </td>
                          <td className="py-2 text-right text-slate-300">
                            {y.gross > 0 ? `${((y.tax / y.gross) * 100).toFixed(2)}%` : "—"}
                          </td>
                          <td className="py-2 text-right font-semibold text-sky-400">
                            {isInr ? fmtINR(y.net) : fmtUSD(y.net)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {divExpanded && (
              <div className="overflow-x-auto border-t border-slate-800 pt-4">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                    <tr>
                      <th className="pb-2.5 font-medium">Date</th>
                      <th className="pb-2.5 font-medium">Type</th>
                      <th className="pb-2.5 font-medium">Symbol</th>
                      <th className="pb-2.5 text-right font-medium">Amount ({displayCurrency})</th>
                      {isInr && <th className="pb-2.5 text-right font-medium">SBI TT Buy</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {divPager.pageItems.map((d) => (
                      <tr key={d.id} className="hover:bg-slate-800/30">
                        <td className="py-2 text-slate-300">{d.execution_date}</td>
                        <td className="py-2">
                          <span
                            className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                              d.transaction_type === "DIVIDEND"
                                ? "bg-emerald-500/15 text-emerald-300"
                                : "bg-amber-500/15 text-amber-300"
                            }`}
                          >
                            {d.transaction_type}
                          </span>
                        </td>
                        <td className="py-2 font-medium text-white">{d.symbol}</td>
                        <td
                          className={`py-2 text-right font-medium ${
                            d.transaction_type === "DIVIDEND" ? "text-emerald-400" : "text-amber-300"
                          }`}
                        >
                          {d.transaction_type === "TAX_WITHHOLDING" ? "-" : ""}
                          {fmtVal(d.amount_usd, d.amount_inr)}
                        </td>
                        {isInr && (
                          <td className="py-2 text-right text-xs text-slate-400">
                            ₹{d.fx_rate.toFixed(2)} {d.fx_date ? `(${d.fx_date})` : ""}
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
                <TablePagination
                  page={divPager.page}
                  pageSize={divPager.pageSize}
                  totalPages={divPager.totalPages}
                  totalItems={divPager.totalItems}
                  startIdx={divPager.startIdx}
                  endIdx={divPager.endIdx}
                  onPageChange={divPager.setPage}
                  onPageSizeChange={divPager.setPageSize}
                />
              </div>
            )}
          </>
        )}
      </section>
      )}
    </div>
  );
}
