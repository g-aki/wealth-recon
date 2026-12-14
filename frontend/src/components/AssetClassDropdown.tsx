import { useEffect, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";

export interface AssetOption {
  value: string; // e.g. "Equity", "ETF", "Bond", "Mutual Fund"
  label: string; // e.g. "Stocks", "ETF", "Bond", "Mutual Fund"
}

interface AssetClassDropdownProps {
  options?: AssetOption[];
  selected: string[]; // empty or all selected => ALL
  onChange: (next: string[]) => void;
}

const DEFAULT_OPTIONS: AssetOption[] = [
  { value: "Equity", label: "Stocks" },
  { value: "ETF", label: "ETF" },
  { value: "Bond", label: "Bond" },
];

export default function AssetClassDropdown({
  options = DEFAULT_OPTIONS,
  selected,
  onChange,
}: AssetClassDropdownProps) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, []);

  const allValues = options.map((o) => o.value);
  const isAll = selected.length === 0 || selected.length === allValues.length;

  const toggleAll = () => {
    onChange(allValues);
  };

  const toggleOne = (val: string) => {
    if (isAll && selected.length === 0) {
      onChange([val]);
      return;
    }
    if (selected.includes(val)) {
      const next = selected.filter((v) => v !== val);
      onChange(next.length === 0 ? allValues : next);
    } else {
      onChange([...selected, val]);
    }
  };

  const summaryLabel = isAll
    ? "All"
    : options
        .filter((o) => selected.includes(o.value))
        .map((o) => o.label)
        .join(", ");

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white hover:border-slate-500 focus:border-sky-500 focus:outline-none"
      >
        <span className="text-slate-400">Asset Class:</span>
        <span className="font-medium text-sky-300">{summaryLabel}</span>
        <ChevronDown className="h-4 w-4 text-slate-400" />
      </button>

      {open && (
        <div className="absolute right-0 z-30 mt-1.5 w-48 rounded-lg border border-slate-700 bg-slate-900 p-1.5 shadow-xl">
          <button
            type="button"
            onClick={toggleAll}
            className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-sm text-white hover:bg-slate-800"
          >
            <span
              className={`flex h-4 w-4 items-center justify-center rounded border ${
                isAll
                  ? "border-sky-500 bg-sky-600 text-white"
                  : "border-slate-600 bg-slate-950"
              }`}
            >
              {isAll && <Check className="h-3 w-3" />}
            </span>
            <span className="font-medium">ALL</span>
          </button>

          <div className="my-1 border-t border-slate-800" />

          {options.map((opt) => {
            const checked = isAll || selected.includes(opt.value);
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => toggleOne(opt.value)}
                className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-sm text-slate-200 hover:bg-slate-800"
              >
                <span
                  className={`flex h-4 w-4 items-center justify-center rounded border ${
                    checked
                      ? "border-sky-500 bg-sky-600 text-white"
                      : "border-slate-600 bg-slate-950"
                  }`}
                >
                  {checked && <Check className="h-3 w-3" />}
                </span>
                <span>{opt.label}</span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
