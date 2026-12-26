import { useMemo, useState } from "react";
import { AlertTriangle, Building2, Calendar, CheckCircle2, FileSpreadsheet, Search, ShieldCheck } from "lucide-react";
import DataIntegritySection from "../components/DataIntegritySection";
import ExportCsvButton from "../components/ExportCsvButton";
import MultiSelectDropdown from "../components/MultiSelectDropdown";
import { CollapseToggleButton, TablePagination, usePagination } from "../components/TablePagination";
import {
  CashflowReconciliation,
  CdslCasReconciliation,
  ComparisonData,
  GrowwStocksAudit,
  PaytmMfAudit,
  PaytmReconciliation,
  SourceFile,
  TimelineCoverage,
  XirrAnalysis,
  fmtINR,
  fmtNum,
} from "../types";
import { downloadCsv } from "../utils/csvExport";

interface AuditPageProps {
  userId?: number;
  comparison: ComparisonData | null;
  paytmRecon: PaytmReconciliation | null;
  timeline: TimelineCoverage | null;
  sourceFiles: SourceFile[];
  xirr?: XirrAnalysis | null;
  cashflowRecon?: CashflowReconciliation | null;
  cdslCasRecon?: CdslCasReconciliation | null;
  paytmMfAudit?: PaytmMfAudit | null;
  growwStocksAudit?: GrowwStocksAudit | null;
}

