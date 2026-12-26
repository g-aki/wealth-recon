import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Banknote,
  Building2,
  CheckCircle2,
  Download,
  FileText,
  Info,
  RefreshCw,
  Trash2,
  TrendingUp,
  Upload,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ChartTooltip } from "../components/ChartTooltip";
import { CollapseToggleButton, TablePagination, usePagination } from "../components/TablePagination";
import { downloadCsv } from "../utils/csvExport";

interface SalaryComponentItem {
  original_label: string;
  normalized_name: string;
  category: string;
  component_type: string;
  amount: number;
  arrear_amount?: number | null;
  ytd_amount?: number | null;
  is_non_cash_perq?: boolean;
  is_unknown?: boolean;
}

interface ValidationIssueItem {
  rule_id: string;
  severity: string;
  title: string;
  description: string;
}

interface StagedPayslipItem {
  filename: string;
  status: string;
  parser_name?: string;
  format_id?: string;
  metadata?: {
    employer_name?: string | null;
    pay_period?: string | null;
  };
  total_earnings?: number;
  total_deductions?: number;
  net_salary?: number;
  earnings?: SalaryComponentItem[];
  deductions?: SalaryComponentItem[];
  edit_history?: { field: string; old_value: number; new_value: number }[];
  issues?: ValidationIssueItem[];
}

interface SavedSalaryRecord {
  id: number;
  employer_id?: number;
  employer_name: string;
  pay_period: string;
  payslip_month?: number;
  payslip_year?: number;
  designation: string | null;
  total_earnings: number;
  total_deductions: number;
  net_salary: number;
  parser_name: string;
  format_id: string;
  parse_status: string;
}

interface SalaryAnalyticsPayload {
  filters: {
    employers: { id: number; name: string }[];
    financial_years: string[];
    calendar_years: number[];
  };
  overview: {
    records_count: number;
    months_covered: number;
    latest_period: string | null;
    latest_gross: number;
    latest_net: number;
    total_earnings: number;
    total_deductions: number;
    total_net: number;
    total_employer_contributions: number;
    total_tds: number;
    total_employee_epf: number;
    total_vpf: number;
    total_bonus: number;
    total_arrears: number;
    total_espp_deduction: number;
    total_non_cash_perq: number;
    take_home_pct: number;
    effective_tds_pct: number;
    deduction_pct: number;
    annualized_estimate_gross: number;
    annualized_estimate_net: number;
  };
  monthly_series: {
    record_id: number;
    pay_period: string;
    employer_name: string;
    gross: number;
    deductions: number;
    net: number;
    take_home_pct: number;
    basic: number;
    hra: number;
    special_allowance: number;
    bonus: number;
    arrears: number;
    other_earnings: number;
    tds: number;
    epf: number;
    pt: number;
    espp: number;
    other_deductions: number;
    mom_gross_change_pct: number | null;
  }[];
  fy_summary: {
    financial_year: string;
    months_count: number;
    is_partial_year: boolean;
    missing_months?: string[];
    total_gross: number;
    total_deductions: number;
    total_net: number;
    total_tds: number;
    total_epf: number;
    effective_tds_pct: number;
    yoy_gross_change_pct: number | null;
  }[];
  calendar_year_summary?: {
    year: number;
    months_count: number;
    is_partial_year: boolean;
    missing_months?: string[];
    total_gross: number;
    total_deductions: number;
    total_net: number;
    total_tds: number;
  }[];
  component_breakdown: {
    earnings: { category: string; name: string; total_amount: number; share_pct: number }[];
    deductions: { category: string; name: string; total_amount: number; share_pct: number }[];
  };
  employer_progression: {
    employer_id: number;
    employer_name: string;
    first_period: string;
    last_period: string;
    months_count: number;
    avg_monthly_gross: number;
    avg_monthly_net: number;
    min_monthly_gross: number;
    max_monthly_gross: number;
    first_monthly_gross?: number;
    last_monthly_gross?: number;
    tenure_growth_pct?: number | null;
    cagr_pct?: number | null;
    total_gross: number;
    total_deductions?: number;
    total_net: number;
    total_tds?: number;
    total_epf?: number;
    total_espp?: number;
    total_bonus?: number;
    take_home_pct?: number;
    effective_tax_pct?: number;
    designations: string[];
  }[];
  overall_cagr_pct: number | null;
}

interface SalaryReconPayload {
  summary: {
    matched: number;
    matched_with_timing_diff: number;
    amount_mismatch: number;
    missing_bank_credit: number;
    total_payslips: number;
    unmatched_salary_credits: number;
    bank_transactions_loaded: number;
  };
  items: {
    salary_record_id: number;
    pay_period: string;
    employer_name: string;
    net_salary: number;
    status: string;
    bank_name: string | null;
    bank_date: string | null;
    bank_credit: number | null;
    bank_narration: string | null;
    amount_diff: number | null;
    timing_diff_days: number | null;
  }[];
  unmatched_credits: {
    bank_tx_id: number;
    bank_name: string;
    bank_date: string;
    bank_credit: number;
    bank_narration: string;
  }[];
}

interface SalaryInsightsPayload {
  tax: {
    disclaimer: string;
    by_financial_year: {
      financial_year: string;
      months_count: number;
      gross_earnings: number;
      tds_deducted: number;
      rsu_withholding_adjustment?: number;
      cash_tds_paid?: number;
      effective_tds_pct: number;
      professional_tax: number;
      non_cash_perquisites: number;
      rsu_perquisite_value?: number;
      espp_perquisite_value?: number;
      employer_contributions: number;
    }[];
  };
  total_compensation: {
    rules_note: string;
    by_financial_year: {
      financial_year: string;
      fixed_and_other_cash: number;
      cash_bonus: number;
      employer_contributions: number;
      non_cash_perquisites: number;
      espp_payroll_deductions: number;
      espp_perquisite_value?: number;
      rsu_vested_cost_basis_inr: number;
      total_compensation_inr: number;
    }[];
  };
  epf_cross_verification?: {
    financial_year: string;
    payslip_ee_epf: number;
    passbook_ee_epf: number;
    ee_diff: number;
    payslip_er_epf: number;
    passbook_er_epf: number;
    er_diff: number;
    status: string;
  }[];
  anomalies: {
    issue_key: string;
    rule_id: string;
    severity: string;
    pay_period: string | null;
    employer_name: string | null;
    title: string;
    description: string;
    status: string;
    resolution_notes?: string | null;
  }[];
}

interface SalaryRsuReconPayload {
  summary: {
    matched: number;
    sell_to_cover_variance: number;
    variance: number;
    payslip_only: number;
    us_lots_only: number;
    total_payslip_rsu_inr: number;
    total_payslip_rsu_tax_inr: number;
    total_us_lots_rsu_inr: number;
    total_us_lots_rsu_usd: number;
    total_payslip_espp_taxable_inr: number;
    total_us_lots_espp_inr: number;
  };
  fy_summary: {
    financial_year: string;
    months_count: number;
    payslip_rsu_inr: number;
    payslip_rsu_tax_inr: number;
    us_lots_rsu_usd: number;
    us_lots_rsu_inr: number;
    rsu_diff_inr: number;
    payslip_espp_taxable_inr: number;
    us_lots_espp_usd: number;
    us_lots_espp_inr: number;
  }[];
  items: {
    pay_period: string;
    financial_year: string;
    employer_name: string;
    symbols: string;
    payslip_rsu_inr: number;
    payslip_rsu_tax_inr: number;
    payslip_rsu_adj_inr: number;
    payslip_net_rsu_after_tax_inr: number;
    post_tax_rsu_diff_inr?: number;
    us_lots_rsu_usd: number;
    us_lots_rsu_inr: number;
    rsu_diff_inr: number;
    payslip_espp_taxable_inr: number;
    payslip_espp_6m_deductions_inr?: number;
    us_lots_espp_usd: number;
    us_lots_espp_inr: number;
    espp_diff_inr?: number;
    avg_fx_rate: number | null;
    status: string;
  }[];
}

const fmtINR = (v: number | null | undefined) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(Number(v || 0));

