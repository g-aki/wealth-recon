import { useState } from "react";
import { ChevronDown, ChevronUp, Clock } from "lucide-react";
import { HorizonBucket, HorizonItem, fmtINR } from "../types";

interface HoldingHorizonCardProps {
  title?: string;
  cutoffDate: string;
  bucket: HorizonBucket;
  items: HorizonItem[];
}

export default function HoldingHorizonCard({
  title = "Holding Horizon Analysis (Short-Term < 1 Yr vs Long-Term ≥ 1 Yr)",
  cutoffDate,
  bucket,
  items,
}: HoldingHorizonCardProps) {
  const [expanded, setExpanded] = useState(false);

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Clock className="h-4 w-4 text-sky-400" />
          <h2 className="text-sm font-semibold text-white">{title}</h2>
          <span className="rounded-md bg-slate-800 px-2 py-0.5 text-[11px] text-slate-400">
            1-Yr Cutoff: {cutoffDate}
          </span>
        </div>
        <button
          onClick={() => setExpanded((e) => !e)}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1 text-xs font-medium text-sky-300 hover:border-slate-500"
        >
          {expanded ? (
            <>
              Hide Breakdown <ChevronUp className="h-3.5 w-3.5" />
            </>
          ) : (
            <>
              View Holding Breakdown ({items.length}) <ChevronDown className="h-3.5 w-3.5" />
            </>
          )}
        </button>
      </div>

      {/* Progress Bar */}
      <div className="mt-4 flex h-2.5 w-full overflow-hidden rounded-full bg-slate-800">
        <div
          className="bg-emerald-500 transition-all"
          style={{ width: `${bucket.lt_pct}%` }}
          title={`Long-Term: ${bucket.lt_pct}%`}
        />
        <div
          className="bg-amber-500 transition-all"
          style={{ width: `${bucket.st_pct}%` }}
          title={`Short-Term: ${bucket.st_pct}%`}
        />
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-4">
          <div className="flex items-center justify-between text-xs uppercase text-emerald-300">
            <span>Long-Term (≥ 1 Year)</span>
            <span className="font-semibold">{bucket.lt_pct}%</span>
          </div>
          <div className="mt-1.5 text-xl font-bold text-white">{fmtINR(bucket.lt_current)}</div>
          <div className="mt-1 flex justify-between text-xs text-slate-400">
            <span>Invested: {fmtINR(bucket.lt_invested)}</span>
            <span className={bucket.lt_pnl >= 0 ? "text-emerald-400" : "text-rose-400"}>
              P&amp;L: {fmtINR(bucket.lt_pnl)}
            </span>
          </div>
        </div>

        <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-4">
          <div className="flex items-center justify-between text-xs uppercase text-amber-300">
            <span>Short-Term (&lt; 1 Year)</span>
            <span className="font-semibold">{bucket.st_pct}%</span>
          </div>
          <div className="mt-1.5 text-xl font-bold text-white">{fmtINR(bucket.st_current)}</div>
          <div className="mt-1 flex justify-between text-xs text-slate-400">
            <span>Invested: {fmtINR(bucket.st_invested)}</span>
            <span className={bucket.st_pnl >= 0 ? "text-emerald-400" : "text-rose-400"}>
              P&amp;L: {fmtINR(bucket.st_pnl)}
            </span>
          </div>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
          <div className="text-xs uppercase text-slate-400">Unclassified (IPO / Bonus / Demerger)</div>
          <div className="mt-1.5 text-xl font-bold text-slate-200">
            {fmtINR(bucket.unclassified_current)}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Lots without Tradebook acquisition date
          </div>
        </div>
      </div>

      {expanded && (
        <div className="mt-5 overflow-x-auto border-t border-slate-800 pt-4">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 uppercase text-slate-400">
              <tr>
                <th className="pb-2.5 font-medium">Instrument</th>
                <th className="pb-2.5 font-medium">Platform</th>
                <th className="pb-2.5 text-right font-medium">LT Invested</th>
                <th className="pb-2.5 text-right font-medium">LT Current</th>
                <th className="pb-2.5 text-right font-medium">ST Invested</th>
                <th className="pb-2.5 text-right font-medium">ST Current</th>
                <th className="pb-2.5 text-right font-medium">Unclassified</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {items.map((it, idx) => (
                <tr key={idx} className="hover:bg-slate-800/30">
                  <td className="py-2 pr-3 font-medium text-white">{it.instrument_name}</td>
                  <td className="py-2 pr-3 text-slate-400">{it.platform}</td>
                  <td className="py-2 text-right text-slate-300">{fmtINR(it.lt_invested)}</td>
                  <td className="py-2 text-right text-emerald-300">{fmtINR(it.lt_current)}</td>
                  <td className="py-2 text-right text-slate-300">{fmtINR(it.st_invested)}</td>
                  <td className="py-2 text-right text-amber-300">{fmtINR(it.st_current)}</td>
                  <td className="py-2 text-right text-slate-400">{fmtINR(it.unclassified_current)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
