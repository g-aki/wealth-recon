import { useMemo, useState } from "react";
import { AlertTriangle, Building2, Calendar, CheckCircle2, Search, ShieldCheck } from "lucide-react";
import DataIntegritySection from "../components/DataIntegritySection";
import ExportCsvButton from "../components/ExportCsvButton";
import MultiSelectDropdown from "../components/MultiSelectDropdown";
import { CollapseToggleButton, usePagination } from "../components/TablePagination";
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
} from "../types";
import { AuditCashflowTab } from "./audit/AuditCashflowTab";
import { AuditCdslCasTab } from "./audit/AuditCdslCasTab";
import { AuditEquityFifoTab } from "./audit/AuditEquityFifoTab";
import { AuditMfRtaTab } from "./audit/AuditMfRtaTab";
import { AuditFilesTab, AuditXirrTab } from "./audit/AuditXirrFilesTab";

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

          {subTab === "mf_rta_audit" && (
            <AuditMfRtaTab
              mfAuditBroker={mfAuditBroker}
              paytmMfAudit={paytmMfAudit}
              comparison={comparison}
              filteredGrowwCams={filteredGrowwCams}
            />
          )}

          {subTab === "equity_fifo_audit" && (
            <AuditEquityFifoTab
              equityAuditBroker={equityAuditBroker}
              growwStocksAudit={growwStocksAudit}
              paytmRecon={paytmRecon}
              filteredPaytmHoldings={filteredPaytmHoldings}
            />
          )}

          {subTab === "cashflow_3way" && cashflowRecon && (
            <AuditCashflowTab
              cashflowRecon={cashflowRecon}
              filteredTransfers={filteredTransfers}
              transfersPager={transfersPager}
            />
          )}

          {subTab === "cdsl_cas" && cdslCasRecon && (
            <AuditCdslCasTab
              cdslCasRecon={cdslCasRecon}
              filteredCasItems={filteredCasItems}
              casPager={casPager}
            />
          )}

          {subTab === "xirr_perf" && xirr && (
            <AuditXirrTab
              xirr={xirr}
              filteredXirrHoldings={filteredXirrHoldings}
              xirrPager={xirrPager}
            />
          )}

          {subTab === "data_integrity" && <DataIntegritySection userId={userId} search={search} />}

          {subTab === "files" && (
            <AuditFilesTab
              sourceFilesCount={sourceFiles.length}
              filteredFiles={filteredFiles}
              filesPager={filesPager}
            />
          )}
        </div>
        )}
      </section>
    </div>
  );
}
