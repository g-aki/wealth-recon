import { useEffect, useState } from "react";
import { Layers, Moon, RefreshCw, Sun, Upload, Users } from "lucide-react";
import PageNav from "./components/PageNav";
import UserPortfolioModal from "./components/UserPortfolioModal";
import AuditPage from "./pages/AuditPage";
import EpfPage from "./pages/EpfPage";
import IndianBrokersHub from "./pages/IndianBrokersHub";
import OverviewPage from "./pages/OverviewPage";
import TransactionsPage from "./pages/TransactionsPage";
import UsStocksPage from "./pages/UsStocksPage";
import {
  AssetAllocation,
  BrokerTabId,
  CashflowReconciliation,
  CdslCasReconciliation,
  ComparisonData,
  EpfSummaryData,
  FundLedgerRow,
  GrowwStocksAudit,
  Holding,
  HoldingHorizonAnalysis,
  KPIs,
  LinkedMFItem,
  LinkedMFSummary,
  PageId,
  PaytmMfAudit,
  PaytmReconciliation,
  SourceFile,
  TimelineCoverage,
  Transaction,
  UsPortfolioData,
  UserProfile,
  XirrAnalysis,
} from "./types";

export default function App() {
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [activeUserId, setActiveUserId] = useState<number>(() => {
    const saved = localStorage.getItem("wealth_recon_user_id");
    return saved ? Number(saved) || 1 : 1;
  });
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    const saved = localStorage.getItem("wealth_recon_theme");
    return saved === "light" ? "light" : "dark";
  });

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("wealth_recon_theme", theme);
  }, [theme]);

  const [userModalOpen, setUserModalOpen] = useState(false);
  const [userModalTab, setUserModalTab] = useState<"upload" | "users">("upload");
  const [activeBroker, setActiveBroker] = useState<BrokerTabId>("all");

  const [activePage, setActivePage] = useState<PageId>("all");
  const [kpis, setKpis] = useState<KPIs | null>(null);
  const [allocation, setAllocation] = useState<AssetAllocation[]>([]);
  const [sourceFiles, setSourceFiles] = useState<SourceFile[]>([]);
  const [holdings, setHoldings] = useState<Holding[]>([]);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [comparison, setComparison] = useState<ComparisonData | null>(null);
  const [fundLedger, setFundLedger] = useState<FundLedgerRow[]>([]);
  const [linkedMF, setLinkedMF] = useState<LinkedMFItem[]>([]);
  const [linkedMFSummary, setLinkedMFSummary] = useState<LinkedMFSummary | null>(null);
  const [timeline, setTimeline] = useState<TimelineCoverage | null>(null);
  const [paytmRecon, setPaytmRecon] = useState<PaytmReconciliation | null>(null);
  const [growwStocksAudit, setGrowwStocksAudit] = useState<GrowwStocksAudit | null>(null);
  const [paytmMfAudit, setPaytmMfAudit] = useState<PaytmMfAudit | null>(null);
  const [horizon, setHorizon] = useState<HoldingHorizonAnalysis | null>(null);
  const [usPortfolio, setUsPortfolio] = useState<UsPortfolioData | null>(null);
  const [xirr, setXirr] = useState<XirrAnalysis | null>(null);
  const [cashflowRecon, setCashflowRecon] = useState<CashflowReconciliation | null>(null);
  const [cdslCasRecon, setCdslCasRecon] = useState<CdslCasReconciliation | null>(null);
  const [epfSummary, setEpfSummary] = useState<EpfSummaryData | null>(null);

  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [syncMenuOpen, setSyncMenuOpen] = useState(false);
  const [syncPlatform, setSyncPlatform] = useState("All");
  const [syncAssetType, setSyncAssetType] = useState("All");
  const [syncMessage, setSyncMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const fetchUsers = async () => {
    try {
      const res = await fetch("/api/users");
      if (res.ok) {
        const data = await res.json();
        const list: UserProfile[] = data.users ?? [];
        setUsers(list);
        if (list.length > 0 && !list.some((u) => u.id === activeUserId)) {
          setActiveUserId(list[0].id);
        }
      }
    } catch {
      // ignore transient user fetch error
    }
  };

  const fetchAll = async (uid: number = activeUserId) => {
    setLoading(true);
    setError(null);
    try {
      const q = `user_id=${uid}`;
      const [sumRes, holdRes, txRes, cmpRes, ledRes, lnkRes, tlRes, prRes, gsaRes, pmfRes, horRes, usRes, xirrRes, cfRes, casRes, epfRes] = await Promise.all([
        fetch(`/api/dashboard/summary?${q}`),
        fetch(`/api/holdings?source_system=All&${q}`),
        fetch(`/api/transactions?source_system=All&${q}`),
        fetch(`/api/compare/mf?${q}`),
        fetch(`/api/fund-ledger?${q}`),
        fetch(`/api/transactions/linked-mf?${q}`),
        fetch(`/api/audit/timeline-coverage?${q}`),
        fetch(`/api/audit/paytm-reconciliation?${q}`),
        fetch(`/api/audit/groww-stocks?${q}`),
        fetch(`/api/audit/paytm-mf?${q}`),
        fetch(`/api/analytics/holding-horizon?${q}`),
        fetch(`/api/us/portfolio?${q}`),
        fetch(`/api/analytics/xirr?${q}`),
        fetch(`/api/audit/cashflow-reconciliation?${q}`),
        fetch(`/api/audit/cdsl-cas?${q}`),
        fetch(`/api/epf/summary?${q}`),
      ]);
      if (!sumRes.ok || !holdRes.ok || !txRes.ok || !cmpRes.ok || !ledRes.ok || !lnkRes.ok || !tlRes.ok || !prRes.ok || !gsaRes.ok || !pmfRes.ok || !horRes.ok || !usRes.ok || !xirrRes.ok || !cfRes.ok || !casRes.ok || !epfRes.ok) {
        throw new Error("Failed to load portfolio data from API");
      }
      const sumData = await sumRes.json();
      const holdData = await holdRes.json();
      const txData = await txRes.json();
      const cmpData = await cmpRes.json();
      const ledData = await ledRes.json();
      const lnkData = await lnkRes.json();
      const tlData = await tlRes.json();
      const prData = await prRes.json();
      const gsaData = await gsaRes.json();
      const pmfData = await pmfRes.json();
      const horData = await horRes.json();
      const usData = await usRes.json();
      const xirrData = await xirrRes.json();
      const cfData = await cfRes.json();
      const casData = await casRes.json();
      const epfData = await epfRes.json();

      setKpis(sumData.kpis);
      setAllocation(sumData.asset_allocation);
      setSourceFiles(sumData.source_files);
      setHoldings(holdData.items);
      setTransactions(txData.items);
      setComparison(cmpData);
      setFundLedger(ledData.items);
      setLinkedMF(lnkData.items);
      setLinkedMFSummary(lnkData.summary);
      setTimeline(tlData);
      setPaytmRecon(prData);
      setGrowwStocksAudit(gsaData);
      setPaytmMfAudit(pmfData);
      setHorizon(horData);
      setUsPortfolio(usData);
      setXirr(xirrData);
      setCashflowRecon(cfData);
      setCdslCasRecon(casData);
      setEpfSummary(epfData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchUsers();
  }, []);

  useEffect(() => {
    localStorage.setItem("wealth_recon_user_id", String(activeUserId));
    fetchAll(activeUserId);
  }, [activeUserId]);

  const handleSync = async () => {
    setSyncing(true);
    setSyncMenuOpen(false);
    setSyncMessage(null);
    try {
      const params = new URLSearchParams({
        user_id: String(activeUserId),
        platform: syncPlatform,
        asset_type: syncAssetType,
        force: "true",
      });
      const res = await fetch(`/api/ingest/sync?${params.toString()}`, { method: "POST" });
      if (res.ok) {
        const data = await res.json();
        setSyncMessage(
          `Re-synced ${data.imported_files} file(s) (Platform: ${syncPlatform}, Asset: ${syncAssetType}).`
        );
      }
      await fetchUsers();
      await fetchAll(activeUserId);
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-900/70 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-sky-500/15 text-sky-400 ring-1 ring-sky-500/30">
              <Layers className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-semibold tracking-tight text-white">Wealth Recon</h1>
              </div>
              <p className="text-xs text-slate-400">
                Groww + Paytm Money + Zerodha + CAMS Multi-Source Portfolio &amp; Audit Platform
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5">
              <Users className="h-4 w-4 text-sky-400" />
              <select
                value={activeUserId}
                onChange={(e) => setActiveUserId(Number(e.target.value))}
                className="bg-transparent text-sm font-medium text-white focus:outline-none"
                title="Active Portfolio User"
              >
                {users.length === 0 ? (
                  <option value={1}>Default Portfolio</option>
                ) : (
                  users.map((u) => (
                    <option key={u.id} value={u.id} className="bg-slate-900 text-white">
                      {u.name}
                    </option>
                  ))
                )}
              </select>
            </div>

            <button
              type="button"
              onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
              title={theme === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode"}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-2 text-sm font-medium text-slate-200 transition hover:bg-slate-700"
            >
              {theme === "dark" ? (
                <Sun className="h-4 w-4 text-amber-300" />
              ) : (
                <Moon className="h-4 w-4 text-sky-400" />
              )}
              <span className="hidden sm:inline">{theme === "dark" ? "Light" : "Dark"}</span>
            </button>

            <button
              onClick={() => {
                setUserModalTab("upload");
                setUserModalOpen(true);
              }}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-2 text-sm font-medium text-slate-200 transition hover:bg-slate-700"
            >
              <Upload className="h-4 w-4 text-sky-400" />
              Upload / Users
            </button>

            <div className="relative">
            <button
              onClick={() => setSyncMenuOpen((o) => !o)}
              disabled={syncing}
              className="inline-flex items-center gap-2 rounded-lg bg-sky-600 px-3.5 py-2 text-sm font-medium text-white transition hover:bg-sky-500 disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 ${syncing ? "animate-spin" : ""}`} />
              {syncing ? "Re-syncing..." : "Re-sync Statements"}
            </button>

            {syncMenuOpen && (
              <div className="absolute right-0 z-40 mt-2 w-72 rounded-xl border border-slate-700 bg-slate-900 p-4 shadow-2xl">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Force Re-Parse Scope
                </div>
                <div className="mt-3 space-y-3">
                  <div>
                    <label className="block text-xs text-slate-400 mb-1">Platform</label>
                    <select
                      value={syncPlatform}
                      onChange={(e) => setSyncPlatform(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                    >
                      <option value="All">All Platforms</option>
                      <option value="Groww">Groww</option>
                      <option value="Paytm Money">Paytm Money</option>
                      <option value="Zerodha">Zerodha</option>
                      <option value="US Stocks">US Stocks (CSV)</option>
                      <option value="Bank Statement">Bank Statement</option>
                      <option value="CAMS">CAMS</option>
                      <option value="CDSL_CAS">CDSL CAS (PDF)</option>
                      <option value="EPF">EPF</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1">Asset Type</label>
                    <select
                      value={syncAssetType}
                      onChange={(e) => setSyncAssetType(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
                    >
                      <option value="All">All Asset Types</option>
                      <option value="Mutual Fund">Mutual Funds</option>
                      <option value="Stocks">Stocks / ETF / Bond</option>
                      <option value="Fund Ledger">Fund Ledger</option>
                    </select>
                  </div>
                  <button
                    onClick={handleSync}
                    disabled={syncing}
                    className="w-full rounded-lg bg-sky-600 py-2 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-50"
                  >
                    Run Re-sync
                  </button>
                </div>
              </div>
            )}
          </div>
          </div>
        </div>
      </header>

      <PageNav
        activePage={activePage}
        onSelect={setActivePage}
        missingGapsCount={timeline?.paytm_eq_tradebook.missing_gaps.length ?? 0}
      />

      <main className="mx-auto max-w-7xl px-6 py-6">
        {syncMessage && (
          <div className="mb-4 flex items-center justify-between rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-300">
            <span>{syncMessage}</span>
            <button onClick={() => setSyncMessage(null)} className="text-emerald-400 hover:text-white">
              Dismiss
            </button>
          </div>
        )}
        {error && (
          <div className="mb-6 rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-300">
            {error}
          </div>
        )}

        {activePage === "all" && (
          <OverviewPage
            kpis={kpis}
            allocation={allocation}
            holdings={holdings}
            sourceFiles={sourceFiles}
            timeline={timeline}
            horizon={horizon}
            xirr={xirr}
            usPortfolio={usPortfolio}
            epfSummary={epfSummary}
            onNavigate={(page, broker) => {
              setActivePage(page);
              if (broker) setActiveBroker(broker);
            }}
            loading={loading}
          />
        )}

        {activePage === "brokers" && (
          <IndianBrokersHub
            activeBroker={activeBroker}
            onSelectBroker={setActiveBroker}
            holdings={holdings}
            transactions={transactions}
            fundLedger={fundLedger}
            growwCashBalance={kpis?.groww_cash_balance ?? 0}
            paytmCashBalance={kpis?.paytm_cash_balance ?? 0}
            comparison={comparison}
            growwStocksAudit={growwStocksAudit}
            paytmMfAudit={paytmMfAudit}
            paytmRecon={paytmRecon}
            horizon={horizon}
          />
        )}

        {activePage === "epf" && (
          <EpfPage data={epfSummary} userId={activeUserId} onOpenUpload={() => setUserModalOpen(true)} />
        )}

        {activePage === "us_stocks" && <UsStocksPage data={usPortfolio} xirr={xirr} />}

        {activePage === "audit" && (
          <AuditPage
            comparison={comparison}
            paytmRecon={paytmRecon}
            timeline={timeline}
            sourceFiles={sourceFiles}
            xirr={xirr}
            cashflowRecon={cashflowRecon}
            cdslCasRecon={cdslCasRecon}
            paytmMfAudit={paytmMfAudit}
            growwStocksAudit={growwStocksAudit}
          />
        )}

        {activePage === "transactions" && (
          <TransactionsPage
            transactions={transactions}
            linkedMF={linkedMF}
            linkedMFSummary={linkedMFSummary}
          />
        )}
      </main>

      <UserPortfolioModal
        open={userModalOpen}
        initialTab={userModalTab}
        users={users}
        activeUserId={activeUserId}
        onClose={() => setUserModalOpen(false)}
        onSelectUser={(uid) => setActiveUserId(uid)}
        onUsersChanged={fetchUsers}
        onDataChanged={() => fetchAll(activeUserId)}
      />
    </div>
  );
}
