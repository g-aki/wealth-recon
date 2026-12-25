import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Plus, RefreshCw, ShieldAlert } from "lucide-react";

interface DataQualityIssue {
  id: number;
  rule_id: string;
  severity: "HIGH" | "MEDIUM" | "LOW";
  category: string;
  title: string;
  description: string;
  affected_entity?: string;
  suggested_resolution?: string;
  status: "OPEN" | "ACKNOWLEDGED" | "RESOLVED";
  resolution_notes?: string;
}

interface CorporateAction {
  id: number;
  symbol?: string;
  isin?: string;
  instrument_name: string;
  action_type: string;
  ex_date: string;
  ratio_numerator: number;
  ratio_denominator: number;
  status: string;
  notes?: string;
}

interface AdjustedPosition {
  instrument_key: string;
  instrument_name: string;
  raw_net_qty: number;
  adjusted_net_qty: number;
  reported_qty: number;
  variance: number;
  reconciliation_status: "MATCHED" | "VARIANCE";
}

interface DataIntegritySectionProps {
  userId: number;
  search: string;
}

export default function DataIntegritySection({ userId, search }: DataIntegritySectionProps) {
  const [issues, setIssues] = useState<DataQualityIssue[]>([]);
  const [actions, setActions] = useState<CorporateAction[]>([]);
  const [positions, setPositions] = useState<AdjustedPosition[]>([]);
  const [scanning, setScanning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // New corporate action form
  const [showForm, setShowForm] = useState(false);
  const [instrumentName, setInstrumentName] = useState("");
  const [symbol, setSymbol] = useState("");
  const [actionType, setActionType] = useState("SPLIT");
  const [exDate, setExDate] = useState("");
  const [ratioNum, setRatioNum] = useState("1");
  const [ratioDen, setRatioDen] = useState("1");

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [dqRes, caRes, recRes] = await Promise.all([
        fetch(`/api/data-quality/issues?user_id=${userId}`),
        fetch(`/api/corporate-actions?user_id=${userId}`),
        fetch(`/api/corporate-actions/reconciliation?user_id=${userId}`),
      ]);
      if (!dqRes.ok || !caRes.ok || !recRes.ok) {
        throw new Error("Failed to load data integrity records");
      }
      const [dqData, caData, recData] = await Promise.all([dqRes.json(), caRes.json(), recRes.json()]);
      setIssues(dqData.items ?? []);
      setActions(caData.items ?? []);
      setPositions(recData.adjusted_positions ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [userId]);

  const handleScan = async () => {
    setScanning(true);
    try {
      const res = await fetch(`/api/data-quality/scan?user_id=${userId}`, { method: "POST" });
      if (res.ok) {
        const data = await res.json();
        setIssues(data.items ?? []);
      }
    } finally {
      setScanning(false);
    }
  };

  const handleIssueStatus = async (issueId: number, status: "OPEN" | "ACKNOWLEDGED" | "RESOLVED") => {
    const res = await fetch(`/api/data-quality/issues/${issueId}?user_id=${userId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    });
    if (res.ok) {
      await loadAll();
    }
  };

  const handleActionStatus = async (actionId: number, status: "APPROVED" | "REJECTED") => {
    const res = await fetch(`/api/corporate-actions/${actionId}?user_id=${userId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    });
    if (res.ok) {
      await loadAll();
    }
  };

  const handleCreateAction = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!instrumentName.trim() || !exDate) return;
    const res = await fetch(`/api/corporate-actions?user_id=${userId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        instrument_name: instrumentName.trim(),
        symbol: symbol.trim() || null,
        action_type: actionType,
        ex_date: exDate,
        ratio_numerator: Number(ratioNum) || 1,
        ratio_denominator: Number(ratioDen) || 1,
      }),
    });
    if (res.ok) {
      setInstrumentName("");
      setSymbol("");
      setExDate("");
      setRatioNum("1");
      setRatioDen("1");
      setShowForm(false);
      await loadAll();
    }
  };

  const q = search.trim().toLowerCase();
  const filteredIssues = issues.filter(
    (i) => !q || `${i.title} ${i.description} ${i.category} ${i.rule_id}`.toLowerCase().includes(q)
  );
  const filteredActions = actions.filter(
    (a) => !q || `${a.instrument_name} ${a.symbol ?? ""} ${a.action_type}`.toLowerCase().includes(q)
  );

  if (loading) {
    return <div className="p-6 text-sm text-slate-400">Loading data quality & corporate actions...</div>;
  }

  if (error) {
    return <div className="p-6 text-sm text-rose-400">{error}</div>;
  }

  return (
    <div className="space-y-6 p-5">
      {/* Data-Quality Scanner & Issue Triage */}
      <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-4">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-amber-400" />
            <h3 className="text-sm font-semibold text-white">Data-Quality & Anomaly Detection</h3>
            <span className="rounded-full bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
              {filteredIssues.filter((i) => i.status === "OPEN").length} Open
            </span>
          </div>
          <button
            onClick={handleScan}
            disabled={scanning}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-500 disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${scanning ? "animate-spin" : ""}`} />
            <span>{scanning ? "Scanning..." : "Run Data-Quality Scan"}</span>
          </button>
        </div>

        {filteredIssues.length === 0 ? (
          <div className="flex items-center gap-2 rounded-lg border border-emerald-500/20 bg-emerald-500/5 px-4 py-3 text-xs text-emerald-300">
            <CheckCircle2 className="h-4 w-4" />
            <span>No data-quality anomalies recorded. Click "Run Data-Quality Scan" to evaluate current records.</span>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Severity</th>
                  <th className="py-2 pr-3">Category</th>
                  <th className="py-2 pr-3">Issue</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {filteredIssues.map((iss) => (
                  <tr key={iss.id}>
                    <td className="py-2.5 pr-3">
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                          iss.severity === "HIGH"
                            ? "bg-rose-500/20 text-rose-300"
                            : iss.severity === "MEDIUM"
                            ? "bg-amber-500/20 text-amber-300"
                            : "bg-slate-700 text-slate-300"
                        }`}
                      >
                        {iss.severity}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3 text-slate-300">{iss.category}</td>
                    <td className="py-2.5 pr-3">
                      <div className="font-medium text-white">{iss.title}</div>
                      <div className="text-[11px] text-slate-400">{iss.description}</div>
                    </td>
                    <td className="py-2.5 pr-3 text-slate-300">{iss.status}</td>
                    <td className="py-2.5 text-right">
                      <div className="inline-flex gap-1.5">
                        {iss.status !== "ACKNOWLEDGED" && (
                          <button
                            onClick={() => handleIssueStatus(iss.id, "ACKNOWLEDGED")}
                            className="rounded border border-slate-700 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
                          >
                            Acknowledge
                          </button>
                        )}
                        {iss.status !== "RESOLVED" && (
                          <button
                            onClick={() => handleIssueStatus(iss.id, "RESOLVED")}
                            className="rounded border border-emerald-700/60 px-2 py-1 text-[11px] text-emerald-300 hover:bg-emerald-950/40"
                          >
                            Resolve
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Corporate Actions Master & Reconciliation */}
      <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-4">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-sky-400" />
            <h3 className="text-sm font-semibold text-white">Corporate Actions & Quantity Reconciliation</h3>
          </div>
          <button
            onClick={() => setShowForm((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Add Corporate Action</span>
          </button>
        </div>

        {showForm && (
          <form onSubmit={handleCreateAction} className="mb-4 grid grid-cols-1 gap-3 rounded-lg border border-slate-800 bg-slate-900/60 p-3 sm:grid-cols-6">
            <input
              type="text"
              required
              placeholder="Instrument name"
              value={instrumentName}
              onChange={(e) => setInstrumentName(e.target.value)}
              className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white sm:col-span-2"
            />
            <input
              type="text"
              placeholder="Symbol (optional)"
              value={symbol}
              onChange={(e) => setSymbol(e.target.value)}
              className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
            <select
              value={actionType}
              onChange={(e) => setActionType(e.target.value)}
              className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            >
              <option value="SPLIT">SPLIT</option>
              <option value="BONUS">BONUS</option>
              <option value="RIGHTS">RIGHTS</option>
              <option value="MERGER">MERGER</option>
              <option value="DEMERGER">DEMERGER</option>
              <option value="SYMBOL_CHANGE">SYMBOL_CHANGE</option>
            </select>
            <input
              type="date"
              required
              value={exDate}
              onChange={(e) => setExDate(e.target.value)}
              className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
            <div className="flex gap-1.5">
              <input
                type="number"
                step="0.0001"
                placeholder="Num"
                value={ratioNum}
                onChange={(e) => setRatioNum(e.target.value)}
                className="w-1/2 rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-white"
              />
              <input
                type="number"
                step="0.0001"
                placeholder="Den"
                value={ratioDen}
                onChange={(e) => setRatioDen(e.target.value)}
                className="w-1/2 rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-white"
              />
            </div>
            <div className="sm:col-span-6 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowForm(false)}
                className="rounded border border-slate-700 px-3 py-1 text-xs text-slate-300"
              >
                Cancel
              </button>
              <button type="submit" className="rounded bg-sky-600 px-3 py-1 text-xs font-medium text-white">
                Save Action
              </button>
            </div>
          </form>
        )}

        {filteredActions.length === 0 ? (
          <p className="text-xs text-slate-400">No corporate actions recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Ex-Date</th>
                  <th className="py-2 pr-3">Instrument</th>
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Ratio</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Review</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {filteredActions.map((a) => (
                  <tr key={a.id}>
                    <td className="py-2 pr-3 text-slate-300">{a.ex_date}</td>
                    <td className="py-2 pr-3 text-white">{a.instrument_name}</td>
                    <td className="py-2 pr-3 text-sky-300">{a.action_type}</td>
                    <td className="py-2 pr-3 text-slate-300">
                      {a.ratio_numerator}:{a.ratio_denominator}
                    </td>
                    <td className="py-2 pr-3 text-slate-300">{a.status}</td>
                    <td className="py-2 text-right">
                      {a.status === "PENDING_APPROVAL" ? (
                        <div className="inline-flex gap-1.5">
                          <button
                            onClick={() => handleActionStatus(a.id, "APPROVED")}
                            className="rounded border border-emerald-700/60 px-2 py-0.5 text-[11px] text-emerald-300 hover:bg-emerald-950/40"
                          >
                            Approve
                          </button>
                          <button
                            onClick={() => handleActionStatus(a.id, "REJECTED")}
                            className="rounded border border-rose-700/60 px-2 py-0.5 text-[11px] text-rose-300 hover:bg-rose-950/40"
                          >
                            Reject
                          </button>
                        </div>
                      ) : (
                        <span className="text-[11px] text-slate-500">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {positions.length > 0 && (
          <div className="mt-4 overflow-x-auto border-t border-slate-800 pt-3">
            <h4 className="mb-2 text-xs font-semibold text-slate-300">Adjusted Quantity Reconciliation</h4>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-1.5 pr-3">Instrument</th>
                  <th className="py-1.5 pr-3 text-right">Raw Tx Qty</th>
                  <th className="py-1.5 pr-3 text-right">Adjusted Qty</th>
                  <th className="py-1.5 pr-3 text-right">Reported Qty</th>
                  <th className="py-1.5 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {positions.map((p) => (
                  <tr key={p.instrument_key}>
                    <td className="py-1.5 pr-3 text-white">{p.instrument_name}</td>
                    <td className="py-1.5 pr-3 text-right text-slate-300">{p.raw_net_qty}</td>
                    <td className="py-1.5 pr-3 text-right text-sky-300">{p.adjusted_net_qty}</td>
                    <td className="py-1.5 pr-3 text-right text-slate-300">{p.reported_qty}</td>
                    <td className="py-1.5 text-right">
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                          p.reconciliation_status === "MATCHED"
                            ? "bg-emerald-500/20 text-emerald-300"
                            : "bg-amber-500/20 text-amber-300"
                        }`}
                      >
                        {p.reconciliation_status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
