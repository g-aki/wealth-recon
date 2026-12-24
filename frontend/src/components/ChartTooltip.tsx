interface TooltipPayloadItem {
  dataKey?: string | number;
  name?: string | number;
  value?: number | string;
  color?: string;
  payload?: Record<string, unknown>;
}

interface ChartTooltipProps {
  active?: boolean;
  payload?: TooltipPayloadItem[];
  label?: string | number;
  formatValue: (val: number) => string;
  showPercent?: boolean;
  showTotal?: boolean;
  hideZero?: boolean;
  headerRight?: (items: TooltipPayloadItem[]) => string | null;
}

export function ChartTooltip({
  active,
  payload,
  label,
  formatValue,
  showPercent = true,
  showTotal = true,
  hideZero = true,
  headerRight,
}: ChartTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;

  const items = hideZero
    ? payload.filter((p) => Number(p.value ?? 0) !== 0)
    : payload;
  if (items.length === 0) return null;

  const absDenom = items.reduce((s, p) => s + Math.abs(Number(p.value ?? 0)), 0);
  const netSum = items.reduce((s, p) => s + Number(p.value ?? 0), 0);
  const rightText = headerRight ? headerRight(items) : showTotal ? formatValue(netSum) : null;

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-xs shadow-xl space-y-1.5">
      <div className="flex items-center justify-between gap-4 border-b border-slate-800 pb-1">
        <span className="font-semibold text-white">
          {label !== undefined && label !== "" ? String(label) : String(items[0]?.name ?? "")}
        </span>
        {rightText && <span className="font-semibold text-sky-400">{rightText}</span>}
      </div>
      <div className="space-y-1">
        {items.map((entry, idx) => {
          const val = Number(entry.value ?? 0);
          const pct = absDenom > 0 ? (Math.abs(val) / absDenom) * 100 : 0;
          const dotColor =
            entry.color ||
            (typeof entry.payload?.color === "string" ? entry.payload.color : "#38bdf8");
          return (
            <div
              key={`${String(entry.dataKey ?? entry.name ?? idx)}-${idx}`}
              className="flex items-center justify-between gap-4"
            >
              <span className="inline-flex items-center gap-1.5 text-slate-300">
                <span
                  className="h-2.5 w-2.5 rounded-sm shrink-0"
                  style={{ backgroundColor: dotColor }}
                />
                {String(entry.name ?? entry.dataKey ?? "")}
              </span>
              <span className="font-medium text-white tabular-nums">
                {formatValue(val)}
                {showPercent && items.length > 1 && (
                  <span className="ml-1 text-slate-400">({pct.toFixed(1)}%)</span>
                )}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export const CHART_GRID_STROKE = "rgba(148, 163, 184, 0.25)";
export const CHART_AXIS_STROKE = "#64748b";
export const CHART_CURSOR_FILL = "rgba(148, 163, 184, 0.14)";
