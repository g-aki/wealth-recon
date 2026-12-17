import { Building2, FileCheck2, TrendingUp } from "lucide-react";
import {
  BrokerTabId,
  ComparisonData,
  FundLedgerRow,
  GrowwStocksAudit,
  Holding,
  HoldingHorizonAnalysis,
  PaytmMfAudit,
  PaytmReconciliation,
  Transaction,
} from "../types";
import CamsPage from "./CamsPage";
import GrowwPage from "./GrowwPage";
import PaytmPage from "./PaytmPage";
import ZerodhaPage from "./ZerodhaPage";

interface IndianBrokersHubProps {
  activeBroker: BrokerTabId;
  onSelectBroker: (id: BrokerTabId) => void;
  holdings: Holding[];
  transactions: Transaction[];
  fundLedger: FundLedgerRow[];
  growwCashBalance: number;
  paytmCashBalance: number;
  comparison: ComparisonData | null;
  growwStocksAudit: GrowwStocksAudit | null;
  paytmMfAudit: PaytmMfAudit | null;
  paytmRecon: PaytmReconciliation | null;
  horizon: HoldingHorizonAnalysis | null;
}

interface BrokerDescriptor {
  id: BrokerTabId;
  label: string;
  subtitle: string;
  icon: typeof TrendingUp;
  countFor: (holdings: Holding[]) => number;
}

const BROKER_REGISTRY: BrokerDescriptor[] = [
  {
    id: "groww",
    label: "Groww",
    subtitle: "Stocks, ETFs, Bonds & Direct MFs",
    icon: TrendingUp,
    countFor: (hs) => hs.filter((h) => h.source_system === "Groww").length,
  },
  {
    id: "paytm",
    label: "Paytm Money",
    subtitle: "Demat Equity, MFs & 3-Way Audit",
    icon: Building2,
    countFor: (hs) => hs.filter((h) => h.source_system === "Paytm_PDF").length,
  },
  {
    id: "zerodha",
    label: "Zerodha",
    subtitle: "Console Holdings & EQ Tradebook",
    icon: TrendingUp,
    countFor: (hs) => hs.filter((h) => h.source_system === "Zerodha").length,
  },
  {
    id: "cams",
    label: "CAMS (RTA)",
    subtitle: "Registrar MF Holdings & Ledger",
    icon: FileCheck2,
    countFor: (hs) => hs.filter((h) => h.source_system === "CAMS_PDF").length,
  },
];

export default function IndianBrokersHub({
  activeBroker,
  onSelectBroker,
  holdings,
  transactions,
  fundLedger,
  growwCashBalance,
  paytmCashBalance,
  comparison,
  growwStocksAudit,
  paytmMfAudit,
  paytmRecon,
  horizon,
}: IndianBrokersHubProps) {
  return (
    <div className="space-y-6">
      {/* Scalable Broker Selector Bar */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {BROKER_REGISTRY.map((b) => {
          const Icon = b.icon;
          const count = b.countFor(holdings);
          const selected = activeBroker === b.id;
          return (
            <button
              key={b.id}
              type="button"
              onClick={() => onSelectBroker(b.id)}
              className={`flex items-start justify-between rounded-xl border p-4 text-left transition ${
                selected
                  ? "border-sky-500/60 bg-sky-500/10 shadow-sm"
                  : "border-slate-800 bg-slate-900/60 hover:border-slate-700 hover:bg-slate-900"
              }`}
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <Icon className={`h-4 w-4 ${selected ? "text-sky-400" : "text-slate-400"}`} />
                  <span className={`text-sm font-semibold ${selected ? "text-white" : "text-slate-200"}`}>
                    {b.label}
                  </span>
                </div>
                <div className="text-xs text-slate-400">{b.subtitle}</div>
              </div>
              <span
                className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                  selected ? "bg-sky-500/20 text-sky-300" : "bg-slate-800 text-slate-300"
                }`}
              >
                {count}
              </span>
            </button>
          );
        })}
      </div>

      {activeBroker === "groww" && (
        <GrowwPage
          holdings={holdings}
          transactions={transactions}
          fundLedger={fundLedger}
          growwCashBalance={growwCashBalance}
          comparison={comparison}
          growwStocksAudit={growwStocksAudit}
          horizon={horizon}
        />
      )}

      {activeBroker === "paytm" && (
        <PaytmPage
          holdings={holdings}
          transactions={transactions}
          fundLedger={fundLedger}
          paytmCashBalance={paytmCashBalance}
          paytmMfAudit={paytmMfAudit}
          paytmRecon={paytmRecon}
          horizon={horizon}
        />
      )}

      {activeBroker === "zerodha" && (
        <ZerodhaPage holdings={holdings} transactions={transactions} horizon={horizon} />
      )}

      {activeBroker === "cams" && <CamsPage holdings={holdings} transactions={transactions} />}
    </div>
  );
}
