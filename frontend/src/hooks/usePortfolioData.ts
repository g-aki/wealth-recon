import { useCallback, useEffect, useRef, useState } from "react";
import { apiGet } from "../api/client";
import {
  AssetAllocation,
  CashflowReconciliation,
  CdslCasReconciliation,
  ComparisonData,
  EpfSummaryData,
  FundLedgerRow,
  GrowwStocksAudit,
  Holding,
  HoldingHorizonAnalysis,
  IndianCapitalGainsData,
  KPIs,
  LinkedMFItem,
  LinkedMFSummary,
  PaytmMfAudit,
  PaytmReconciliation,
  SourceFile,
  TimelineCoverage,
  Transaction,
  UsPortfolioData,
  UserProfile,
  XirrAnalysis,
} from "../types";

export function usePortfolioData() {
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [usersLoaded, setUsersLoaded] = useState(false);
  const [activeUserId, setActiveUserId] = useState<number>(() => {
    const saved = localStorage.getItem("wealth_recon_user_id");
    return saved ? Number(saved) || 1 : 1;
  });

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
  const [indianCapGains, setIndianCapGains] = useState<IndianCapitalGainsData | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [usersError, setUsersError] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  const fetchUsers = useCallback(async () => {
    try {
      setUsersError(null);
      const data = await apiGet<{ users?: UserProfile[] }>("/api/users");
      const list: UserProfile[] = data.users ?? [];
      setUsers(list);
      if (list.length > 0 && !list.some((u) => u.id === activeUserId)) {
        setActiveUserId(list[0].id);
      }
    } catch (err) {
      setUsersError(
        err instanceof Error
          ? `Unable to reach the backend API (${err.message}). Make sure the backend server is running.`
          : "Unable to reach the backend API. Make sure the backend server is running."
      );
    } finally {
      setUsersLoaded(true);
    }
  }, [activeUserId]);

  const fetchAll = useCallback(async (uid: number = activeUserId) => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const { signal } = controller;

    setLoading(true);
    setError(null);
    try {
      const q = `user_id=${uid}`;
      const [
        sumData,
        holdData,
        txData,
        cmpData,
        ledData,
        lnkData,
        tlData,
        prData,
        gsaData,
        pmfData,
        horData,
        usData,
        xirrData,
        cfData,
        casData,
        epfData,
        icgData,
      ] = await Promise.all([
        apiGet<any>(`/api/dashboard/summary?${q}`, signal),
        apiGet<{ items: Holding[] }>(`/api/holdings?source_system=All&${q}`, signal),
        apiGet<{ items: Transaction[] }>(`/api/transactions?source_system=All&${q}`, signal),
        apiGet<ComparisonData>(`/api/compare/mf?${q}`, signal),
        apiGet<{ items: FundLedgerRow[] }>(`/api/fund-ledger?${q}`, signal),
        apiGet<{ items: LinkedMFItem[]; summary: LinkedMFSummary }>(`/api/transactions/linked-mf?${q}`, signal),
        apiGet<TimelineCoverage>(`/api/audit/timeline-coverage?${q}`, signal),
        apiGet<PaytmReconciliation>(`/api/audit/paytm-reconciliation?${q}`, signal),
        apiGet<GrowwStocksAudit>(`/api/audit/groww-stocks?${q}`, signal),
        apiGet<PaytmMfAudit>(`/api/audit/paytm-mf?${q}`, signal),
        apiGet<HoldingHorizonAnalysis>(`/api/analytics/holding-horizon?${q}`, signal),
        apiGet<UsPortfolioData>(`/api/us/portfolio?${q}`, signal),
        apiGet<XirrAnalysis>(`/api/analytics/xirr?${q}`, signal),
        apiGet<CashflowReconciliation>(`/api/audit/cashflow-reconciliation?${q}`, signal),
        apiGet<CdslCasReconciliation>(`/api/audit/cdsl-cas?${q}`, signal),
        apiGet<EpfSummaryData>(`/api/epf/summary?${q}`, signal),
        apiGet<IndianCapitalGainsData>(`/api/analytics/indian-capital-gains?${q}`, signal),
      ]);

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
      setIndianCapGains(icgData);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      if (abortRef.current === controller) {
        setLoading(false);
      }
    }
  }, [activeUserId]);

  useEffect(() => {
    fetchUsers();
  }, [fetchUsers]);

  useEffect(() => {
    if (!usersLoaded) return;
    if (users.length === 0) {
      abortRef.current?.abort();
      setLoading(false);
      return;
    }
    localStorage.setItem("wealth_recon_user_id", String(activeUserId));
    fetchAll(activeUserId);
    return () => {
      abortRef.current?.abort();
    };
  }, [activeUserId, fetchAll, users.length, usersLoaded]);

  return {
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
  };
}
