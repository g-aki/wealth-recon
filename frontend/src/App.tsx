import { lazy, Suspense, useEffect, useState } from "react";
import { Database, Layers, Moon, RefreshCw, Sun, Upload, Users } from "lucide-react";
import { apiGet, apiPost } from "./api/client";
import { isDemoModeSelected, setDemoModeSelected } from "./utils/demoMode";
import CreateFirstUserOnboarding from "./components/CreateFirstUserOnboarding";
import PageNav from "./components/PageNav";
import UserPortfolioModal from "./components/UserPortfolioModal";
import { usePortfolioData } from "./hooks/usePortfolioData";
import { useTheme } from "./hooks/useTheme";
import { BrokerTabId, PageId } from "./types";

const AuditPage = lazy(() => import("./pages/AuditPage"));
const BalanceSheetPage = lazy(() => import("./pages/BalanceSheetPage"));
const EpfPage = lazy(() => import("./pages/EpfPage"));
const ForecastingPage = lazy(() => import("./pages/ForecastingPage"));
const IndianBrokersHub = lazy(() => import("./pages/IndianBrokersHub"));
const IntelligencePage = lazy(() => import("./pages/IntelligencePage"));
const OverviewPage = lazy(() => import("./pages/OverviewPage"));
const PlanningPage = lazy(() => import("./pages/PlanningPage"));
const SalaryPage = lazy(() => import("./pages/SalaryPage"));
const TransactionsPage = lazy(() => import("./pages/TransactionsPage"));
const UsStocksPage = lazy(() => import("./pages/UsStocksPage"));
const WealthHistoryPage = lazy(() => import("./pages/WealthHistoryPage"));

