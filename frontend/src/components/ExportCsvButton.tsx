import { Download } from "lucide-react";

interface ExportCsvButtonProps {
  onClick: () => void;
  count?: number;
  label?: string;
}

export default function ExportCsvButton({
  onClick,
  count,
  label = "Export CSV",
}: ExportCsvButtonProps) {
  const disabled = count !== undefined && count === 0;
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-sky-500/60 hover:bg-slate-800 hover:text-white disabled:cursor-not-allowed disabled:opacity-40"
      title={disabled ? "No matching rows to export" : "Download currently filtered rows as CSV"}
    >
      <Download className="h-3.5 w-3.5 text-sky-400" />
      <span>{count !== undefined ? `${label} (${count})` : label}</span>
    </button>
  );
}
