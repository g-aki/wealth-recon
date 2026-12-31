import { useEffect, useState } from "react";
import { Calculator, Layers, Scale } from "lucide-react";
import FxWarningBanner, { FxWarningsPayload } from "../components/FxWarningBanner";

interface RebalanceRow {
  bucket: string;
  current_value_inr: number;
  current_pct: number;
  target_pct: number;
  deviation_pct: number;
  action: "BUY" | "SELL" | "HOLD";
  action_amount_inr: number;
}

interface RebalanceData {
  mode: string;
  total_portfolio_inr: number;
  fresh_capital_required_inr: number;
  disclaimer: string;
  allocations: RebalanceRow[];
  fx_warnings?: FxWarningsPayload;
}

interface TaxSimData {
  disclaimer: string;
  fx_warnings?: FxWarningsPayload;
  summary: {
    total_unrealized_pnl_inr: number;
    harvestable_loss_inr: number;
    us_lt_unrealized_gain_inr: number;
    us_st_unrealized_gain_inr: number;
    india_lt_unrealized_gain_inr?: number;
    india_st_unrealized_gain_inr?: number;
    estimated_tax_on_us_gains_inr: number;
    estimated_tax_on_india_gains_inr?: number;
  };
  candidates: {
    market: string;
    instrument: string;
    platform: string;
    holding_period: string;
    unrealized_pnl_inr: number;
    harvest_action: string;
  }[];
}

interface OverlapData {
  summary: {
    total_evaluated_inr: number;
    overlapping_stocks_count: number;
    funds_with_disclosures: number;
    funds_missing_disclosures: number;
  };
  missing_disclosure_funds: string[];
  underlying_exposures: {
    stock_key: string;
    stock_name: string;
    sector: string;
    direct_value_inr: number;
    indirect_mf_value_inr: number;
    total_exposure_inr: number;
    portfolio_weight_pct: number;
    sources: string[];
    is_overlapping: boolean;
  }[];
}

const fmtINR0 = (v: number) => `₹${Math.round(v).toLocaleString("en-IN")}`;

