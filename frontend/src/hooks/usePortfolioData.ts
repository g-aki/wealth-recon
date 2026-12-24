import { useEffect, useState } from "react";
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
        fetch(`/api/analytics/indian-capital-gains?${q}`),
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
