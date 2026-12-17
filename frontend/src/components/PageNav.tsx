import {
  Activity,
  ArrowLeftRight,
  Building2,
  DollarSign,
  FileCheck2,
  Landmark,
  LayoutDashboard,
  ShieldAlert,
  TrendingUp,
} from "lucide-react";
import { PageId } from "../types";

interface PageNavProps {
  activePage: PageId;
  onSelect: (page: PageId) => void;
  missingGapsCount: number;
}

const NAV_ITEMS: { id: PageId; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "all", label: "All (Consolidated)", icon: LayoutDashboard },
  { id: "groww", label: "Groww", icon: TrendingUp },
  { id: "paytm", label: "Paytm Money", icon: Building2 },
  { id: "zerodha", label: "Zerodha", icon: TrendingUp },
  { id: "us_stocks", label: "US Stocks (USD)", icon: DollarSign },
  { id: "cams", label: "CAMS", icon: FileCheck2 },
  { id: "epf", label: "EPF", icon: Landmark },
  { id: "audit", label: "Audit", icon: ShieldAlert },
  { id: "transactions", label: "Transactions", icon: ArrowLeftRight },
];

export default function PageNav({ activePage, onSelect, missingGapsCount }: PageNavProps) {
  return (
    <nav className="border-b border-slate-800 bg-slate-900/40">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-1.5 px-6 py-2.5">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = activePage === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onSelect(item.id)}
              className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition ${
                isActive
                  ? "bg-sky-600 text-white shadow-sm"
                  : "text-slate-400 hover:bg-slate-800/60 hover:text-white"
              }`}
            >
              <Icon className="h-4 w-4" />
              <span>{item.label}</span>
              {item.id === "audit" && missingGapsCount > 0 && (
                <span className="rounded-full bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300">
                  {missingGapsCount}
                </span>
              )}
              {item.id === "audit" && missingGapsCount === 0 && (
                <Activity className="h-3.5 w-3.5 text-emerald-400" />
              )}
            </button>
          );
        })}
      </div>
    </nav>
  );
}
