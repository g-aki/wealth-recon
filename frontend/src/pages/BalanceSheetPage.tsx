import { useEffect, useState } from "react";
import { Briefcase, Coins, Eye, EyeOff, Pencil, Plus, Shield, Trash2, Wallet } from "lucide-react";
import { fmtINR } from "../types";

interface RegistryItem {
  sub_type: string;
  category: string;
  kind: string;
  label: string;
}

interface BalanceSheetItem {
  id: number;
  category: string;
  sub_type: string;
  name: string;
  institution?: string;
  account_or_policy_no?: string | null;
  has_account_or_policy_no?: boolean;
  currency: string;
  principal_or_cost: number;
  current_value: number;
  outstanding_balance: number;
  interest_rate?: number;
  maturity_date?: string;
  coverage_amount?: number;
  nominee_name?: string;
}

interface BalanceSheetTotals {
  market_and_epf_assets_inr: number;
  balance_sheet_assets_inr: number;
  gross_assets_inr: number;
  total_liabilities_inr: number;
  net_worth_inr: number;
  insurance_coverage_inr: number;
}

interface DividendData {
  summary: {
    india_gross_inr: number;
    us_gross_usd: number;
    us_withholding_tax_usd: number;
    us_net_usd: number;
    total_net_inr: number;
    events_count: number;
  };
  by_financial_year: { financial_year: string; gross_inr: number; tax_withheld_inr: number; net_inr: number }[];
  by_instrument: {
    instrument_name: string;
    market: string;
    currency: string;
    gross_native: number;
    tax_withheld_native: number;
    net_native: number;
    net_inr: number;
    events_count: number;
  }[];
}

interface StockCompData {
  summary: {
    rsu_lots_count: number;
    espp_lots_count: number;
    rsu_market_value_usd: number;
    espp_market_value_usd: number;
    total_comp_cost_basis_usd: number;
    total_comp_market_value_usd: number;
    total_comp_unrealized_gain_usd: number;
  };
  by_financial_year: { financial_year: string; rsu_cost_usd: number; espp_cost_usd: number; market_value_usd: number }[];
  by_symbol: { symbol: string; quantity: number; cost_basis_usd: number; market_value_usd: number; gain_loss_usd: number }[];
}

