import { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, Flame, ShieldAlert } from "lucide-react";
import { ChartTooltip } from "../components/ChartTooltip";

interface ForecastPoint {
  age: number;
  nominal_base_inr: number;
  real_base_inr: number;
  nominal_conservative_inr: number;
  nominal_optimistic_inr: number;
  fire_target_inr: number;
}

interface ForecastData {
  disclaimer: string;
  summary: {
    starting_corpus_inr: number;
    fire_target_today_inr: number;
    coast_fire_target_today_inr: number;
    coast_fire_achieved: boolean;
    projected_fire_age: number | null;
    corpus_at_retirement_nominal_inr: number;
    corpus_at_retirement_real_inr: number;
    corpus_at_life_expectancy_inr: number;
    retirement_corpus_sufficient: boolean;
  };
  series: ForecastPoint[];
}

interface StressData {
  disclaimer: string;
  summary: {
    pre_shock_total_inr: number;
    post_shock_total_inr: number;
    total_impact_inr: number;
    total_impact_pct: number;
  };
  impacts: {
    bucket: string;
    pre_shock_inr: number;
    applied_shock_pct: number;
    post_shock_inr: number;
    delta_inr: number;
  }[];
}

interface HealthData {
  overall_score: number | null;
  status: string;
  disclaimer: string;
  components: { name: string; score: number; reason: string }[];
}

const fmtINR0 = (v: number) => `₹${Math.round(v).toLocaleString("en-IN")}`;
const fmtAxis = (val: number) => {
  if (Math.abs(val) >= 1e7) return `₹${(val / 1e7).toFixed(1)}Cr`;
  if (Math.abs(val) >= 1e5) return `₹${Math.round(val / 1e5)}L`;
  return `₹${Math.round(val)}`;
};

