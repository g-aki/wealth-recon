import { useState } from "react";
import { CheckCircle2, FileUp, Plus, Trash2, Upload, User, Users, X, AlertCircle } from "lucide-react";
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
  const [uploadResults, setUploadResults] = useState<UploadResultItem[] | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const [newName, setNewName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [creating, setCreating] = useState(false);
  const [userError, setUserError] = useState<string | null>(null);

  if (!open) return null;

  const handleFilePick = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? []);
    if (files.length > 0) {
      setSelectedFiles(files);
      setSymbolOverrides({});
      setUploadResults(null);
      setUploadError(null);
    }
  };

  const handleUpload = async () => {
    if (selectedFiles.length === 0) return;
    setUploading(true);
    setUploadError(null);
    setUploadResults(null);
    try {
      const form = new FormData();
      form.append("platform", platform);
      if (Object.keys(symbolOverrides).length > 0) {
        form.append("symbol_overrides", JSON.stringify(symbolOverrides));
      }
      for (const f of selectedFiles) {
        form.append("files", f);
      }
      const res = await fetch(`/api/users/${uploadUserId}/upload`, {
        method: "POST",
        body: form,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Upload failed");
      }
      const data = await res.json();
      const resultsList: UploadResultItem[] = data.results ?? [];
      setUploadResults(resultsList);
      const needsInputNames = new Set(
        resultsList.filter((r) => r.status === "needs_input").map((r) => r.filename)
      );
      setSelectedFiles((prev) => prev.filter((f) => needsInputNames.has(f.name)));
      await onUsersChanged();
      if (uploadUserId === activeUserId) {
        await onDataChanged();
      }
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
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
      <div className="w-full max-w-2xl rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
          <div className="flex items-center gap-2.5">
            <Users className="h-5 w-5 text-sky-400" />
            <h2 className="text-base font-semibold text-white">
              Portfolio Profiles &amp; Statement Upload
            </h2>
          </div>
          <button
            onClick={onClose}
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
                    Ready to upload ({selectedFiles.length} file{selectedFiles.length > 1 ? "s" : ""}):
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
                  <div className="text-xs font-semibold text-slate-300">Parse Results</div>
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
                        <span className="text-amber-300 shrink-0">Duplicate (already imported)</span>
                      ) : r.status === "needs_input" ? (
                        <div className="w-full space-y-1.5 pt-1">
                          <div className="text-amber-300">{r.error}</div>
                          <div className="flex items-center gap-2">
                            <input
                              type="text"
                              placeholder="Enter ticker symbol"
                              value={symbolOverrides[r.filename] ?? ""}
                              onChange={(e) =>
                                setSymbolOverrides((prev) => ({
                                  ...prev,
                                  [r.filename]: e.target.value.toUpperCase(),
                                }))
                              }
                              className="rounded-md border border-amber-500/50 bg-slate-900 px-2.5 py-1 text-xs text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
                            />
                            <span className="text-[11px] text-slate-400">
                              Then click <strong>Upload &amp; Parse</strong> below
                            </span>
                          </div>
                        </div>
                      ) : (
                        <span className="text-rose-400 break-words">{r.error || r.status}</span>
                      )}
                    </div>
                  ))}
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  onClick={onClose}
                  className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
                >
                  Close
                </button>
                <button
                  onClick={handleUpload}
                  disabled={uploading || selectedFiles.length === 0}
                  className="inline-flex items-center gap-2 rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-50"
                >
                  <Upload className="h-4 w-4" />
                  {uploading ? "Uploading & Parsing..." : "Upload & Parse"}
                </button>
              </div>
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
                      {u.id !== 1 && (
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