export default function AuditPage({
  userId = 1,
  comparison,
  paytmRecon,
  timeline,
  sourceFiles,
  xirr,
  cashflowRecon,
  cdslCasRecon,
  paytmMfAudit,
  growwStocksAudit,
}: AuditPageProps) {
  const [subTab, setSubTab] = useState<
    "timeline" | "cashflow_3way" | "cdsl_cas" | "mf_rta_audit" | "equity_fifo_audit" | "xirr_perf" | "data_integrity" | "files"
  >("timeline");
  const [mfAuditBroker, setMfAuditBroker] = useState<"groww" | "paytm">("groww");
  const [equityAuditBroker, setEquityAuditBroker] = useState<"paytm" | "groww">("paytm");
  const [sectionExpanded, setSectionExpanded] = useState(true);
  const [search, setSearch] = useState("");

  // Timeline filters
  const [timelineSourceFilter, setTimelineSourceFilter] = useState<string[]>([]);
  const [timelineFyFilter, setTimelineFyFilter] = useState<string[]>([]);
  const [timelineStatusFilter, setTimelineStatusFilter] = useState<string[]>([]);

  // 3-Way Cashflow filters
  const [cfBankFilter, setCfBankFilter] = useState<string[]>([]);
  const [cfBrokerFilter, setCfBrokerFilter] = useState<string[]>([]);
  const [cfDirectionFilter, setCfDirectionFilter] = useState<string[]>([]);
  const [cfStatusFilter, setCfStatusFilter] = useState<string[]>([]);

  // XIRR filters
  const [xirrPlatformFilter, setXirrPlatformFilter] = useState<string[]>([]);
  const [xirrAssetFilter, setXirrAssetFilter] = useState<string[]>([]);
  const [xirrReturnFilter, setXirrReturnFilter] = useState<string[]>([]);

  // Groww vs CAMS MF filters
  const [mfStatusFilter, setMfStatusFilter] = useState<string[]>([
    "MATCHED",
    "UNIT_MISMATCH",
    "ONLY_IN_GROWW",
    "ONLY_IN_CAMS",
  ]);

  // Paytm 3-Way filters
  const [paytmStatusFilter, setPaytmStatusFilter] = useState<string[]>([
    "EXACT_MATCH",
    "CORPORATE_ACTION",
    "NO_TRADEBOOK_COST",
    "GAP_MISMATCH",
  ]);

  // Imported Files filters
  const [fileTypeFilter, setFileTypeFilter] = useState<string[]>([]);

  // CDSL CAS filters
  const [casAssetFilter, setCasAssetFilter] = useState<string[]>([]);
  const [casSourceFilter, setCasSourceFilter] = useState<string[]>([]);
  const [casStatusFilter, setCasStatusFilter] = useState<string[]>([]);

  const casAssetOptions = useMemo(() => {
    const vals = Array.from(new Set((cdslCasRecon?.items ?? []).map((i) => i.asset_class))).sort();
    return vals.map((v) => ({ value: v, label: v }));
  }, [cdslCasRecon]);

  const casSourceOptions = useMemo(() => {
    const vals = Array.from(new Set((cdslCasRecon?.items ?? []).map((i) => i.dp_or_source))).sort();
    return vals.map((v) => ({ value: v, label: v }));
  }, [cdslCasRecon]);

  const filteredCasItems = useMemo(() => {
    const items = cdslCasRecon?.items ?? [];
    const q = search.trim().toLowerCase();
    return items.filter((it) => {
      if (casAssetFilter.length > 0 && !casAssetFilter.includes(it.asset_class)) return false;
      if (casSourceFilter.length > 0 && !casSourceFilter.includes(it.dp_or_source)) return false;
      if (casStatusFilter.length > 0 && !casStatusFilter.includes(it.status)) return false;
      if (
        q &&
        !`${it.instrument_name} ${it.isin} ${it.folio_no} ${it.dp_or_source} ${it.broker_source}`
          .toLowerCase()
          .includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [cdslCasRecon, casAssetFilter, casSourceFilter, casStatusFilter, search]);

  const bankTimelines = timeline?.bank_statements ?? [];
  const timelineSourceOptions = useMemo(() => {
    const opts = [
      { value: "Paytm Equity", label: "Paytm Equity" },
      { value: "Paytm Fund Ledger", label: "Paytm Fund Ledger" },
      ...bankTimelines.map((b) => ({ value: b.bank_name, label: b.bank_name })),
    ];
    return opts;
  }, [bankTimelines]);

  const timelineFyOptions = useMemo(() => {
    const fys = new Set<string>();
    for (const b of bankTimelines) {
      for (const fy of b.covered_fys) fys.add(fy);
      for (const f of b.files) if (f.fy_label) fys.add(f.fy_label);
    }
    return Array.from(fys)
      .sort()
      .map((v) => ({ value: v, label: v }));
  }, [bankTimelines]);

  const cfBankOptions = useMemo(() => {
    const vals = Array.from(new Set((cashflowRecon?.transfer_items ?? []).map((t) => t.bank_name))).sort();
    return vals.map((v) => ({ value: v, label: v }));
  }, [cashflowRecon]);

  const cfBrokerOptions = useMemo(() => {
    const vals = Array.from(new Set((cashflowRecon?.transfer_items ?? []).map((t) => t.platform))).sort();
    return vals.map((v) => ({ value: v, label: v }));
  }, [cashflowRecon]);

  const filteredTransfers = useMemo(() => {
    const items = cashflowRecon?.transfer_items ?? [];
    const q = search.trim().toLowerCase();
    return items.filter((t) => {
      if (cfBankFilter.length > 0 && !cfBankFilter.includes(t.bank_name)) return false;
      if (cfBrokerFilter.length > 0 && !cfBrokerFilter.includes(t.platform)) return false;
      if (cfDirectionFilter.length > 0 && !cfDirectionFilter.includes(t.direction)) return false;
      if (cfStatusFilter.length > 0 && !cfStatusFilter.includes(t.status)) return false;
      if (q && !`${t.date} ${t.bank_name} ${t.platform} ${t.direction} ${t.status} ${t.narration}`.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [cashflowRecon, cfBankFilter, cfBrokerFilter, cfDirectionFilter, cfStatusFilter, search]);

  const xirrPlatformOptions = useMemo(() => {
    const vals = Array.from(new Set((xirr?.holdings ?? []).map((h) => h.platform))).sort();
    return vals.map((v) => ({ value: v, label: v }));
  }, [xirr]);

  const xirrAssetOptions = useMemo(() => {
    const vals = Array.from(new Set((xirr?.holdings ?? []).map((h) => h.asset_class))).sort();
    return vals.map((v) => ({ value: v, label: v }));
  }, [xirr]);

  const filteredXirrHoldings = useMemo(() => {
    const items = xirr?.holdings ?? [];
    const q = search.trim().toLowerCase();
    return items.filter((h) => {
      if (xirrPlatformFilter.length > 0 && !xirrPlatformFilter.includes(h.platform)) return false;
      if (xirrAssetFilter.length > 0 && !xirrAssetFilter.includes(h.asset_class)) return false;
      if (xirrReturnFilter.length > 0) {
        const bucket = h.abs_return_pct >= 0 ? "POSITIVE" : "NEGATIVE";
        if (!xirrReturnFilter.includes(bucket)) return false;
      }
      if (q && !`${h.instrument_name} ${h.platform} ${h.asset_class}`.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [xirr, xirrPlatformFilter, xirrAssetFilter, xirrReturnFilter, search]);

  const filteredGrowwCams = useMemo(() => {
    const rows = comparison?.holdings_comparison ?? [];
    const q = search.trim().toLowerCase();
    return rows.filter((row) => {
      if (mfStatusFilter.length > 0 && !mfStatusFilter.includes(row.status)) return false;
      if (q && !`${row.groww_scheme ?? ""} ${row.cams_scheme ?? ""} ${row.folio_no}`.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [comparison, mfStatusFilter, search]);

  const filteredPaytmHoldings = useMemo(() => {
    const rows = paytmRecon?.holdings_audit ?? [];
    const q = search.trim().toLowerCase();
    return rows.filter((r) => {
      if (paytmStatusFilter.length > 0 && !paytmStatusFilter.includes(r.status)) return false;
      if (q && !`${r.instrument_name} ${r.isin} ${r.note}`.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [paytmRecon, paytmStatusFilter, search]);

  const fileTypeOptions = useMemo(() => {
    const vals = Array.from(new Set(sourceFiles.map((f) => f.statement_type))).sort();
    return vals.map((v) => ({ value: v, label: v }));
  }, [sourceFiles]);

  const filteredFiles = useMemo(() => {
    const q = search.trim().toLowerCase();
    return sourceFiles.filter((f) => {
      if (fileTypeFilter.length > 0 && !fileTypeFilter.includes(f.statement_type)) return false;
      if (q && !`${f.filename} ${f.statement_type} ${f.file_hash}`.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [sourceFiles, fileTypeFilter, search]);

  const transfersPager = usePagination(filteredTransfers, 25);
  const casPager = usePagination(filteredCasItems, 25);
  const xirrPager = usePagination(filteredXirrHoldings, 25);
  const filesPager = usePagination(filteredFiles, 25);

  return (
    <div className="space-y-6">
      {/* Scope Banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3 text-xs text-slate-300">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 shrink-0 text-sky-400" />
          <span>
            <strong className="text-white">India Investments &amp; Bank Audit Scope:</strong> Reconciles Indian
            Equities, Mutual Funds, ETFs, Bonds &amp; Indian Bank Cashflows across Groww, Paytm Money, Zerodha, CAMS,
            and CDSL CAS.
          </span>
        </div>
        <span className="text-slate-400">
          US Equities &amp; EPF/Retirement have dedicated audit sections in their respective tabs.
        </span>
      </div>

      <section className="rounded-xl border border-slate-800 bg-slate-900/60">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 px-5 py-4">
          <div className="flex flex-wrap items-center gap-2">
            {[
              { id: "timeline", label: "Statement Coverage" },
              { id: "cashflow_3way", label: "Bank ↔ Broker Cashflows" },
              { id: "cdsl_cas", label: "Depository (CDSL CAS)" },
              { id: "mf_rta_audit", label: "RTA MF Audit (CAMS)" },
              { id: "equity_fifo_audit", label: "Equity FIFO & Ledger" },
              { id: "xirr_perf", label: "XIRR Performance" },
              { id: "data_integrity", label: "Data Quality & Corp Actions" },
              { id: "files", label: `Imported Files (${sourceFiles.length})` },
            ].map((t) => (
              <button
                key={t.id}
                onClick={() => setSubTab(t.id as typeof subTab)}
                className={`rounded-lg px-3.5 py-2 text-xs font-medium transition ${
                  subTab === t.id
                    ? "bg-sky-600 text-white shadow-sm"
                    : "border border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700 hover:text-white"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={
                  subTab === "timeline"
                    ? "Search bank, file, FY..."
                    : subTab === "cashflow_3way"
                    ? "Search bank, broker, narration..."
                    : subTab === "cdsl_cas"
                    ? "Search ISIN, scheme, stock, DP..."
                    : subTab === "xirr_perf"
                    ? "Search instrument, platform..."
                    : subTab === "files"
                    ? "Search filename, type..."
                    : "Search..."
                }
                className="rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>

            {subTab === "timeline" && (
              <>
                <MultiSelectDropdown
                  label="Source / Bank"
                  options={timelineSourceOptions}
                  selected={timelineSourceFilter}
                  onChange={setTimelineSourceFilter}
                />
                {timelineFyOptions.length > 0 && (
                  <MultiSelectDropdown
                    label="Financial Year"
                    options={timelineFyOptions}
                    selected={timelineFyFilter}
                    onChange={setTimelineFyFilter}
                  />
                )}
                <MultiSelectDropdown
                  label="Status"
                  options={[
                    { value: "COMPLETE", label: "Complete (0 Gaps)" },
                    { value: "HAS_GAPS", label: "Has Gaps" },
                  ]}
                  selected={timelineStatusFilter}
                  onChange={setTimelineStatusFilter}
                />
              </>
            )}

            {subTab === "cashflow_3way" && (
              <>
                <MultiSelectDropdown
                  label="Bank"
                  options={cfBankOptions}
                  selected={cfBankFilter}
                  onChange={setCfBankFilter}
                />
                <MultiSelectDropdown
                  label="Broker"
                  options={cfBrokerOptions}
                  selected={cfBrokerFilter}
                  onChange={setCfBrokerFilter}
                />
                <MultiSelectDropdown
                  label="Direction"
                  options={[
                    { value: "TO_BROKER", label: "To Broker" },
                    { value: "FROM_BROKER", label: "From Broker" },
                  ]}
                  selected={cfDirectionFilter}
                  onChange={setCfDirectionFilter}
                />
                <MultiSelectDropdown
                  label="Status"
                  options={[
                    { value: "MATCHED", label: "Matched" },
                    { value: "SETTLED", label: "Settled / Reversed" },
                    { value: "UNMATCHED", label: "Unmatched" },
                  ]}
                  selected={cfStatusFilter}
                  onChange={setCfStatusFilter}
                />
              </>
            )}

            {subTab === "cdsl_cas" && (
              <>
                <MultiSelectDropdown
                  label="Asset"
                  options={casAssetOptions}
                  selected={casAssetFilter}
                  onChange={setCasAssetFilter}
                />
                <MultiSelectDropdown
                  label="DP / Source"
                  options={casSourceOptions}
                  selected={casSourceFilter}
                  onChange={setCasSourceFilter}
                />
                <MultiSelectDropdown
                  label="Status"
                  options={[
                    { value: "MATCHED", label: "Matched" },
                    { value: "QTY_DIFF", label: "Qty Diff" },
                    { value: "ONLY_IN_CDSL_CAS", label: "Only in CDSL CAS" },
                    { value: "ONLY_IN_BROKER", label: "Only in Broker" },
                  ]}
                  selected={casStatusFilter}
                  onChange={setCasStatusFilter}
                />
              </>
            )}

            {subTab === "xirr_perf" && (
              <>
                <MultiSelectDropdown
                  label="Platform"
                  options={xirrPlatformOptions}
                  selected={xirrPlatformFilter}
                  onChange={setXirrPlatformFilter}
                />
                <MultiSelectDropdown
                  label="Asset"
                  options={xirrAssetOptions}
                  selected={xirrAssetFilter}
                  onChange={setXirrAssetFilter}
                />
                <MultiSelectDropdown
                  label="Return"
                  options={[
                    { value: "POSITIVE", label: "Positive" },
                    { value: "NEGATIVE", label: "Negative" },
                  ]}
                  selected={xirrReturnFilter}
                  onChange={setXirrReturnFilter}
                />
              </>
            )}

            {subTab === "mf_rta_audit" && (
              <>
                <select
                  value={mfAuditBroker}
                  onChange={(e) => setMfAuditBroker(e.target.value as "groww" | "paytm")}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white focus:border-sky-500 focus:outline-none"
                >
                  <option value="groww">Broker: Groww vs CAMS</option>
                  <option value="paytm">Broker: Paytm Money vs CAMS</option>
                </select>
                {mfAuditBroker === "groww" && (
                  <MultiSelectDropdown
                    label="Status"
                    options={[
                      { value: "MATCHED", label: "Matched" },
                      { value: "UNIT_MISMATCH", label: "Unit Diff" },
                      { value: "ONLY_IN_GROWW", label: "Only in Groww" },
                      { value: "ONLY_IN_CAMS", label: "Only in CAMS" },
                    ]}
                    selected={mfStatusFilter}
                    onChange={setMfStatusFilter}
                  />
                )}
              </>
            )}

            {subTab === "equity_fifo_audit" && (
              <>
                <select
                  value={equityAuditBroker}
                  onChange={(e) => setEquityAuditBroker(e.target.value as "paytm" | "groww")}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white focus:border-sky-500 focus:outline-none"
                >
                  <option value="paytm">Broker: Paytm Money (3-Way)</option>
                  <option value="groww">Broker: Groww (FIFO)</option>
                </select>
                {equityAuditBroker === "paytm" && (
                  <MultiSelectDropdown
                    label="Status"
                    options={[
                      { value: "EXACT_MATCH", label: "Exact Match" },
                      { value: "CORPORATE_ACTION", label: "Corporate Action" },
                      { value: "NO_TRADEBOOK_COST", label: "No Tradebook Cost" },
                      { value: "GAP_MISMATCH", label: "Gap Mismatch" },
                    ]}
                    selected={paytmStatusFilter}
                    onChange={setPaytmStatusFilter}
                  />
                )}
              </>
            )}

            {subTab === "data_integrity" && <DataIntegritySection userId={userId} search={search} />}

          {subTab === "files" && (
              <MultiSelectDropdown
                label="Type"
                options={fileTypeOptions}
                selected={fileTypeFilter}
                onChange={setFileTypeFilter}
              />
            )}
            <CollapseToggleButton expanded={sectionExpanded} onToggle={() => setSectionExpanded((v) => !v)} />
          </div>
        </div>

        {sectionExpanded && (
        <div className="overflow-x-auto p-5">
          {subTab === "timeline" && timeline && (() => {
            const q = search.trim().toLowerCase();
            const matchTimelineFilter = (sourceKey: string, textBlob: string, hasGaps: boolean) => {
              if (timelineSourceFilter.length > 0 && !timelineSourceFilter.includes(sourceKey)) return false;
              if (timelineStatusFilter.length > 0) {
                const statusKey = hasGaps ? "HAS_GAPS" : "COMPLETE";
                if (!timelineStatusFilter.includes(statusKey)) return false;
              }
              if (q && !textBlob.toLowerCase().includes(q)) return false;
              return true;
            };

            const hasPaytmEq =
              timeline.paytm_eq_tradebook.files.length > 0 || timeline.paytm_eq_tradebook.missing_gaps.length > 0;
            const hasPaytmLedger = timeline.paytm_fund_ledger.files.length > 0;

            const showPaytmEq =
              hasPaytmEq &&
              matchTimelineFilter(
                "Paytm Equity",
                `Paytm Money Equity Coverage Tradebooks ATS ${timeline.paytm_eq_tradebook.files.map((f) => f.filename).join(" ")}`,
                timeline.paytm_eq_tradebook.missing_gaps.length > 0
              );
            const showPaytmLedger =
              hasPaytmLedger &&
              matchTimelineFilter(
                "Paytm Fund Ledger",
                `Paytm Money Fund Ledger Coverage ${timeline.paytm_fund_ledger.files.map((f) => f.filename).join(" ")}`,
                timeline.paytm_fund_ledger.missing_gaps.length > 0
              );
            const fyFilterSet = new Set(timelineFyFilter);
            const visibleBanks = bankTimelines.filter((b) => {
              if (
                fyFilterSet.size > 0 &&
                !b.covered_fys.some((fy) => fyFilterSet.has(fy))
              ) {
                return false;
              }
              return matchTimelineFilter(
                b.bank_name,
                `${b.bank_name} ${b.covered_fys.join(" ")} ${b.files.map((f) => `${f.filename} ${f.fy_label}`).join(" ")}`,
                b.missing_gaps.length > 0
              );
            });
            const matrixFys = [
              ...(timelineFyFilter.length > 0 ? timelineFyFilter : timelineFyOptions.map((o) => o.value)),
            ].sort();

            return (
              <div className="space-y-6">
                {showPaytmEq && (
                  <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-5">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <h3 className="text-sm font-semibold text-white">
                          Paytm Money Equity Coverage (Tradebooks + ATS)
                        </h3>
                        <p className="text-xs text-slate-400">
                          Expected window: {timeline.paytm_eq_tradebook.expected_window.start} →{" "}
                          {timeline.paytm_eq_tradebook.expected_window.end}
                        </p>
                      </div>
                      {timeline.paytm_eq_tradebook.missing_gaps.length === 0 ? (
                        <span className="inline-flex items-center gap-1.5 rounded-md bg-emerald-500/15 px-3 py-1 text-xs font-medium text-emerald-300">
                          <CheckCircle2 className="h-4 w-4" />0 Missing Gaps
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1.5 rounded-md bg-amber-500/15 px-3 py-1 text-xs font-medium text-amber-300">
                          <AlertTriangle className="h-4 w-4" />
                          {timeline.paytm_eq_tradebook.missing_gaps.length} Missing Gap(s)
                        </span>
                      )}
                    </div>

                    <div className="mt-4 flex flex-wrap gap-2">
                      {timeline.paytm_eq_tradebook.covered_intervals.map((iv, idx) => (
                        <span
                          key={idx}
                          className="inline-flex items-center gap-1.5 rounded-md bg-emerald-500/15 px-3 py-1.5 text-xs text-emerald-300"
                        >
                          <Calendar className="h-3.5 w-3.5" />
                          Covered: {iv.start} → {iv.end}
                        </span>
                      ))}
                    </div>

                    {timeline.paytm_eq_tradebook.missing_gaps.length > 0 && (
                      <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
                        {timeline.paytm_eq_tradebook.missing_gaps.map((g, i) => (
                          <div key={i} className="rounded-lg border border-rose-500/30 bg-slate-900 p-3.5">
                            <div className="font-semibold text-rose-300">
                              Missing: {g.gap_start} → {g.gap_end} ({g.days_missing} days)
                            </div>
                            <div className="mt-1 text-xs text-slate-300">
                              {g.unmatched_settlements_count} unmatched ledger settlements (e.g.{" "}
                              {g.sample_settlement_dates.join(", ")})
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {showPaytmLedger && (
                  <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-5">
                    <h3 className="text-sm font-semibold text-white">Paytm Money Fund Ledger Coverage</h3>
                    <div className="mt-3 flex flex-wrap gap-2">
                      {timeline.paytm_fund_ledger.covered_intervals.map((iv, idx) => (
                        <span
                          key={idx}
                          className="inline-flex items-center gap-1.5 rounded-md bg-emerald-500/15 px-3 py-1.5 text-xs text-emerald-300"
                        >
                          <Calendar className="h-3.5 w-3.5" />
                          Covered: {iv.start} → {iv.end}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {visibleBanks.length > 0 && (
                  <div className="space-y-4">
                    <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                      <Building2 className="h-4 w-4 text-sky-400" />
                      Bank Statement Coverage Matrix (Bank × Financial Year)
                    </div>
                    {matrixFys.length > 0 && (
                      <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                        <table className="w-full min-w-[600px] text-left text-xs">
                          <thead className="border-b border-slate-800 uppercase text-slate-400">
                            <tr>
                              <th className="pb-2.5 pr-4 font-medium">Bank</th>
                              {matrixFys.map((fy) => (
                                <th key={fy} className="pb-2.5 px-3 text-center font-medium whitespace-nowrap">
                                  {fy}
                                </th>
                              ))}
                              <th className="pb-2.5 pl-3 text-right font-medium">Status</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-800/70">
                            {visibleBanks.map((bank) => {
                              const coveredSet = new Set(bank.covered_fys);
                              const filesByFy = new Map<string, typeof bank.files>();
                              for (const f of bank.files) {
                                for (const fy of matrixFys) {
                                  if (f.fy_label === fy || (coveredSet.has(fy) && f.fy_label?.includes(fy.replace("FY ", "")))) {
                                    const bucket = filesByFy.get(fy);
                                    if (bucket) bucket.push(f);
                                    else filesByFy.set(fy, [f]);
                                  }
                                }
                              }
                              return (
                              <tr key={bank.bank_name} className="hover:bg-slate-900/50">
                                <td className="py-2.5 pr-4 font-medium text-white whitespace-nowrap">
                                  {bank.bank_name}
                                </td>
                                {matrixFys.map((fy) => {
                                  const fyFiles = filesByFy.get(fy) ?? [];
                                  const isCovered = coveredSet.has(fy) || fyFiles.length > 0;
                                  const totalRows = fyFiles.reduce((acc, f) => acc + f.rows_parsed, 0);
                                  return (
                                    <td key={fy} className="py-2.5 px-3 text-center whitespace-nowrap">
                                      {isCovered ? (
                                        <span
                                          title={fyFiles.map((f) => f.filename).join(", ")}
                                          className="inline-flex items-center gap-1 rounded-md bg-emerald-500/15 px-2 py-0.5 font-medium text-emerald-300"
                                        >
                                          <CheckCircle2 className="h-3 w-3" />
                                          {totalRows > 0 ? `${totalRows} rows` : "Covered"}
                                        </span>
                                      ) : (
                                        <span className="inline-block rounded-md bg-slate-800/80 px-2 py-0.5 text-slate-500">
                                          —
                                        </span>
                                      )}
                                    </td>
                                  );
                                })}
                                <td className="py-2.5 pl-3 text-right whitespace-nowrap">
                                  {bank.missing_gaps.length === 0 ? (
                                    <span className="text-emerald-400 font-medium">Complete</span>
                                  ) : (
                                    <span className="text-amber-300 font-medium">
                                      {bank.missing_gaps.length} gap(s)
                                    </span>
                                  )}
                                </td>
                              </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    )}
                    {visibleBanks.map((bank) => (
                      <div key={bank.bank_name} className="rounded-xl border border-slate-800 bg-slate-950/70 p-5">
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <div>
                            <h3 className="text-sm font-semibold text-white">{bank.bank_name}</h3>
                            <p className="text-xs text-slate-400">
                              Coverage window: {bank.expected_window.start} → {bank.expected_window.end} • Covered FYs:{" "}
                              {bank.covered_fys.join(", ") || "—"}
                            </p>
                          </div>
                          {bank.missing_gaps.length === 0 ? (
                            <span className="inline-flex items-center gap-1.5 rounded-md bg-emerald-500/15 px-3 py-1 text-xs font-medium text-emerald-300">
                              <CheckCircle2 className="h-4 w-4" />0 Missing FY Gaps
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1.5 rounded-md bg-amber-500/15 px-3 py-1 text-xs font-medium text-amber-300">
                              <AlertTriangle className="h-4 w-4" />
                              {bank.missing_gaps.length} Missing FY Gap(s)
                            </span>
                          )}
                        </div>

                        <div className="mt-4 flex flex-wrap gap-2">
                          {bank.covered_intervals.map((iv, idx) => (
                            <span
                              key={idx}
                              className="inline-flex items-center gap-1.5 rounded-md bg-emerald-500/15 px-3 py-1.5 text-xs text-emerald-300"
                            >
                              <Calendar className="h-3.5 w-3.5" />
                              Covered: {iv.start} → {iv.end}
                            </span>
                          ))}
                        </div>

                        <div className="mt-4 grid grid-cols-1 gap-2 md:grid-cols-2 lg:grid-cols-3">
                          {bank.files.map((f, idx) => (
                            <div
                              key={idx}
                              className="flex items-center justify-between rounded-lg border border-slate-800/80 bg-slate-900/60 px-3 py-2 text-xs"
                            >
                              <div className="min-w-0 pr-2">
                                <div className="truncate font-medium text-slate-200">{f.filename}</div>
                                <div className="text-slate-400">
                                  {f.fy_label} • {f.period_start} → {f.period_end}
                                </div>
                              </div>
                              <span className="shrink-0 rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                                {f.rows_parsed} rows
                              </span>
                            </div>
                          ))}
                        </div>

                        {bank.missing_gaps.length > 0 && (
                          <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
                            {bank.missing_gaps.map((g, i) => (
                              <div key={i} className="rounded-lg border border-rose-500/30 bg-slate-900 p-3.5">
                                <div className="font-semibold text-rose-300">
                                  Missing {g.statement_type}: {g.gap_start} → {g.gap_end} ({g.days_missing} days)
                                </div>
                                <div className="mt-1 text-xs text-slate-300">
                                  {g.unmatched_settlements_count > 0
                                    ? `${g.unmatched_settlements_count} unmatched broker ledger transfer(s) in this period (e.g. ${g.sample_settlement_dates.join(", ")})`
                                    : "No statement uploaded for this financial year in your active portfolio window."}
                                </div>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {!showPaytmEq && !showPaytmLedger && visibleBanks.length === 0 && (
                  <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-8 text-center text-sm text-slate-400">
                    No timeline sections match the active search or filters.
                  </div>
                )}
              </div>
            );
          })()}

          {subTab === "mf_rta_audit" && mfAuditBroker === "paytm" && paytmMfAudit && (
            <div className="space-y-5">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Paytm MF vs CAMS Summary</div>
                  <div className="mt-2 flex flex-wrap gap-2 text-xs">
                    <span className="rounded-md bg-emerald-500/15 px-2.5 py-1 text-emerald-300">
                      Matched: {paytmMfAudit.summary.status_counts.MATCHED ?? 0}
                    </span>
                    <span className="rounded-md bg-amber-500/15 px-2.5 py-1 text-amber-300">
                      Unit Diff: {paytmMfAudit.summary.status_counts.UNIT_MISMATCH ?? 0}
                    </span>
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Paytm MF Valuation</div>
                  <div className="mt-2 text-lg font-semibold text-white">
                    {fmtINR(paytmMfAudit.summary.paytm_total_value)}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Paytm Orders Confirmed in CAMS</div>
                  <div className="mt-2 text-lg font-semibold text-sky-400">
                    {paytmMfAudit.summary.paytm_confirmed_in_cams} / {paytmMfAudit.summary.paytm_orders_count}
                  </div>
                </div>
              </div>
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="pb-3 pr-3 font-medium">Status</th>
                    <th className="pb-3 pr-3 font-medium">Folio</th>
                    <th className="pb-3 pr-4 font-medium">Scheme</th>
                    <th className="pb-3 text-right font-medium">Paytm Units</th>
                    <th className="pb-3 text-right font-medium">CAMS Units</th>
                    <th className="pb-3 text-right font-medium">Unit Diff</th>
                    <th className="pb-3 text-right font-medium">Paytm Val</th>
                    <th className="pb-3 text-right font-medium">CAMS Val</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {paytmMfAudit.items.map((row, idx) => (
                    <tr key={`${row.folio_no}-${idx}`} className="hover:bg-slate-800/30">
                      <td className="py-2.5 pr-3">
                        <span className="rounded-md bg-slate-800 px-2 py-0.5 text-xs text-slate-200">{row.status}</span>
                      </td>
                      <td className="py-2.5 pr-3 text-xs text-slate-300">{row.folio_no}</td>
                      <td className="py-2.5 pr-4 text-white">{row.paytm_scheme || row.cams_scheme}</td>
                      <td className="py-2.5 text-right text-slate-300">{fmtNum(row.paytm_units, 3)}</td>
                      <td className="py-2.5 text-right text-slate-300">{fmtNum(row.cams_units, 3)}</td>
                      <td className="py-2.5 text-right text-slate-400">{fmtNum(row.unit_diff, 3)}</td>
                      <td className="py-2.5 text-right text-white">{fmtINR(row.paytm_value)}</td>
                      <td className="py-2.5 text-right text-slate-300">{fmtINR(row.cams_value)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {subTab === "mf_rta_audit" && mfAuditBroker === "groww" && comparison && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Holdings Match Summary</div>
                  <div className="mt-2 flex flex-wrap gap-2 text-xs">
                    <span className="rounded-md bg-emerald-500/15 px-2.5 py-1 text-emerald-300">
                      Matched: {comparison.holdings_summary.status_counts.MATCHED ?? 0}
                    </span>
                    <span className="rounded-md bg-amber-500/15 px-2.5 py-1 text-amber-300">
                      Unit Diff: {comparison.holdings_summary.status_counts.UNIT_MISMATCH ?? 0}
                    </span>
                    <span className="rounded-md bg-sky-500/15 px-2.5 py-1 text-sky-300">
                      Only Groww: {comparison.holdings_summary.status_counts.ONLY_IN_GROWW ?? 0}
                    </span>
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">MF Valuation Comparison</div>
                  <div className="mt-2 space-y-1 text-xs">
                    <div className="flex justify-between">
                      <span className="text-slate-400">Groww ({comparison.holdings_summary.groww_count}):</span>
                      <span className="text-white">{fmtINR(comparison.holdings_summary.groww_total_value)}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">CAMS PDF ({comparison.holdings_summary.cams_pdf_count}):</span>
                      <span className="text-white">{fmtINR(comparison.holdings_summary.cams_total_value)}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">Paytm ({comparison.holdings_summary.paytm_pdf_count}):</span>
                      <span className="text-white">{fmtINR(comparison.holdings_summary.paytm_total_value)}</span>
                    </div>
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Transaction Overlap</div>
                  <div className="mt-2 space-y-1 text-xs text-slate-300">
                    <div className="flex justify-between">
                      <span>Groww in CAMS PDF:</span>
                      <span className="text-emerald-400">
                        {comparison.transactions_overlap.groww_confirmed_in_cams_pdf} /{" "}
                        {comparison.transactions_overlap.groww_mf_orders}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span>Paytm in CAMS PDF:</span>
                      <span className="text-emerald-400">
                        {comparison.transactions_overlap.paytm_confirmed_in_cams_pdf} /{" "}
                        {comparison.transactions_overlap.paytm_pdf_orders}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span>CAMS XLS in CAMS PDF:</span>
                      <span className="text-amber-300">
                        {comparison.transactions_overlap.cams_xls_duplicated_in_cams_pdf} /{" "}
                        {comparison.transactions_overlap.cams_xls_orders}
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">
                  Scheme-Level Comparison ({filteredGrowwCams.length} / {comparison.holdings_comparison.length})
                </h3>
                <ExportCsvButton
                  count={filteredGrowwCams.length}
                  onClick={() =>
                    downloadCsv("groww_vs_cams_mf_audit", filteredGrowwCams, [
                      { header: "Status", value: (r) => r.status },
                      { header: "Folio", value: (r) => r.folio_no },
                      { header: "Groww Scheme", value: (r) => r.groww_scheme ?? "" },
                      { header: "CAMS Scheme", value: (r) => r.cams_scheme ?? "" },
                      { header: "Groww Units", value: (r) => r.groww_units },
                      { header: "CAMS Units", value: (r) => r.cams_units },
                      { header: "Unit Diff", value: (r) => r.unit_diff },
                      { header: "Groww Value", value: (r) => r.groww_value },
                      { header: "CAMS Value", value: (r) => r.cams_value },
                    ])
                  }
                />
              </div>

              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="pb-3 font-medium">Status</th>
                    <th className="pb-3 font-medium">Folio</th>
                    <th className="pb-3 font-medium">Scheme</th>
                    <th className="pb-3 text-right font-medium">Groww Units</th>
                    <th className="pb-3 text-right font-medium">CAMS Units</th>
                    <th className="pb-3 text-right font-medium">Unit Diff</th>
                    <th className="pb-3 text-right font-medium">Groww Value</th>
                    <th className="pb-3 text-right font-medium">CAMS Value</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {filteredGrowwCams.map((row, idx) => (
                    <tr key={idx} className="hover:bg-slate-800/30">
                      <td className="py-2.5 pr-3">
                        <span
                          className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                            row.status === "MATCHED"
                              ? "bg-emerald-500/15 text-emerald-300"
                              : row.status === "UNIT_MISMATCH"
                              ? "bg-amber-500/15 text-amber-300"
                              : "bg-sky-500/15 text-sky-300"
                          }`}
                        >
                          {row.status}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 text-xs text-slate-300">{row.folio_no}</td>
                      <td className="py-2.5 pr-4 text-white">{row.groww_scheme || row.cams_scheme}</td>
                      <td className="py-2.5 text-right text-slate-300">{fmtNum(row.groww_units, 3)}</td>
                      <td className="py-2.5 text-right text-slate-300">{fmtNum(row.cams_units, 3)}</td>
                      <td className="py-2.5 text-right text-slate-400">{fmtNum(row.unit_diff, 3)}</td>
                      <td className="py-2.5 text-right text-white">{fmtINR(row.groww_value)}</td>
                      <td className="py-2.5 text-right text-slate-300">{fmtINR(row.cams_value)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {subTab === "equity_fifo_audit" && equityAuditBroker === "groww" && growwStocksAudit && (
            <div className="space-y-5">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Groww FIFO Matches</div>
                  <div className="mt-1 text-lg font-semibold text-emerald-400">
                    {growwStocksAudit.summary.exact_qty_matches} / {growwStocksAudit.summary.holdings_count} Exact
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Reported Invested</div>
                  <div className="mt-1 text-lg font-semibold text-white">
                    {fmtINR(growwStocksAudit.summary.total_reported_cost)}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">FIFO Derived Invested</div>
                  <div className="mt-1 text-lg font-semibold text-sky-400">
                    {fmtINR(growwStocksAudit.summary.total_fifo_cost)}
                  </div>
                </div>
              </div>
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="pb-3 pr-3 font-medium">Status</th>
                    <th className="pb-3 pr-4 font-medium">Stock / ETF</th>
                    <th className="pb-3 text-right font-medium">Holdings Qty</th>
                    <th className="pb-3 text-right font-medium">FIFO Qty</th>
                    <th className="pb-3 text-right font-medium">Reported Cost</th>
                    <th className="pb-3 text-right font-medium">FIFO Cost</th>
                    <th className="pb-3 text-right font-medium">Cost Diff</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {growwStocksAudit.items.map((r, idx) => (
                    <tr key={`${r.isin}-${idx}`} className="hover:bg-slate-800/30">
                      <td className="py-2.5 pr-3">
                        <span className="rounded-md bg-slate-800 px-2 py-0.5 text-xs text-slate-200">{r.status}</span>
                      </td>
                      <td className="py-2.5 pr-4">
                        <div className="font-medium text-white">{r.instrument_name}</div>
                        <div className="text-xs text-slate-400">{r.isin}</div>
                      </td>
                      <td className="py-2.5 text-right text-slate-300">{fmtNum(r.holding_qty, 0)}</td>
                      <td className="py-2.5 text-right text-slate-300">{fmtNum(r.fifo_qty, 0)}</td>
                      <td className="py-2.5 text-right text-slate-200">{fmtINR(r.reported_cost)}</td>
                      <td className="py-2.5 text-right text-sky-300">{fmtINR(r.fifo_cost)}</td>
                      <td className="py-2.5 text-right text-slate-300">{fmtINR(r.cost_diff)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {subTab === "equity_fifo_audit" && equityAuditBroker === "paytm" && paytmRecon && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Demat ↔ Tradebook+ATS</div>
                  <div className="mt-1 text-lg font-semibold text-emerald-400">
                    {paytmRecon.summary.exact_qty_matches} / {paytmRecon.summary.demat_holdings_count} Exact
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Derived FIFO Invested</div>
                  <div className="mt-1 text-lg font-semibold text-white">
                    {fmtINR(paytmRecon.summary.total_derived_invested)}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Demat Current Value</div>
                  <div className="mt-1 text-lg font-semibold text-sky-400">
                    {fmtINR(paytmRecon.summary.total_current_value)}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Trades ↔ Ledger Days</div>
                  <div className="mt-1 text-lg font-semibold text-emerald-400">
                    {paytmRecon.summary.trade_days_matched_to_ledger} / {paytmRecon.summary.trade_days_total} Matched
                  </div>
                </div>
              </div>

              <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-3 text-xs text-sky-200">
                <strong>Why some holdings show ₹0.00 derived cost:</strong> Demerged shares carry their original cost inside their parent stock, while public issues/IPOs are excluded from exchange Tradebooks and ATS statements.
              </div>

              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">
                  Demat ↔ Tradebook + ATS Holdings Audit ({filteredPaytmHoldings.length} / {paytmRecon.holdings_audit.length})
                </h3>
                <ExportCsvButton
                  count={filteredPaytmHoldings.length}
                  onClick={() =>
                    downloadCsv("paytm_3way_holdings_audit", filteredPaytmHoldings, [
                      { header: "Status", value: (r) => r.status },
                      { header: "Instrument", value: (r) => r.instrument_name },
                      { header: "ISIN", value: (r) => r.isin },
                      { header: "Demat Qty", value: (r) => r.demat_qty },
                      { header: "FIFO Qty", value: (r) => r.fifo_qty },
                      { header: "Derived Invested", value: (r) => r.derived_invested },
                      { header: "Current Value", value: (r) => r.current_value },
                      { header: "Unrealized P&L", value: (r) => r.unrealized_pnl },
                      { header: "Note", value: (r) => r.note },
                    ])
                  }
                />
              </div>

              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="pb-3 font-medium">Status</th>
                    <th className="pb-3 font-medium">Instrument</th>
                    <th className="pb-3 text-right font-medium">Demat Qty</th>
                    <th className="pb-3 text-right font-medium">FIFO Qty</th>
                    <th className="pb-3 text-right font-medium">Derived Invested</th>
                    <th className="pb-3 text-right font-medium">Current Value</th>
                    <th className="pb-3 text-right font-medium">P&amp;L</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {filteredPaytmHoldings.map((r) => (
                    <tr key={r.isin} className="hover:bg-slate-800/30">
                      <td className="py-2.5 pr-3">
                        <span
                          className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                            r.status === "EXACT_MATCH"
                              ? "bg-emerald-500/15 text-emerald-300"
                              : r.status === "CORPORATE_ACTION"
                              ? "bg-sky-500/15 text-sky-300"
                              : r.status === "GAP_MISMATCH"
                              ? "bg-amber-500/15 text-amber-300"
                              : "bg-slate-700 text-slate-300"
                          }`}
                        >
                          {r.status}
                        </span>
                      </td>
                      <td className="py-2.5 pr-4">
                        <div className="font-medium text-white">{r.instrument_name}</div>
                        <div className="text-xs text-slate-400">
                          {r.isin} • {r.note}
                        </div>
                      </td>
                      <td className="py-2.5 text-right text-slate-300">{fmtNum(r.demat_qty, 0)}</td>
                      <td className="py-2.5 text-right text-slate-300">{fmtNum(r.fifo_qty, 0)}</td>
                      <td className="py-2.5 text-right text-slate-200">{fmtINR(r.derived_invested)}</td>
                      <td className="py-2.5 text-right font-medium text-white">{fmtINR(r.current_value)}</td>
                      <td
                        className={`py-2.5 text-right font-medium ${
                          r.unrealized_pnl >= 0 ? "text-emerald-400" : "text-rose-400"
                        }`}
                      >
                        {fmtINR(r.unrealized_pnl)}
                      </td>
                    </tr>
                  ))}
                </tbody>
                <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
                  <tr>
                    <td colSpan={4} className="py-3 pr-4 text-right text-xs uppercase text-slate-400">
                      Totals ({filteredPaytmHoldings.length} holdings)
                    </td>
                    <td className="py-3 text-right">
                      {fmtINR(filteredPaytmHoldings.reduce((a, r) => a + r.derived_invested, 0))}
                    </td>
                    <td className="py-3 text-right">
                      {fmtINR(filteredPaytmHoldings.reduce((a, r) => a + r.current_value, 0))}
                    </td>
                    <td className="py-3 text-right text-rose-400">
                      {fmtINR(filteredPaytmHoldings.reduce((a, r) => a + r.unrealized_pnl, 0))}
                    </td>
                  </tr>
                </tfoot>
              </table>
            </div>
          )}

          {subTab === "cashflow_3way" && cashflowRecon && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Leg 1: Bank Statements</div>
                  <div className="mt-1.5 text-2xl font-bold text-white">
                    {cashflowRecon.has_bank_statements
                      ? fmtINR(cashflowRecon.leg1_bank.net_bank_outflow)
                      : "No Bank CSV/XLS"}
                  </div>
                  <div className="mt-1 text-xs text-slate-400">
                    {cashflowRecon.has_bank_statements
                      ? `${cashflowRecon.leg1_bank.matched_transfers} matched • ${cashflowRecon.leg1_bank.unmatched_transfers} unmatched • Div: ${fmtINR(cashflowRecon.leg1_bank.dividends_received)}`
                      : "Upload HDFC/ICICI/SBI Bank CSV/XLSX via Upload / Users to match transfers"}
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Leg 2: Broker Fund Ledgers</div>
                  <div className="mt-1.5 text-2xl font-bold text-sky-400">
                    {fmtINR(cashflowRecon.leg2_broker_ledgers.net_cash_deposited)}
                  </div>
                  <div className="mt-1 text-xs text-slate-400">
                    Deposits: {fmtINR(cashflowRecon.leg2_broker_ledgers.total_deposits)} • Withdrawals:{" "}
                    {fmtINR(cashflowRecon.leg2_broker_ledgers.total_withdrawals)} • Idle Cash:{" "}
                    {fmtINR(cashflowRecon.leg2_broker_ledgers.total_idle_cash)}
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">Leg 3: Holdings + Idle Cash</div>
                  <div className="mt-1.5 text-2xl font-bold text-emerald-400">
                    {fmtINR(cashflowRecon.leg3_holdings.portfolio_plus_cash)}
                  </div>
                  <div className="mt-1 text-xs text-slate-400">
                    Invested: {fmtINR(cashflowRecon.leg3_holdings.total_invested)} • Market Value:{" "}
                    {fmtINR(cashflowRecon.leg3_holdings.total_current_value)}
                  </div>
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                <h3 className="mb-3 text-sm font-semibold text-white">
                  Broker Fund Ledger Cashflow Breakdown (Leg 2)
                </h3>
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                    <tr>
                      <th className="pb-2 font-medium">Broker</th>
                      <th className="pb-2 text-right font-medium">Entries</th>
                      <th className="pb-2 text-right font-medium">Total Deposits</th>
                      <th className="pb-2 text-right font-medium">Total Withdrawals</th>
                      <th className="pb-2 text-right font-medium">Net Cash Deposited</th>
                      <th className="pb-2 text-right font-medium">Latest Idle Cash</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {cashflowRecon.leg2_broker_ledgers.by_platform.map((b) => (
                      <tr key={b.platform} className="hover:bg-slate-800/30">
                        <td className="py-2.5 font-medium text-white">{b.platform}</td>
                        <td className="py-2.5 text-right text-slate-300">{b.entries_count}</td>
                        <td className="py-2.5 text-right text-slate-300">{fmtINR(b.deposits)}</td>
                        <td className="py-2.5 text-right text-slate-300">{fmtINR(b.withdrawals)}</td>
                        <td className="py-2.5 text-right font-medium text-sky-300">{fmtINR(b.net_cash_in)}</td>
                        <td className="py-2.5 text-right font-medium text-emerald-400">{fmtINR(b.latest_balance)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {cashflowRecon.transfer_items.length > 0 && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-white">
                      Bank ↔ Broker Transfers ({filteredTransfers.length} / {cashflowRecon.transfer_items.length})
                    </h3>
                    <ExportCsvButton
                      count={filteredTransfers.length}
                      onClick={() =>
                        downloadCsv("bank_broker_cashflow_audit", filteredTransfers, [
                          { header: "Date", value: (t) => t.date },
                          { header: "Bank", value: (t) => t.bank_name },
                          { header: "Broker", value: (t) => t.platform },
                          { header: "Direction", value: (t) => t.direction },
                          { header: "Amount", value: (t) => t.amount },
                          { header: "Status", value: (t) => t.status },
                          { header: "Narration", value: (t) => t.narration },
                        ])
                      }
                    />
                  </div>
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                      <tr>
                        <th className="pb-2 font-medium">Status</th>
                        <th className="pb-2 font-medium">Date</th>
                        <th className="pb-2 font-medium">Bank</th>
                        <th className="pb-2 font-medium">Broker</th>
                        <th className="pb-2 font-medium">Direction</th>
                        <th className="pb-2 font-medium">Narration</th>
                        <th className="pb-2 text-right font-medium">Amount</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {transfersPager.pageItems.map((t, i) => (
                          <tr key={i} className="hover:bg-slate-800/30">
                            <td className="py-2">
                              <span
                                className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                                  t.status === "MATCHED"
                                    ? "bg-emerald-500/15 text-emerald-300"
                                    : t.status === "SETTLED"
                                    ? "bg-sky-500/15 text-sky-300"
                                    : "bg-amber-500/15 text-amber-300"
                                }`}
                              >
                                {t.status}
                              </span>
                            </td>
                            <td className="py-2 text-slate-300">{t.date}</td>
                            <td className="py-2 text-slate-300">{t.bank_name}</td>
                            <td className="py-2 text-white font-medium">{t.platform}</td>
                            <td className="py-2 text-xs text-slate-400">{t.direction}</td>
                            <td className="py-2 text-xs text-slate-400 max-w-xs truncate">{t.narration}</td>
                            <td className="py-2 text-right font-medium text-white">{fmtINR(t.amount)}</td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                  <TablePagination
                    page={transfersPager.page}
                    pageSize={transfersPager.pageSize}
                    totalPages={transfersPager.totalPages}
                    totalItems={transfersPager.totalItems}
                    startIdx={transfersPager.startIdx}
                    endIdx={transfersPager.endIdx}
                    onPageChange={transfersPager.setPage}
                    onPageSizeChange={transfersPager.setPageSize}
                  />
                </div>
              )}
            </div>
          )}

          {subTab === "cdsl_cas" && cdslCasRecon && (
            <div className="space-y-6">
              {!cdslCasRecon.has_cdsl_cas ? (
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-8 text-center text-sm text-slate-400">
                  No CDSL CAS PDFs imported yet. Upload CDSL CAS PDFs under the <code>CDSL_CAS</code> folder to cross-verify Demat &amp; MF holdings.
                </div>
              ) : (
                <>
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                    <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                      <div className="text-xs uppercase text-slate-400">
                        CDSL CAS Snapshot ({cdslCasRecon.as_of_date})
                      </div>
                      <div className="mt-1.5 text-2xl font-bold text-white">
                        {fmtINR(cdslCasRecon.summary.cas_total_value)}
                      </div>
                      <div className="mt-1 text-xs text-slate-400">
                        {cdslCasRecon.summary.cas_count} holdings (Demat + CAMS + KFintech)
                      </div>
                    </div>

                    <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                      <div className="text-xs uppercase text-slate-400">Broker Statements Total</div>
                      <div className="mt-1.5 text-2xl font-bold text-sky-400">
                        {fmtINR(cdslCasRecon.summary.broker_total_value)}
                      </div>
                      <div className="mt-1 text-xs text-slate-400">
                        {cdslCasRecon.summary.broker_count} holdings across Groww + Paytm + Zerodha
                      </div>
                    </div>

                    <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                      <div className="text-xs uppercase text-slate-400">Reconciliation Status</div>
                      <div className="mt-2 flex flex-wrap gap-2 text-xs">
                        <span className="rounded-md bg-emerald-500/15 px-2.5 py-1 text-emerald-300">
                          Matched: {cdslCasRecon.summary.status_counts.MATCHED ?? 0}
                        </span>
                        <span className="rounded-md bg-amber-500/15 px-2.5 py-1 text-amber-300">
                          Qty Diff: {cdslCasRecon.summary.status_counts.QTY_DIFF ?? 0}
                        </span>
                        <span className="rounded-md bg-sky-500/15 px-2.5 py-1 text-sky-300">
                          Only CAS: {cdslCasRecon.summary.status_counts.ONLY_IN_CDSL_CAS ?? 0}
                        </span>
                        <span className="rounded-md bg-slate-700 px-2.5 py-1 text-slate-300">
                          Only Broker: {cdslCasRecon.summary.status_counts.ONLY_IN_BROKER ?? 0}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    {cdslCasRecon.summary.by_asset_class.map((ac) => (
                      <div key={ac.asset_class} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3.5">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-semibold text-white">{ac.asset_class}</span>
                          <span className="text-emerald-400">
                            {ac.matched} / {ac.total} matched
                          </span>
                        </div>
                        <div className="mt-2 space-y-1 text-xs">
                          <div className="flex justify-between text-slate-400">
                            <span>CDSL CAS:</span>
                            <span className="text-slate-200">{fmtINR(ac.cas_value)}</span>
                          </div>
                          <div className="flex justify-between text-slate-400">
                            <span>Brokers:</span>
                            <span className="text-slate-200">{fmtINR(ac.broker_value)}</span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>

                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-white">
                      CDSL CAS ↔ Broker Holdings ({filteredCasItems.length} / {cdslCasRecon.items.length})
                    </h3>
                    <ExportCsvButton
                      count={filteredCasItems.length}
                      onClick={() =>
                        downloadCsv("cdsl_cas_reconciliation", filteredCasItems, [
                          { header: "Status", value: (r) => r.status },
                          { header: "Asset Class", value: (r) => r.asset_class },
                          { header: "DP / Source", value: (r) => r.dp_or_source },
                          { header: "Broker", value: (r) => r.broker_source },
                          { header: "ISIN", value: (r) => r.isin },
                          { header: "Folio / DP", value: (r) => r.folio_no },
                          { header: "Instrument", value: (r) => r.instrument_name },
                          { header: "Broker Qty", value: (r) => r.broker_qty },
                          { header: "CAS Qty", value: (r) => r.cas_qty },
                          { header: "Qty Diff", value: (r) => r.qty_diff },
                          { header: "Broker Value", value: (r) => r.broker_value },
                          { header: "CAS Value", value: (r) => r.cas_value },
                        ])
                      }
                    />
                  </div>

                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                      <tr>
                        <th className="pb-2.5 font-medium">Status</th>
                        <th className="pb-2.5 font-medium">Asset</th>
                        <th className="pb-2.5 font-medium">DP / Source</th>
                        <th className="pb-2.5 font-medium">Instrument</th>
                        <th className="pb-2.5 text-right font-medium">Broker Qty</th>
                        <th className="pb-2.5 text-right font-medium">CAS Qty</th>
                        <th className="pb-2.5 text-right font-medium">Qty Diff</th>
                        <th className="pb-2.5 text-right font-medium">Broker Val</th>
                        <th className="pb-2.5 text-right font-medium">CAS Val</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {casPager.pageItems.map((r, i) => (
                        <tr key={i} className="hover:bg-slate-800/30">
                          <td className="py-2.5 pr-3">
                            <span
                              className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                                r.status === "MATCHED"
                                  ? "bg-emerald-500/15 text-emerald-300"
                                  : r.status === "QTY_DIFF"
                                  ? "bg-amber-500/15 text-amber-300"
                                  : r.status === "ONLY_IN_CDSL_CAS"
                                  ? "bg-sky-500/15 text-sky-300"
                                  : "bg-slate-700 text-slate-300"
                              }`}
                            >
                              {r.status}
                            </span>
                          </td>
                          <td className="py-2.5 pr-3 text-xs text-slate-300">{r.asset_class}</td>
                          <td className="py-2.5 pr-3 text-xs text-slate-300">
                            <div>{r.dp_or_source}</div>
                            {r.broker_source !== "—" && r.broker_source !== r.dp_or_source && (
                              <div className="text-[11px] text-slate-500">Broker: {r.broker_source}</div>
                            )}
                          </td>
                          <td className="py-2.5 pr-4">
                            <div className="font-medium text-white">{r.instrument_name}</div>
                            <div className="text-xs text-slate-400">
                              {r.isin || "—"}
                              {r.folio_no ? ` • ${r.folio_no}` : ""}
                            </div>
                          </td>
                          <td className="py-2.5 text-right text-slate-300">{fmtNum(r.broker_qty, 3)}</td>
                          <td className="py-2.5 text-right text-slate-300">{fmtNum(r.cas_qty, 3)}</td>
                          <td
                            className={`py-2.5 text-right font-medium ${
                              Math.abs(r.qty_diff) <= 0.01 ? "text-slate-400" : "text-amber-300"
                            }`}
                          >
                            {fmtNum(r.qty_diff, 3)}
                          </td>
                          <td className="py-2.5 text-right text-slate-200">{fmtINR(r.broker_value)}</td>
                          <td className="py-2.5 text-right font-medium text-white">{fmtINR(r.cas_value)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <TablePagination
                    page={casPager.page}
                    pageSize={casPager.pageSize}
                    totalPages={casPager.totalPages}
                    totalItems={casPager.totalItems}
                    startIdx={casPager.startIdx}
                    endIdx={casPager.endIdx}
                    onPageChange={casPager.setPage}
                    onPageSizeChange={casPager.setPageSize}
                  />
                </>
              )}
            </div>
          )}

          {subTab === "xirr_perf" && xirr && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                  <div className="text-xs uppercase text-slate-400">India Consolidated XIRR</div>
                  <div className="mt-1.5 text-2xl font-bold text-sky-400">
                    {xirr.portfolio_in.xirr_pct !== null ? `${xirr.portfolio_in.xirr_pct}%` : "—"}
                  </div>
                  <div className="mt-1 text-xs text-slate-400">
                    Abs Return: {xirr.portfolio_in.abs_return_pct}%
                  </div>
                </div>
                {(["Groww", "Paytm Money", "Zerodha"] as const).map((plat) => {
                  const p = xirr.by_platform_in[plat];
                  return (
                    <div key={plat} className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                      <div className="text-xs uppercase text-slate-400">{plat} XIRR</div>
                      <div className="mt-1.5 text-2xl font-bold text-white">
                        {p.tx_xirr_pct !== null ? `${p.tx_xirr_pct}%` : "—"}
                      </div>
                      <div className="mt-1 text-xs text-slate-400">
                        Abs: {p.abs_return_pct}%
                        {p.ledger_xirr_pct !== null ? ` • Ledger XIRR: ${p.ledger_xirr_pct}%` : ""}
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">
                  Per-Holding Cashflow XIRR (India INR) ({filteredXirrHoldings.length} / {xirr.holdings.length})
                </h3>
                <ExportCsvButton
                  count={filteredXirrHoldings.length}
                  onClick={() =>
                    downloadCsv(
                      "holdings_xirr_performance",
                      filteredXirrHoldings,
                      [
                        { header: "Instrument", value: (h) => h.instrument_name },
                        { header: "Platform", value: (h) => h.platform },
                        { header: "Asset Class", value: (h) => h.asset_class },
                        { header: "First Buy", value: (h) => h.first_buy_date },
                        { header: "Days Held", value: (h) => h.days_held },
                        { header: "Invested", value: (h) => h.invested_value },
                        { header: "Current Value", value: (h) => h.current_value },
                        { header: "Abs Return %", value: (h) => h.abs_return_pct },
                        { header: "XIRR %", value: (h) => h.xirr_pct },
                      ]
                    )
                  }
                />
              </div>

              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="pb-2.5 font-medium">Instrument</th>
                    <th className="pb-2.5 font-medium">Platform</th>
                    <th className="pb-2.5 font-medium">Asset</th>
                    <th className="pb-2.5 text-right font-medium">First Buy</th>
                    <th className="pb-2.5 text-right font-medium">Invested</th>
                    <th className="pb-2.5 text-right font-medium">Current</th>
                    <th className="pb-2.5 text-right font-medium">Abs %</th>
                    <th className="pb-2.5 text-right font-medium">XIRR %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {xirrPager.pageItems.map((h, i) => (
                      <tr key={i} className="hover:bg-slate-800/30">
                        <td className="py-2.5 font-medium text-white">{h.instrument_name}</td>
                        <td className="py-2.5 text-xs text-slate-300">{h.platform}</td>
                        <td className="py-2.5 text-xs text-slate-400">{h.asset_class}</td>
                        <td className="py-2.5 text-right text-xs text-slate-400">{h.first_buy_date || "—"}</td>
                        <td className="py-2.5 text-right text-slate-300">{fmtINR(h.invested_value)}</td>
                        <td className="py-2.5 text-right font-medium text-white">{fmtINR(h.current_value)}</td>
                        <td
                          className={`py-2.5 text-right font-medium ${
                            h.abs_return_pct >= 0 ? "text-emerald-400" : "text-rose-400"
                          }`}
                        >
                          {h.abs_return_pct >= 0 ? "+" : ""}
                          {h.abs_return_pct}%
                        </td>
                        <td
                          className={`py-2.5 text-right font-semibold ${
                            h.xirr_pct === null
                              ? "text-slate-500"
                              : h.xirr_pct >= 0
                              ? "text-sky-400"
                              : "text-rose-400"
                          }`}
                        >
                          {h.xirr_pct !== null ? `${h.xirr_pct >= 0 ? "+" : ""}${h.xirr_pct}%` : "—"}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
              <TablePagination
                page={xirrPager.page}
                pageSize={xirrPager.pageSize}
                totalPages={xirrPager.totalPages}
                totalItems={xirrPager.totalItems}
                startIdx={xirrPager.startIdx}
                endIdx={xirrPager.endIdx}
                onPageChange={xirrPager.setPage}
                onPageSizeChange={xirrPager.setPageSize}
              />
            </div>
          )}

          {subTab === "data_integrity" && <DataIntegritySection userId={userId} search={search} />}

          {subTab === "files" && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">
                  Imported Source Files ({filteredFiles.length} / {sourceFiles.length})
                </h3>
                <ExportCsvButton
                  count={filteredFiles.length}
                  onClick={() =>
                    downloadCsv("imported_source_files", filteredFiles, [
                      { header: "Filename", value: (f) => f.filename },
                      { header: "Statement Type", value: (f) => f.statement_type },
                      { header: "Rows Parsed", value: (f) => f.rows_parsed },
                      { header: "SHA-256", value: (f) => f.file_hash },
                      { header: "Imported At", value: (f) => f.imported_at },
                    ])
                  }
                />
              </div>
              {filesPager.pageItems.map((f) => (
                <div
                  key={f.id}
                  className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-slate-800 bg-slate-950/70 p-4"
                >
                  <div className="flex items-center gap-3">
                    <FileSpreadsheet className="h-5 w-5 text-sky-400" />
                    <div>
                      <div className="font-medium text-white">{f.filename}</div>
                      <div className="text-xs text-slate-400">
                        Type: {f.statement_type} • SHA-256: {f.file_hash.slice(0, 12)}...
                      </div>
                    </div>
                  </div>
                  <div className="text-right text-xs text-slate-400">
                    <div className="font-medium text-slate-200">{f.rows_parsed} rows imported</div>
                    <div>{f.imported_at} UTC</div>
                  </div>
                </div>
              ))}
              <TablePagination
                page={filesPager.page}
                pageSize={filesPager.pageSize}
                totalPages={filesPager.totalPages}
                totalItems={filesPager.totalItems}
                startIdx={filesPager.startIdx}
                endIdx={filesPager.endIdx}
                onPageChange={filesPager.setPage}
                onPageSizeChange={filesPager.setPageSize}
              />
            </div>
          )}
        </div>
        )}
      </section>
    </div>
  );
}
