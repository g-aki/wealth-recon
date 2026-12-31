import { AlertTriangle } from "lucide-react";

export interface FxWarningItem {
  context: string;
  target_date: string;
  matched_date: string | null;
  rate: number;
  status: "DEFAULT_FALLBACK" | "NEAREST_FUTURE" | string;
  message: string;
}

export interface FxWarningsPayload {
  has_warnings: boolean;
  count: number;
  default_fallback_count: number;
  nearest_future_count: number;
  warnings: FxWarningItem[];
}

export default function FxWarningBanner({
  fxWarnings,
}: {
  fxWarnings?: FxWarningsPayload | null;
}) {
  if (!fxWarnings || !fxWarnings.has_warnings || fxWarnings.warnings.length === 0) {
    return null;
  }

  return (
    <div
      role="alert"
      className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-xs text-amber-200"
    >
      <div className="flex items-start gap-2">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
        <div className="space-y-1">
          <div className="font-semibold text-amber-300">
            Estimated FX Rate Warning ({fxWarnings.count})
          </div>
          <p className="text-amber-200/90">
            Some USD → INR amounts used a{" "}
            {fxWarnings.default_fallback_count > 0 ? "default fallback" : ""}
            {fxWarnings.default_fallback_count > 0 && fxWarnings.nearest_future_count > 0
              ? " or "
              : ""}
            {fxWarnings.nearest_future_count > 0 ? "nearest future" : ""} FX rate because no
            historical SBI TT rate was available on or before the transaction date.
          </p>
          <ul className="list-disc space-y-0.5 pl-4 text-amber-100/80">
            {fxWarnings.warnings.slice(0, 5).map((w, idx) => (
              <li key={`${w.status}-${w.target_date}-${idx}`}>{w.message}</li>
            ))}
            {fxWarnings.warnings.length > 5 && (
              <li>...and {fxWarnings.warnings.length - 5} more warning(s).</li>
            )}
          </ul>
        </div>
      </div>
    </div>
  );
}
