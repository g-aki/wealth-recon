import { useCallback, useEffect, useMemo, useState } from "react";
import { Banknote, Download } from "lucide-react";
import { apiDelete, apiGet, apiPost, apiUpload } from "../api/client";
import { SalaryAnomaliesTab, SalaryReconciliationTab } from "./salary/SalaryAnomaliesReconTab";
import { SalaryGrowthTab } from "./salary/SalaryGrowthTab";
import { SalaryEarningsTab, SalaryOverviewTab } from "./salary/SalaryOverviewTab";
import { SalaryRsuReconTab } from "./salary/SalaryRsuReconTab";
import { SalaryTaxCompTab } from "./salary/SalaryTaxCompTab";
import { SalaryPayslipsTab, SalaryUploadTab } from "./salary/SalaryUploadPayslipsTab";
import {
  SalaryAnalyticsPayload,
  SalaryComponentItem,
  SalaryInsightsPayload,
  SalaryReconPayload,
  SalaryRsuReconPayload,
  SalarySubTab,
  SavedSalaryRecord,
  StagedPayslipItem,
} from "./salary/types";

export default function SalaryPage({ userId }: { userId: number }) {
  const [subTab, setSubTab] = useState<SalarySubTab>("overview");
  const [records, setRecords] = useState<SavedSalaryRecord[]>([]);
  const [analytics, setAnalytics] = useState<SalaryAnalyticsPayload | null>(null);
  const [recon, setRecon] = useState<SalaryReconPayload | null>(null);
  const [rsuRecon, setRsuRecon] = useState<SalaryRsuReconPayload | null>(null);
  const [insights, setInsights] = useState<SalaryInsightsPayload | null>(null);

  const [filterEmployerId, setFilterEmployerId] = useState<string>("");
  const [filterFy, setFilterFy] = useState<string>("");
  const [filterYear, setFilterYear] = useState<string>("");
  const [startPeriod, setStartPeriod] = useState<string>("");
  const [endPeriod, setEndPeriod] = useState<string>("");

  const [yearViewMode, setYearViewMode] = useState<"fy" | "cy">("fy");
  const [excludeSpikes, setExcludeSpikes] = useState<boolean>(false);
  const [reconStatusFilter, setReconStatusFilter] = useState<string>("ALL");
  const [rsuReconStatusFilter, setRsuReconStatusFilter] = useState<string>("ALL");
  const [anomSeverityFilter, setAnomSeverityFilter] = useState<string>("ALL");
  const [anomStatusFilter, setAnomStatusFilter] = useState<string>("ALL");
  const [payslipSearch, setPayslipSearch] = useState<string>("");
  const [payslipStatusFilter, setPayslipStatusFilter] = useState<string>("ALL");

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

  const [batchId, setBatchId] = useState<string | null>(null);
  const [stagedItems, setStagedItems] = useState<StagedPayslipItem[]>([]);
  const [uploading, setUploading] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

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
    setErrorMsg(null);
    try {
      const q = buildFilterQuery();
      const suffix = q ? `?${q}` : "";
      const [recData, anaData, reconData, rsuData, insData] = await Promise.all([
        apiGet<{ records?: SavedSalaryRecord[] }>(`/api/users/${userId}/salary/records`),
        apiGet<SalaryAnalyticsPayload>(`/api/users/${userId}/salary/analytics${suffix}`),
        apiGet<SalaryReconPayload>(`/api/users/${userId}/salary/reconciliation${suffix}`),
        apiGet<SalaryRsuReconPayload>(`/api/users/${userId}/salary/rsu-reconciliation${suffix}`),
        apiGet<SalaryInsightsPayload>(`/api/users/${userId}/salary/insights${suffix}`),
      ]);
      setRecords(recData.records || []);
      setAnalytics(anaData);
      setRecon(reconData);
      setRsuRecon(rsuData);
      setInsights(insData);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load salary data.");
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
    setErrorMsg(null);
    try {
      const fd = new FormData();
      Array.from(files).forEach((f) => fd.append("files", f));
      const data = await apiUpload<{ batch_id: string; files?: StagedPayslipItem[] }>(
        `/api/users/${userId}/salary/upload/preview`,
        fd
      );
      setBatchId(data.batch_id);
      setStagedItems(data.files || []);
      setSubTab("upload");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to preview payslip files.");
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
    setErrorMsg(null);
    try {
      const data = await apiPost<{ results?: { status: string }[] }>(
        `/api/users/${userId}/salary/upload/commit`,
        { batch_id: batchId, approved_files: approvable }
      );
      const imported = (data.results || []).filter((r) => r.status === "imported").length;
      setMessage(`Approved and saved ${imported} payslip(s).`);
      setBatchId(null);
      setStagedItems([]);
      setSubTab("overview");
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to commit payslips.");
    } finally {
      setCommitting(false);
    }
  };

  const handleDiscard = async () => {
    if (batchId) {
      try {
        await apiDelete(`/api/users/${userId}/salary/upload/preview/${batchId}`);
      } catch {
        // ignore cleanup failure
      }
    }
    setBatchId(null);
    setStagedItems([]);
  };

  const openDetail = async (rec: SavedSalaryRecord) => {
    try {
      const data = await apiGet<SavedSalaryRecord & { components?: SalaryComponentItem[] }>(
        `/api/users/${userId}/salary/records/${rec.id}`
      );
      setSelectedDetail({ record: data, components: data.components || [] });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load payslip details.");
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await apiDelete(`/api/users/${userId}/salary/records/${id}`);
      if (selectedDetail?.record.id === id) setSelectedDetail(null);
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to delete payslip.");
    }
  };

  const handleReprocess = async (id: number) => {
    try {
      const data = await apiPost<{ parse_status: string; parser_version: string }>(
        `/api/users/${userId}/salary/records/${id}/reprocess`
      );
      setMessage(`Reprocessed payslip (${data.parse_status}, v${data.parser_version}).`);
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to reprocess payslip.");
    }
  };

  const handleBackfillEpf = async () => {
    try {
      const data = await apiPost<{ updated_records: number }>(
        `/api/users/${userId}/salary/backfill-epf?min_fy_start_year=2023`
      );
      setMessage(`Backfilled Employer PF on ${data.updated_records} salary record(s) from EPF passbook (FY 2023-24+).`);
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to backfill Employer PF.");
    }
  };

  const handleAnomalyStatus = async (
    a: SalaryInsightsPayload["anomalies"][number],
    status: "ACKNOWLEDGED" | "RESOLVED"
  ) => {
    try {
      await apiPost(`/api/users/${userId}/salary/anomalies/status`, {
        issue_key: a.issue_key,
        rule_id: a.rule_id,
        severity: a.severity,
        title: a.title,
        description: a.description,
        status,
        resolution_notes: anomalyNotes[a.issue_key] || a.resolution_notes || null,
      });
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to update anomaly status.");
    }
  };

  const handleSaveUnknownMapping = async (
    idx: number,
    comp: SalaryComponentItem,
    category: string
  ) => {
    try {
      await apiPost(`/api/users/${userId}/salary/mappings`, {
        original_label: comp.original_label,
        component_type: comp.component_type,
        normalized_name: comp.original_label,
        category,
        is_non_cash_perq: category === "employer_perquisites",
      });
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
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save component mapping.");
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

  const filteredPayslips = useMemo(() => {
    const searchLower = payslipSearch.trim().toLowerCase();
    return records.filter((r) => {
      if (filterEmployerId && String(r.employer_id || "") !== filterEmployerId) {
        const empObj = analytics?.filters.employers.find((e) => String(e.id) === filterEmployerId);
        if (!empObj || r.employer_name !== empObj.name) return false;
      }
      if (filterYear && !r.pay_period.startsWith(filterYear)) return false;
      if (startPeriod && r.pay_period < startPeriod) return false;
      if (endPeriod && r.pay_period > endPeriod) return false;
      if (payslipStatusFilter !== "ALL" && r.parse_status !== payslipStatusFilter) return false;
      if (searchLower) {
        const hay = `${r.pay_period} ${r.employer_name} ${r.designation || ""} ${r.format_id}`.toLowerCase();
        if (!hay.includes(searchLower)) return false;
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

      {errorMsg && (
        <div className="flex items-center justify-between rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-sm text-rose-300">
          <span>{errorMsg}</span>
          <button onClick={() => setErrorMsg(null)} className="text-xs underline">
            Dismiss
          </button>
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

      {subTab === "overview" && (
        <SalaryOverviewTab
          analytics={analytics}
          monthlyChartData={monthlyChartData}
          overviewExtras={overviewExtras}
          records={records}
          excludeSpikes={excludeSpikes}
          setExcludeSpikes={setExcludeSpikes}
          yearViewMode={yearViewMode}
          setYearViewMode={setYearViewMode}
          openSections={openSections}
          toggleSection={toggleSection}
          onGoToUpload={() => setSubTab("upload")}
          onInspectPayslip={(match) => {
            setSubTab("payslips");
            openDetail(match);
          }}
        />
      )}

      {subTab === "earnings" && analytics && <SalaryEarningsTab analytics={analytics} />}

      {subTab === "growth" && analytics && (
        <SalaryGrowthTab
          analytics={analytics}
          employerTrajectory={employerTrajectory}
          excludeSpikes={excludeSpikes}
          setExcludeSpikes={setExcludeSpikes}
          openSections={openSections}
          toggleSection={toggleSection}
        />
      )}

      {subTab === "tax_comp" && insights && (
        <SalaryTaxCompTab insights={insights} onBackfillEpf={handleBackfillEpf} />
      )}

      {subTab === "rsu_recon" && rsuRecon && (
        <SalaryRsuReconTab
          rsuRecon={rsuRecon}
          filteredRsuReconItems={filteredRsuReconItems}
          rsuReconStatusFilter={rsuReconStatusFilter}
          setRsuReconStatusFilter={setRsuReconStatusFilter}
          openSections={openSections}
          toggleSection={toggleSection}
        />
      )}

      {subTab === "anomalies" && insights && (
        <SalaryAnomaliesTab
          filteredAnomalies={filteredAnomalies}
          anomSeverityFilter={anomSeverityFilter}
          setAnomSeverityFilter={setAnomSeverityFilter}
          anomStatusFilter={anomStatusFilter}
          setAnomStatusFilter={setAnomStatusFilter}
          anomalyNotes={anomalyNotes}
          setAnomalyNotes={setAnomalyNotes}
          openSections={openSections}
          toggleSection={toggleSection}
          onAnomalyStatus={handleAnomalyStatus}
        />
      )}

      {subTab === "reconciliation" && recon && (
        <SalaryReconciliationTab
          recon={recon}
          filteredReconItems={filteredReconItems}
          reconStatusFilter={reconStatusFilter}
          setReconStatusFilter={setReconStatusFilter}
          openSections={openSections}
          toggleSection={toggleSection}
        />
      )}

      {subTab === "upload" && (
        <SalaryUploadTab
          stagedItems={stagedItems}
          uploading={uploading}
          committing={committing}
          onFilesSelected={handleFilesSelected}
          onDiscard={handleDiscard}
          onCommit={handleCommit}
          onEditStagedAmount={handleEditStagedAmount}
          onSaveUnknownMapping={handleSaveUnknownMapping}
        />
      )}

      {subTab === "payslips" && (
        <SalaryPayslipsTab
          loading={loading}
          filteredPayslips={filteredPayslips}
          payslipSearch={payslipSearch}
          setPayslipSearch={setPayslipSearch}
          payslipStatusFilter={payslipStatusFilter}
          setPayslipStatusFilter={setPayslipStatusFilter}
          selectedDetail={selectedDetail}
          onOpenDetail={openDetail}
          onReprocess={handleReprocess}
          onDelete={handleDelete}
        />
      )}
    </div>
  );
}
