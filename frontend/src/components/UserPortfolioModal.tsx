import { useEffect, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  FileUp,
  Pencil,
  Plus,
  Trash2,
  Upload,
  User,
  Users,
  X,
} from "lucide-react";
import { UserProfile } from "../types";

interface UserPortfolioModalProps {
  open: boolean;
  initialTab?: "upload" | "users";
  users: UserProfile[];
  activeUserId: number;
  onClose: () => void;
  onSelectUser: (userId: number) => void;
  onUsersChanged: () => Promise<void>;
  onDataChanged: () => Promise<void>;
}

interface UploadResultItem {
  filename: string;
  status: string;
  statement_type?: string;
  holdings_count?: number;
  transactions_count?: number;
  fund_ledger_count?: number;
  us_lots_count?: number;
  bank_tx_count?: number;
  epf_count?: number;
  rows_parsed?: number;
  missing_field?: string;
  error?: string;
}

type PreviewCollectionKey =
  | "us_lots"
  | "holdings"
  | "transactions"
  | "fund_ledger"
  | "bank_transactions"
  | "epf_entries";

interface PreviewFileItem {
  filename: string;
  status: "ready_for_review" | "needs_input" | "skipped_duplicate" | "error";
  missing_field?: string | null;
  warnings?: string[];
  supersedes_count?: number;
  statement_type?: string;
  period_start?: string | null;
  period_end?: string | null;
  rows_parsed?: number;
  error?: string;
  counts?: Record<PreviewCollectionKey, number>;
  holdings?: Record<string, any>[];
  transactions?: Record<string, any>[];
  fund_ledger?: Record<string, any>[];
  us_lots?: Record<string, any>[];
  bank_transactions?: Record<string, any>[];
  epf_entries?: Record<string, any>[];
}

const COLLECTION_META: {
  key: PreviewCollectionKey;
  label: string;
  columns: { key: string; label: string; width?: string }[];
}[] = [
  {
    key: "us_lots",
    label: "US Lots",
    columns: [
      { key: "symbol", label: "Symbol", width: "w-20" },
      { key: "share_source", label: "Source", width: "w-24" },
      { key: "acquired_date", label: "Acquired", width: "w-28" },
      { key: "quantity", label: "Qty", width: "w-24" },
      { key: "cost_per_share", label: "Cost/Sh", width: "w-24" },
      { key: "cost_basis", label: "Cost Basis", width: "w-28" },
      { key: "current_price", label: "Price", width: "w-24" },
      { key: "market_value", label: "Mkt Value", width: "w-28" },
      { key: "holding_period", label: "Term", width: "w-28" },
    ],
  },
  {
    key: "holdings",
    label: "Holdings",
    columns: [
      { key: "instrument_name", label: "Instrument", width: "w-48" },
      { key: "symbol", label: "Symbol", width: "w-24" },
      { key: "asset_class", label: "Asset Class", width: "w-28" },
      { key: "quantity", label: "Qty", width: "w-24" },
      { key: "invested_value", label: "Invested", width: "w-28" },
      { key: "current_value", label: "Current", width: "w-28" },
    ],
  },
  {
    key: "transactions",
    label: "Transactions",
    columns: [
      { key: "execution_date", label: "Date", width: "w-28" },
      { key: "symbol", label: "Symbol", width: "w-24" },
      { key: "instrument_name", label: "Instrument", width: "w-44" },
      { key: "transaction_type", label: "Type", width: "w-28" },
      { key: "quantity", label: "Qty", width: "w-24" },
      { key: "unit_price", label: "Price", width: "w-24" },
      { key: "gross_amount", label: "Amount", width: "w-28" },
    ],
  },
  {
    key: "fund_ledger",
    label: "Fund Ledger",
    columns: [
      { key: "transaction_date", label: "Date", width: "w-28" },
      { key: "transaction_type", label: "Type", width: "w-28" },
      { key: "narration", label: "Narration", width: "w-56" },
      { key: "debit", label: "Debit", width: "w-24" },
      { key: "credit", label: "Credit", width: "w-24" },
      { key: "balance", label: "Balance", width: "w-28" },
    ],
  },
  {
    key: "bank_transactions",
    label: "Bank Tx",
    columns: [
      { key: "transaction_date", label: "Date", width: "w-28" },
      { key: "bank_name", label: "Bank", width: "w-24" },
      { key: "category", label: "Category", width: "w-28" },
      { key: "narration", label: "Narration", width: "w-56" },
      { key: "debit", label: "Debit", width: "w-24" },
      { key: "credit", label: "Credit", width: "w-24" },
    ],
  },
  {
    key: "epf_entries",
    label: "EPF Entries",
    columns: [
      { key: "financial_year", label: "FY", width: "w-24" },
      { key: "wage_month", label: "Month", width: "w-24" },
      { key: "company_name", label: "Company", width: "w-48" },
      { key: "tx_type", label: "Type", width: "w-24" },
      { key: "ee_deposit", label: "EE Dep", width: "w-24" },
      { key: "er_deposit", label: "ER Dep", width: "w-24" },
    ],
  },
];