function StatusBadgeWithTooltip({
  status,
  colorClass,
  tooltip,
}: {
  status: string;
  colorClass: string;
  tooltip: string;
}) {
  return (
    <span className="group relative inline-flex items-center gap-1 cursor-help" title={tooltip}>
      <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${colorClass}`}>
        {status}
        <Info className="h-3 w-3 opacity-75" />
      </span>
      <span className="pointer-events-none absolute bottom-full right-0 z-30 mb-1.5 hidden w-64 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-2 text-[11px] font-normal leading-relaxed text-slate-200 shadow-xl group-hover:block">
        {tooltip}
      </span>
    </span>
  );
}

const PIE_COLORS = ["#38bdf8", "#818cf8", "#34d399", "#fbbf24", "#f472b6", "#94a3b8", "#fb7185"];

type SalarySubTab =
  | "overview"
  | "earnings"
  | "growth"
  | "tax_comp"
  | "rsu_recon"
  | "reconciliation"
  | "anomalies"
  | "payslips"
  | "upload";

export default function SalaryPage({ userId }: { userId: number }) {
  const [subTab, setSubTab] = useState<SalarySubTab>("overview");
  const [records, setRecords] = useState<SavedSalaryRecord[]>([]);
  const [analytics, setAnalytics] = useState<SalaryAnalyticsPayload | null>(null);
  const [recon, setRecon] = useState<SalaryReconPayload | null>(null);
  const [rsuRecon, setRsuRecon] = useState<SalaryRsuReconPayload | null>(null);
  const [insights, setInsights] = useState<SalaryInsightsPayload | null>(null);

  // Unified filters across all tabs
  const [filterEmployerId, setFilterEmployerId] = useState<string>("");
  const [filterFy, setFilterFy] = useState<string>("");
  const [filterYear, setFilterYear] = useState<string>("");
  const [startPeriod, setStartPeriod] = useState<string>("");
  const [endPeriod, setEndPeriod] = useState<string>("");

  // Tab-specific filters
  const [yearViewMode, setYearViewMode] = useState<"fy" | "cy">("fy");
  const [excludeSpikes, setExcludeSpikes] = useState<boolean>(false);
  const [reconStatusFilter, setReconStatusFilter] = useState<string>("ALL");
  const [rsuReconStatusFilter, setRsuReconStatusFilter] = useState<string>("ALL");
  const [anomSeverityFilter, setAnomSeverityFilter] = useState<string>("ALL");
  const [anomStatusFilter, setAnomStatusFilter] = useState<string>("ALL");
  const [payslipSearch, setPayslipSearch] = useState<string>("");
  const [payslipStatusFilter, setPayslipStatusFilter] = useState<string>("ALL");

  // Collapsible section states (open/close toggle)
  const [openSections, setOpenSections] = useState<Record<string, boolean>>({
    ovAnnual: true,
    ovMonthly: true,
    ovYearTable: true,
    edMix: true,
    edTrends: true,
    edBreakdown: true,
    growthChart: true,
    growthEmp: true,
    taxTable: true,
    tcTable: true,
    epfVerify: true,
    reconTable: true,
    rsuFyTable: true,
    rsuMonthlyTable: true,
    anomList: true,
    payslipTable: true,
  });
  const toggleSection = (key: string) =>
    setOpenSections((prev) => ({ ...prev, [key]: !prev[key] }));

  const [anomalyNotes, setAnomalyNotes] = useState<Record<string, string>>({});
  const [selectedDetail, setSelectedDetail] = useState<{
    record: SavedSalaryRecord;
    components: SalaryComponentItem[];
  } | null>(null);
  const [loading, setLoading] = useState(false);

  // Staged upload state
  const [batchId, setBatchId] = useState<string | null>(null);
  const [stagedItems, setStagedItems] = useState<StagedPayslipItem[]>([]);
  const [uploading, setUploading] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const buildFilterQuery = useCallback(() => {
    const qs = new URLSearchParams();
    if (filterEmployerId) qs.set("employer_id", filterEmployerId);
    if (filterFy) qs.set("fy", filterFy);
    if (filterYear) qs.set("year", filterYear);
    if (startPeriod) qs.set("start_period", startPeriod);
    if (endPeriod) qs.set("end_period", endPeriod);
    return qs.toString();
  }, [filterEmployerId, filterFy, filterYear, startPeriod, endPeriod]);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const q = buildFilterQuery();
      const suffix = q ? `?${q}` : "";
      const [recRes, anaRes, reconRes, rsuRes, insRes] = await Promise.all([
        fetch(`/api/users/${userId}/salary/records`),
        fetch(`/api/users/${userId}/salary/analytics${suffix}`),
        fetch(`/api/users/${userId}/salary/reconciliation${suffix}`),
        fetch(`/api/users/${userId}/salary/rsu-reconciliation${suffix}`),
        fetch(`/api/users/${userId}/salary/insights${suffix}`),
      ]);
      if (recRes.ok) {
        const data = await recRes.json();
        setRecords(data.records || []);
      }
      if (anaRes.ok) setAnalytics(await anaRes.json());
      if (reconRes.ok) setRecon(await reconRes.json());
      if (rsuRes.ok) setRsuRecon(await rsuRes.json());
      if (insRes.ok) setInsights(await insRes.json());
    } finally {
      setLoading(false);
    }
  }, [userId, buildFilterQuery]);

  useEffect(() => {
    loadData();
    setSelectedDetail(null);
  }, [loadData]);

  const handleFilesSelected = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setUploading(true);
    setMessage(null);
    try {
      const fd = new FormData();
      Array.from(files).forEach((f) => fd.append("files", f));
      const res = await fetch(`/api/users/${userId}/salary/upload/preview`, {
        method: "POST",
        body: fd,
      });
      if (res.ok) {
        const data = await res.json();
        setBatchId(data.batch_id);
        setStagedItems(data.files || []);
        setSubTab("upload");
      } else {
        setMessage("Failed to preview payslip files.");
      }
    } finally {
      setUploading(false);
    }
  };

  const handleCommit = async () => {
    if (!batchId) return;
    const approvable = stagedItems.filter(
      (i) => i.status !== "DUPLICATE_DOCUMENT" && i.status !== "UNSUPPORTED_FORMAT"
    );
    if (approvable.length === 0) return;
    setCommitting(true);
    try {
      const res = await fetch(`/api/users/${userId}/salary/upload/commit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ batch_id: batchId, approved_files: approvable }),
      });
      if (res.ok) {
        const data = await res.json();
        const imported = (data.results || []).filter((r: { status: string }) => r.status === "imported").length;
        setMessage(`Approved and saved ${imported} payslip(s).`);
        setBatchId(null);
        setStagedItems([]);
        setSubTab("overview");
        await loadData();
      }
    } finally {
      setCommitting(false);
    }
  };

  const handleDiscard = async () => {
    if (batchId) {
      await fetch(`/api/users/${userId}/salary/upload/preview/${batchId}`, { method: "DELETE" });
    }
    setBatchId(null);
    setStagedItems([]);
  };

  const openDetail = async (rec: SavedSalaryRecord) => {
    const res = await fetch(`/api/users/${userId}/salary/records/${rec.id}`);
    if (res.ok) {
      const data = await res.json();
      setSelectedDetail({ record: data, components: data.components || [] });
    }
  };

  const handleDelete = async (id: number) => {
    const res = await fetch(`/api/users/${userId}/salary/records/${id}`, { method: "DELETE" });
    if (res.ok) {
      if (selectedDetail?.record.id === id) setSelectedDetail(null);
      await loadData();
    }
  };

  const handleReprocess = async (id: number) => {
    const res = await fetch(`/api/users/${userId}/salary/records/${id}/reprocess`, { method: "POST" });
    if (res.ok) {
      const data = await res.json();
      setMessage(`Reprocessed payslip (${data.parse_status}, v${data.parser_version}).`);
      await loadData();
    }
  };

  const handleBackfillEpf = async () => {
    const res = await fetch(`/api/users/${userId}/salary/backfill-epf?min_fy_start_year=2023`, {
      method: "POST",
    });
    if (res.ok) {
      const data = await res.json();
      setMessage(`Backfilled Employer PF on ${data.updated_records} salary record(s) from EPF passbook (FY 2023-24+).`);
      await loadData();
    }
  };

  const handleAnomalyStatus = async (
    a: NonNullable<SalaryInsightsPayload["anomalies"]>[number],
    status: "ACKNOWLEDGED" | "RESOLVED"
  ) => {
    const res = await fetch(`/api/users/${userId}/salary/anomalies/status`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        issue_key: a.issue_key,
        rule_id: a.rule_id,
        severity: a.severity,
        title: a.title,
        description: a.description,
        status,
        resolution_notes: anomalyNotes[a.issue_key] || a.resolution_notes || null,
      }),
    });
    if (res.ok) {
      await loadData();
    }
  };

  const handleSaveUnknownMapping = async (
    idx: number,
    comp: SalaryComponentItem,
    category: string
  ) => {
    const res = await fetch(`/api/users/${userId}/salary/mappings`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        original_label: comp.original_label,
        component_type: comp.component_type,
        normalized_name: comp.original_label,
        category,
        is_non_cash_perq: category === "employer_perquisites",
      }),
    });
    if (res.ok) {
      setStagedItems((prev) =>
        prev.map((item, i) => {
          if (i !== idx) return item;
          const upd = (list?: SalaryComponentItem[]) =>
            list?.map((c) =>
              c.original_label === comp.original_label && c.component_type === comp.component_type
                ? { ...c, category, is_unknown: false }
                : c
            );
          return { ...item, earnings: upd(item.earnings), deductions: upd(item.deductions) };
        })
      );
      setMessage(`Saved mapping for "${comp.original_label}" → ${category}`);
    }
  };

  const handleEditStagedAmount = (
    idx: number,
    field: "total_earnings" | "total_deductions" | "net_salary",
    newVal: number
  ) => {
    setStagedItems((prev) =>
      prev.map((item, i) => {
        if (i !== idx) return item;
        const oldVal = Number(item[field] || 0);
        if (oldVal === newVal) return item;
        const hist = [...(item.edit_history || []), { field, old_value: oldVal, new_value: newVal }];
        return { ...item, [field]: newVal, edit_history: hist };
      })
    );
  };

  const ov = analytics?.overview;

  // Derived monthly chart data (with optional spike-capping for readability over 100+ months)
  const monthlyChartData = useMemo(() => {
    const rows = analytics?.monthly_series || [];
    if (!excludeSpikes) return rows;
    return rows.map((r) => ({
      ...r,
      gross: Math.max(0, r.gross - r.bonus - r.arrears),
      bonus: 0,
      arrears: 0,
    }));
  }, [analytics, excludeSpikes]);

  const employerTrajectory = useMemo(() => {
    const rows = monthlyChartData;
    const empNames = Array.from(new Set(rows.map((r) => r.employer_name)));
    const data = rows.map((r) => {
      const point: Record<string, string | number> = { pay_period: r.pay_period };
      empNames.forEach((name) => {
        if (r.employer_name === name) point[name] = r.gross;
      });
      return point;
    });
    return { empNames, data };
  }, [monthlyChartData]);

  // Derived Overview stats
  const overviewExtras = useMemo(() => {
    const rows = analytics?.monthly_series || [];
    if (rows.length === 0) return null;
    const peakGross = rows.reduce((best, r) => (r.gross > best.gross ? r : best), rows[0]);
    const peakNet = rows.reduce((best, r) => (r.net > best.net ? r : best), rows[0]);
    const totalG = ov?.total_earnings || 0;
    const fixedCash = Math.max(0, totalG - (ov?.total_bonus || 0) - (ov?.total_arrears || 0));
    const fixedPct = totalG > 0 ? Math.round((fixedCash / totalG) * 1000) / 10 : 0;
    const varPct = totalG > 0 ? Math.round(((totalG - fixedCash) / totalG) * 1000) / 10 : 0;
    const wealthBuilt =
      (ov?.total_net || 0) +
      (ov?.total_employee_epf || 0) +
      (ov?.total_vpf || 0) +
      (ov?.total_espp_deduction || 0) +
      (ov?.total_employer_contributions || 0);
    return { peakGross, peakNet, fixedCash, fixedPct, varPct, wealthBuilt };
  }, [analytics, ov]);

  // Client-side filtered Payslips, Recon, Anomalies
  const filteredPayslips = useMemo(() => {
    return records.filter((r) => {
      if (filterEmployerId && String(r.employer_id || "") !== filterEmployerId) {
        const empObj = analytics?.filters.employers.find((e) => String(e.id) === filterEmployerId);
        if (!empObj || r.employer_name !== empObj.name) return false;
      }
      if (filterYear && !r.pay_period.startsWith(filterYear)) return false;
      if (startPeriod && r.pay_period < startPeriod) return false;
      if (endPeriod && r.pay_period > endPeriod) return false;
      if (payslipStatusFilter !== "ALL" && r.parse_status !== payslipStatusFilter) return false;
      if (payslipSearch.trim()) {
        const q = payslipSearch.toLowerCase();
        const hay = `${r.pay_period} ${r.employer_name} ${r.designation || ""} ${r.format_id}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [records, analytics, filterEmployerId, filterYear, startPeriod, endPeriod, payslipStatusFilter, payslipSearch]);

  const filteredReconItems = useMemo(() => {
    const items = recon?.items || [];
    if (reconStatusFilter === "ALL") return items;
    return items.filter((i) => i.status === reconStatusFilter);
  }, [recon, reconStatusFilter]);

  const filteredAnomalies = useMemo(() => {
    return (insights?.anomalies || []).filter((a) => {
      if (anomSeverityFilter !== "ALL" && a.severity !== anomSeverityFilter) return false;
      if (anomStatusFilter !== "ALL" && a.status !== anomStatusFilter) return false;
      return true;
    });
  }, [insights, anomSeverityFilter, anomStatusFilter]);

  const filteredRsuReconItems = useMemo(() => {
    const items = rsuRecon?.items || [];
    if (rsuReconStatusFilter === "ALL") return items;
    return items.filter((i) => i.status === rsuReconStatusFilter);
  }, [rsuRecon, rsuReconStatusFilter]);

  const payslipsPag = usePagination(filteredPayslips, 25);
  const reconPag = usePagination(filteredReconItems, 25);
  const rsuReconPag = usePagination(filteredRsuReconItems, 25);
  const anomPag = usePagination(filteredAnomalies, 25);

  const hasActiveFilters = Boolean(filterEmployerId || filterFy || filterYear || startPeriod || endPeriod);

  const exportQuery = useMemo(() => {
    const qs = new URLSearchParams();
    if (filterEmployerId) qs.set("employer_id", filterEmployerId);
    if (filterFy) qs.set("fy", filterFy);
    return qs.toString();
  }, [filterEmployerId, filterFy]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-white flex items-center gap-2">
            <Banknote className="h-5 w-5 text-sky-400" />
            Salary Analysis
          </h2>
          <p className="text-xs text-slate-400">
            Multi-employer compensation overview, earnings/deductions trends, growth, bank recon, and payslip review.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(
            [
              ["overview", "Overview"],
              ["earnings", "Earnings & Deductions"],
              ["growth", "Growth & Career"],
              ["tax_comp", "Tax & Total Comp"],
              ["rsu_recon", "RSU / Stock Recon"],
              ["reconciliation", "Bank Recon"],
              ["anomalies", `Anomalies (${insights?.anomalies.length ?? 0})`],
              ["payslips", `Payslips (${filteredPayslips.length})`],
              ["upload", "Upload & Review"],
            ] as [SalarySubTab, string][]
          ).map(([id, label]) => (
            <button
              key={id}
              onClick={() => setSubTab(id)}
              className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                subTab === id
                  ? "bg-sky-600 text-white"
                  : "border border-slate-700 text-slate-300 hover:bg-slate-800"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* Unified Filter Bar across ALL non-upload tabs */}
      {subTab !== "upload" && analytics && (
        <div className="flex flex-wrap items-center gap-2.5 rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3">
          <span className="text-xs font-medium uppercase tracking-wider text-slate-400">Filters:</span>
          <select
            value={filterEmployerId}
            onChange={(e) => setFilterEmployerId(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="">All Employers ({analytics.filters.employers.length})</option>
            {analytics.filters.employers.map((emp) => (
              <option key={emp.id} value={emp.id}>
                {emp.name}
              </option>
            ))}
          </select>

          <select
            value={filterFy}
            onChange={(e) => {
              setFilterFy(e.target.value);
              if (e.target.value) setFilterYear("");
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="">All Financial Years ({analytics.filters.financial_years.length})</option>
            {analytics.filters.financial_years.map((f) => (
              <option key={f} value={f}>
                {f}
              </option>
            ))}
          </select>

          <select
            value={filterYear}
            onChange={(e) => {
              setFilterYear(e.target.value);
              if (e.target.value) setFilterFy("");
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          >
            <option value="">All Calendar Years ({analytics.filters.calendar_years.length})</option>
            {analytics.filters.calendar_years.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>

          <div className="flex items-center gap-1 text-xs text-slate-400">
            <span>From:</span>
            <input
              type="month"
              value={startPeriod}
              onChange={(e) => setStartPeriod(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
            />
            <span>To:</span>
            <input
              type="month"
              value={endPeriod}
              onChange={(e) => setEndPeriod(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
            />
          </div>

          {hasActiveFilters && (
            <button
              onClick={() => {
                setFilterEmployerId("");
                setFilterFy("");
                setFilterYear("");
                setStartPeriod("");
                setEndPeriod("");
              }}
              className="text-xs text-sky-400 hover:underline"
            >
              Reset
            </button>
          )}

          <div className="ml-auto flex items-center gap-2">
            <a
              href={`/api/users/${userId}/salary/export?format=csv${exportQuery ? `&${exportQuery}` : ""}`}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
            >
              <Download className="h-3.5 w-3.5" /> CSV
            </a>
            <a
              href={`/api/users/${userId}/salary/export?format=xlsx${exportQuery ? `&${exportQuery}` : ""}`}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
            >
              <Download className="h-3.5 w-3.5" /> Excel
            </a>
          </div>
        </div>
      )}

      {message && (
        <div className="flex items-center justify-between rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-sm text-emerald-300">
          <span>{message}</span>
          <button onClick={() => setMessage(null)} className="text-xs underline">
            Dismiss
          </button>
        </div>
      )}

      {/* OVERVIEW TAB (Phase 6) */}
      {subTab === "overview" && (
        <div className="space-y-6">
          {!ov || ov.records_count === 0 ? (
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
              No payslips match the current filters.{" "}
              <button onClick={() => setSubTab("upload")} className="text-sky-400 underline">
                Upload &amp; Review
              </button>{" "}
              or reset filters.
            </div>
          ) : (
            <>
              {/* Row 1: Primary KPIs */}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                  <div className="text-xs text-slate-400">Latest Month ({ov.latest_period})</div>
                  <div className="mt-1 text-2xl font-semibold text-white">{fmtINR(ov.latest_gross)}</div>
                  <div className="mt-1 text-xs text-emerald-400">Net: {fmtINR(ov.latest_net)}</div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                  <div className="text-xs text-slate-400">Actual Total Gross ({ov.months_covered} mo)</div>
                  <div className="mt-1 text-2xl font-semibold text-white">{fmtINR(ov.total_earnings)}</div>
                  <div className="mt-1 text-xs text-slate-400">Net Take-Home: {fmtINR(ov.total_net)}</div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                  <div className="text-xs text-slate-400">Total Income Tax (TDS)</div>
                  <div className="mt-1 text-2xl font-semibold text-amber-300">{fmtINR(ov.total_tds)}</div>
                  <div className="mt-1 text-xs text-slate-400">
                    Eff. TDS: {ov.effective_tds_pct}% | EE EPF+VPF: {fmtINR(ov.total_employee_epf + ov.total_vpf)}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                  <div className="text-xs text-slate-400">Take-Home Rate</div>
                  <div className="mt-1 text-2xl font-semibold text-emerald-400">{ov.take_home_pct}%</div>
                  <div className="mt-1 text-xs text-slate-400">
                    Annualized Est. Gross: {fmtINR(ov.annualized_estimate_gross)}
                  </div>
                </div>
              </div>

              {/* Row 2: Rich Overview Analytics Cards */}
              {overviewExtras && (
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-xs text-slate-400">Fixed vs Variable / Bonus</div>
                    <div className="mt-1 text-lg font-semibold text-white">
                      {overviewExtras.fixedPct}% Fixed / {overviewExtras.varPct}% Var
                    </div>
                    <div className="mt-1 text-xs text-slate-400">
                      Bonus: {fmtINR(ov.total_bonus)} | Arrears: {fmtINR(ov.total_arrears)}
                    </div>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-xs text-slate-400">Wealth Built via Payroll</div>
                    <div className="mt-1 text-lg font-semibold text-sky-400">
                      {fmtINR(overviewExtras.wealthBuilt)}
                    </div>
                    <div className="mt-1 text-xs text-slate-400">
                      Net + EPF/VPF + ESPP ({fmtINR(ov.total_espp_deduction)})
                    </div>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-xs text-slate-400">Peak Gross Month</div>
                    <div className="mt-1 text-lg font-semibold text-white">
                      {fmtINR(overviewExtras.peakGross.gross)}
                    </div>
                    <div className="mt-1 text-xs text-slate-400">
                      {overviewExtras.peakGross.pay_period} ({overviewExtras.peakGross.employer_name})
                    </div>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                    <div className="text-xs text-slate-400">Peak Net Take-Home Month</div>
                    <div className="mt-1 text-lg font-semibold text-emerald-400">
                      {fmtINR(overviewExtras.peakNet.net)}
                    </div>
                    <div className="mt-1 text-xs text-slate-400">
                      {overviewExtras.peakNet.pay_period} ({overviewExtras.peakNet.employer_name})
                    </div>
                  </div>
                </div>
              )}

              {/* Chart 1: Financial Year Summary BarChart (Clean thick bars) */}
              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                <div className="mb-3 flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-white">
                    Annual Compensation &amp; Tax Trajectory (By Financial Year)
                  </h3>
                  <CollapseToggleButton expanded={openSections.ovAnnual} onToggle={() => toggleSection("ovAnnual")} />
                </div>
                {openSections.ovAnnual && (
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={[...(analytics?.fy_summary || [])].reverse()}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
                      <XAxis dataKey="financial_year" stroke="#64748b" fontSize={12} />
                      <YAxis stroke="#64748b" fontSize={12} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
                      <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} showPercent={false} showTotal={false} />} />
                      <Legend />
                      <Bar dataKey="total_gross" name="Gross Earnings" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="total_net" name="Net Take-Home" fill="#34d399" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="total_tds" name="TDS" fill="#fbbf24" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                )}
              </div>

              {/* Chart 2: Smooth Monthly Area/Line Trajectory with Spike Toggle */}
              <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-white">Monthly Salary Trajectory</h3>
                    <span className="text-[11px] text-slate-400">Click any point to inspect that month&apos;s payslip</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => setExcludeSpikes((v) => !v)}
                      className={`rounded-lg px-3 py-1 text-xs font-medium transition ${
                        excludeSpikes
                          ? "bg-sky-600 text-white"
                          : "border border-slate-700 text-slate-300 hover:bg-slate-800"
                      }`}
                    >
                      {excludeSpikes ? "Showing Base Gross (Spikes Excluded)" : "Hide Bonus / Arrears Spikes"}
                    </button>
                    <CollapseToggleButton expanded={openSections.ovMonthly} onToggle={() => toggleSection("ovMonthly")} />
                  </div>
                </div>
                {openSections.ovMonthly && (
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart
                      data={monthlyChartData}
                      onClick={(state) => {
                        const rid = (state as { activePayload?: { payload?: { record_id?: number } }[] })
                          ?.activePayload?.[0]?.payload?.record_id;
                        if (rid) {
                          const match = records.find((r) => r.id === rid);
                          if (match) {
                            setSubTab("payslips");
                            openDetail(match);
                          }
                        }
                      }}
                    >
                      <defs>
                        <linearGradient id="grossGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.35} />
                          <stop offset="95%" stopColor="#38bdf8" stopOpacity={0.02} />
                        </linearGradient>
                        <linearGradient id="netGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#34d399" stopOpacity={0.35} />
                          <stop offset="95%" stopColor="#34d399" stopOpacity={0.02} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
                      <XAxis dataKey="pay_period" stroke="#64748b" fontSize={11} minTickGap={24} />
                      <YAxis stroke="#64748b" fontSize={12} tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} />
                      <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} showPercent={false} showTotal={false} />} />
                      <Legend />
                      <Area type="monotone" dataKey="gross" name="Gross Earnings" stroke="#38bdf8" fill="url(#grossGrad)" strokeWidth={2} />
                      <Area type="monotone" dataKey="net" name="Net Take-Home" stroke="#34d399" fill="url(#netGrad)" strokeWidth={2} />
                      <Line type="monotone" dataKey="tds" name="TDS" stroke="#fbbf24" dot={false} strokeWidth={1.5} />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
                )}
              </div>

              {/* Financial Year / Calendar Year Summary Table */}
              <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
                <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
                  <span className="text-sm font-semibold text-white">
                    {yearViewMode === "fy" ? "Financial Year" : "Calendar Year"} Summary (Actual Recorded Payslips)
                  </span>
                  <div className="flex items-center gap-1.5">
                    <button
                      onClick={() => setYearViewMode("fy")}
                      className={`rounded px-2.5 py-1 text-xs font-medium ${yearViewMode === "fy" ? "bg-sky-600 text-white" : "border border-slate-700 text-slate-300"}`}
                    >
                      Financial Year
                    </button>
                    <button
                      onClick={() => setYearViewMode("cy")}
                      className={`rounded px-2.5 py-1 text-xs font-medium ${yearViewMode === "cy" ? "bg-sky-600 text-white" : "border border-slate-700 text-slate-300"}`}
                    >
                      Calendar Year
                    </button>
                    <CollapseToggleButton expanded={openSections.ovYearTable} onToggle={() => toggleSection("ovYearTable")} />
                  </div>
                </div>
                {openSections.ovYearTable && (yearViewMode === "fy" ? (
                  <table className="w-full text-left text-sm">
                    <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
                      <tr>
                        <th className="px-4 py-2.5">Financial Year</th>
                        <th className="px-4 py-2.5">Months</th>
                        <th className="px-4 py-2.5 text-right">Gross</th>
                        <th className="px-4 py-2.5 text-right">TDS</th>
                        <th className="px-4 py-2.5 text-right">EPF + VPF</th>
                        <th className="px-4 py-2.5 text-right">Net Pay</th>
                        <th className="px-4 py-2.5 text-right">TDS %</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {(analytics?.fy_summary || []).map((f) => (
                        <tr key={f.financial_year}>
                          <td className="px-4 py-2.5 font-medium text-white">
                            {f.financial_year}
                            {f.is_partial_year && (
                              <span className="ml-2">
                                <StatusBadgeWithTooltip
                                  status={`Partial (${f.months_count}m)`}
                                  colorClass="bg-amber-500/20 text-amber-300"
                                  tooltip={
                                    f.missing_months && f.missing_months.length > 0
                                      ? `Missing payslip(s): ${f.missing_months.join(", ")}`
                                      : `${f.months_count} of 12 months recorded.`
                                  }
                                />
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-2.5 text-slate-300">{f.months_count}</td>
                          <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(f.total_gross)}</td>
                          <td className="px-4 py-2.5 text-right text-amber-300">{fmtINR(f.total_tds)}</td>
                          <td className="px-4 py-2.5 text-right text-sky-300">{fmtINR(f.total_epf)}</td>
                          <td className="px-4 py-2.5 text-right font-medium text-emerald-400">{fmtINR(f.total_net)}</td>
                          <td className="px-4 py-2.5 text-right text-slate-300">{f.effective_tds_pct}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <table className="w-full text-left text-sm">
                    <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
                      <tr>
                        <th className="px-4 py-2.5">Calendar Year</th>
                        <th className="px-4 py-2.5">Months</th>
                        <th className="px-4 py-2.5 text-right">Gross</th>
                        <th className="px-4 py-2.5 text-right">TDS</th>
                        <th className="px-4 py-2.5 text-right">Net Pay</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {(analytics?.calendar_year_summary || []).map((c) => (
                        <tr key={c.year}>
                          <td className="px-4 py-2.5 font-medium text-white">
                            {c.year}
                            {c.is_partial_year && (
                              <span className="ml-2">
                                <StatusBadgeWithTooltip
                                  status={`Partial (${c.months_count}m)`}
                                  colorClass="bg-amber-500/20 text-amber-300"
                                  tooltip={
                                    c.missing_months && c.missing_months.length > 0
                                      ? `Missing payslip(s): ${c.missing_months.join(", ")}`
                                      : `${c.months_count} of 12 months recorded.`
                                  }
                                />
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-2.5 text-slate-300">{c.months_count}</td>
                          <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(c.total_gross)}</td>
                          <td className="px-4 py-2.5 text-right text-amber-300">{fmtINR(c.total_tds)}</td>
                          <td className="px-4 py-2.5 text-right font-medium text-emerald-400">{fmtINR(c.total_net)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ))}
              </div>
            </>
          )}
        </div>
      )}

      {/* EARNINGS & DEDUCTIONS TAB (Phase 7) */}
      {subTab === "earnings" && analytics && (
        <div className="space-y-6">
          {/* Donut Charts for Earnings Mix & Deductions Mix */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <h3 className="mb-2 text-sm font-semibold text-white">Earnings Mix</h3>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={analytics.component_breakdown.earnings.slice(0, 7)}
                      dataKey="total_amount"
                      nameKey="name"
                      innerRadius={55}
                      outerRadius={88}
                      paddingAngle={2}
                    >
                      {analytics.component_breakdown.earnings.slice(0, 7).map((_, i) => (
                        <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} showTotal={false} />} />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <h3 className="mb-2 text-sm font-semibold text-white">Deductions Mix</h3>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={analytics.component_breakdown.deductions.slice(0, 7)}
                      dataKey="total_amount"
                      nameKey="name"
                      innerRadius={55}
                      outerRadius={88}
                      paddingAngle={2}
                    >
                      {analytics.component_breakdown.deductions.slice(0, 7).map((_, i) => (
                        <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} showTotal={false} />} />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Stacked Area Charts for Monthly Earnings & Deductions */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <h3 className="mb-4 text-sm font-semibold text-white">Monthly Earnings Composition</h3>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={analytics.monthly_series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
                    <XAxis dataKey="pay_period" stroke="#64748b" fontSize={11} minTickGap={24} />
                    <YAxis stroke="#64748b" fontSize={11} tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} />
                    <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} />} />
                    <Legend />
                    <Area type="monotone" dataKey="basic" stackId="1" name="Basic" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.6} />
                    <Area type="monotone" dataKey="hra" stackId="1" name="HRA" stroke="#818cf8" fill="#818cf8" fillOpacity={0.6} />
                    <Area type="monotone" dataKey="special_allowance" stackId="1" name="Special Allow." stroke="#34d399" fill="#34d399" fillOpacity={0.6} />
                    <Area type="monotone" dataKey="bonus" stackId="1" name="Bonus" stroke="#fbbf24" fill="#fbbf24" fillOpacity={0.7} />
                    <Area type="monotone" dataKey="other_earnings" stackId="1" name="Other / Arrears" stroke="#94a3b8" fill="#94a3b8" fillOpacity={0.5} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <h3 className="mb-4 text-sm font-semibold text-white">Monthly Deductions Trend</h3>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={analytics.monthly_series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
                    <XAxis dataKey="pay_period" stroke="#64748b" fontSize={11} minTickGap={24} />
                    <YAxis stroke="#64748b" fontSize={11} tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} />
                    <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} />} />
                    <Legend />
                    <Area type="monotone" dataKey="tds" stackId="1" name="TDS" stroke="#fbbf24" fill="#fbbf24" fillOpacity={0.65} />
                    <Area type="monotone" dataKey="epf" stackId="1" name="EPF + VPF" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.6} />
                    <Area type="monotone" dataKey="espp" stackId="1" name="ESPP" stroke="#818cf8" fill="#818cf8" fillOpacity={0.6} />
                    <Area type="monotone" dataKey="other_deductions" stackId="1" name="Other" stroke="#f472b6" fill="#f472b6" fillOpacity={0.5} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <h3 className="mb-3 text-sm font-semibold text-white">Earnings Breakdown</h3>
              <div className="space-y-2 text-sm">
                {analytics.component_breakdown.earnings.map((e) => (
                  <div key={e.category} className="flex items-center justify-between">
                    <span className="text-slate-300">{e.name}</span>
                    <span className="text-white font-medium">
                      {fmtINR(e.total_amount)} <span className="text-xs text-slate-400">({e.share_pct}%)</span>
                    </span>
                  </div>
                ))}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <h3 className="mb-3 text-sm font-semibold text-white">Deductions Breakdown</h3>
              <div className="space-y-2 text-sm">
                {analytics.component_breakdown.deductions.map((d) => (
                  <div key={d.category} className="flex items-center justify-between">
                    <span className="text-slate-300">{d.name}</span>
                    <span className="text-amber-300 font-medium">
                      {fmtINR(d.total_amount)} <span className="text-xs text-slate-400">({d.share_pct}%)</span>
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* GROWTH & CAREER TAB (Phase 8) */}
      {subTab === "growth" && analytics && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">Employers Tracked</div>
              <div className="mt-1 text-2xl font-semibold text-white">{analytics.employer_progression.length}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">Monthly Gross CAGR</div>
              <div className="mt-1 text-2xl font-semibold text-emerald-400 flex items-center gap-1.5">
                <TrendingUp className="h-5 w-5" />
                {analytics.overall_cagr_pct !== null ? `${analytics.overall_cagr_pct}%` : "N/A (<12m span)"}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">ESPP Payroll Contributions</div>
              <div className="mt-1 text-2xl font-semibold text-sky-400">
                {fmtINR(analytics.overview.total_espp_deduction)}
              </div>
            </div>
          </div>

          {/* Employer Comparison Bar Charts */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">Avg &amp; Range Monthly Pay by Employer</h3>
                <CollapseToggleButton expanded={openSections.growthEmp} onToggle={() => toggleSection("growthEmp")} />
              </div>
              {openSections.growthEmp && (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analytics.employer_progression}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
                      <XAxis dataKey="employer_name" stroke="#64748b" fontSize={12} />
                      <YAxis stroke="#64748b" fontSize={11} tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} />
                      <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} showPercent={false} showTotal={false} />} />
                      <Legend />
                      <Bar dataKey="avg_monthly_gross" name="Avg Gross/mo" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="avg_monthly_net" name="Avg Net/mo" fill="#34d399" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="min_monthly_gross" name="Min Gross/mo" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">Cumulative Earned by Employer</h3>
                <CollapseToggleButton expanded={openSections.growthEmp} onToggle={() => toggleSection("growthEmp")} />
              </div>
              {openSections.growthEmp && (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analytics.employer_progression}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
                      <XAxis dataKey="employer_name" stroke="#64748b" fontSize={12} />
                      <YAxis stroke="#64748b" fontSize={11} tickFormatter={(v) => `₹${(v / 100000).toFixed(0)}L`} />
                      <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} showPercent={false} showTotal={false} />} />
                      <Legend />
                      <Bar dataKey="total_gross" name="Total Gross" fill="#818cf8" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="total_net" name="Total Net" fill="#34d399" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>

          {/* Multi-Employer Career Gross Trajectory */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-white">Career Monthly Gross by Employer</h3>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setExcludeSpikes((v) => !v)}
                  className={`rounded-lg px-3 py-1 text-xs font-medium transition ${
                    excludeSpikes
                      ? "bg-sky-600 text-white"
                      : "border border-slate-700 text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  {excludeSpikes ? "Base Gross (Spikes Hidden)" : "Hide Bonus / Arrears Spikes"}
                </button>
                <CollapseToggleButton expanded={openSections.growthChart} onToggle={() => toggleSection("growthChart")} />
              </div>
            </div>
            {openSections.growthChart && (
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={employerTrajectory.data}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
                    <XAxis dataKey="pay_period" stroke="#64748b" fontSize={11} minTickGap={24} />
                    <YAxis stroke="#64748b" fontSize={11} tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} />
                    <Tooltip content={<ChartTooltip formatValue={(v) => fmtINR(v)} showPercent={false} showTotal={false} />} />
                    <Legend />
                    {employerTrajectory.empNames.map((empName, i) => (
                      <Area
                        key={empName}
                        type="monotone"
                        dataKey={empName}
                        name={empName}
                        stroke={PIE_COLORS[i % PIE_COLORS.length]}
                        fill={PIE_COLORS[i % PIE_COLORS.length]}
                        fillOpacity={0.25}
                        strokeWidth={2}
                        connectNulls={false}
                      />
                    ))}
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
            <h3 className="mb-4 text-sm font-semibold text-white">Take-Home % Trajectory</h3>
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={analytics.monthly_series}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" strokeOpacity={0.35} />
                  <XAxis dataKey="pay_period" stroke="#64748b" fontSize={11} minTickGap={24} />
                  <YAxis stroke="#64748b" fontSize={12} domain={[0, 100]} tickFormatter={(v) => `${v}%`} />
                  <Tooltip content={<ChartTooltip formatValue={(v) => `${v.toFixed(1)}%`} showPercent={false} showTotal={false} />} />
                  <Line type="monotone" dataKey="take_home_pct" name="Take-Home %" stroke="#34d399" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
            {analytics.employer_progression.map((ep, idx) => {
              const accentColor = PIE_COLORS[idx % PIE_COLORS.length];
              const takeHomePct = ep.take_home_pct ?? (ep.total_gross > 0 ? Math.round((ep.total_net / ep.total_gross) * 1000) / 10 : 0);
              const taxPct = ep.effective_tax_pct ?? (ep.total_gross > 0 && ep.total_tds ? Math.round((ep.total_tds / ep.total_gross) * 1000) / 10 : 0);
              const otherDedPct = Math.max(0, Math.round((100 - takeHomePct - taxPct) * 10) / 10);
              return (
                <div
                  key={ep.employer_id}
                  className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden flex flex-col justify-between"
                  style={{ borderTopColor: accentColor, borderTopWidth: "3px" }}
                >
                  <div className="p-4 space-y-4">
                    {/* Card Header */}
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2 font-semibold text-white text-base">
                          <Building2 className="h-4 w-4 shrink-0" style={{ color: accentColor }} />
                          <span>{ep.employer_name}</span>
                        </div>
                        <div className="mt-1 text-xs text-slate-400">
                          {ep.first_period} → {ep.last_period} ·{" "}
                          <span className="font-medium text-slate-200">{ep.months_count} months</span>
                        </div>
                      </div>
                      <div className="flex flex-col items-end gap-1">
                        <span className="rounded-full bg-emerald-500/15 border border-emerald-500/30 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
                          {takeHomePct.toFixed(1)}% Take-Home
                        </span>
                        {ep.cagr_pct !== undefined && ep.cagr_pct !== null && (
                          <span className="rounded-full bg-sky-500/15 border border-sky-500/30 px-2 py-0.5 text-[11px] font-medium text-sky-300">
                            {ep.cagr_pct >= 0 ? "+" : ""}{ep.cagr_pct}% CAGR
                          </span>
                        )}
                      </div>
                    </div>

                    {/* Designation Progression */}
                    {ep.designations.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5 text-xs">
                        {ep.designations.map((d, di) => (
                          <div key={d} className="flex items-center gap-1.5">
                            <span className="rounded-md bg-slate-800/80 border border-slate-700/70 px-2 py-0.5 text-sky-300 font-medium">
                              {d}
                            </span>
                            {di < ep.designations.length - 1 && <span className="text-slate-500">→</span>}
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Primary Averages & Totals */}
                    <div className="grid grid-cols-2 gap-3 rounded-lg bg-slate-950/50 border border-slate-800/80 p-3 text-xs">
                      <div>
                        <div className="text-slate-400">Avg Gross / mo</div>
                        <div className="mt-0.5 text-sm font-semibold text-white">{fmtINR(ep.avg_monthly_gross)}</div>
                      </div>
                      <div>
                        <div className="text-slate-400">Avg Net / mo</div>
                        <div className="mt-0.5 text-sm font-semibold text-emerald-400">{fmtINR(ep.avg_monthly_net)}</div>
                      </div>
                      <div>
                        <div className="text-slate-400">Total Gross Earned</div>
                        <div className="mt-0.5 font-semibold text-white">{fmtINR(ep.total_gross)}</div>
                      </div>
                      <div>
                        <div className="text-slate-400">Total Net Take-Home</div>
                        <div className="mt-0.5 font-semibold text-emerald-300">{fmtINR(ep.total_net)}</div>
                      </div>
                    </div>

                    {/* Monthly Range & Tenure Growth */}
                    <div className="grid grid-cols-2 gap-3 text-xs">
                      <div>
                        <div className="text-slate-400">Monthly Gross Range</div>
                        <div className="mt-0.5 font-medium text-slate-200">
                          {fmtINR(ep.min_monthly_gross)} – {fmtINR(ep.max_monthly_gross)}
                        </div>
                      </div>
                      {ep.first_monthly_gross !== undefined && ep.last_monthly_gross !== undefined && (
                        <div>
                          <div className="text-slate-400 flex items-center gap-1.5">
                            <span>Start → Latest</span>
                            {ep.tenure_growth_pct !== undefined && ep.tenure_growth_pct !== null && (
                              <span
                                className={`font-semibold ${
                                  ep.tenure_growth_pct >= 0 ? "text-emerald-400" : "text-amber-400"
                                }`}
                              >
                                ({ep.tenure_growth_pct >= 0 ? "+" : ""}{ep.tenure_growth_pct}%)
                              </span>
                            )}
                          </div>
                          <div className="mt-0.5 font-medium text-slate-200">
                            {fmtINR(ep.first_monthly_gross)} → {fmtINR(ep.last_monthly_gross)}
                          </div>
                        </div>
                      )}
                    </div>

                    {/* Tax, EPF, ESPP & Bonus Breakdown */}
                    <div className="grid grid-cols-2 gap-2 border-t border-slate-800/80 pt-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="text-slate-400">TDS ({taxPct.toFixed(1)}%)</span>
                        <span className="font-medium text-amber-300">{fmtINR(ep.total_tds ?? 0)}</span>
                      </div>
                      <div className="flex items-center justify-between">
                        <span className="text-slate-400">EPF + VPF</span>
                        <span className="font-medium text-sky-300">{fmtINR(ep.total_epf ?? 0)}</span>
                      </div>
                      {(ep.total_espp ?? 0) > 0 && (
                        <div className="flex items-center justify-between">
                          <span className="text-slate-400">ESPP</span>
                          <span className="font-medium text-indigo-300">{fmtINR(ep.total_espp ?? 0)}</span>
                        </div>
                      )}
                      {(ep.total_bonus ?? 0) > 0 && (
                        <div className="flex items-center justify-between">
                          <span className="text-slate-400">Bonuses</span>
                          <span className="font-medium text-emerald-300">{fmtINR(ep.total_bonus ?? 0)}</span>
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Gross Allocation Bar */}
                  <div className="px-4 pb-3 pt-1">
                    <div className="flex h-2 w-full overflow-hidden rounded-full bg-slate-800">
                      <div
                        className="bg-emerald-400"
                        style={{ width: `${Math.min(100, takeHomePct)}%` }}
                        title={`Net Take-Home: ${takeHomePct.toFixed(1)}%`}
                      />
                      <div
                        className="bg-amber-400"
                        style={{ width: `${Math.min(100 - takeHomePct, taxPct)}%` }}
                        title={`Income Tax (TDS): ${taxPct.toFixed(1)}%`}
                      />
                      <div
                        className="bg-sky-400"
                        style={{ width: `${Math.max(0, otherDedPct)}%` }}
                        title={`EPF / ESPP / Other Deductions: ${otherDedPct.toFixed(1)}%`}
                      />
                    </div>
                    <div className="mt-1.5 flex items-center justify-between text-[10px] text-slate-400">
                      <span className="flex items-center gap-1">
                        <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-400" />
                        Net {takeHomePct.toFixed(1)}%
                      </span>
                      <span className="flex items-center gap-1">
                        <span className="inline-block h-1.5 w-1.5 rounded-full bg-amber-400" />
                        Tax {taxPct.toFixed(1)}%
                      </span>
                      <span className="flex items-center gap-1">
                        <span className="inline-block h-1.5 w-1.5 rounded-full bg-sky-400" />
                        EPF/ESPP/Other {otherDedPct.toFixed(1)}%
                      </span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* TAX & TOTAL COMP TAB (Phases 10 & 11) */}
      {subTab === "tax_comp" && insights && (
        <div className="space-y-6">
          <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
            {insights.tax.disclaimer}
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
            <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
              <span className="text-sm font-semibold text-white">
                Financial Year Salary Tax &amp; Perquisites Summary
              </span>
              <button
                onClick={() =>
                  downloadCsv("salary_tax_summary.csv", insights.tax.by_financial_year, [
                    { header: "FY", value: (r) => r.financial_year },
                    { header: "Months", value: (r) => r.months_count },
                    { header: "Cash Gross", value: (r) => r.gross_earnings },
                    { header: "Stock Perqs (RSU+ESPP)", value: (r) => r.non_cash_perquisites },
                    { header: "Total TDS", value: (r) => r.tds_deducted },
                    { header: "RSU Tax Adj", value: (r) => r.rsu_withholding_adjustment ?? 0 },
                    { header: "Cash TDS", value: (r) => r.cash_tds_paid ?? r.tds_deducted },
                    { header: "Effective Tax %", value: (r) => r.effective_tds_pct },
                    { header: "Professional Tax", value: (r) => r.professional_tax },
                    { header: "Employer PF", value: (r) => r.employer_contributions },
                  ])
                }
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
              >
                <Download className="h-3.5 w-3.5" /> Export Tax CSV
              </button>
            </div>
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">FY</th>
                  <th className="px-4 py-2.5 text-right">Cash Gross</th>
                  <th className="px-4 py-2.5 text-right">Stock Perqs</th>
                  <th className="px-4 py-2.5 text-right">Total TDS</th>
                  <th className="px-4 py-2.5 text-right">RSU Tax Adj</th>
                  <th className="px-4 py-2.5 text-right">Cash TDS</th>
                  <th className="px-4 py-2.5 text-right">Eff. Tax %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {insights.tax.by_financial_year.map((row) => (
                  <tr key={row.financial_year}>
                    <td className="px-4 py-2.5 font-medium text-white">{row.financial_year}</td>
                    <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(row.gross_earnings)}</td>
                    <td className="px-4 py-2.5 text-right text-sky-300">{fmtINR(row.non_cash_perquisites)}</td>
                    <td className="px-4 py-2.5 text-right text-amber-300">{fmtINR(row.tds_deducted)}</td>
                    <td className="px-4 py-2.5 text-right text-emerald-400">{fmtINR(row.rsu_withholding_adjustment ?? 0)}</td>
                    <td className="px-4 py-2.5 text-right text-amber-300">{fmtINR(row.cash_tds_paid ?? row.tds_deducted)}</td>
                    <td className="px-4 py-2.5 text-right text-slate-300">{row.effective_tds_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
              <div>
                <div className="text-sm font-semibold text-white">Total Compensation (Cash + Employer PF + RSU)</div>
                <div className="text-xs text-slate-400 mt-0.5">{insights.total_compensation.rules_note}</div>
              </div>
              <button
                onClick={() =>
                  downloadCsv("total_compensation.csv", insights.total_compensation.by_financial_year, [
                    { header: "FY", value: (r) => r.financial_year },
                    { header: "Cash Salary", value: (r) => r.fixed_and_other_cash },
                    { header: "Cash Bonus", value: (r) => r.cash_bonus },
                    { header: "Employer PF", value: (r) => r.employer_contributions },
                    { header: "RSU Vested INR", value: (r) => r.rsu_vested_cost_basis_inr },
                    { header: "ESPP Contrib", value: (r) => r.espp_payroll_deductions },
                    { header: "Total Comp INR", value: (r) => r.total_compensation_inr },
                  ])
                }
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
              >
                <Download className="h-3.5 w-3.5" /> Export Total Comp CSV
              </button>
            </div>
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">FY</th>
                  <th className="px-4 py-2.5 text-right">Cash Salary</th>
                  <th className="px-4 py-2.5 text-right">Cash Bonus</th>
                  <th className="px-4 py-2.5 text-right">Employer PF</th>
                  <th className="px-4 py-2.5 text-right">RSU Perq (INR)</th>
                  <th className="px-4 py-2.5 text-right">ESPP Disc. Perq</th>
                  <th className="px-4 py-2.5 text-right">ESPP Contrib.</th>
                  <th className="px-4 py-2.5 text-right">Total Comp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {insights.total_compensation.by_financial_year.map((row) => (
                  <tr key={row.financial_year}>
                    <td className="px-4 py-2.5 font-medium text-white">{row.financial_year}</td>
                    <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(row.fixed_and_other_cash)}</td>
                    <td className="px-4 py-2.5 text-right text-sky-300">{fmtINR(row.cash_bonus)}</td>
                    <td className="px-4 py-2.5 text-right text-slate-300">{fmtINR(row.employer_contributions)}</td>
                    <td className="px-4 py-2.5 text-right text-indigo-300">{fmtINR(row.rsu_vested_cost_basis_inr)}</td>
                    <td className="px-4 py-2.5 text-right text-sky-300">{fmtINR(row.espp_perquisite_value ?? 0)}</td>
                    <td className="px-4 py-2.5 text-right text-slate-400">{fmtINR(row.espp_payroll_deductions)}</td>
                    <td className="px-4 py-2.5 text-right font-semibold text-emerald-400">{fmtINR(row.total_compensation_inr)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {insights.epf_cross_verification && insights.epf_cross_verification.length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
                <div>
                  <div className="text-sm font-semibold text-white">EPF Cross-Verification (Payslips vs EPF Passbook)</div>
                  <div className="text-xs text-slate-400 mt-0.5">
                    Compares payslip-reported Employee &amp; Employer PF against EPF passbook deposits.
                  </div>
                </div>
                <button
                  onClick={handleBackfillEpf}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-sky-600/50 bg-sky-600/15 px-3 py-1.5 text-xs font-medium text-sky-300 hover:bg-sky-600/25"
                >
                  <RefreshCw className="h-3.5 w-3.5" /> Backfill Missing Employer PF (FY23-24+)
                </button>
              </div>
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="px-4 py-2.5">FY</th>
                    <th className="px-4 py-2.5 text-right">Payslip EE PF</th>
                    <th className="px-4 py-2.5 text-right">Passbook EE PF</th>
                    <th className="px-4 py-2.5 text-right">Payslip ER PF</th>
                    <th className="px-4 py-2.5 text-right">Passbook ER PF</th>
                    <th className="px-4 py-2.5">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {insights.epf_cross_verification.map((row) => (
                    <tr key={row.financial_year}>
                      <td className="px-4 py-2.5 font-medium text-white">{row.financial_year}</td>
                      <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(row.payslip_ee_epf)}</td>
                      <td className="px-4 py-2.5 text-right text-sky-300">{fmtINR(row.passbook_ee_epf)}</td>
                      <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(row.payslip_er_epf)}</td>
                      <td className="px-4 py-2.5 text-right text-sky-300">{fmtINR(row.passbook_er_epf)}</td>
                      <td className="px-4 py-2.5">
                        <StatusBadgeWithTooltip
                          status={row.status}
                          colorClass={
                            row.status === "MATCHED"
                              ? "bg-emerald-500/20 text-emerald-300"
                              : row.status === "EE_MATCHED_ER_NOT_ON_PAYSLIP"
                              ? "bg-sky-500/20 text-sky-300"
                              : "bg-amber-500/20 text-amber-300"
                          }
                          tooltip={
                            row.status === "MATCHED"
                              ? `Employee PF (diff ${fmtINR(row.ee_diff)}) and Employer PF (diff ${fmtINR(row.er_diff)}) match EPF passbook.`
                              : row.status === "EE_MATCHED_ER_NOT_ON_PAYSLIP"
                              ? `Employee PF matches passbook (diff ${fmtINR(row.ee_diff)}). Employer PF (${fmtINR(row.passbook_er_epf)}) is in EPF passbook but not printed on payslip.`
                              : row.status === "VARIANCE"
                              ? `Mismatch vs EPF passbook: EE diff ${fmtINR(row.ee_diff)}, ER diff ${fmtINR(row.er_diff)}. Often due to missing monthly payslips or unimported passbook months.`
                              : row.status === "EPF_PASSBOOK_ONLY"
                              ? `EPF passbook has ${fmtINR(row.passbook_ee_epf)} EE + ${fmtINR(row.passbook_er_epf)} ER, but no payslips are uploaded for this FY.`
                              : "No EPF passbook entries found for this FY."
                          }
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* RSU / FOREIGN STOCKS RECONCILIATION TAB */}
      {subTab === "rsu_recon" && rsuRecon && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">Payslip RSU Perquisite (INR)</div>
              <div className="mt-1 text-2xl font-semibold text-white">
                {fmtINR(rsuRecon.summary.total_payslip_rsu_inr)}
              </div>
              <div className="mt-1 text-xs text-amber-300">
                RSU Tax Withheld: {fmtINR(rsuRecon.summary.total_payslip_rsu_tax_inr)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">Foreign Stocks RSU Lots (INR)</div>
              <div className="mt-1 text-2xl font-semibold text-sky-400">
                {fmtINR(rsuRecon.summary.total_us_lots_rsu_inr)}
              </div>
              <div className="mt-1 text-xs text-slate-400">
                USD Cost Basis: ${rsuRecon.summary.total_us_lots_rsu_usd.toLocaleString("en-US")}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">ESPP Taxable vs Foreign Lots</div>
              <div className="mt-1 text-2xl font-semibold text-indigo-300">
                {fmtINR(rsuRecon.summary.total_payslip_espp_taxable_inr)}
              </div>
              <div className="mt-1 text-xs text-slate-400">
                US ESPP Lots (INR): {fmtINR(rsuRecon.summary.total_us_lots_espp_inr)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">Reconciliation Summary</div>
              <div className="mt-1 text-lg font-semibold text-emerald-400">
                {rsuRecon.summary.matched} Matched / {rsuRecon.summary.sell_to_cover_variance} Net-of-Tax
              </div>
              <div className="mt-1 text-xs text-slate-400">
                Variance: {rsuRecon.summary.variance} | Payslip-Only: {rsuRecon.summary.payslip_only} | Lots-Only: {rsuRecon.summary.us_lots_only}
              </div>
            </div>
          </div>

          {/* FY RSU Reconciliation Table */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
            <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
              <span className="text-sm font-semibold text-white">
                Financial Year RSU &amp; ESPP Reconciliation
              </span>
              <CollapseToggleButton expanded={openSections.rsuFyTable} onToggle={() => toggleSection("rsuFyTable")} />
            </div>
            {openSections.rsuFyTable && (
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="px-4 py-2.5">FY</th>
                    <th className="px-4 py-2.5 text-right">Payslip RSU (INR)</th>
                    <th className="px-4 py-2.5 text-right">Payslip RSU Tax</th>
                    <th className="px-4 py-2.5 text-right">US Lots RSU (USD)</th>
                    <th className="px-4 py-2.5 text-right">US Lots RSU (INR)</th>
                    <th className="px-4 py-2.5 text-right">RSU Diff (INR)</th>
                    <th className="px-4 py-2.5 text-right">ESPP Lots (INR)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {rsuRecon.fy_summary.map((row) => (
                    <tr key={row.financial_year}>
                      <td className="px-4 py-2.5 font-medium text-white">{row.financial_year}</td>
                      <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(row.payslip_rsu_inr)}</td>
                      <td className="px-4 py-2.5 text-right text-amber-300">{fmtINR(row.payslip_rsu_tax_inr)}</td>
                      <td className="px-4 py-2.5 text-right text-slate-300">${row.us_lots_rsu_usd.toLocaleString("en-US")}</td>
                      <td className="px-4 py-2.5 text-right text-sky-300">{fmtINR(row.us_lots_rsu_inr)}</td>
                      <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(row.rsu_diff_inr)}</td>
                      <td className="px-4 py-2.5 text-right text-indigo-300">{fmtINR(row.us_lots_espp_inr)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          {/* Monthly RSU & Foreign Stocks Reconciliation Table */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
              <span className="text-sm font-semibold text-white">
                Monthly Vesting &amp; Purchase Reconciliation ({filteredRsuReconItems.length} rows)
              </span>
              <div className="flex items-center gap-2">
                <select
                  value={rsuReconStatusFilter}
                  onChange={(e) => setRsuReconStatusFilter(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
                >
                  <option value="ALL">All Statuses</option>
                  <option value="MATCHED">MATCHED</option>
                  <option value="SELL_TO_COVER_VARIANCE">SELL_TO_COVER_VARIANCE</option>
                  <option value="VARIANCE">VARIANCE</option>
                  <option value="PAYSLIP_ONLY">PAYSLIP_ONLY</option>
                  <option value="US_LOTS_ONLY">US_LOTS_ONLY</option>
                </select>
                <button
                  onClick={() =>
                    downloadCsv("rsu_stock_reconciliation.csv", filteredRsuReconItems, [
                      { header: "Period", value: (r) => r.pay_period },
                      { header: "FY", value: (r) => r.financial_year },
                      { header: "Symbols", value: (r) => r.symbols },
                      { header: "Payslip RSU INR", value: (r) => r.payslip_rsu_inr },
                      { header: "Payslip RSU Tax INR", value: (r) => r.payslip_rsu_tax_inr },
                      { header: "US Lots RSU USD", value: (r) => r.us_lots_rsu_usd },
                      { header: "US Lots RSU INR", value: (r) => r.us_lots_rsu_inr },
                      { header: "Avg FX Rate", value: (r) => r.avg_fx_rate ?? "" },
                      { header: "Status", value: (r) => r.status },
                    ])
                  }
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
                >
                  <Download className="h-3.5 w-3.5" /> Export RSU Recon CSV
                </button>
                <CollapseToggleButton expanded={openSections.rsuMonthlyTable} onToggle={() => toggleSection("rsuMonthlyTable")} />
              </div>
            </div>
            {openSections.rsuMonthlyTable && (
              <div className="p-4 pt-0">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
                    <tr>
                      <th className="px-3 py-2.5">Period</th>
                      <th className="px-3 py-2.5">Symbol(s)</th>
                      <th className="px-3 py-2.5 text-right">Post-Tax RSU</th>
                      <th className="px-3 py-2.5 text-right">US RSU (INR)</th>
                      <th className="px-3 py-2.5 text-right">RSU Diff</th>
                      <th className="px-3 py-2.5 text-right">ESPP 6M Ded</th>
                      <th className="px-3 py-2.5 text-right">US ESPP (INR)</th>
                      <th className="px-3 py-2.5 text-right">FX</th>
                      <th className="px-3 py-2.5">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {rsuReconPag.pageItems.map((row) => (
                      <tr key={row.pay_period}>
                        <td className="px-3 py-2.5 font-medium text-white">{row.pay_period}</td>
                        <td className="px-3 py-2.5 text-slate-300">{row.symbols}</td>
                        <td className="px-3 py-2.5 text-right text-slate-200">{fmtINR(row.payslip_net_rsu_after_tax_inr)}</td>
                        <td className="px-3 py-2.5 text-right text-sky-300">{fmtINR(row.us_lots_rsu_inr)}</td>
                        <td className="px-3 py-2.5 text-right text-amber-300">{fmtINR(row.post_tax_rsu_diff_inr ?? 0)}</td>
                        <td className="px-3 py-2.5 text-right text-indigo-300">{fmtINR(row.payslip_espp_6m_deductions_inr ?? 0)}</td>
                        <td className="px-3 py-2.5 text-right text-sky-300">{fmtINR(row.us_lots_espp_inr)}</td>
                        <td className="px-3 py-2.5 text-right text-slate-400">{row.avg_fx_rate ?? "-"}</td>
                        <td className="px-3 py-2.5">
                          <StatusBadgeWithTooltip
                            status={row.status}
                            colorClass={
                              row.status === "MATCHED"
                                ? "bg-emerald-500/20 text-emerald-300"
                                : row.status === "SELL_TO_COVER_VARIANCE"
                                ? "bg-sky-500/20 text-sky-300"
                                : row.status === "VARIANCE"
                                ? "bg-amber-500/20 text-amber-300"
                                : "bg-slate-800 text-slate-300"
                            }
                            tooltip={
                              row.status === "SELL_TO_COVER_VARIANCE"
                                ? `Net shares in US broker match Post-Tax RSU (${fmtINR(row.payslip_net_rsu_after_tax_inr)} vs ${fmtINR(row.us_lots_rsu_inr)}, diff ${fmtINR(row.post_tax_rsu_diff_inr ?? 0)}). ${fmtINR(row.payslip_rsu_tax_inr)} was sold-to-cover tax.`
                                : row.status === "MATCHED"
                                ? `Payslip value matches US Stock lots (${fmtINR(row.us_lots_rsu_inr || row.us_lots_espp_inr)}) within FX/rounding tolerance.`
                                : row.status === "VARIANCE"
                                ? `Post-Tax RSU (${fmtINR(row.payslip_net_rsu_after_tax_inr)}) differs from US RSU lots (${fmtINR(row.us_lots_rsu_inr)}) by ${fmtINR(row.post_tax_rsu_diff_inr ?? 0)}. Check for sold/missing RSU lots or partial ESPP cycle.`
                                : row.status === "PAYSLIP_ONLY"
                                ? `Payslip reports ${fmtINR(row.payslip_rsu_inr)} RSU / ${fmtINR(row.payslip_espp_taxable_inr)} ESPP perq, but no matching lot is in Foreign Stocks for this month.`
                                : `Foreign Stocks has ${fmtINR(row.us_lots_rsu_inr || row.us_lots_espp_inr)} acquired in this month, but no RSU/ESPP Table 3 perquisite was printed on the payslip.`
                            }
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <TablePagination
                  page={rsuReconPag.page}
                  pageSize={rsuReconPag.pageSize}
                  totalPages={rsuReconPag.totalPages}
                  totalItems={rsuReconPag.totalItems}
                  startIdx={rsuReconPag.startIdx}
                  endIdx={rsuReconPag.endIdx}
                  onPageChange={rsuReconPag.setPage}
                  onPageSizeChange={rsuReconPag.setPageSize}
                />
              </div>
            )}
          </div>
        </div>
      )}

      {/* ANOMALIES TAB (Phase 12) */}
      {subTab === "anomalies" && insights && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-white">
              Detected Salary Anomalies &amp; Review Signals ({filteredAnomalies.length})
            </h3>
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={anomSeverityFilter}
                onChange={(e) => setAnomSeverityFilter(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
              >
                <option value="ALL">All Severities</option>
                <option value="HIGH">HIGH</option>
                <option value="MEDIUM">MEDIUM</option>
                <option value="LOW">LOW</option>
              </select>
              <select
                value={anomStatusFilter}
                onChange={(e) => setAnomStatusFilter(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
              >
                <option value="ALL">All Statuses</option>
                <option value="OPEN">OPEN</option>
                <option value="ACKNOWLEDGED">ACKNOWLEDGED</option>
                <option value="RESOLVED">RESOLVED</option>
              </select>
              <button
                onClick={() =>
                  downloadCsv("salary_anomalies.csv", filteredAnomalies, [
                    { header: "Period", value: (a) => a.pay_period || "" },
                    { header: "Employer", value: (a) => a.employer_name || "" },
                    { header: "Severity", value: (a) => a.severity },
                    { header: "Status", value: (a) => a.status },
                    { header: "Title", value: (a) => a.title },
                    { header: "Description", value: (a) => a.description },
                    { header: "Notes", value: (a) => a.resolution_notes || "" },
                  ])
                }
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
              >
                <Download className="h-3.5 w-3.5" /> Export CSV
              </button>
              <CollapseToggleButton expanded={openSections.anomList} onToggle={() => toggleSection("anomList")} />
            </div>
          </div>

          {openSections.anomList && (filteredAnomalies.length === 0 ? (
            <div className="py-8 text-center text-sm text-emerald-400">
              No salary anomalies match the current filters.
            </div>
          ) : (
            <div className="space-y-2">
              {anomPag.pageItems.map((a, idx) => (
                <div key={idx} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 flex flex-wrap items-start justify-between gap-4">
                  <div className="space-y-1 flex-1 min-w-[240px]">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-white">{a.title}</span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                          a.status === "RESOLVED"
                            ? "bg-emerald-500/20 text-emerald-300"
                            : a.status === "ACKNOWLEDGED"
                            ? "bg-sky-500/20 text-sky-300"
                            : "bg-slate-800 text-slate-300"
                        }`}
                      >
                        {a.status}
                      </span>
                    </div>
                    <div className="text-xs text-slate-400">{a.description}</div>
                    <input
                      type="text"
                      placeholder="Add resolution note..."
                      value={anomalyNotes[a.issue_key] ?? a.resolution_notes ?? ""}
                      onChange={(e) => setAnomalyNotes((prev) => ({ ...prev, [a.issue_key]: e.target.value }))}
                      className="mt-1.5 w-full max-w-md rounded border border-slate-800 bg-slate-900 px-2 py-1 text-xs text-slate-200 placeholder:text-slate-500"
                    />
                  </div>
                  <div className="flex items-center gap-2">
                    <span
                      className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium ${
                        a.severity === "HIGH"
                          ? "bg-rose-500/20 text-rose-300"
                          : a.severity === "MEDIUM"
                          ? "bg-amber-500/20 text-amber-300"
                          : "bg-sky-500/20 text-sky-300"
                      }`}
                    >
                      {a.severity}
                    </span>
                    {a.status !== "ACKNOWLEDGED" && (
                      <button
                        onClick={() => handleAnomalyStatus(a, "ACKNOWLEDGED")}
                        className="rounded border border-slate-700 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
                      >
                        Acknowledge
                      </button>
                    )}
                    {a.status !== "RESOLVED" && (
                      <button
                        onClick={() => handleAnomalyStatus(a, "RESOLVED")}
                        className="rounded border border-emerald-700/60 bg-emerald-600/20 px-2 py-1 text-[11px] text-emerald-300 hover:bg-emerald-600/30"
                      >
                        Resolve
                      </button>
                    )}
                  </div>
                </div>
              ))}
              <TablePagination
                page={anomPag.page}
                pageSize={anomPag.pageSize}
                totalPages={anomPag.totalPages}
                totalItems={anomPag.totalItems}
                startIdx={anomPag.startIdx}
                endIdx={anomPag.endIdx}
                onPageChange={anomPag.setPage}
                onPageSizeChange={anomPag.setPageSize}
              />
            </div>
          ))}
        </div>
      )}

      {/* BANK RECONCILIATION TAB (Phase 9) */}
      {subTab === "reconciliation" && recon && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">Matched</div>
              <div className="mt-1 text-2xl font-semibold text-emerald-400">{recon.summary.matched}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">Timing Diff</div>
              <div className="mt-1 text-2xl font-semibold text-sky-400">{recon.summary.matched_with_timing_diff}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">Amount Mismatch</div>
              <div className="mt-1 text-2xl font-semibold text-amber-300">{recon.summary.amount_mismatch}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">Missing Bank Credit</div>
              <div className="mt-1 text-2xl font-semibold text-rose-400">{recon.summary.missing_bank_credit}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-xs text-slate-400">Missing Payslip</div>
              <div className="mt-1 text-2xl font-semibold text-amber-300">{recon.summary.unmatched_salary_credits}</div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
              <span className="text-sm font-semibold text-white">
                Payslip Net Pay vs Bank Credits ({filteredReconItems.length} rows)
              </span>
              <div className="flex items-center gap-2">
                <select
                  value={reconStatusFilter}
                  onChange={(e) => setReconStatusFilter(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-white"
                >
                  <option value="ALL">All Statuses</option>
                  <option value="MATCHED">MATCHED</option>
                  <option value="MATCHED_WITH_TIMING_DIFF">MATCHED_WITH_TIMING_DIFF</option>
                  <option value="AMOUNT_MISMATCH">AMOUNT_MISMATCH</option>
                  <option value="MISSING_BANK_CREDIT">MISSING_BANK_CREDIT</option>
                </select>
                <button
                  onClick={() =>
                    downloadCsv("salary_bank_reconciliation.csv", filteredReconItems, [
                      { header: "Period", value: (r) => r.pay_period },
                      { header: "Employer", value: (r) => r.employer_name },
                      { header: "Net Payslip", value: (r) => r.net_salary },
                      { header: "Bank Date", value: (r) => r.bank_date || "" },
                      { header: "Bank Name", value: (r) => r.bank_name || "" },
                      { header: "Bank Credit", value: (r) => r.bank_credit ?? "" },
                      { header: "Amount Diff", value: (r) => r.amount_diff ?? "" },
                      { header: "Status", value: (r) => r.status },
                    ])
                  }
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
                >
                  <Download className="h-3.5 w-3.5" /> Export Recon CSV
                </button>
                <CollapseToggleButton expanded={openSections.reconTable} onToggle={() => toggleSection("reconTable")} />
              </div>
            </div>
            {openSections.reconTable && (
            <div className="p-4 pt-0">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-950/60 text-xs uppercase text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Period</th>
                  <th className="px-4 py-2.5">Employer</th>
                  <th className="px-4 py-2.5 text-right">Net Payslip</th>
                  <th className="px-4 py-2.5">Bank Date</th>
                  <th className="px-4 py-2.5 text-right">Bank Credit</th>
                  <th className="px-4 py-2.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {reconPag.pageItems.map((row) => (
                  <tr key={row.salary_record_id}>
                    <td className="px-4 py-2.5 font-medium text-white">{row.pay_period}</td>
                    <td className="px-4 py-2.5 text-slate-300">{row.employer_name}</td>
                    <td className="px-4 py-2.5 text-right text-slate-200">{fmtINR(row.net_salary)}</td>
                    <td className="px-4 py-2.5 text-slate-300">
                      {row.bank_date ? `${row.bank_date} (${row.bank_name})` : "-"}
                    </td>
                    <td className="px-4 py-2.5 text-right text-emerald-400">
                      {row.bank_credit !== null ? fmtINR(row.bank_credit) : "-"}
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadgeWithTooltip
                        status={row.status}
                        colorClass={
                          row.status === "MATCHED"
                            ? "bg-emerald-500/20 text-emerald-300"
                            : row.status === "MATCHED_WITH_TIMING_DIFF"
                            ? "bg-sky-500/20 text-sky-300"
                            : row.status === "AMOUNT_MISMATCH"
                            ? "bg-amber-500/20 text-amber-300"
                            : "bg-rose-500/20 text-rose-300"
                        }
                        tooltip={
                          row.status === "MATCHED"
                            ? `Exact bank credit match (${row.bank_date}, diff ${fmtINR(row.amount_diff ?? 0)}).`
                            : row.status === "MATCHED_WITH_TIMING_DIFF"
                            ? `Amount matches (${fmtINR(row.bank_credit)}), credited ${row.timing_diff_days ?? 0} day(s) from month-end (${row.bank_date}).`
                            : row.status === "AMOUNT_MISMATCH"
                            ? `Employer credit found on ${row.bank_date} (${fmtINR(row.bank_credit)}), but differs from net payslip by ${fmtINR(row.amount_diff ?? 0)}.`
                            : `No matching bank credit found around month-end. Check if bank statement for this period is imported.`
                        }
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <TablePagination
              page={reconPag.page}
              pageSize={reconPag.pageSize}
              totalPages={reconPag.totalPages}
              totalItems={reconPag.totalItems}
              startIdx={reconPag.startIdx}
              endIdx={reconPag.endIdx}
              onPageChange={reconPag.setPage}
              onPageSizeChange={reconPag.setPageSize}
            />
            </div>
            )}
          </div>
        </div>
      )}

      {/* UPLOAD & REVIEW TAB (Phase 4) */}
      {subTab === "upload" && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-5">
          <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-700 bg-slate-950/50 p-8 text-center">
            <Upload className="h-8 w-8 text-sky-400 mb-2" />
            <div className="text-sm font-medium text-white">
              Select one or more PDF payslips to parse &amp; validate locally
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Files are parsed locally and staged for review before saving to PostgreSQL.
            </p>
            <label className="mt-4 cursor-pointer rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500">
              {uploading ? "Parsing..." : "Choose PDF Files"}
              <input
                type="file"
                accept=".pdf"
                multiple
                className="hidden"
                disabled={uploading}
                onChange={(e) => handleFilesSelected(e.target.files)}
              />
            </label>
          </div>

          {stagedItems.length > 0 && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">
                  Staged Parse Preview ({stagedItems.length} file(s))
                </h3>
                <div className="flex gap-2">
                  <button
                    onClick={handleDiscard}
                    className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
                  >
                    Discard Batch
                  </button>
                  <button
                    onClick={handleCommit}
                    disabled={committing}
                    className="rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                  >
                    {committing ? "Saving..." : "Approve & Save Valid Payslips"}
                  </button>
                </div>
              </div>

              {stagedItems.map((item, idx) => (
                <div key={idx} className="rounded-lg border border-slate-800 bg-slate-950/70 p-4 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <FileText className="h-4 w-4 text-sky-400" />
                      <span className="font-medium text-white text-sm">{item.filename}</span>
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                        {item.format_id || "unknown"}
                      </span>
                    </div>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${
                        item.status === "PARSED_OK"
                          ? "bg-emerald-500/20 text-emerald-300"
                          : item.status === "PARSED_WITH_WARNINGS"
                          ? "bg-amber-500/20 text-amber-300"
                          : "bg-rose-500/20 text-rose-300"
                      }`}
                    >
                      {item.status === "PARSED_OK" ? (
                        <CheckCircle2 className="h-3.5 w-3.5" />
                      ) : (
                        <AlertTriangle className="h-3.5 w-3.5" />
                      )}
                      {item.status}
                    </span>
                  </div>

                  {item.metadata && (
                    <div className="grid grid-cols-2 gap-2 text-xs text-slate-300 sm:grid-cols-5 pt-1 items-center">
                      <div>Employer: <span className="text-white">{item.metadata.employer_name || "-"}</span></div>
                      <div>Period: <span className="text-white">{item.metadata.pay_period || "-"}</span></div>
                      <label className="flex items-center gap-1">
                        Gross:
                        <input
                          type="number"
                          value={item.total_earnings ?? 0}
                          onChange={(e) => handleEditStagedAmount(idx, "total_earnings", Number(e.target.value))}
                          className="w-24 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-white"
                        />
                      </label>
                      <label className="flex items-center gap-1">
                        Ded:
                        <input
                          type="number"
                          value={item.total_deductions ?? 0}
                          onChange={(e) => handleEditStagedAmount(idx, "total_deductions", Number(e.target.value))}
                          className="w-24 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-amber-300"
                        />
                      </label>
                      <label className="flex items-center gap-1">
                        Net:
                        <input
                          type="number"
                          value={item.net_salary ?? 0}
                          onChange={(e) => handleEditStagedAmount(idx, "net_salary", Number(e.target.value))}
                          className="w-24 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-emerald-400"
                        />
                      </label>
                    </div>
                  )}

                  {[...(item.earnings || []), ...(item.deductions || [])]
                    .filter((c) => c.is_unknown)
                    .map((c, uIdx) => (
                      <div key={uIdx} className="mt-2 flex flex-wrap items-center gap-2 rounded bg-amber-500/10 px-2.5 py-1.5 text-xs text-amber-200">
                        <span>Map &quot;{c.original_label}&quot; ({c.component_type}):</span>
                        <select
                          defaultValue=""
                          onChange={(e) => handleSaveUnknownMapping(idx, c, e.target.value)}
                          className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-white"
                        >
                          <option value="" disabled>Select category...</option>
                          {c.component_type === "EARNING" ? (
                            <>
                              <option value="other_earnings">Other Earnings</option>
                              <option value="performance_bonus">Performance Bonus</option>
                              <option value="special_allowance">Special Allowance</option>
                              <option value="employer_perquisites">Non-Cash Perquisite</option>
                            </>
                          ) : (
                            <>
                              <option value="other_recoveries">Other Recoveries</option>
                              <option value="income_tax">Income Tax / TDS</option>
                              <option value="insurance_deduction">Insurance Deduction</option>
                              <option value="espp_deduction">ESPP Contribution</option>
                            </>
                          )}
                        </select>
                      </div>
                    ))}

                  {item.issues && item.issues.length > 0 && (
                    <ul className="mt-2 space-y-1 text-xs text-amber-300">
                      {item.issues.map((iss, j) => (
                        <li key={j}>• [{iss.severity}] {iss.title}: {iss.description}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* SAVED PAYSLIPS TAB */}
      {subTab === "payslips" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2.5 rounded-xl border border-slate-800 bg-slate-900/50 px-4 py-2.5">
            <input
              type="text"
              placeholder="Search period, employer, designation..."
              value={payslipSearch}
              onChange={(e) => setPayslipSearch(e.target.value)}
              className="w-64 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white placeholder:text-slate-500"
            />
            <select
              value={payslipStatusFilter}
              onChange={(e) => setPayslipStatusFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            >
              <option value="ALL">All Parse Statuses</option>
              <option value="PARSED_OK">PARSED_OK</option>
              <option value="PARSED_WITH_WARNINGS">PARSED_WITH_WARNINGS</option>
              <option value="REQUIRES_REVIEW">REQUIRES_REVIEW</option>
            </select>
            <button
              onClick={() =>
                downloadCsv("filtered_payslips.csv", filteredPayslips, [
                  { header: "Period", value: (r) => r.pay_period },
                  { header: "Employer", value: (r) => r.employer_name },
                  { header: "Designation", value: (r) => r.designation || "" },
                  { header: "Gross", value: (r) => r.total_earnings },
                  { header: "Deductions", value: (r) => r.total_deductions },
                  { header: "Net Pay", value: (r) => r.net_salary },
                  { header: "Status", value: (r) => r.parse_status },
                ])
              }
              className="ml-auto inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
            >
              <Download className="h-3.5 w-3.5" /> Export Filtered CSV
            </button>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <div className="lg:col-span-2 rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
              {loading ? (
                <div className="p-8 text-center text-sm text-slate-400">Loading payslips...</div>
              ) : filteredPayslips.length === 0 ? (
                <div className="p-8 text-center text-sm text-slate-400">
                  No payslips match the current filters.
                </div>
              ) : (
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase text-slate-400">
                    <tr>
                      <th className="px-4 py-3">Period</th>
                      <th className="px-4 py-3">Employer</th>
                      <th className="px-4 py-3 text-right">Gross</th>
                      <th className="px-4 py-3 text-right">Deductions</th>
                      <th className="px-4 py-3 text-right">Net Pay</th>
                      <th className="px-4 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {payslipsPag.pageItems.map((r) => (
                      <tr
                        key={r.id}
                        onClick={() => openDetail(r)}
                        className="cursor-pointer hover:bg-slate-800/40"
                      >
                        <td className="px-4 py-3 font-medium text-white">{r.pay_period}</td>
                        <td className="px-4 py-3 text-slate-300">
                          <div>{r.employer_name}</div>
                          <div className="text-xs text-slate-500">{r.designation || r.format_id}</div>
                        </td>
                        <td className="px-4 py-3 text-right text-slate-200">{fmtINR(r.total_earnings)}</td>
                        <td className="px-4 py-3 text-right text-amber-300">{fmtINR(r.total_deductions)}</td>
                        <td className="px-4 py-3 text-right font-medium text-emerald-400">{fmtINR(r.net_salary)}</td>
                        <td className="px-4 py-3 text-right">
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              handleReprocess(r.id);
                            }}
                            title="Reprocess with latest parser"
                            className="mr-1 rounded p-1 text-slate-400 hover:bg-sky-500/20 hover:text-sky-300"
                          >
                            <RefreshCw className="h-4 w-4" />
                          </button>
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              handleDelete(r.id);
                            }}
                            title="Delete payslip"
                            className="rounded p-1 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              <div className="px-4 pb-3">
                <TablePagination
                  page={payslipsPag.page}
                  pageSize={payslipsPag.pageSize}
                  totalPages={payslipsPag.totalPages}
                  totalItems={payslipsPag.totalItems}
                  startIdx={payslipsPag.startIdx}
                  endIdx={payslipsPag.endIdx}
                  onPageChange={payslipsPag.setPage}
                  onPageSizeChange={payslipsPag.setPageSize}
                />
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              {selectedDetail ? (
                <div className="space-y-4">
                  <div>
                    <h3 className="font-semibold text-white">
                      {selectedDetail.record.employer_name} — {selectedDetail.record.pay_period}
                    </h3>
                    <p className="text-xs text-slate-400">
                      Parser: {selectedDetail.record.parser_name} ({selectedDetail.record.parse_status})
                    </p>
                  </div>
                  <div className="space-y-3 max-h-96 overflow-y-auto pr-1 text-xs">
                    {(["EARNING", "DEDUCTION", "EMPLOYER_CONTRIBUTION", "STATUTORY_SUMMARY"] as const).map((ctype) => {
                      const rows = selectedDetail.components.filter((c) => c.component_type === ctype);
                      if (rows.length === 0) return null;
                      return (
                        <div key={ctype}>
                          <div className="font-semibold uppercase text-slate-400 mb-1">
                            {ctype === "STATUTORY_SUMMARY" ? "STOCK PERQS & RSU TAX" : ctype.replace("_", " ")}
                          </div>
                          <div className="space-y-1">
                            {rows.map((c, idx) => (
                              <div key={idx} className="flex justify-between text-slate-200">
                                <span>
                                  {c.normalized_name}
                                  {c.is_non_cash_perq && (
                                    <span className="ml-1 text-[10px] text-amber-400">(Perq)</span>
                                  )}
                                </span>
                                <span>{fmtINR(c.amount)}</span>
                              </div>
                            ))}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              ) : (
                <div className="py-12 text-center text-xs text-slate-500">
                  Select a payslip row to inspect component-level earnings, deductions, and PF details.
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
