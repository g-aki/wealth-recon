import { useState } from "react";
import { ArrowRight, CheckCircle2, FileUp, Layers, ShieldCheck, UserPlus } from "lucide-react";

interface CreateFirstUserOnboardingProps {
  onUserCreated: (newUserId: number) => Promise<void>;
}

export default function CreateFirstUserOnboarding({
  onUserCreated,
}: CreateFirstUserOnboardingProps) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedName = name.trim();
    if (!trimmedName) {
      setError("Please enter a portfolio user name to continue.");
      return;
    }
    setCreating(true);
    setError(null);
    try {
      const res = await fetch("/api/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: trimmedName,
          email: email.trim() || null,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || "Failed to create portfolio user");
      }
      const data = await res.json();
      const createdId = Number(data?.user?.id);
      if (!createdId) {
        throw new Error("Server did not return a valid user ID");
      }
      await onUserCreated(createdId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create portfolio user");
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl py-10">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-8 shadow-2xl">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-sky-500/15 text-sky-400 ring-1 ring-sky-500/30">
            <UserPlus className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-xl font-semibold text-white">Welcome to Wealth Recon</h2>
            <p className="text-sm text-slate-400">
              Create your first portfolio profile before uploading statements.
            </p>
          </div>
        </div>

        {/* 3-step onboarding flow indicator */}
        <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="rounded-xl border border-sky-500/40 bg-sky-500/10 p-3">
            <div className="flex items-center gap-2 text-xs font-semibold text-sky-300">
              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-sky-500 text-[11px] font-bold text-slate-950">
                1
              </span>
              Create User
            </div>
            <p className="mt-1 text-xs text-slate-300">
              Isolate holdings, EPF, and payslips under your profile.
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-400">
              <FileUp className="h-4 w-4 text-slate-500" />
              2. Upload Statements
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Review &amp; approve parsed broker, bank, EPF, or salary files.
            </p>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-400">
              <Layers className="h-4 w-4 text-slate-500" />
              3. Audit Wealth
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Explore net worth, XIRR, capital gains, and reconciliations.
            </p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label
              htmlFor="first-user-name"
              className="block text-xs font-medium uppercase tracking-wider text-slate-300"
            >
              Portfolio Name <span className="text-rose-400">*</span>
            </label>
            <input
              id="first-user-name"
              type="text"
              autoFocus
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Personal Portfolio or Priya"
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="first-user-email"
              className="block text-xs font-medium uppercase tracking-wider text-slate-400"
            >
              Email <span className="text-slate-500">(optional)</span>
            </label>
            <input
              id="first-user-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
            />
          </div>

          {error && (
            <div
              role="alert"
              className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300"
            >
              {error}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <div className="flex items-center gap-2 text-xs text-slate-400">
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
              <span>Local-first: data stays in your PostgreSQL DB &amp; local disk.</span>
            </div>
            <button
              type="submit"
              disabled={creating || !name.trim()}
              className="inline-flex items-center gap-2 rounded-lg bg-sky-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-sky-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <CheckCircle2 className="h-4 w-4" />
              {creating ? "Creating User..." : "Create User & Continue"}
              <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