export default function UserPortfolioModal({
  open,
  initialTab = "upload",
  users,
  activeUserId,
  onClose,
  onSelectUser,
  onUsersChanged,
  onDataChanged,
}: UserPortfolioModalProps) {
  const [tab, setTab] = useState<"upload" | "users">(initialTab);
  const [uploadUserId, setUploadUserId] = useState<number>(activeUserId);
  const [platform, setPlatform] = useState<string>("Auto");
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [symbolOverrides, setSymbolOverrides] = useState<Record<string, string>>({});
  const [uploading, setUploading] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [previewBatchId, setPreviewBatchId] = useState<string | null>(null);
  const [previewFiles, setPreviewFiles] = useState<PreviewFileItem[] | null>(null);
  const [approvedFileNames, setApprovedFileNames] = useState<Set<string>>(new Set());
  const [expandedFile, setExpandedFile] = useState<string | null>(null);
  const [activeCollection, setActiveCollection] = useState<Record<string, PreviewCollectionKey>>({});
  const [previewLimit, setPreviewLimit] = useState<number>(25);
  const [uploadResults, setUploadResults] = useState<UploadResultItem[] | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const [newName, setNewName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [creating, setCreating] = useState(false);
  const [userError, setUserError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setTab(users.length === 0 ? "users" : initialTab);
  }, [open, initialTab, users.length]);

  useEffect(() => {
    if (users.length > 0 && !users.some((u) => u.id === uploadUserId)) {
      setUploadUserId(activeUserId || users[0].id);
    }
  }, [users, activeUserId, uploadUserId]);

  if (!open) return null;

  const discardPreviewBatch = async (batchId: string | null) => {
    if (!batchId) return;
    await fetch(`/api/users/${uploadUserId}/upload/preview/${batchId}`, {
      method: "DELETE",
    }).catch(() => {});
  };

  const handleCloseModal = () => {
    if (previewBatchId) {
      void discardPreviewBatch(previewBatchId);
      setPreviewBatchId(null);
      setPreviewFiles(null);
    }
    onClose();
  };

  const handleFilePick = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? []);
    if (files.length > 0) {
      if (previewBatchId) {
        void discardPreviewBatch(previewBatchId);
        setPreviewBatchId(null);
        setPreviewFiles(null);
      }
      setSelectedFiles(files);
      setSymbolOverrides({});
      setUploadResults(null);
      setUploadError(null);
    }
  };

  const handlePreviewParse = async () => {
    if (selectedFiles.length === 0) return;
    setUploading(true);
    setUploadError(null);
    setUploadResults(null);
    if (previewBatchId) {
      await discardPreviewBatch(previewBatchId);
      setPreviewBatchId(null);
      setPreviewFiles(null);
    }
    try {
      const form = new FormData();
      form.append("platform", platform);
      if (Object.keys(symbolOverrides).length > 0) {
        form.append("symbol_overrides", JSON.stringify(symbolOverrides));
      }
      for (const f of selectedFiles) {
        form.append("files", f);
      }
      const res = await fetch(`/api/users/${uploadUserId}/upload/preview`, {
        method: "POST",
        body: form,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Preview parse failed");
      }
      const data = await res.json();
      const files: PreviewFileItem[] = data.files ?? [];
      setPreviewBatchId(data.batch_id ?? null);
      setPreviewFiles(files);

      const defaultApproved = new Set<string>();
      const defaultCols: Record<string, PreviewCollectionKey> = {};
      let firstExpand: string | null = null;
      for (const f of files) {
        if (f.status === "ready_for_review" || f.status === "needs_input") {
          defaultApproved.add(f.filename);
          if (!firstExpand) firstExpand = f.filename;
          const firstNonEmpty = COLLECTION_META.find((m) => (f[m.key]?.length ?? 0) > 0);
          if (firstNonEmpty) defaultCols[f.filename] = firstNonEmpty.key;
        }
      }
      setApprovedFileNames(defaultApproved);
      setActiveCollection(defaultCols);
      setExpandedFile(firstExpand);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Preview parse failed");
    } finally {
      setUploading(false);
    }
  };

  const applySymbolToPreviewFile = (filename: string, rawSymbol: string) => {
    const sym = rawSymbol.toUpperCase();
    setSymbolOverrides((prev) => ({ ...prev, [filename]: sym }));
    setPreviewFiles((prev) =>
      prev
        ? prev.map((f) => {
            if (f.filename !== filename) return f;
            const replaceUnknown = (rows?: Record<string, any>[]) =>
              rows?.map((r) => {
                const next = { ...r };
                if (next.symbol === "UNKNOWN_SYMBOL" || f.missing_field === "symbol") {
                  next.symbol = sym || "UNKNOWN_SYMBOL";
                }
                if (typeof next.instrument_name === "string" && next.instrument_name.includes("UNKNOWN_SYMBOL")) {
                  next.instrument_name = next.instrument_name.replace(/UNKNOWN_SYMBOL/g, sym || "UNKNOWN_SYMBOL");
                }
                if (typeof next.external_order_id === "string" && next.external_order_id.includes("UNKNOWN_SYMBOL")) {
                  next.external_order_id = next.external_order_id.replace(/UNKNOWN_SYMBOL/g, sym || "UNKNOWN_SYMBOL");
                }
                return next;
              });
            return {
              ...f,
              status: sym.trim() ? "ready_for_review" : "needs_input",
              us_lots: replaceUnknown(f.us_lots),
              holdings: replaceUnknown(f.holdings),
              transactions: replaceUnknown(f.transactions),
            };
          })
        : prev
    );
  };

  const updatePreviewCell = (
    filename: string,
    colKey: PreviewCollectionKey,
    rowIdx: number,
    field: string,
    value: string
  ) => {
    setPreviewFiles((prev) =>
      prev
        ? prev.map((f) => {
            if (f.filename !== filename) return f;
            const rows = [...(f[colKey] ?? [])];
            rows[rowIdx] = { ...rows[rowIdx], [field]: value };
            return { ...f, [colKey]: rows };
          })
        : prev
    );
  };

  const deletePreviewRow = (filename: string, colKey: PreviewCollectionKey, rowIdx: number) => {
    setPreviewFiles((prev) =>
      prev
        ? prev.map((f) => {
            if (f.filename !== filename) return f;
            const rows = (f[colKey] ?? []).filter((_, idx) => idx !== rowIdx);
            return { ...f, [colKey]: rows };
          })
        : prev
    );
  };

  const handleApproveCommit = async () => {
    if (!previewBatchId || !previewFiles) return;
    const toCommit = previewFiles.filter(
      (f) =>
        approvedFileNames.has(f.filename) &&
        (f.status === "ready_for_review" || f.status === "needs_input")
    );
    if (toCommit.length === 0) return;

    setCommitting(true);
    setUploadError(null);
    try {
      const res = await fetch(`/api/users/${uploadUserId}/upload/commit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          batch_id: previewBatchId,
          platform,
          approved_files: toCommit.map((f) => ({
            filename: f.filename,
            statement_type: f.statement_type ?? "unknown",
            period_start: f.period_start ?? null,
            period_end: f.period_end ?? null,
            holdings: f.holdings ?? [],
            transactions: f.transactions ?? [],
            fund_ledger: f.fund_ledger ?? [],
            us_lots: f.us_lots ?? [],
            bank_transactions: f.bank_transactions ?? [],
            epf_entries: f.epf_entries ?? [],
          })),
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to commit statements");
      }
      const data = await res.json();
      const committedResults: UploadResultItem[] = data.results ?? [];
      const skippedOrErrors: UploadResultItem[] = previewFiles
        .filter((f) => f.status === "skipped_duplicate" || f.status === "error")
        .map((f) => ({
          filename: f.filename,
          status: f.status,
          statement_type: f.statement_type,
          rows_parsed: f.rows_parsed,
          error: f.error,
        }));
      setUploadResults([...committedResults, ...skippedOrErrors]);
      setPreviewBatchId(null);
      setPreviewFiles(null);
      setSelectedFiles([]);
      await onUsersChanged();
      if (uploadUserId === activeUserId) {
        await onDataChanged();
      }
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Commit failed");
    } finally {
      setCommitting(false);
    }
  };

  const handleDiscardPreview = async () => {
    await discardPreviewBatch(previewBatchId);
    setPreviewBatchId(null);
    setPreviewFiles(null);
    setUploadError(null);
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setCreating(true);
    setUserError(null);
    try {
      const res = await fetch("/api/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: newName.trim(), email: newEmail.trim() || null }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to create user");
      }
      const data = await res.json();
      setNewName("");
      setNewEmail("");
      await onUsersChanged();
      if (data.user?.id) {
        setUploadUserId(data.user.id);
        onSelectUser(data.user.id);
        setTab("upload");
      }
    } catch (err) {
      setUserError(err instanceof Error ? err.message : "Failed to create user");
    } finally {
      setCreating(false);
    }
  };

  const handleDeleteUser = async (uid: number, uname: string) => {
    if (!window.confirm(`Delete user "${uname}" and all their uploaded statements?`)) return;
    setUserError(null);
    try {
      const res = await fetch(`/api/users/${uid}`, { method: "DELETE" });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to delete user");
      }
      await onUsersChanged();
      if (activeUserId === uid) {
        onSelectUser(1);
      }
    } catch (err) {
      setUserError(err instanceof Error ? err.message : "Failed to delete user");
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
      <div
        className={`w-full rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl transition-all ${
          previewFiles ? "max-w-5xl" : "max-w-2xl"
        }`}
      >
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
          <div className="flex items-center gap-2.5">
            <Users className="h-5 w-5 text-sky-400" />
            <h2 className="text-base font-semibold text-white">
              Portfolio Profiles &amp; Statement Upload
            </h2>
          </div>
          <button
            onClick={handleCloseModal}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex border-b border-slate-800 px-6">
          <button
            onClick={() => setTab("upload")}
            className={`border-b-2 px-4 py-2.5 text-sm font-medium transition ${
              tab === "upload"
                ? "border-sky-500 text-sky-400"
                : "border-transparent text-slate-400 hover:text-white"
            }`}
          >
            <span className="inline-flex items-center gap-1.5">
              <Upload className="h-4 w-4" /> Upload Statements
            </span>
          </button>
          <button
            onClick={() => setTab("users")}
            className={`border-b-2 px-4 py-2.5 text-sm font-medium transition ${
              tab === "users"
                ? "border-sky-500 text-sky-400"
                : "border-transparent text-slate-400 hover:text-white"
            }`}
          >
            <span className="inline-flex items-center gap-1.5">
              <User className="h-4 w-4" /> Manage Users ({users.length})
            </span>
          </button>
        </div>

        <div className="max-h-[75vh] overflow-y-auto p-6">
          {tab === "upload" ? (
            <div className="space-y-4">
              {previewFiles ? (
                <div className="space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-sky-500/30 bg-sky-500/10 px-4 py-3">
                    <div>
                      <div className="text-sm font-semibold text-white">
                        Review Parsed Output Before Importing
                      </div>
                      <div className="text-xs text-slate-300">
                        Inspect or edit any parsed values below. Nothing is saved to your portfolio until you click{" "}
                        <strong>Approve &amp; Import</strong>.
                      </div>
                    </div>
                    <div className="flex items-center gap-2 text-xs text-slate-300">
                      <span>Rows/page:</span>
                      <select
                        value={previewLimit}
                        onChange={(e) => setPreviewLimit(Number(e.target.value))}
                        className="rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
                      >
                        <option value={10}>10</option>
                        <option value={25}>25</option>
                        <option value={50}>50</option>
                        <option value={1000}>All</option>
                      </select>
                    </div>
                  </div>

                  <div className="space-y-3">
                    {previewFiles.map((pf) => {
                      const canApprove =
                        pf.status === "ready_for_review" || pf.status === "needs_input";
                      const isChecked = approvedFileNames.has(pf.filename);
                      const isExpanded = expandedFile === pf.filename;
                      const nonEmptyCols = COLLECTION_META.filter(
                        (m) => (pf[m.key]?.length ?? 0) > 0
                      );
                      const currentColKey =
                        activeCollection[pf.filename] ?? nonEmptyCols[0]?.key ?? "holdings";
                      const currentColMeta =
                        COLLECTION_META.find((m) => m.key === currentColKey) ?? COLLECTION_META[0];
                      const currentRows = pf[currentColKey] ?? [];

                      return (
                        <div
                          key={pf.filename}
                          className="rounded-xl border border-slate-700/80 bg-slate-950/70 overflow-hidden"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 bg-slate-900/60">
                            <div className="flex items-center gap-2.5 min-w-0">
                              {canApprove && (
                                <input
                                  type="checkbox"
                                  checked={isChecked}
                                  onChange={(e) => {
                                    setApprovedFileNames((prev) => {
                                      const next = new Set(prev);
                                      if (e.target.checked) next.add(pf.filename);
                                      else next.delete(pf.filename);
                                      return next;
                                    });
                                  }}
                                  className="h-4 w-4 rounded border-slate-600 bg-slate-950 text-sky-500"
                                />
                              )}
                              <button
                                type="button"
                                onClick={() =>
                                  setExpandedFile(isExpanded ? null : pf.filename)
                                }
                                className="flex items-center gap-1.5 text-left min-w-0"
                              >
                                {canApprove &&
                                  (isExpanded ? (
                                    <ChevronDown className="h-4 w-4 text-slate-400 shrink-0" />
                                  ) : (
                                    <ChevronRight className="h-4 w-4 text-slate-400 shrink-0" />
                                  ))}
                                <span className="truncate text-sm font-medium text-white">
                                  {pf.filename}
                                </span>
                              </button>
                            </div>

                            <div className="flex flex-wrap items-center gap-2 text-xs">
                              {pf.statement_type && (
                                <span className="rounded-md bg-slate-800 px-2 py-0.5 font-mono text-slate-300">
                                  {pf.statement_type}
                                </span>
                              )}
                              {pf.period_start && pf.period_end && (
                                <span className="text-slate-400">
                                  {pf.period_start} → {pf.period_end}
                                </span>
                              )}
                              {pf.status === "ready_for_review" ? (
                                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-emerald-300">
                                  <CheckCircle2 className="h-3.5 w-3.5" /> Ready
                                </span>
                              ) : pf.status === "needs_input" ? (
                                <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2.5 py-0.5 text-amber-300">
                                  <AlertTriangle className="h-3.5 w-3.5" /> Needs Symbol
                                </span>
                              ) : pf.status === "skipped_duplicate" ? (
                                <span className="rounded-full bg-amber-500/15 px-2.5 py-0.5 text-amber-300">
                                  Duplicate (already imported)
                                </span>
                              ) : (
                                <span className="rounded-full bg-rose-500/15 px-2.5 py-0.5 text-rose-300">
                                  {pf.error || "Error"}
                                </span>
                              )}
                            </div>
                          </div>

                          {pf.warnings && pf.warnings.length > 0 && (
                            <div className="border-t border-slate-800/80 bg-amber-500/5 px-4 py-2 space-y-1.5">
                              {pf.warnings.map((w, wi) => (
                                <div
                                  key={wi}
                                  className="flex items-center gap-2 text-xs text-amber-300"
                                >
                                  <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                                  <span>{w}</span>
                                </div>
                              ))}
                              {pf.missing_field === "symbol" && (
                                <div className="flex flex-wrap items-center gap-2 pt-1">
                                  <label className="text-xs font-medium text-slate-300">
                                    Ticker Symbol:
                                  </label>
                                  <input
                                    type="text"
                                    placeholder="Enter ticker (e.g. AAPL)"
                                    value={symbolOverrides[pf.filename] ?? ""}
                                    onChange={(e) =>
                                      applySymbolToPreviewFile(pf.filename, e.target.value)
                                    }
                                    className="rounded-md border border-amber-500/50 bg-slate-900 px-2.5 py-1 text-xs text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
                                  />
                                </div>
                              )}
                            </div>
                          )}

                          {canApprove && isExpanded && nonEmptyCols.length > 0 && (
                            <div className="border-t border-slate-800 p-3 space-y-2.5">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex flex-wrap gap-1.5">
                                  {nonEmptyCols.map((col) => (
                                    <button
                                      key={col.key}
                                      type="button"
                                      onClick={() =>
                                        setActiveCollection((prev) => ({
                                          ...prev,
                                          [pf.filename]: col.key,
                                        }))
                                      }
                                      className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                                        currentColKey === col.key
                                          ? "bg-sky-600 text-white"
                                          : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                                      }`}
                                    >
                                      {col.label} ({pf[col.key]?.length ?? 0})
                                    </button>
                                  ))}
                                </div>
                                <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
                                  <Pencil className="h-3 w-3" /> Click any cell to edit
                                </span>
                              </div>

                              <div className="max-h-72 overflow-auto rounded-lg border border-slate-800">
                                <table className="w-full text-left text-xs">
                                  <thead className="sticky top-0 bg-slate-900 text-slate-400">
                                    <tr>
                                      <th className="px-2 py-1.5 font-medium">#</th>
                                      {currentColMeta.columns.map((c) => (
                                        <th key={c.key} className="px-2 py-1.5 font-medium">
                                          {c.label}
                                        </th>
                                      ))}
                                      <th className="px-2 py-1.5 font-medium text-right">
                                        Remove
                                      </th>
                                    </tr>
                                  </thead>
                                  <tbody className="divide-y divide-slate-800/70">
                                    {currentRows.slice(0, previewLimit).map((row, rIdx) => (
                                      <tr key={rIdx} className="hover:bg-slate-900/40">
                                        <td className="px-2 py-1 text-slate-500">{rIdx + 1}</td>
                                        {currentColMeta.columns.map((c) => (
                                          <td key={c.key} className="px-1.5 py-1">
                                            <input
                                              type="text"
                                              value={String(row[c.key] ?? "")}
                                              onChange={(e) =>
                                                updatePreviewCell(
                                                  pf.filename,
                                                  currentColKey,
                                                  rIdx,
                                                  c.key,
                                                  e.target.value
                                                )
                                              }
                                              className={`${
                                                c.width ?? "w-24"
                                              } rounded border border-transparent bg-transparent px-1.5 py-0.5 text-xs text-slate-200 focus:border-sky-500 focus:bg-slate-900 focus:outline-none`}
                                            />
                                          </td>
                                        ))}
                                        <td className="px-2 py-1 text-right">
                                          <button
                                            type="button"
                                            onClick={() =>
                                              deletePreviewRow(pf.filename, currentColKey, rIdx)
                                            }
                                            title="Remove row"
                                            className="rounded p-1 text-slate-500 hover:bg-rose-500/15 hover:text-rose-400"
                                          >
                                            <Trash2 className="h-3.5 w-3.5" />
                                          </button>
                                        </td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              </div>
                              {currentRows.length > previewLimit && (
                                <div className="text-[11px] text-slate-400">
                                  Showing first {previewLimit} of {currentRows.length} rows. Change{" "}
                                  <strong>Rows/page</strong> above to view more.
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>

                  {uploadError && (
                    <div className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                      <AlertCircle className="h-4 w-4 shrink-0" />
                      <span>{uploadError}</span>
                    </div>
                  )}

                  <div className="flex justify-end gap-2 pt-2">
                    <button
                      type="button"
                      onClick={handleDiscardPreview}
                      disabled={committing}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-sm font-medium text-rose-300 hover:bg-rose-500/20 disabled:opacity-50"
                    >
                      <X className="h-4 w-4" />
                      Discard
                    </button>
                    <button
                      type="button"
                      onClick={handleApproveCommit}
                      disabled={
                        committing ||
                        previewFiles.filter(
                          (f) =>
                            approvedFileNames.has(f.filename) && f.status === "ready_for_review"
                        ).length === 0
                      }
                      className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                    >
                      <Check className="h-4 w-4" />
                      {committing ? "Importing..." : "Approve & Import"}
                    </button>
                  </div>
                </div>
              ) : (
                <>
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-400">
                        Target Portfolio User
                      </label>
                      <select
                        value={uploadUserId}
                        onChange={(e) => setUploadUserId(Number(e.target.value))}
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-sky-500 focus:outline-none"
                      >
                        {users.map((u) => (
                          <option key={u.id} value={u.id}>
                            {u.name} ({u.files_count} files)
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-400">
                        Platform Folder
                      </label>
                      <select
                        value={platform}
                        onChange={(e) => setPlatform(e.target.value)}
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-sky-500 focus:outline-none"
                      >
                        <option value="Auto">Auto-detect by Parser</option>
                        <option value="Groww">Groww</option>
                        <option value="Paytm Money">Paytm Money</option>
                        <option value="Zerodha">Zerodha</option>
                        <option value="US Stocks">US Stocks (CSV)</option>
                        <option value="Bank Statement">Bank Statement (CSV/XLS/XLSX)</option>
                        <option value="CAMS">CAMS</option>
                        <option value="CDSL_CAS">CDSL CAS (PDF)</option>
                        <option value="EPF">EPF Passbook (PDF/XLSX/CSV)</option>
                      </select>
                    </div>
                  </div>

                  <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-700 bg-slate-950/60 px-6 py-8 text-center transition hover:border-sky-500/60 hover:bg-slate-950">
                    <FileUp className="h-8 w-8 text-sky-400" />
                    <div className="mt-2 text-sm font-medium text-white">
                      Click to choose statement files (.xlsx, .xls, .pdf, .csv)
                    </div>
                    <div className="mt-1 text-xs text-slate-400">
                      Supports Groww, Paytm Money, Zerodha, CAMS, and US Stocks/ESPP/RSU CSVs
                    </div>
                    <input
                      type="file"
                      multiple
                      accept=".xlsx,.xls,.pdf,.csv"
                      onChange={handleFilePick}
                      className="hidden"
                    />
                  </label>

                  {selectedFiles.length > 0 && (
                    <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                      <div className="text-xs font-medium text-slate-300">
                        Ready to parse &amp; review ({selectedFiles.length} file
                        {selectedFiles.length > 1 ? "s" : ""}):
                      </div>
                      <ul className="mt-1.5 space-y-1 text-xs text-slate-400">
                        {selectedFiles.map((f, i) => (
                          <li key={i} className="flex items-center justify-between">
                            <span className="truncate">{f.name}</span>
                            <span className="ml-2 shrink-0 text-slate-500">
                              {(f.size / 1024).toFixed(1)} KB
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {uploadError && (
                    <div className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                      <AlertCircle className="h-4 w-4 shrink-0" />
                      <span>{uploadError}</span>
                    </div>
                  )}

                  {uploadResults && (
                    <div className="space-y-1.5 rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                      <div className="text-xs font-semibold text-slate-300">Import Results</div>
                      {uploadResults.map((r, i) => (
                        <div
                          key={i}
                          className="flex flex-wrap items-start justify-between gap-2 text-xs border-b border-slate-800/60 pb-1.5 last:border-0 last:pb-0"
                        >
                          <span className="truncate font-medium text-slate-200">{r.filename}</span>
                          {r.status === "imported" ? (
                            <span className="inline-flex items-center gap-1 text-emerald-400 shrink-0">
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              {r.statement_type} (
                              {r.epf_count
                                ? `${r.epf_count} EPF`
                                : r.bank_tx_count
                                ? `${r.bank_tx_count} Bank`
                                : r.us_lots_count
                                ? `${r.us_lots_count} US Lots`
                                : `${r.holdings_count ?? 0}H / ${r.transactions_count ?? 0}T / ${r.fund_ledger_count ?? 0}L`}
                              )
                            </span>
                          ) : r.status === "skipped_duplicate" ? (
                            <span className="text-amber-300 shrink-0">
                              Duplicate (already imported)
                            </span>
                          ) : (
                            <span className="text-rose-400 break-words">
                              {r.error || r.status}
                            </span>
                          )}
                        </div>
                      ))}
                    </div>
                  )}

                  <div className="flex justify-end gap-2 pt-2">
                    <button
                      onClick={handleCloseModal}
                      className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
                    >
                      Close
                    </button>
                    <button
                      onClick={handlePreviewParse}
                      disabled={uploading || selectedFiles.length === 0}
                      className="inline-flex items-center gap-2 rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-50"
                    >
                      <Upload className="h-4 w-4" />
                      {uploading ? "Parsing for Review..." : "Parse & Review"}
                    </button>
                  </div>
                </>
              )}
            </div>
          ) : (
            <div className="space-y-5">
              <form
                onSubmit={handleCreateUser}
                className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-3"
              >
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Add New Portfolio User
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <input
                    type="text"
                    value={newName}
                    onChange={(e) => setNewName(e.target.value)}
                    placeholder="Full Name (e.g., Priya)"
                    className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
                  />
                  <input
                    type="email"
                    value={newEmail}
                    onChange={(e) => setNewEmail(e.target.value)}
                    placeholder="Email (optional)"
                    className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
                  />
                </div>
                {userError && <div className="text-xs text-rose-400">{userError}</div>}
                <button
                  type="submit"
                  disabled={creating || !newName.trim()}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-50"
                >
                  <Plus className="h-4 w-4" />
                  {creating ? "Creating..." : "Create User & Upload Files"}
                </button>
              </form>

              <div className="space-y-2">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Existing Portfolio Users
                </div>
                {users.map((u) => (
                  <div
                    key={u.id}
                    className={`flex items-center justify-between rounded-xl border p-3.5 ${
                      u.id === activeUserId
                        ? "border-sky-500/60 bg-sky-500/10"
                        : "border-slate-800 bg-slate-950/50"
                    }`}
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-white">{u.name}</span>
                        {u.id === activeUserId && (
                          <span className="rounded-full bg-sky-500/20 px-2 py-0.5 text-[11px] font-medium text-sky-300">
                            Active
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 text-xs text-slate-400">
                        {u.files_count} files • {u.holdings_count} holdings • {u.transactions_count}{" "}
                        transactions
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      {u.id !== activeUserId && (
                        <button
                          onClick={() => {
                            onSelectUser(u.id);
                            setUploadUserId(u.id);
                          }}
                          className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
                        >
                          Switch
                        </button>
                      )}
                      {users.length > 0 && (
                        <button
                          onClick={() => handleDeleteUser(u.id, u.name)}
                          className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-500/15 hover:text-rose-400"
                          title="Delete user"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
