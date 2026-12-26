import { Info } from "lucide-react";

export function StatusBadgeWithTooltip({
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