export default function App() {
  const { theme, setTheme } = useTheme();
  const {
    users,
    usersLoaded,
    activeUserId,
    setActiveUserId,
    kpis,
    allocation,
    sourceFiles,
    holdings,
    transactions,
    comparison,
    fundLedger,
    linkedMF,
    linkedMFSummary,
    timeline,
    paytmRecon,
    growwStocksAudit,
    paytmMfAudit,
    horizon,
    usPortfolio,
    xirr,
    cashflowRecon,
    cdslCasRecon,
    epfSummary,
    indianCapGains,
    loading,
    error,
    usersError,
    fetchUsers,
    fetchAll,
  } = usePortfolioData();

  const [userModalOpen, setUserModalOpen] = useState(false);
  const [userModalTab, setUserModalTab] = useState<"upload" | "users">("upload");
  const [activeBroker, setActiveBroker] = useState<BrokerTabId>("all");

  const [activePage, setActivePage] = useState<PageId>("all");
  const [syncing, setSyncing] = useState(false);
  const [syncMenuOpen, setSyncMenuOpen] = useState(false);
  const [syncPlatform, setSyncPlatform] = useState("All");
  const [syncAssetType, setSyncAssetType] = useState("All");
  const [syncForce, setSyncForce] = useState(false);
  const [syncMessage, setSyncMessage] = useState<string | null>(null);
  const [demoStatus, setDemoStatus] = useState<{ enabled: boolean; active_mode: string }>({
    enabled: false,
    active_mode: "primary",
  });
  const [demoBusy, setDemoBusy] = useState(false);

  useEffect(() => {
    apiGet<{ enabled: boolean; active_mode: string }>("/api/demo/status")
      .then((status) => {
        setDemoStatus(status);
        if (!status.enabled && isDemoModeSelected()) {
          setDemoModeSelected(false);
        }
      })
      .catch(() => {
        setDemoStatus({ enabled: false, active_mode: "primary" });
      });
  }, []);

  const handleToggleDemoDb = async () => {
    const nextDemo = demoStatus.active_mode !== "demo";
    setDemoBusy(true);
    try {
      if (nextDemo) {
        // Seed/ensure demo DB has synthetic data before switching view
        await apiPost("/api/demo/reset");
      }
      setDemoModeSelected(nextDemo);
      window.location.reload();
    } catch (err) {
      setSyncMessage(err instanceof Error ? `Demo DB switch failed: ${err.message}` : "Demo DB switch failed.");
      setDemoBusy(false);
    }
  };

  const handleResetDemoDb = async () => {
    setDemoBusy(true);
    try {
      await apiPost("/api/demo/reset");
      window.location.reload();
    } catch (err) {
      setSyncMessage(err instanceof Error ? `Demo reset failed: ${err.message}` : "Demo reset failed.");
      setDemoBusy(false);
    }
  };

  const handleSync = async () => {
    if (syncForce) {
      const confirmed = window.confirm(
        `Force re-parse will delete and rebuild imported rows for Platform: ${syncPlatform}, Asset: ${syncAssetType}. Any manual review edits in this scope may be overwritten. Continue?`
      );
      if (!confirmed) return;
    }
    const useForce = syncForce;
    setSyncing(true);
    setSyncMenuOpen(false);
    setSyncForce(false);
    setSyncMessage(null);
    try {
      const params = new URLSearchParams({
        user_id: String(activeUserId),
        platform: syncPlatform,
        asset_type: syncAssetType,
        force: useForce ? "true" : "false",
      });
      const data = await apiPost<{
        imported_files: number;
        error_files?: number;
        aborted_replace?: boolean;
        results?: Array<{ filename: string; status: string; error?: string }>;
      }>(`/api/ingest/sync?${params.toString()}`);
      const errCount = data.error_files ?? 0;
      const errSummary = (data.results ?? [])
        .filter((r) => r.status === "error")
        .slice(0, 3)
        .map((r) => `${r.filename}: ${r.error ?? "parse error"}`)
        .join("; ");
      if (errCount > 0 && data.aborted_replace) {
        setSyncMessage(
          `Force re-sync aborted (${errCount} error(s): ${errSummary}). Existing data was kept unchanged.`
        );
      } else if (errCount > 0) {
        setSyncMessage(
          `${useForce ? "Force re-synced" : "Synced"} ${data.imported_files} file(s), ${errCount} failed (${errSummary}).`
        );
      } else {
        setSyncMessage(
          `${useForce ? "Force re-synced" : "Synced"} ${data.imported_files} file(s) (Platform: ${syncPlatform}, Asset: ${syncAssetType}).`
        );
      }
      await fetchUsers();
      await fetchAll(activeUserId);
    } catch (err) {
      setSyncMessage(err instanceof Error ? `Sync failed: ${err.message}` : "Sync failed due to network error.");
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {demoStatus.active_mode === "demo" && (
        <div className="demo-banner px-6 py-2 text-xs">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2">
            <span className="font-semibold">
              DEMO DATABASE ACTIVE — Showing synthetic test data (your real database is untouched)
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleResetDemoDb}
                disabled={demoBusy}
                className="demo-banner-btn-secondary rounded px-2.5 py-1 font-medium transition disabled:opacity-50"
              >
                Reset Demo Data
              </button>
              <button
                type="button"
                onClick={handleToggleDemoDb}
                disabled={demoBusy}
                className="demo-banner-btn-primary rounded px-2.5 py-1 font-medium transition disabled:opacity-50"
              >
                Exit Demo DB
              </button>
            </div>
          </div>
        </div>
      )}
      <header className="border-b border-slate-800 bg-slate-900/70 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-6 py-3.5 lg:flex-nowrap">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-sky-500/15 text-sky-400 ring-1 ring-sky-500/30">
              <Layers className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <h1 className="text-base font-semibold tracking-tight text-white leading-tight">Wealth Recon</h1>
              <p className="truncate text-xs text-slate-400">
                Multi-Source Portfolio &amp; Audit Platform
              </p>
            </div>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <div className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5">
              <Users className="h-4 w-4 shrink-0 text-sky-400" />
              <select
                value={users.length === 0 ? "" : activeUserId}
                onChange={(e) => setActiveUserId(Number(e.target.value))}
                disabled={users.length === 0}
                className="max-w-[140px] bg-transparent text-sm font-medium text-white focus:outline-none disabled:text-slate-400"
                title="Active Portfolio User"
              >
                {users.length === 0 ? (
                  <option value="">No users yet</option>
                ) : (
                  users.map((u) => (
                    <option key={u.id} value={u.id} className="bg-slate-900 text-white">
                      {u.name}
                    </option>
                  ))
                )}
              </select>
            </div>

            {demoStatus.enabled && (
              <button
                type="button"
                onClick={handleToggleDemoDb}
                disabled={demoBusy}
                title="Switch between your real database and the isolated synthetic demo database"
                className={`inline-flex whitespace-nowrap items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-sm font-medium transition disabled:opacity-50 ${
                  demoStatus.active_mode === "demo"
                    ? "demo-toggle-active"
                    : "border-slate-700 bg-slate-800/80 text-slate-200 hover:bg-slate-700"
                }`}
              >
                <Database className="h-4 w-4 shrink-0" />
                <span>{demoStatus.active_mode === "demo" ? "Demo DB On" : "Demo DB"}</span>
              </button>
            )}

            <button
              type="button"
              onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
              title={theme === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode"}
              className="inline-flex whitespace-nowrap items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-1.5 text-sm font-medium text-slate-200 transition hover:bg-slate-700"
            >
              {theme === "dark" ? (
                <Sun className="h-4 w-4 text-amber-300" />
              ) : (
                <Moon className="h-4 w-4 text-sky-400" />
              )}
              <span className="hidden xl:inline">{theme === "dark" ? "Light" : "Dark"}</span>
            </button>

            <button
              onClick={() => {
                setUserModalTab(users.length === 0 ? "users" : "upload");
                setUserModalOpen(true);
              }}
              className="inline-flex whitespace-nowrap items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-1.5 text-sm font-medium text-slate-200 transition hover:bg-slate-700"
            >
              <Upload className="h-4 w-4 shrink-0 text-sky-400" />
              Upload / Users
            </button>

            <div className="relative">
            <button
              onClick={() => setSyncMenuOpen((o) => !o)}
              disabled={syncing || users.length === 0}
              className="inline-flex whitespace-nowrap items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-1.5 text-sm font-medium text-white transition hover:bg-sky-500 disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 shrink-0 ${syncing ? "animate-spin" : ""}`} />
              {syncing ? "Re-syncing..." : "Re-sync"}
            </button>

            {syncMenuOpen && (
              <div className="absolute right-0 z-40 mt-2 w-72 rounded-xl border border-slate-700 bg-slate-900 p-4 shadow-2xl">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Sync Scope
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
                      <option value="Bank">Bank Statement</option>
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
                  <label className="flex items-start gap-2 rounded-lg border border-slate-800 bg-slate-950/60 p-2 text-xs text-slate-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={syncForce}
                      onChange={(e) => setSyncForce(e.target.checked)}
                      className="mt-0.5 rounded border-slate-600 bg-slate-900 text-amber-500 focus:ring-amber-500"
                    />
                    <span>
                      <span className="font-medium text-white">Force re-parse</span>
                      <span className="block text-slate-400">
                        {syncForce
                          ? "Deletes and rebuilds imported rows in this scope (confirmation required)."
                          : "Off by default: only imports new/unseen files."}
                      </span>
                    </span>
                  </label>
                  <button
                    onClick={handleSync}
                    disabled={syncing}
                    className={`w-full rounded-lg py-2 text-sm font-medium text-white disabled:opacity-50 ${
                      syncForce ? "bg-amber-600 hover:bg-amber-500" : "bg-sky-600 hover:bg-sky-500"
                    }`}
                  >
                    {syncForce ? "Force Re-sync" : "Run Sync"}
                  </button>
                </div>
              </div>
            )}
          </div>
          </div>
        </div>
      </header>

      {(!usersLoaded || users.length > 0) && (
        <PageNav
          activePage={activePage}
          onSelect={setActivePage}
          missingGapsCount={timeline?.paytm_eq_tradebook.missing_gaps.length ?? 0}
        />
      )}

      <main className="mx-auto max-w-7xl px-6 py-6">
        {usersLoaded && usersError && users.length === 0 ? (
          <div className="mx-auto max-w-xl rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-sm text-rose-200">
            <div className="font-semibold text-rose-100">Backend Connection Error</div>
            <p className="mt-1 text-xs text-rose-200/90">{usersError}</p>
            <button
              onClick={() => void fetchUsers()}
              className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-500"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </button>
          </div>
        ) : usersLoaded && users.length === 0 ? (
          <CreateFirstUserOnboarding
            onUserCreated={async (newUserId) => {
              setActiveUserId(newUserId);
              await fetchUsers();
              setUserModalTab("upload");
              setUserModalOpen(true);
            }}
          />
        ) : (
          <>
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

        <Suspense
          fallback={
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-sm text-slate-400">
              Loading view…
            </div>
          }
        >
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
            indianCapGains={indianCapGains}
          />
        )}

        {activePage === "epf" && (
          <EpfPage data={epfSummary} userId={activeUserId} onOpenUpload={() => setUserModalOpen(true)} />
        )}

        {activePage === "salary" && <SalaryPage userId={activeUserId} />}

        {activePage === "balance_sheet" && <BalanceSheetPage userId={activeUserId} />}

        {activePage === "wealth_history" && <WealthHistoryPage userId={activeUserId} />}

        {activePage === "intelligence" && <IntelligencePage userId={activeUserId} />}

        {activePage === "planning" && <PlanningPage userId={activeUserId} />}

        {activePage === "forecasting" && <ForecastingPage userId={activeUserId} />}

        {activePage === "us_stocks" && <UsStocksPage data={usPortfolio} xirr={xirr} />}

        {activePage === "audit" && (
          <AuditPage
            userId={activeUserId}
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
        </Suspense>
          </>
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
