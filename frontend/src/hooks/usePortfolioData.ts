import { useCallback, useEffect, useRef, useState } from "react";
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

  const abortRef = useRef<AbortController | null>(null);

  const fetchUsers = useCallback(async () => {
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
        sumRes,
        holdRes,
        txRes,
        cmpRes,
        ledRes,
        lnkRes,
        tlRes,
        prRes,
        gsaRes,
        pmfRes,
        horRes,
        usRes,
        xirrRes,
        cfRes,
        casRes,
        epfRes,
        icgRes,
      ] = await Promise.all([
        fetch(`/api/dashboard/summary?${q}`, { signal }),
        fetch(`/api/holdings?source_system=All&${q}`, { signal }),
        fetch(`/api/transactions?source_system=All&${q}`, { signal }),
        fetch(`/api/compare/mf?${q}`, { signal }),
        fetch(`/api/fund-ledger?${q}`, { signal }),
        fetch(`/api/transactions/linked-mf?${q}`, { signal }),
        fetch(`/api/audit/timeline-coverage?${q}`, { signal }),
        fetch(`/api/audit/paytm-reconciliation?${q}`, { signal }),
        fetch(`/api/audit/groww-stocks?${q}`, { signal }),
        fetch(`/api/audit/paytm-mf?${q}`, { signal }),
        fetch(`/api/analytics/holding-horizon?${q}`, { signal }),
        fetch(`/api/us/portfolio?${q}`, { signal }),
        fetch(`/api/analytics/xirr?${q}`, { signal }),
        fetch(`/api/audit/cashflow-reconciliation?${q}`, { signal }),
        fetch(`/api/audit/cdsl-cas?${q}`, { signal }),
        fetch(`/api/epf/summary?${q}`, { signal }),
        fetch(`/api/analytics/indian-capital-gains?${q}`, { signal }),
      ]);
      if (
        !sumRes.ok ||
        !holdRes.ok ||
        !txRes.ok ||
        !cmpRes.ok ||
        !ledRes.ok ||
        !lnkRes.ok ||
        !tlRes.ok ||
        !prRes.ok ||
        !gsaRes.ok ||
        !pmfRes.ok ||
        !horRes.ok ||
        !usRes.ok ||
        !xirrRes.ok ||
        !cfRes.ok ||
        !casRes.ok ||
        !epfRes.ok ||
        !icgRes.ok
      ) {
        throw new Error("Failed to load portfolio data from API");
      }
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
        sumRes.json(),
        holdRes.json(),
        txRes.json(),
        cmpRes.json(),
        ledRes.json(),
        lnkRes.json(),
        tlRes.json(),
        prRes.json(),
        gsaRes.json(),
        pmfRes.json(),
        horRes.json(),
        usRes.json(),
        xirrRes.json(),
        cfRes.json(),
        casRes.json(),
        epfRes.json(),
        icgRes.json(),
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
    localStorage.setItem("wealth_recon_user_id", String(activeUserId));
    fetchAll(activeUserId);
    return () => {
      abortRef.current?.abort();
    };
  }, [activeUserId, fetchAll]);

  return {
    users,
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
    fetchUsers,
    fetchAll,
  };
}