export default function IntelligencePage({ userId }: { userId: number }) {
  const [subTab, setSubTab] = useState<"rebalance" | "tax" | "overlap">("rebalance");
  const [mode, setMode] = useState<"FRESH_INVESTMENT" | "BUY_SELL">("FRESH_INVESTMENT");
  const [rebalance, setRebalance] = useState<RebalanceData | null>(null);
  const [targetsDraft, setTargetsDraft] = useState<Record<string, number>>({});
  const [savingTargets, setSavingTargets] = useState(false);
  const [targetErr, setTargetErr] = useState<string | null>(null);

  const [taxSim, setTaxSim] = useState<TaxSimData | null>(null);
  const [overlap, setOverlap] = useState<OverlapData | null>(null);
  const [discJson, setDiscJson] = useState("");
  const [discStatus, setDiscStatus] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [rbRes, txRes, ovRes] = await Promise.all([
        fetch(`/api/intelligence/rebalance?user_id=${userId}&mode=${mode}`),
        fetch(`/api/intelligence/tax-simulation?user_id=${userId}`),
        fetch(`/api/intelligence/overlap?user_id=${userId}`),
      ]);
      if (!rbRes.ok || !txRes.ok || !ovRes.ok) {
        throw new Error("Failed to load portfolio intelligence analytics");
      }
      const [rbData, txData, ovData] = await Promise.all([rbRes.json(), txRes.json(), ovRes.json()]);
      setRebalance(rbData);
      const draft: Record<string, number> = {};
      for (const row of rbData.allocations ?? []) {
        draft[row.bucket] = row.target_pct;
      }
      setTargetsDraft(draft);
      setTaxSim(txData);
      setOverlap(ovData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [userId, mode]);

  const handleSaveTargets = async () => {
    setSavingTargets(true);
    setTargetErr(null);
    try {
      const res = await fetch(`/api/intelligence/rebalance/targets?user_id=${userId}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ targets: targetsDraft }),
      });
      if (!res.ok) {
        const d = await res.json();
        throw new Error(d.detail || "Failed to save targets");
      }
      await loadAll();
    } catch (err) {
      setTargetErr(err instanceof Error ? err.message : "Error saving targets");
    } finally {
      setSavingTargets(false);
    }
  };

  const handleUploadDisclosures = async () => {
    setDiscStatus(null);
    try {
      const parsed = JSON.parse(discJson);
      const disclosures = Array.isArray(parsed) ? parsed : parsed.disclosures ?? [];
      const res = await fetch(`/api/intelligence/disclosures?user_id=${userId}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ disclosures }),
      });
      if (!res.ok) throw new Error("Failed to upload disclosures");
      const data = await res.json();
      setDiscStatus(`Imported ${data.upserted} disclosure rows.`);
      setDiscJson("");
      await loadAll();
    } catch (err) {
      setDiscStatus(err instanceof Error ? err.message : "Invalid JSON");
    }
  };

  if (loading) {
    return <div className="p-6 text-sm text-slate-400">Loading portfolio intelligence...</div>;
  }

  if (error) {
    return <div className="p-6 text-sm text-rose-400">{error}</div>;
  }

  const targetSum = Object.values(targetsDraft).reduce((a, b) => a + (Number(b) || 0), 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        {[
          { id: "rebalance", label: "Portfolio Rebalancing", icon: Scale },
          { id: "tax", label: "Tax & Harvesting Sim", icon: Calculator },
          { id: "overlap", label: "Equity & MF Overlap", icon: Layers },
        ].map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              onClick={() => setSubTab(t.id as typeof subTab)}
              className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition ${
                subTab === t.id
                  ? "bg-sky-600 text-white shadow-sm"
                  : "border border-slate-800 bg-slate-900/60 text-slate-300 hover:bg-slate-800 hover:text-white"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              <span>{t.label}</span>
            </button>
          );
        })}
      </div>

      {subTab === "rebalance" && rebalance && (
        <div className="space-y-5">
          <FxWarningBanner fxWarnings={rebalance.fx_warnings} />
          <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">
            {rebalance.disclaimer}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div>
              <div className="text-xs uppercase text-slate-400">Evaluated Portfolio</div>
              <div className="text-xl font-bold text-white">{fmtINR0(rebalance.total_portfolio_inr)}</div>
              {rebalance.mode === "FRESH_INVESTMENT" && (
                <div className="text-xs text-sky-300">
                  Fresh capital needed to rebalance without selling: {fmtINR0(rebalance.fresh_capital_required_inr)}
                </div>
              )}
            </div>
            <div className="flex items-center gap-2">
              <select
                value={mode}
                onChange={(e) => setMode(e.target.value as typeof mode)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
              >
                <option value="FRESH_INVESTMENT">Rebalance via Fresh Investment Only</option>
                <option value="BUY_SELL">Rebalance via Buy &amp; Sell</option>
              </select>
              <button
                onClick={handleSaveTargets}
                disabled={savingTargets || Math.abs(targetSum - 100) > 0.05}
                className="rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-500 disabled:opacity-50"
              >
                {savingTargets ? "Saving..." : `Save Targets (${targetSum.toFixed(0)}%)`}
              </button>
            </div>
          </div>

          {targetErr && <div className="text-xs text-rose-400">{targetErr}</div>}

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-2">
            <div className="text-xs font-semibold text-white">Import Local Fund Portfolio Disclosures (JSON)</div>
            <textarea
              rows={3}
              value={discJson}
              onChange={(e) => setDiscJson(e.target.value)}
              placeholder='[{"fund_name":"Nifty 50 Index Fund","disclosure_date":"2026-11-30","stock_name":"HDFC Bank","stock_isin":"INE040A01034","sector":"Banking","weight_pct":10.5}]'
              className="w-full rounded border border-slate-700 bg-slate-950 p-2 text-xs text-white"
            />
            <div className="flex items-center justify-between">
              <span className="text-xs text-sky-300">{discStatus}</span>
              <button
                onClick={handleUploadDisclosures}
                disabled={!discJson.trim()}
                className="rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-500 disabled:opacity-50"
              >
                Import Disclosures
              </button>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Asset Bucket</th>
                  <th className="py-2 pr-3 text-right">Current Value</th>
                  <th className="py-2 pr-3 text-right">Current %</th>
                  <th className="py-2 pr-3 text-right">Target %</th>
                  <th className="py-2 pr-3 text-right">Deviation</th>
                  <th className="py-2 pr-3 text-right">Action</th>
                  <th className="py-2 text-right">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {rebalance.allocations.map((row) => (
                  <tr key={row.bucket}>
                    <td className="py-2.5 pr-3 font-medium text-white">{row.bucket}</td>
                    <td className="py-2.5 pr-3 text-right text-slate-300">{fmtINR0(row.current_value_inr)}</td>
                    <td className="py-2.5 pr-3 text-right text-slate-300">{row.current_pct}%</td>
                    <td className="py-2.5 pr-3 text-right">
                      <input
                        type="number"
                        step="1"
                        min="0"
                        max="100"
                        value={targetsDraft[row.bucket] ?? row.target_pct}
                        onChange={(e) =>
                          setTargetsDraft((prev) => ({ ...prev, [row.bucket]: Number(e.target.value) || 0 }))
                        }
                        className="w-16 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-right text-xs text-white"
                      />
                    </td>
                    <td
                      className={`py-2.5 pr-3 text-right font-medium ${
                        row.deviation_pct >= 0 ? "text-amber-300" : "text-sky-300"
                      }`}
                    >
                      {row.deviation_pct >= 0 ? "+" : ""}
                      {row.deviation_pct}%
                    </td>
                    <td className="py-2.5 pr-3 text-right">
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                          row.action === "BUY"
                            ? "bg-emerald-500/20 text-emerald-300"
                            : row.action === "SELL"
                            ? "bg-rose-500/20 text-rose-300"
                            : "bg-slate-700 text-slate-300"
                        }`}
                      >
                        {row.action}
                      </span>
                    </td>
                    <td className="py-2.5 text-right font-medium text-white">{fmtINR0(row.action_amount_inr)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subTab === "tax" && taxSim && (
        <div className="space-y-5">
          <FxWarningBanner fxWarnings={taxSim.fx_warnings} />
          <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">
            {taxSim.disclaimer}
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Total Unrealized P&amp;L</div>
              <div className="mt-1 text-xl font-bold text-emerald-400">
                {fmtINR0(taxSim.summary.total_unrealized_pnl_inr)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Harvestable Losses</div>
              <div className="mt-1 text-xl font-bold text-rose-400">
                {fmtINR0(taxSim.summary.harvestable_loss_inr)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">US LT / ST Unrealized Gain</div>
              <div className="mt-1 text-sm font-semibold text-white">
                {fmtINR0(taxSim.summary.us_lt_unrealized_gain_inr)} / {fmtINR0(taxSim.summary.us_st_unrealized_gain_inr)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Est. Tax if Sold Today (US / IN)</div>
              <div className="mt-1 text-lg font-bold text-amber-300">
                {fmtINR0(taxSim.summary.estimated_tax_on_us_gains_inr)} / {fmtINR0(taxSim.summary.estimated_tax_on_india_gains_inr ?? 0)}
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <h3 className="mb-3 text-sm font-semibold text-white">
              Tax-Loss Harvesting Candidates ({taxSim.candidates.length})
            </h3>
            {taxSim.candidates.length === 0 ? (
              <p className="text-xs text-slate-400">No unrealized loss positions found for harvesting.</p>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Market</th>
                    <th className="py-2 pr-3">Instrument</th>
                    <th className="py-2 pr-3">Platform</th>
                    <th className="py-2 pr-3">Horizon</th>
                    <th className="py-2 text-right">Unrealized Loss</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {taxSim.candidates.map((c, idx) => (
                    <tr key={idx}>
                      <td className="py-2 pr-3 text-sky-300">{c.market}</td>
                      <td className="py-2 pr-3 font-medium text-white">{c.instrument}</td>
                      <td className="py-2 pr-3 text-slate-300">{c.platform}</td>
                      <td className="py-2 pr-3 text-slate-400">{c.holding_period}</td>
                      <td className="py-2 text-right font-medium text-rose-400">{fmtINR0(c.unrealized_pnl_inr)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}

      {subTab === "overlap" && overlap && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Evaluated Equity &amp; MF</div>
              <div className="mt-1 text-xl font-bold text-white">{fmtINR0(overlap.summary.total_evaluated_inr)}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Overlapping Stocks</div>
              <div className="mt-1 text-xl font-bold text-amber-300">{overlap.summary.overlapping_stocks_count}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Funds Missing Disclosures</div>
              <div className="mt-1 text-xl font-bold text-slate-200">{overlap.summary.funds_missing_disclosures}</div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-2">
            <div className="text-xs font-semibold text-white">Import Local Fund Portfolio Disclosures (JSON)</div>
            <textarea
              rows={3}
              value={discJson}
              onChange={(e) => setDiscJson(e.target.value)}
              placeholder='[{"fund_name":"Nifty 50 Index Fund","disclosure_date":"2026-11-30","stock_name":"HDFC Bank","stock_isin":"INE040A01034","sector":"Banking","weight_pct":10.5}]'
              className="w-full rounded border border-slate-700 bg-slate-950 p-2 text-xs text-white"
            />
            <div className="flex items-center justify-between">
              <span className="text-xs text-sky-300">{discStatus}</span>
              <button
                onClick={handleUploadDisclosures}
                disabled={!discJson.trim()}
                className="rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-500 disabled:opacity-50"
              >
                Import Disclosures
              </button>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 overflow-x-auto">
            <h3 className="mb-3 text-sm font-semibold text-white">Underlying Stock Exposure</h3>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Stock</th>
                  <th className="py-2 pr-3">Sources</th>
                  <th className="py-2 pr-3 text-right">Direct</th>
                  <th className="py-2 pr-3 text-right">Via MF</th>
                  <th className="py-2 pr-3 text-right">Total Exposure</th>
                  <th className="py-2 text-right">Weight %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {overlap.underlying_exposures.slice(0, 30).map((o) => (
                  <tr key={o.stock_key}>
                    <td className="py-2 pr-3 font-medium text-white">{o.stock_name}</td>
                    <td className="py-2 pr-3 text-slate-400">{o.sources.join(", ")}</td>
                    <td className="py-2 pr-3 text-right text-slate-300">{fmtINR0(o.direct_value_inr)}</td>
                    <td className="py-2 pr-3 text-right text-slate-300">{fmtINR0(o.indirect_mf_value_inr)}</td>
                    <td className="py-2 pr-3 text-right font-medium text-white">{fmtINR0(o.total_exposure_inr)}</td>
                    <td className="py-2 text-right text-sky-300">{o.portfolio_weight_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