export default function ForecastingPage({ userId }: { userId: number }) {
  const [subTab, setSubTab] = useState<"forecast" | "stress" | "health">("forecast");

  // Forecast parameters
  const [monthlySip, setMonthlySip] = useState(50000);
  const [expectedRet, setExpectedRet] = useState(11);
  const [inflation, setInflation] = useState(6);
  const [currentAge, setCurrentAge] = useState(35);
  const [retirementAge, setRetirementAge] = useState(55);
  const [annualExpenses, setAnnualExpenses] = useState(1200000);

  // Stress parameters
  const [eqShock, setEqShock] = useState(-30);
  const [fxShock, setFxShock] = useState(-10);
  const [debtShock, setDebtShock] = useState(-5);
  const [goldShock, setGoldShock] = useState(5);
  const [concSymbol, setConcSymbol] = useState("");
  const [concShock, setConcShock] = useState(-40);

  const [forecast, setForecast] = useState<ForecastData | null>(null);
  const [stress, setStress] = useState<StressData | null>(null);
  const [health, setHealth] = useState<HealthData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const runForecast = async () => {
    const res = await fetch(`/api/forecasting/simulate?user_id=${userId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        monthly_contribution_inr: monthlySip,
        expected_return_pct: expectedRet,
        inflation_pct: inflation,
        current_age: currentAge,
        retirement_age: retirementAge,
        current_annual_expenses_inr: annualExpenses,
      }),
    });
    if (res.ok) setForecast(await res.json());
  };

  const runStress = async () => {
    const res = await fetch(`/api/forecasting/stress-test?user_id=${userId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        equity_shock_pct: eqShock,
        us_fx_shock_pct: fxShock,
        debt_shock_pct: debtShock,
        gold_shock_pct: goldShock,
        concentrated_symbol: concSymbol.trim() || null,
        concentrated_shock_pct: concSymbol.trim() ? concShock : 0,
      }),
    });
    if (res.ok) setStress(await res.json());
  };

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [fRes, sRes, hRes] = await Promise.all([
        fetch(`/api/forecasting/simulate?user_id=${userId}`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            monthly_contribution_inr: monthlySip,
            expected_return_pct: expectedRet,
            inflation_pct: inflation,
            current_age: currentAge,
            retirement_age: retirementAge,
            current_annual_expenses_inr: annualExpenses,
          }),
        }),
        fetch(`/api/forecasting/stress-test?user_id=${userId}`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            equity_shock_pct: eqShock,
            us_fx_shock_pct: fxShock,
            debt_shock_pct: debtShock,
          }),
        }),
        fetch(`/api/analytics/health-score?user_id=${userId}`),
      ]);
      if (!fRes.ok || !sRes.ok || !hRes.ok) {
        throw new Error("Failed to load forecasting and health score");
      }
      const [fData, sData, hData] = await Promise.all([fRes.json(), sRes.json(), hRes.json()]);
      setForecast(fData);
      setStress(sData);
      setHealth(hData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [userId]);

  if (loading) {
    return <div className="p-6 text-sm text-slate-400">Loading forecasting &amp; portfolio health...</div>;
  }

  if (error) {
    return <div className="p-6 text-sm text-rose-400">{error}</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        {[
          { id: "forecast", label: "Retirement & FIRE Forecast", icon: Flame },
          { id: "stress", label: "Stress Testing", icon: ShieldAlert },
          { id: "health", label: "Portfolio Health Score", icon: Activity },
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

      {subTab === "forecast" && forecast && (
        <div className="space-y-5">
          <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">
            {forecast.disclaimer}
          </div>

          <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-6">
            <label className="text-xs text-slate-400">
              Monthly SIP (₹)
              <input
                type="number"
                value={monthlySip}
                onChange={(e) => setMonthlySip(Number(e.target.value) || 0)}
                className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
              />
            </label>
            <label className="text-xs text-slate-400">
              Return %
              <input
                type="number"
                step="0.5"
                value={expectedRet}
                onChange={(e) => setExpectedRet(Number(e.target.value) || 0)}
                className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
              />
            </label>
            <label className="text-xs text-slate-400">
              Inflation %
              <input
                type="number"
                step="0.5"
                value={inflation}
                onChange={(e) => setInflation(Number(e.target.value) || 0)}
                className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
              />
            </label>
            <label className="text-xs text-slate-400">
              Current / Ret Age
              <div className="mt-1 flex gap-1">
                <input
                  type="number"
                  value={currentAge}
                  onChange={(e) => setCurrentAge(Number(e.target.value) || 30)}
                  className="w-1/2 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
                />
                <input
                  type="number"
                  value={retirementAge}
                  onChange={(e) => setRetirementAge(Number(e.target.value) || 55)}
                  className="w-1/2 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
                />
              </div>
            </label>
            <label className="text-xs text-slate-400">
              Annual Expenses (₹)
              <input
                type="number"
                value={annualExpenses}
                onChange={(e) => setAnnualExpenses(Number(e.target.value) || 0)}
                className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
              />
            </label>
            <div className="flex items-end">
              <button
                onClick={runForecast}
                className="w-full rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-500"
              >
                Recalculate
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">FIRE Target (Today's ₹)</div>
              <div className="mt-1 text-lg font-bold text-white">{fmtINR0(forecast.summary.fire_target_today_inr)}</div>
              <div className="text-[11px] text-slate-400">
                Coast FIRE: {fmtINR0(forecast.summary.coast_fire_target_today_inr)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Projected FIRE Age</div>
              <div className="mt-1 text-lg font-bold text-emerald-400">
                {forecast.summary.projected_fire_age ?? "Not Reached"}
              </div>
              <div className="text-[11px] text-slate-400">
                Coast FIRE: {forecast.summary.coast_fire_achieved ? "Achieved" : "In Progress"}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Corpus at Retirement (Real)</div>
              <div className="mt-1 text-lg font-bold text-sky-400">
                {fmtINR0(forecast.summary.corpus_at_retirement_real_inr)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Post-Retirement Sufficiency</div>
              <div
                className={`mt-1 text-lg font-bold ${
                  forecast.summary.retirement_corpus_sufficient ? "text-emerald-400" : "text-rose-400"
                }`}
              >
                {forecast.summary.retirement_corpus_sufficient ? "Sufficient" : "Depletes Early"}
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <h3 className="mb-4 text-sm font-semibold text-white">Nominal vs. Inflation-Adjusted (Real) Corpus</h3>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={forecast.series}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="age" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} tickFormatter={fmtAxis} width={72} />
                  <Tooltip
                    content={({ active, payload, label }) => (
                      <ChartTooltip
                        active={active}
                        label={`Age ${label ?? ""}`}
                        payload={payload as never}
                        formatValue={fmtINR0}
                        showTotal={false}
                      />
                    )}
                  />
                  <Area
                    type="monotone"
                    dataKey="nominal_base_inr"
                    name="Nominal Corpus"
                    stroke="#0ea5e9"
                    fill="#0ea5e9"
                    fillOpacity={0.18}
                  />
                  <Area
                    type="monotone"
                    dataKey="real_base_inr"
                    name="Real (Inflation-Adjusted)"
                    stroke="#10b981"
                    fill="#10b981"
                    fillOpacity={0.18}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      {subTab === "stress" && stress && (
        <div className="space-y-5">
          <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">
            {stress.disclaimer}
          </div>

          <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-6">
            <label className="text-xs text-slate-400">
              Equity Shock %
              <input
                type="number"
                value={eqShock}
                onChange={(e) => setEqShock(Number(e.target.value) || 0)}
                className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
              />
            </label>
            <label className="text-xs text-slate-400">
              USD/INR FX Shock %
              <input
                type="number"
                value={fxShock}
                onChange={(e) => setFxShock(Number(e.target.value) || 0)}
                className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
              />
            </label>
            <label className="text-xs text-slate-400">
              Debt Shock %
              <input
                type="number"
                value={debtShock}
                onChange={(e) => setDebtShock(Number(e.target.value) || 0)}
                className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
              />
            </label>
            <label className="text-xs text-slate-400">
              Gold Shock %
              <input
                type="number"
                value={goldShock}
                onChange={(e) => setGoldShock(Number(e.target.value) || 0)}
                className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
              />
            </label>
            <label className="text-xs text-slate-400">
              Stock / Shock %
              <div className="mt-1 flex gap-1">
                <input
                  type="text"
                  placeholder="e.g. AVGO"
                  value={concSymbol}
                  onChange={(e) => setConcSymbol(e.target.value)}
                  className="w-1/2 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
                />
                <input
                  type="number"
                  value={concShock}
                  onChange={(e) => setConcShock(Number(e.target.value) || 0)}
                  className="w-1/2 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
                />
              </div>
            </label>
            <div className="flex items-end">
              <button
                onClick={runStress}
                className="w-full rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-500"
              >
                Run Stress Test
              </button>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <h3 className="text-sm font-semibold text-white">Stress Test Impact by Asset Class</h3>
              <div className="text-xs text-rose-400 font-semibold">
                Total Impact: {fmtINR0(stress.summary.total_impact_inr)} ({stress.summary.total_impact_pct}%)
              </div>
            </div>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Bucket</th>
                  <th className="py-2 pr-3 text-right">Pre-Shock</th>
                  <th className="py-2 pr-3 text-right">Shock %</th>
                  <th className="py-2 pr-3 text-right">Post-Shock</th>
                  <th className="py-2 text-right">Impact</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {stress.impacts.map((row) => (
                  <tr key={row.bucket}>
                    <td className="py-2 pr-3 font-medium text-white">{row.bucket}</td>
                    <td className="py-2 pr-3 text-right text-slate-300">{fmtINR0(row.pre_shock_inr)}</td>
                    <td className="py-2 pr-3 text-right text-slate-300">{row.applied_shock_pct}%</td>
                    <td className="py-2 pr-3 text-right text-white">{fmtINR0(row.post_shock_inr)}</td>
                    <td
                      className={`py-2 text-right font-medium ${
                        row.delta_inr >= 0 ? "text-emerald-400" : "text-rose-400"
                      }`}
                    >
                      {fmtINR0(row.delta_inr)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subTab === "health" && health && (
        <div className="space-y-5">
          <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">
            {health.disclaimer}
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="text-xs uppercase text-slate-400">Overall Portfolio Health Score</div>
            <div className="mt-1 text-3xl font-bold text-emerald-400">
              {health.overall_score !== null ? `${health.overall_score} / 100` : "Insufficient Data"}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {health.components.map((c) => (
              <div key={c.name} className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-white">{c.name}</span>
                  <span className="text-sm font-bold text-sky-400">{c.score} / 100</span>
                </div>
                <p className="mt-1.5 text-xs text-slate-400">{c.reason}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
