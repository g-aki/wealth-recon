import {
  Activity,
  ArrowLeftRight,
  Banknote,
  Building2,
  DollarSign,
  Flame,
  Landmark,
  LayoutDashboard,
  Scale,
  ShieldAlert,
  Target,
  TrendingUp,
  Wallet,
} from "lucide-react";
import { PageId } from "../types";

interface PageNavProps {
  activePage: PageId;
  onSelect: (page: PageId) => void;
  missingGapsCount: number;
}

const NAV_ITEMS: { id: PageId; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "all", label: "Wealth Overview", icon: LayoutDashboard },
  { id: "brokers", label: "Indian Brokers", icon: Building2 },
  { id: "us_stocks", label: "Foreign Stocks", icon: DollarSign },
  { id: "epf", label: "EPF & Retirement", icon: Landmark },
  { id: "salary", label: "Salary Analysis", icon: Banknote },
  { id: "balance_sheet", label: "Balance Sheet", icon: Wallet },
  { id: "wealth_history", label: "Net Worth History", icon: TrendingUp },
  { id: "intelligence", label: "Portfolio Intel", icon: Scale },
  { id: "planning", label: "Goals & Reports", icon: Target },
  { id: "forecasting", label: "Forecast & Health", icon: Flame },
  { id: "audit", label: "Audit & Recon", icon: ShieldAlert },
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
