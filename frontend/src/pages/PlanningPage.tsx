import { useEffect, useState } from "react";
import { Bell, FileText, Plus, ShieldCheck, Target, Trash2 } from "lucide-react";

interface GoalItem {
  id: number;
  name: string;
  category: string;
  target_amount: number;
  target_date: string;
  allocated_corpus: number;
  monthly_contribution: number;
  inflation_adjusted_target: number;
  projected_conservative: number;
  projected_base: number;
  projected_optimistic: number;
  shortfall_base: number;
  additional_monthly_sip_needed: number;
  projected_progress_pct: number;
}

interface AlertItem {
  id: number;
  category: string;
  title: string;
  due_date: string;
  severity: "HIGH" | "MEDIUM" | "LOW";
  status: "OPEN" | "DISMISSED";
}

interface NomineeAuditData {
  disclaimer: string;
  summary: { checked_assets: number; with_nominee: number; missing_nominee: number };
  missing_items: { id: number; category: string; sub_type: string; name: string; institution?: string }[];
  covered_items: { id: number; category: string; sub_type: string; name: string; nominee_name?: string }[];
}

const fmtINR0 = (v: number) => `₹${Math.round(v).toLocaleString("en-IN")}`;

export default function PlanningPage({ userId }: { userId: number }) {
  const [subTab, setSubTab] = useState<"goals" | "alerts" | "nominee" | "reports">("goals");
  const [goals, setGoals] = useState<GoalItem[]>([]);
  const [goalSummary, setGoalSummary] = useState<{
    goals_count: number;
    total_allocated_corpus_inr: number;
    over_allocated: boolean;
  } | null>(null);
  const [goalDisclaimer, setGoalDisclaimer] = useState("");
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [nomineeAudit, setNomineeAudit] = useState<NomineeAuditData | null>(null);

  // New goal form
  const [showGoalForm, setShowGoalForm] = useState(false);
  const [gName, setGName] = useState("");
  const [gCategory, setGCategory] = useState("RETIREMENT");
  const [gTargetAmt, setGTargetAmt] = useState("");
  const [gTargetDate, setGTargetDate] = useState("");
  const [gAllocated, setGAllocated] = useState("");
  const [gMonthly, setGMonthly] = useState("");

  // Custom report builder
  const [reportName, setReportName] = useState("");
  const [savedConfigs, setSavedConfigs] = useState<{ id: number; name: string; sections_json: string[] }[]>([]);
  const [reportSections, setReportSections] = useState<string[]>(["balance_sheet", "attribution", "goals"]);
  const [generatedReport, setGeneratedReport] = useState<Record<string, unknown> | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [gRes, aRes, nRes, rRes] = await Promise.all([
        fetch(`/api/planning/goals?user_id=${userId}`),
        fetch(`/api/planning/alerts?user_id=${userId}`),
        fetch(`/api/planning/nominee-audit?user_id=${userId}`),
        fetch(`/api/reports/configs?user_id=${userId}`),
      ]);
      if (!gRes.ok || !aRes.ok || !nRes.ok || !rRes.ok) {
        throw new Error("Failed to load goals, alerts, and nominee audit");
      }
      const [gData, aData, nData, rData] = await Promise.all([gRes.json(), aRes.json(), nRes.json(), rRes.json()]);
      setGoals(gData.items ?? []);
      setGoalSummary(gData.summary ?? null);
      setGoalDisclaimer(gData.disclaimer ?? "");
      setAlerts(aData.items ?? []);
      setNomineeAudit(nData);
      setSavedConfigs(rData.items ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [userId]);

  const handleCreateGoal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!gName.trim() || !gTargetAmt || !gTargetDate) return;
    const res = await fetch(`/api/planning/goals?user_id=${userId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: gName.trim(),
        category: gCategory,
        target_amount: Number(gTargetAmt),
        target_date: gTargetDate,
        allocated_corpus: Number(gAllocated) || 0,
        monthly_contribution: Number(gMonthly) || 0,
      }),
    });
    if (res.ok) {
      setGName("");
      setGTargetAmt("");
      setGTargetDate("");
      setGAllocated("");
      setGMonthly("");
      setShowGoalForm(false);
      await loadAll();
    }
  };

  const handleDeleteGoal = async (goalId: number) => {
    const res = await fetch(`/api/planning/goals/${goalId}?user_id=${userId}`, { method: "DELETE" });
    if (res.ok) await loadAll();
  };

  const handleDismissAlert = async (alertId: number) => {
    const res = await fetch(`/api/planning/alerts/${alertId}?user_id=${userId}`, { method: "PATCH" });
    if (res.ok) await loadAll();
  };

  const handleGenerateReport = async () => {
    const res = await fetch(`/api/reports/generate?user_id=${userId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sections: reportSections }),
    });
    if (res.ok) {
      setGeneratedReport(await res.json());
    }
  };

  const handleSaveReportConfig = async () => {
    if (!reportName.trim()) return;
    const res = await fetch(`/api/reports/configs?user_id=${userId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: reportName.trim(), sections: reportSections, filters: {} }),
    });
    if (res.ok) {
      setReportName("");
      await loadAll();
    }
  };

  const handleDownloadExcelReport = async () => {
    const res = await fetch(`/api/reports/export?user_id=${userId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sections: reportSections }),
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `wealth_recon_report_${new Date().toISOString().slice(0, 10)}.xlsx`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDownloadJsonReport = () => {
    if (!generatedReport) return;
    const blob = new Blob([JSON.stringify(generatedReport, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `wealth_recon_report_${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading) {
    return <div className="p-6 text-sm text-slate-400">Loading goals, alerts, and reports...</div>;
  }

  if (error) {
    return <div className="p-6 text-sm text-rose-400">{error}</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        {[
          { id: "goals", label: "Financial Goals", icon: Target },
          { id: "alerts", label: `Alerts (${alerts.filter((a) => a.status === "OPEN").length})`, icon: Bell },
          { id: "nominee", label: "Nominee & Succession", icon: ShieldCheck },
          { id: "reports", label: "Custom Report Builder", icon: FileText },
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

      {subTab === "goals" && (
        <div className="space-y-5">
          {goalDisclaimer && (
            <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">
              {goalDisclaimer}
            </div>
          )}

          {goalSummary?.over_allocated && (
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-300">
              Warning: Total corpus earmarked across goals ({fmtINR0(goalSummary.total_allocated_corpus_inr)}) exceeds current net worth.
            </div>
          )}

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">Financial Goals ({goals.length})</h3>
              <button
                onClick={() => setShowGoalForm((v) => !v)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-500"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>Add Goal</span>
              </button>
            </div>

            {showGoalForm && (
              <form onSubmit={handleCreateGoal} className="mb-5 grid grid-cols-1 gap-3 rounded-lg border border-slate-800 bg-slate-950/60 p-4 sm:grid-cols-3">
                <input
                  type="text"
                  required
                  placeholder="Goal name (e.g. Child Education)"
                  value={gName}
                  onChange={(e) => setGName(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                />
                <select
                  value={gCategory}
                  onChange={(e) => setGCategory(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                >
                  <option value="RETIREMENT">Retirement</option>
                  <option value="EDUCATION">Child Education</option>
                  <option value="MARRIAGE">Child Marriage</option>
                  <option value="HOUSE">House Purchase</option>
                  <option value="EMERGENCY">Emergency Corpus</option>
                  <option value="WEALTH">Wealth Accumulation</option>
                </select>
                <input
                  type="number"
                  required
                  placeholder="Target Amount (Today's INR)"
                  value={gTargetAmt}
                  onChange={(e) => setGTargetAmt(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                />
                <input
                  type="date"
                  required
                  value={gTargetDate}
                  onChange={(e) => setGTargetDate(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                />
                <input
                  type="number"
                  placeholder="Allocated Corpus (INR)"
                  value={gAllocated}
                  onChange={(e) => setGAllocated(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                />
                <input
                  type="number"
                  placeholder="Monthly SIP (INR)"
                  value={gMonthly}
                  onChange={(e) => setGMonthly(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                />
                <div className="sm:col-span-3 flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setShowGoalForm(false)}
                    className="rounded border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
                  >
                    Cancel
                  </button>
                  <button type="submit" className="rounded bg-sky-600 px-3 py-1.5 text-xs font-medium text-white">
                    Save Goal
                  </button>
                </div>
              </form>
            )}

            {goals.length === 0 ? (
              <p className="text-xs text-slate-400">No financial goals defined yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Goal</th>
                      <th className="py-2 pr-3">Target Date</th>
                      <th className="py-2 pr-3 text-right">Inflated Target</th>
                      <th className="py-2 pr-3 text-right">Projected (Base)</th>
                      <th className="py-2 pr-3 text-right">Shortfall</th>
                      <th className="py-2 pr-3 text-right">Extra SIP Needed</th>
                      <th className="py-2 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {goals.map((g) => (
                      <tr key={g.id}>
                        <td className="py-2.5 pr-3">
                          <div className="font-medium text-white">{g.name}</div>
                          <div className="text-[11px] text-slate-400">{g.category}</div>
                        </td>
                        <td className="py-2.5 pr-3 text-slate-300">{g.target_date}</td>
                        <td className="py-2.5 pr-3 text-right text-slate-200">{fmtINR0(g.inflation_adjusted_target)}</td>
                        <td className="py-2.5 pr-3 text-right text-emerald-400">{fmtINR0(g.projected_base)}</td>
                        <td className="py-2.5 pr-3 text-right text-rose-400">
                          {g.shortfall_base > 0 ? fmtINR0(g.shortfall_base) : "On Track"}
                        </td>
                        <td className="py-2.5 pr-3 text-right text-sky-300">
                          {g.additional_monthly_sip_needed > 0 ? `${fmtINR0(g.additional_monthly_sip_needed)}/mo` : "—"}
                        </td>
                        <td className="py-2.5 text-right">
                          <button
                            onClick={() => handleDeleteGoal(g.id)}
                            className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-rose-400"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {subTab === "alerts" && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <h3 className="mb-3 text-sm font-semibold text-white">Document Expiry &amp; Maturity Alerts</h3>
          {alerts.length === 0 ? (
            <p className="text-xs text-slate-400">No upcoming maturities or expiries within the next 90 days.</p>
          ) : (
            <div className="space-y-2">
              {alerts.map((a) => (
                <div
                  key={a.id}
                  className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/50 px-4 py-2.5 text-xs"
                >
                  <div>
                    <span className="font-medium text-white">{a.title}</span>
                    <span className="ml-2 text-slate-400">({a.category})</span>
                  </div>
                  {a.status === "OPEN" ? (
                    <button
                      onClick={() => handleDismissAlert(a.id)}
                      className="rounded border border-slate-700 px-2.5 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
                    >
                      Dismiss
                    </button>
                  ) : (
                    <span className="text-[11px] text-slate-500">Dismissed</span>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {subTab === "nominee" && nomineeAudit && (
        <div className="space-y-5">
          <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">
            {nomineeAudit.disclaimer}
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Assets Checked</div>
              <div className="mt-1 text-xl font-bold text-white">{nomineeAudit.summary.checked_assets}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">With Nominee</div>
              <div className="mt-1 text-xl font-bold text-emerald-400">{nomineeAudit.summary.with_nominee}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Missing Nominee</div>
              <div className="mt-1 text-xl font-bold text-amber-300">{nomineeAudit.summary.missing_nominee}</div>
            </div>
          </div>
          {nomineeAudit.missing_items.length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
              <h3 className="mb-3 text-sm font-semibold text-white">Assets Missing Nominee Details</h3>
              <ul className="space-y-1.5 text-xs text-slate-300">
                {nomineeAudit.missing_items.map((m) => (
                  <li key={m.id}>
                    • <strong className="text-white">{m.name}</strong> ({m.sub_type})
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {subTab === "reports" && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <h3 className="text-sm font-semibold text-white">Custom Wealth Report Builder</h3>
          <div className="flex flex-wrap gap-3 text-xs">
            {[
              { id: "balance_sheet", label: "Balance Sheet & Net Worth" },
              { id: "attribution", label: "Performance Attribution" },
              { id: "dividends", label: "Dividends" },
              { id: "goals", label: "Financial Goals" },
              { id: "nominee_audit", label: "Nominee Audit" },
              { id: "data_quality", label: "Data-Quality Issues" },
            ].map((s) => (
              <label key={s.id} className="inline-flex items-center gap-1.5 text-slate-300">
                <input
                  type="checkbox"
                  checked={reportSections.includes(s.id)}
                  onChange={(e) =>
                    setReportSections((prev) =>
                      e.target.checked ? [...prev, s.id] : prev.filter((x) => x !== s.id)
                    )
                  }
                />
                <span>{s.label}</span>
              </label>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={handleGenerateReport}
              className="rounded-lg bg-sky-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-sky-500"
            >
              Generate Report
            </button>
            <button
              onClick={handleDownloadExcelReport}
              className="rounded-lg border border-emerald-700/60 bg-emerald-950/30 px-3.5 py-1.5 text-xs font-medium text-emerald-300 hover:bg-emerald-900/40"
            >
              Download Excel (.xlsx)
            </button>
            {generatedReport && (
              <button
                onClick={handleDownloadJsonReport}
                className="rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
              >
                Download JSON Report
              </button>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2 border-t border-slate-800 pt-3">
            <input
              type="text"
              placeholder="Save config name..."
              value={reportName}
              onChange={(e) => setReportName(e.target.value)}
              className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
            />
            <button
              onClick={handleSaveReportConfig}
              disabled={!reportName.trim()}
              className="rounded border border-slate-700 px-3 py-1 text-xs text-slate-200 hover:bg-slate-800 disabled:opacity-50"
            >
              Save Config
            </button>
            {savedConfigs.length > 0 && (
              <select
                defaultValue=""
                onChange={(e) => {
                  const found = savedConfigs.find((c) => String(c.id) === e.target.value);
                  if (found && Array.isArray(found.sections_json)) {
                    setReportSections(found.sections_json);
                  }
                }}
                className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
              >
                <option value="" disabled>
                  Load saved config...
                </option>
                {savedConfigs.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            )}
          </div>
          {generatedReport && (
            <pre className="max-h-96 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-4 text-[11px] text-slate-300">
              {JSON.stringify(generatedReport, null, 2)}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}
