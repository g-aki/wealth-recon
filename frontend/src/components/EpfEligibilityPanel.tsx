import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Calendar,
  ChevronDown,
  ChevronUp,
  Info,
  Scale,
  ShieldCheck,
  SlidersHorizontal,
} from "lucide-react";
import { EpfEligibilityCard, EpfEligibilityResponse, fmtINR } from "../types";

interface EpfEligibilityPanelProps {
  userId: number;
}

const STATUS_BADGE: Record<string, string> = {
  ELIGIBLE: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  NOT_ELIGIBLE: "border-slate-700 bg-slate-800/80 text-slate-300",
  CONDITIONALLY_ELIGIBLE: "border-sky-500/40 bg-sky-500/15 text-sky-300",
  INSUFFICIENT_DATA: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  REQUIRES_LEGAL_REVIEW: "border-purple-500/40 bg-purple-500/15 text-purple-300",
};

function CardShell({
  title,
  subtitle,
  card,
  amountLabel,
  isMonthly,
  isTax,
}: {
  title: string;
  subtitle: string;
  card: EpfEligibilityCard;
  amountLabel: string;
  isMonthly?: boolean;
  isTax?: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const taxStatus = card.calculation_breakdown?.tax_status as string | undefined;
  const badgeLabel = isTax && taxStatus ? taxStatus : card.eligibility_status.replace(/_/g, " ");
  const subCategories = (card.calculation_breakdown?.sub_categories ?? []) as Array<{
    category: string;
    eligible: boolean;
    max_amount: number;
    remaining_count: number | null;
    conditions: string[];
  }>;

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="text-sm font-semibold text-white">{title}</div>
          <div className="text-xs text-slate-400">{subtitle}</div>
        </div>
        <span
          className={`shrink-0 rounded-md border px-2 py-0.5 text-[11px] font-medium ${
            STATUS_BADGE[card.eligibility_status] ?? STATUS_BADGE.NOT_ELIGIBLE
          }`}
        >
          {badgeLabel}
        </span>
      </div>

      <div className="flex items-baseline justify-between border-t border-slate-800/80 pt-3">
        <div>
          <div className="text-[11px] uppercase tracking-wider text-slate-400">{amountLabel}</div>
          <div className="mt-0.5 text-xl font-bold text-white">
            {fmtINR(card.eligible_amount)}
            {isMonthly ? <span className="text-xs font-normal text-slate-400"> / mo</span> : null}
          </div>
        </div>
        {card.minimum_retained_amount > 0 && (
          <div className="text-right text-xs text-slate-400">
            <div>Min. Retained</div>
            <div className="font-medium text-slate-200">{fmtINR(card.minimum_retained_amount)}</div>
          </div>
        )}
        {card.earliest_eligibility_date && (
          <div className="text-right text-xs text-slate-400">
            <div>Earliest Date</div>
            <div className="font-medium text-sky-300">{card.earliest_eligibility_date}</div>
          </div>
        )}
      </div>

      {card.calculation_breakdown?.reason && (
        <p className="text-xs text-slate-300 leading-relaxed">{String(card.calculation_breakdown.reason)}</p>
      )}

      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between rounded-lg border border-slate-800 bg-slate-900/60 px-3 py-1.5 text-xs text-slate-300 hover:text-white"
      >
        <span>{expanded ? "Hide Rule & Formula Details" : "View Rule & Formula Details"}</span>
        {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
      </button>

      {expanded && (
        <div className="space-y-2.5 rounded-lg border border-slate-800/80 bg-slate-900/40 p-3 text-xs text-slate-300">
          <div>
            <span className="font-medium text-slate-400">Legal Provision: </span>
            <span className="text-sky-300">{card.applicable_rule}</span>
          </div>
          {card.calculation_breakdown?.formula && (
            <div>
              <span className="font-medium text-slate-400">Formula: </span>
              <span>{String(card.calculation_breakdown.formula)}</span>
            </div>
          )}
          {subCategories.length > 0 && (
            <div className="space-y-1.5 pt-1">
              <div className="font-medium text-slate-400">Purpose Breakdown:</div>
              {subCategories.map((sc) => (
                <div
                  key={sc.category}
                  className="flex items-center justify-between rounded border border-slate-800/80 bg-slate-950/60 px-2.5 py-1.5"
                >
                  <div>
                    <div className="text-slate-200">{sc.category}</div>
                    <div className="text-[11px] text-slate-400">{sc.conditions.join(" ")}</div>
                  </div>
                  <div className="text-right shrink-0 pl-2">
                    <div className={sc.eligible ? "font-semibold text-emerald-300" : "text-slate-500"}>
                      {fmtINR(sc.max_amount)}
                    </div>
                    {sc.remaining_count !== null && (
                      <div className="text-[10px] text-slate-400">{sc.remaining_count} left</div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
          {card.assumptions.length > 0 && (
            <div>
              <div className="font-medium text-slate-400">Assumptions:</div>
              <ul className="list-disc pl-4 text-slate-400 space-y-0.5">
                {card.assumptions.map((a, i) => (
                  <li key={i}>{a}</li>
                ))}
              </ul>
            </div>
          )}
          {card.warnings.length > 0 && (
            <div className="text-amber-300/90 space-y-0.5">
              {card.warnings.map((w, i) => (
                <div key={i}>• {w}</div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function EpfEligibilityPanel({ userId }: EpfEligibilityPanelProps) {
  const [calcDate, setCalcDate] = useState<string>(() => new Date().toISOString().slice(0, 10));
  const [showInputs, setShowInputs] = useState(false);
  const [employedMode, setEmployedMode] = useState<"auto" | "yes" | "no">("auto");
  const [dateOfExit, setDateOfExit] = useState("");
  const [dateOfBirth, setDateOfBirth] = useState("");
  const [panAvailable, setPanAvailable] = useState<"auto" | "yes" | "no">("yes");
  const [form15gh, setForm15gh] = useState(false);
  const [joinedAnother, setJoinedAnother] = useState(false);
  const [permanentMigration, setPermanentMigration] = useState(false);

  const [result, setResult] = useState<EpfEligibilityResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      setError(null);
      try {
        const declarations: Record<string, unknown> = {
          form_15gh_submitted: form15gh,
          joined_another_epfo: joinedAnother,
          permanent_migration_or_incapacity: permanentMigration,
        };
        if (employedMode === "yes") declarations.is_currently_employed = true;
        if (employedMode === "no") declarations.is_currently_employed = false;
        if (dateOfExit) declarations.date_of_exit = dateOfExit;
        if (dateOfBirth) declarations.date_of_birth = dateOfBirth;
        if (panAvailable === "yes") declarations.pan_available = true;
        if (panAvailable === "no") declarations.pan_available = false;

        const resp = await fetch("/api/epf/eligibility", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            user_id: userId,
            calculation_date: calcDate,
            declarations,
          }),
        });
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const json = (await resp.json()) as EpfEligibilityResponse;
        if (!cancelled) setResult(json);
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : "Failed to evaluate EPF eligibility");
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    load();
    return () => {
      cancelled = true;
    };
  }, [userId, calcDate, employedMode, dateOfExit, dateOfBirth, panAvailable, form15gh, joinedAnother, permanentMigration]);

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-400">
            <Scale className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-white">EPF Withdrawal Eligibility &amp; Amount Calculator</h2>
            <p className="text-xs text-slate-400">
              Rule-based Form 31, Form 19, Form 10C, Form 10D &amp; Section 192A tax assessment
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <label className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-300">
            <Calendar className="h-3.5 w-3.5 text-sky-400" />
            <span>As of:</span>
            <input
              type="date"
              value={calcDate}
              onChange={(e) => setCalcDate(e.target.value)}
              className="bg-transparent text-white focus:outline-none"
            />
          </label>
          <button
            type="button"
            onClick={() => setShowInputs((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-sky-500"
          >
            <SlidersHorizontal className="h-3.5 w-3.5 text-sky-400" />
            Member Inputs
          </button>
        </div>
      </div>

      {showInputs && (
        <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-slate-950/70 p-4 sm:grid-cols-2 lg:grid-cols-4 text-xs">
          <label className="space-y-1">
            <span className="text-slate-400">Employment Status</span>
            <select
              value={employedMode}
              onChange={(e) => setEmployedMode(e.target.value as typeof employedMode)}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-white"
            >
              <option value="auto">Auto-detect from Passbook</option>
              <option value="yes">Currently Employed</option>
              <option value="no">Unemployed / Resigned</option>
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-slate-400">Date of Exit (if ceased)</span>
            <input
              type="date"
              value={dateOfExit}
              onChange={(e) => setDateOfExit(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-white"
            />
          </label>
          <label className="space-y-1">
            <span className="text-slate-400">Date of Birth</span>
            <input
              type="date"
              value={dateOfBirth}
              onChange={(e) => setDateOfBirth(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-white"
            />
          </label>
          <label className="space-y-1">
            <span className="text-slate-400">PAN Linked</span>
            <select
              value={panAvailable}
              onChange={(e) => setPanAvailable(e.target.value as typeof panAvailable)}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-white"
            >
              <option value="yes">Yes (10% TDS rate)</option>
              <option value="no">No (20% TDS rate)</option>
              <option value="auto">Unknown</option>
            </select>
          </label>
          <label className="flex items-center gap-2 text-slate-300 pt-1">
            <input type="checkbox" checked={joinedAnother} onChange={(e) => setJoinedAnother(e.target.checked)} />
            Joined another EPFO employer
          </label>
          <label className="flex items-center gap-2 text-slate-300 pt-1">
            <input type="checkbox" checked={permanentMigration} onChange={(e) => setPermanentMigration(e.target.checked)} />
            Permanent migration / incapacity
          </label>
          <label className="flex items-center gap-2 text-slate-300 pt-1">
            <input type="checkbox" checked={form15gh} onChange={(e) => setForm15gh(e.target.checked)} />
            Form 15G / 15H submitted
          </label>
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
          Failed to calculate eligibility: {error}
        </div>
      )}

      {result && (
        <>
          {/* Service & Employment Snapshot Bar */}
          <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-800/80 bg-slate-950/50 p-3.5 sm:grid-cols-4 text-xs">
            <div>
              <div className="text-slate-400">EPF Membership</div>
              <div className="mt-0.5 font-semibold text-white">
                {result.service_summary.total_epf_service_months} months ({result.service_summary.total_epf_service_years} yrs)
              </div>
            </div>
            <div>
              <div className="text-slate-400">EPS Pensionable Service</div>
              <div className="mt-0.5 font-semibold text-sky-300">
                {result.service_summary.total_eps_service_months} months ({result.service_summary.total_eps_service_years} yrs)
              </div>
            </div>
            <div>
              <div className="text-slate-400">Employment Status</div>
              <div className="mt-0.5 font-semibold text-white">
                {result.service_summary.is_currently_employed === true
                  ? "Employed"
                  : result.service_summary.is_currently_employed === false
                  ? `Unemployed (${result.service_summary.unemployment_months ?? 0}m)`
                  : "Unknown"}
              </div>
            </div>
            <div>
              <div className="text-slate-400">5-Yr Tax Continuity</div>
              <div className="mt-0.5 font-semibold text-emerald-300">
                {result.service_summary.continuous_service_for_tax_months} months (
                {result.service_summary.continuous_service_for_tax_months >= 60 ? "Exempt" : "Taxable"})
              </div>
            </div>
          </div>

          {/* 5 Eligibility Cards */}
          <div className={`grid grid-cols-1 gap-4 lg:grid-cols-2 ${loading ? "opacity-60" : ""}`}>
            <CardShell
              title="1. Partial EPF Withdrawal (Form 31)"
              subtitle="Essential Needs, Housing & Special Circumstances"
              card={result.cards.partial_withdrawal}
              amountLabel="Max Withdrawable"
            />
            <CardShell
              title="2. Full EPF Settlement (Form 19)"
              subtitle="Complete EPF balance (excluding EPS)"
              card={result.cards.final_settlement}
              amountLabel="Estimated Settlement"
            />
            <CardShell
              title="3. EPS Withdrawal Benefit (Form 10C)"
              subtitle="Table D lump sum (< 10 yrs EPS) or Scheme Certificate"
              card={result.cards.eps_withdrawal}
              amountLabel="Estimated EPS Benefit"
            />
            <CardShell
              title="4. EPS Monthly Pension (Form 10D)"
              subtitle="Separate monthly pension (>= 10 yrs EPS)"
              card={result.cards.eps_pension}
              amountLabel="Estimated Monthly Pension"
              isMonthly
            />
            <div className="lg:col-span-2">
              <CardShell
                title="5. Tax Implications & Section 192A TDS"
                subtitle="Independent 5-year continuous service taxability check"
                card={result.cards.tax_implications}
                amountLabel="Estimated TDS"
                isTax
              />
            </div>
          </div>

          {result.missing_information.length > 0 && (
            <div className="flex items-start gap-2.5 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-200">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
              <div>
                <span className="font-medium">Missing / Unconfirmed Member Inputs: </span>
                {result.missing_information.join(" • ")}
              </div>
            </div>
          )}

          {result.pending_amendments.length > 0 && (
            <div className="flex items-start gap-2.5 rounded-lg border border-sky-500/30 bg-sky-500/10 px-3.5 py-2.5 text-xs text-sky-200">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
              <div>
                <span className="font-medium">Pending Regulatory Proposal (Not Applied): </span>
                {result.pending_amendments.map((p) => `${p.legal_provision} — ${p.summary}`).join("; ")}
              </div>
            </div>
          )}

          <div className="flex items-center gap-2 text-[11px] text-slate-400">
            <ShieldCheck className="h-3.5 w-3.5 text-slate-500" />
            <span>{result.disclaimer}</span>
          </div>
        </>
      )}
    </section>
  );
}