export default function BalanceSheetPage({ userId }: { userId: number }) {
  const [subTab, setSubTab] = useState<"balance_sheet" | "dividends" | "stock_comp">("balance_sheet");
  const [registry, setRegistry] = useState<RegistryItem[]>([]);
  const [totals, setTotals] = useState<BalanceSheetTotals | null>(null);
  const [items, setItems] = useState<BalanceSheetItem[]>([]);
  const [dividends, setDividends] = useState<DividendData | null>(null);
  const [stockComp, setStockComp] = useState<StockCompData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Add item form
  const [editingId, setEditingId] = useState<number | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [subType, setSubType] = useState("BANK_FD");
  const [name, setName] = useState("");
  const [institution, setInstitution] = useState("");
  const [currentValue, setCurrentValue] = useState("");
  const [outstandingBalance, setOutstandingBalance] = useState("");
  const [coverageAmount, setCoverageAmount] = useState("");
  const [interestRate, setInterestRate] = useState("");
  const [maturityDate, setMaturityDate] = useState("");
  const [nomineeName, setNomineeName] = useState("");
  const [accountOrPolicyNo, setAccountOrPolicyNo] = useState("");
  const [revealedAccounts, setRevealedAccounts] = useState<Record<number, string>>({});

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [regRes, bsRes, divRes, scRes] = await Promise.all([
        fetch("/api/balance-sheet/registry"),
        fetch(`/api/balance-sheet/summary?user_id=${userId}`),
        fetch(`/api/analytics/dividends?user_id=${userId}`),
        fetch(`/api/analytics/stock-comp?user_id=${userId}`),
      ]);
      if (!regRes.ok || !bsRes.ok || !divRes.ok || !scRes.ok) {
        throw new Error("Failed to load balance sheet & income analytics");
      }
      const [regData, bsData, divData, scData] = await Promise.all([
        regRes.json(),
        bsRes.json(),
        divRes.json(),
        scRes.json(),
      ]);
      setRegistry(regData.items ?? []);
      setTotals(bsData.totals ?? null);
      setItems(bsData.items ?? []);
      setRevealedAccounts({});
      setDividends(divData);
      setStockComp(scData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [userId]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    const body: Record<string, unknown> = {
      sub_type: subType,
      name: name.trim(),
      institution: institution.trim() || null,
      current_value: Number(currentValue) || 0,
      principal_or_cost: Number(currentValue) || 0,
      outstanding_balance: Number(outstandingBalance) || 0,
      coverage_amount: coverageAmount ? Number(coverageAmount) : null,
      interest_rate: interestRate ? Number(interestRate) : null,
      maturity_date: maturityDate || null,
      nominee_name: nomineeName.trim() || null,
    };
    // Only send account_or_policy_no when creating or when explicitly typed during edit
    if (!editingId) {
      body.account_or_policy_no = accountOrPolicyNo.trim() || null;
    } else if (accountOrPolicyNo.trim()) {
      body.account_or_policy_no = accountOrPolicyNo.trim();
    }
    const res = editingId
      ? await fetch(`/api/balance-sheet/items/${editingId}?user_id=${userId}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        })
      : await fetch(`/api/balance-sheet/items?user_id=${userId}`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
    if (res.ok) {
      setEditingId(null);
      setName("");
      setInstitution("");
      setAccountOrPolicyNo("");
      setCurrentValue("");
      setOutstandingBalance("");
      setCoverageAmount("");
      setInterestRate("");
      setMaturityDate("");
      setNomineeName("");
      setShowForm(false);
      await loadAll();
    }
  };

  const handleToggleReveal = async (itemId: number) => {
    if (itemId in revealedAccounts) {
      setRevealedAccounts((prev) => {
        const next = { ...prev };
        delete next[itemId];
        return next;
      });
      return;
    }
    const res = await fetch(`/api/balance-sheet/items/${itemId}/reveal?user_id=${userId}`, {
      method: "POST",
    });
    if (res.ok) {
      const data = await res.json();
      if (data.account_or_policy_no) {
        setRevealedAccounts((prev) => ({ ...prev, [itemId]: data.account_or_policy_no }));
      }
    }
  };

  const handleStartEdit = (it: BalanceSheetItem) => {
    setEditingId(it.id);
    setSubType(it.sub_type);
    setName(it.name);
    setInstitution(it.institution || "");
    setAccountOrPolicyNo("");
    setCurrentValue(String(it.current_value ?? 0));
    setOutstandingBalance(String(it.outstanding_balance ?? 0));
    setCoverageAmount(it.coverage_amount ? String(it.coverage_amount) : "");
    setInterestRate(it.interest_rate ? String(it.interest_rate) : "");
    setMaturityDate(it.maturity_date || "");
    setNomineeName(it.nominee_name || "");
    setShowForm(true);
  };

  const handleDelete = async (itemId: number) => {
    const res = await fetch(`/api/balance-sheet/items/${itemId}?user_id=${userId}`, { method: "DELETE" });
    if (res.ok) {
      await loadAll();
    }
  };

  if (loading) {
    return <div className="p-6 text-sm text-slate-400">Loading balance sheet & income analytics...</div>;
  }

  if (error) {
    return <div className="p-6 text-sm text-rose-400">{error}</div>;
  }

  return (
    <div className="space-y-6">
      {/* Sub-navigation */}
      <div className="flex flex-wrap items-center gap-2">
        {[
          { id: "balance_sheet", label: "Net Worth & Balance Sheet", icon: Wallet },
          { id: "dividends", label: "Dividends (India + US)", icon: Coins },
          { id: "stock_comp", label: "RSU & ESPP Compensation", icon: Briefcase },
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

      {subTab === "balance_sheet" && totals && (
        <div className="space-y-6">
          {/* Net Worth KPIs */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Gross Assets</div>
              <div className="mt-1 text-xl font-bold text-white">{fmtINR(totals.gross_assets_inr)}</div>
              <div className="mt-1 text-[11px] text-slate-400">
                Market+EPF: {fmtINR(totals.market_and_epf_assets_inr)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Outstanding Liabilities</div>
              <div className="mt-1 text-xl font-bold text-rose-400">{fmtINR(totals.total_liabilities_inr)}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">True Net Worth</div>
              <div className="mt-1 text-xl font-bold text-emerald-400">{fmtINR(totals.net_worth_inr)}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="flex items-center gap-1.5 text-xs uppercase text-slate-400">
                <Shield className="h-3.5 w-3.5 text-sky-400" />
                <span>Insurance Coverage</span>
              </div>
              <div className="mt-1 text-xl font-bold text-sky-400">{fmtINR(totals.insurance_coverage_inr)}</div>
              <div className="mt-1 text-[11px] text-slate-400">Protection only (excluded from net worth)</div>
            </div>
          </div>

          {/* Items Table + Add Form */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">
                Fixed Income, PPF/NPS, Loans, Insurance, Real Estate & Gold ({items.length})
              </h3>
              <button
                onClick={() => setShowForm((v) => !v)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-500"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>Add Item</span>
              </button>
            </div>

            {showForm && (
              <form onSubmit={handleSave} className="mb-5 grid grid-cols-1 gap-3 rounded-lg border border-slate-800 bg-slate-950/60 p-4 sm:grid-cols-4">
                <select
                  value={subType}
                  onChange={(e) => setSubType(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                >
                  {registry.map((r) => (
                    <option key={r.sub_type} value={r.sub_type}>
                      {r.label} ({r.category})
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  required
                  placeholder="Name (e.g. HDFC FD / Home Loan)"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                />
                <input
                  type="text"
                  placeholder="Institution / Insurer"
                  value={institution}
                  onChange={(e) => setInstitution(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                />
                <input
                  type="number"
                  step="0.01"
                  placeholder="Current / Surrender Value (INR)"
                  value={currentValue}
                  onChange={(e) => setCurrentValue(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                />
                <input
                  type="number"
                  step="0.01"
                  placeholder="Outstanding Loan Balance (if liability)"
                  value={outstandingBalance}
                  onChange={(e) => setOutstandingBalance(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                />
                <input
                  type="number"
                  step="0.01"
                  placeholder="Coverage Amount (if insurance)"
                  value={coverageAmount}
                  onChange={(e) => setCoverageAmount(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                />
                <input
                  type="number"
                  step="0.01"
                  placeholder="Interest Rate %"
                  value={interestRate}
                  onChange={(e) => setInterestRate(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                />
                <input
                  type="date"
                  placeholder="Maturity / Expiry Date"
                  value={maturityDate}
                  onChange={(e) => setMaturityDate(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                />
                <input
                  type="text"
                  placeholder="Nominee (optional)"
                  value={nomineeName}
                  onChange={(e) => setNomineeName(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                />
                <input
                  type="text"
                  placeholder={editingId ? "New Account / Policy No. (leave blank to keep)" : "Account / Policy No. (optional)"}
                  value={accountOrPolicyNo}
                  onChange={(e) => setAccountOrPolicyNo(e.target.value)}
                  className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                />
                <div className="flex justify-end gap-2 sm:col-span-3">
                  <button
                    type="button"
                    onClick={() => {
                      setShowForm(false);
                      setEditingId(null);
                    }}
                    className="rounded border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
                  >
                    Cancel
                  </button>
                  <button type="submit" className="rounded bg-sky-600 px-3 py-1.5 text-xs font-medium text-white">
                    {editingId ? "Update Item" : "Save Item"}
                  </button>
                </div>
              </form>
            )}

            {items.length === 0 ? (
              <p className="text-xs text-slate-400">
                No manual balance sheet items added yet. Add FDs, PPF/NPS, Loans, Insurance, Real Estate, or Gold above.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Category</th>
                      <th className="py-2 pr-3">Name</th>
                      <th className="py-2 pr-3">Institution</th>
                      <th className="py-2 pr-3 text-right">Value / Coverage</th>
                      <th className="py-2 pr-3 text-right">Outstanding</th>
                      <th className="py-2 pr-3">Maturity</th>
                      <th className="py-2 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {items.map((it) => (
                      <tr key={it.id}>
                        <td className="py-2 pr-3 text-sky-300">{it.sub_type}</td>
                        <td className="py-2 pr-3 font-medium text-white">{it.name}</td>
                        <td className="py-2 pr-3 text-slate-300">
                          <div>{it.institution || "—"}</div>
                          {it.account_or_policy_no && (
                            <div className="mt-0.5 inline-flex items-center gap-1 font-mono text-[10px] text-slate-400">
                              <span>{revealedAccounts[it.id] ?? it.account_or_policy_no}</span>
                              {it.has_account_or_policy_no && (
                                <button
                                  type="button"
                                  onClick={() => handleToggleReveal(it.id)}
                                  className="rounded p-0.5 text-slate-400 hover:bg-slate-800 hover:text-sky-400"
                                  title={revealedAccounts[it.id] ? "Hide account/policy number" : "Reveal account/policy number"}
                                  aria-label={revealedAccounts[it.id] ? "Hide account or policy number" : "Reveal account or policy number"}
                                >
                                  {revealedAccounts[it.id] ? (
                                    <EyeOff className="h-3 w-3" />
                                  ) : (
                                    <Eye className="h-3 w-3" />
                                  )}
                                </button>
                              )}
                            </div>
                          )}
                        </td>
                        <td className="py-2 pr-3 text-right text-slate-200">
                          {it.category === "INSURANCE" && it.coverage_amount
                            ? `Cov: ${fmtINR(Number(it.coverage_amount))}`
                            : fmtINR(Number(it.current_value))}
                        </td>
                        <td className="py-2 pr-3 text-right text-rose-300">
                          {Number(it.outstanding_balance) > 0 ? fmtINR(Number(it.outstanding_balance)) : "—"}
                        </td>
                        <td className="py-2 pr-3 text-slate-400">{it.maturity_date || "—"}</td>
                        <td className="py-2 text-right">
                          <div className="inline-flex items-center gap-1">
                            <button
                              onClick={() => handleStartEdit(it)}
                              className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-sky-400"
                              title="Edit item"
                            >
                              <Pencil className="h-3.5 w-3.5" />
                            </button>
                            <button
                              onClick={() => handleDelete(it.id)}
                              className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-rose-400"
                              title="Delete item"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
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

      {subTab === "dividends" && dividends && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Total Net Dividends (INR)</div>
              <div className="mt-1 text-xl font-bold text-emerald-400">{fmtINR(dividends.summary.total_net_inr)}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">US Gross / Withholding Tax</div>
              <div className="mt-1 text-lg font-semibold text-white">
                ${dividends.summary.us_gross_usd.toFixed(2)} / -${dividends.summary.us_withholding_tax_usd.toFixed(2)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">India Gross Dividends</div>
              <div className="mt-1 text-lg font-semibold text-white">{fmtINR(dividends.summary.india_gross_inr)}</div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <h3 className="mb-3 text-sm font-semibold text-white">Dividends by Financial Year</h3>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Financial Year</th>
                  <th className="py-2 pr-3 text-right">Gross (INR)</th>
                  <th className="py-2 pr-3 text-right">Withholding Tax (INR)</th>
                  <th className="py-2 text-right">Net (INR)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {dividends.by_financial_year.map((fy) => (
                  <tr key={fy.financial_year}>
                    <td className="py-2 pr-3 font-medium text-white">{fy.financial_year}</td>
                    <td className="py-2 pr-3 text-right text-slate-300">{fmtINR(fy.gross_inr)}</td>
                    <td className="py-2 pr-3 text-right text-rose-300">{fmtINR(fy.tax_withheld_inr)}</td>
                    <td className="py-2 text-right font-semibold text-emerald-400">{fmtINR(fy.net_inr)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subTab === "stock_comp" && stockComp && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">RSU Market Value</div>
              <div className="mt-1 text-xl font-bold text-white">${stockComp.summary.rsu_market_value_usd.toFixed(2)}</div>
              <div className="text-[11px] text-slate-400">{stockComp.summary.rsu_lots_count} lots</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">ESPP Market Value</div>
              <div className="mt-1 text-xl font-bold text-white">${stockComp.summary.espp_market_value_usd.toFixed(2)}</div>
              <div className="text-[11px] text-slate-400">{stockComp.summary.espp_lots_count} lots</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Total Cost Basis</div>
              <div className="mt-1 text-xl font-bold text-slate-200">
                ${stockComp.summary.total_comp_cost_basis_usd.toFixed(2)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs uppercase text-slate-400">Unrealized Gain</div>
              <div className="mt-1 text-xl font-bold text-emerald-400">
                ${stockComp.summary.total_comp_unrealized_gain_usd.toFixed(2)}
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <h3 className="mb-3 text-sm font-semibold text-white">Employer Stock Compensation by Symbol</h3>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Symbol</th>
                  <th className="py-2 pr-3 text-right">Quantity</th>
                  <th className="py-2 pr-3 text-right">Cost Basis (USD)</th>
                  <th className="py-2 pr-3 text-right">Market Value (USD)</th>
                  <th className="py-2 text-right">Unrealized Gain (USD)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {stockComp.by_symbol.map((s) => (
                  <tr key={s.symbol}>
                    <td className="py-2 pr-3 font-medium text-white">{s.symbol}</td>
                    <td className="py-2 pr-3 text-right text-slate-300">{s.quantity}</td>
                    <td className="py-2 pr-3 text-right text-slate-300">${s.cost_basis_usd.toFixed(2)}</td>
                    <td className="py-2 pr-3 text-right text-white">${s.market_value_usd.toFixed(2)}</td>
                    <td className="py-2 text-right text-emerald-400">${s.gain_loss_usd.toFixed(2)}</td>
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
