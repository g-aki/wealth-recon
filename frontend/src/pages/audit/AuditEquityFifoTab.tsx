import ExportCsvButton from "../../components/ExportCsvButton";
import { fmtINR, fmtNum, GrowwStocksAudit, PaytmReconciliation } from "../../types";
import { downloadCsv } from "../../utils/csvExport";

export function AuditEquityFifoTab({
  equityAuditBroker,
  growwStocksAudit,
  paytmRecon,
  filteredPaytmHoldings,
}: {
  equityAuditBroker: "groww" | "paytm";
  growwStocksAudit?: GrowwStocksAudit | null;
  paytmRecon: PaytmReconciliation | null;
  filteredPaytmHoldings: PaytmReconciliation["holdings_audit"];
}) {
  if (equityAuditBroker === "groww" && growwStocksAudit) {
    return (
      <div className="space-y-5">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            <div className="text-xs uppercase text-slate-400">Groww FIFO Matches</div>
            <div className="mt-1 text-lg font-semibold text-emerald-400">
              {growwStocksAudit.summary.exact_qty_matches} / {growwStocksAudit.summary.holdings_count} Exact
            </div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            <div className="text-xs uppercase text-slate-400">Reported Invested</div>
            <div className="mt-1 text-lg font-semibold text-white">
              {fmtINR(growwStocksAudit.summary.total_reported_cost)}
            </div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            <div className="text-xs uppercase text-slate-400">FIFO Derived Invested</div>
            <div className="mt-1 text-lg font-semibold text-sky-400">
              {fmtINR(growwStocksAudit.summary.total_fifo_cost)}
            </div>
          </div>
        </div>
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
            <tr>
              <th className="pb-3 pr-3 font-medium">Status</th>
              <th className="pb-3 pr-4 font-medium">Stock / ETF</th>
              <th className="pb-3 text-right font-medium">Holdings Qty</th>
              <th className="pb-3 text-right font-medium">FIFO Qty</th>
              <th className="pb-3 text-right font-medium">Reported Cost</th>
              <th className="pb-3 text-right font-medium">FIFO Cost</th>
              <th className="pb-3 text-right font-medium">Cost Diff</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {growwStocksAudit.items.map((r, idx) => (
              <tr key={`${r.isin}-${idx}`} className="hover:bg-slate-800/30">
                <td className="py-2.5 pr-3">
                  <span className="rounded-md bg-slate-800 px-2 py-0.5 text-xs text-slate-200">{r.status}</span>
                </td>
                <td className="py-2.5 pr-4">
                  <div className="font-medium text-white">{r.instrument_name}</div>
                  <div className="text-xs text-slate-400">{r.isin}</div>
                </td>
                <td className="py-2.5 text-right text-slate-300">{fmtNum(r.holding_qty, 0)}</td>
                <td className="py-2.5 text-right text-slate-300">{fmtNum(r.fifo_qty, 0)}</td>
                <td className="py-2.5 text-right text-slate-200">{fmtINR(r.reported_cost)}</td>
                <td className="py-2.5 text-right text-sky-300">{fmtINR(r.fifo_cost)}</td>
                <td className="py-2.5 text-right text-slate-300">{fmtINR(r.cost_diff)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  if (equityAuditBroker === "paytm" && paytmRecon) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            <div className="text-xs uppercase text-slate-400">Demat ↔ Tradebook+ATS</div>
            <div className="mt-1 text-lg font-semibold text-emerald-400">
              {paytmRecon.summary.exact_qty_matches} / {paytmRecon.summary.demat_holdings_count} Exact
            </div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            <div className="text-xs uppercase text-slate-400">Derived FIFO Invested</div>
            <div className="mt-1 text-lg font-semibold text-white">
              {fmtINR(paytmRecon.summary.total_derived_invested)}
            </div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            <div className="text-xs uppercase text-slate-400">Demat Current Value</div>
            <div className="mt-1 text-lg font-semibold text-sky-400">
              {fmtINR(paytmRecon.summary.total_current_value)}
            </div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            <div className="text-xs uppercase text-slate-400">Trades ↔ Ledger Days</div>
            <div className="mt-1 text-lg font-semibold text-emerald-400">
              {paytmRecon.summary.trade_days_matched_to_ledger} / {paytmRecon.summary.trade_days_total} Matched
            </div>
          </div>
        </div>

        <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-3 text-xs text-sky-200">
          <strong>Why some holdings show ₹0.00 derived cost:</strong> Demerged shares carry their original cost inside their parent stock, while public issues/IPOs are excluded from exchange Tradebooks and ATS statements.
        </div>

        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white">
            Demat ↔ Tradebook + ATS Holdings Audit ({filteredPaytmHoldings.length} / {paytmRecon.holdings_audit.length})
          </h3>
          <ExportCsvButton
            count={filteredPaytmHoldings.length}
            onClick={() =>
              downloadCsv("paytm_3way_holdings_audit", filteredPaytmHoldings, [
                { header: "Status", value: (r) => r.status },
                { header: "Instrument", value: (r) => r.instrument_name },
                { header: "ISIN", value: (r) => r.isin },
                { header: "Demat Qty", value: (r) => r.demat_qty },
                { header: "FIFO Qty", value: (r) => r.fifo_qty },
                { header: "Derived Invested", value: (r) => r.derived_invested },
                { header: "Current Value", value: (r) => r.current_value },
                { header: "Unrealized P&L", value: (r) => r.unrealized_pnl },
                { header: "Note", value: (r) => r.note },
              ])
            }
          />
        </div>

        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
            <tr>
              <th className="pb-3 font-medium">Status</th>
              <th className="pb-3 font-medium">Instrument</th>
              <th className="pb-3 text-right font-medium">Demat Qty</th>
              <th className="pb-3 text-right font-medium">FIFO Qty</th>
              <th className="pb-3 text-right font-medium">Derived Invested</th>
              <th className="pb-3 text-right font-medium">Current Value</th>
              <th className="pb-3 text-right font-medium">P&amp;L</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {filteredPaytmHoldings.map((r) => (
              <tr key={r.isin} className="hover:bg-slate-800/30">
                <td className="py-2.5 pr-3">
                  <span
                    className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                      r.status === "EXACT_MATCH"
                        ? "bg-emerald-500/15 text-emerald-300"
                        : r.status === "CORPORATE_ACTION"
                        ? "bg-sky-500/15 text-sky-300"
                        : r.status === "GAP_MISMATCH"
                        ? "bg-amber-500/15 text-amber-300"
                        : "bg-slate-700 text-slate-300"
                    }`}
                  >
                    {r.status}
                  </span>
                </td>
                <td className="py-2.5 pr-4">
                  <div className="font-medium text-white">{r.instrument_name}</div>
                  <div className="text-xs text-slate-400">
                    {r.isin} • {r.note}
                  </div>
                </td>
                <td className="py-2.5 text-right text-slate-300">{fmtNum(r.demat_qty, 0)}</td>
                <td className="py-2.5 text-right text-slate-300">{fmtNum(r.fifo_qty, 0)}</td>
                <td className="py-2.5 text-right text-slate-200">{fmtINR(r.derived_invested)}</td>
                <td className="py-2.5 text-right font-medium text-white">{fmtINR(r.current_value)}</td>
                <td
                  className={`py-2.5 text-right font-medium ${
                    r.unrealized_pnl >= 0 ? "text-emerald-400" : "text-rose-400"
                  }`}
                >
                  {fmtINR(r.unrealized_pnl)}
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
            <tr>
              <td colSpan={4} className="py-3 pr-4 text-right text-xs uppercase text-slate-400">
                Totals ({filteredPaytmHoldings.length} holdings)
              </td>
              <td className="py-3 text-right">
                {fmtINR(filteredPaytmHoldings.reduce((a, r) => a + r.derived_invested, 0))}
              </td>
              <td className="py-3 text-right">
                {fmtINR(filteredPaytmHoldings.reduce((a, r) => a + r.current_value, 0))}
              </td>
              <td className="py-3 text-right text-rose-400">
                {fmtINR(filteredPaytmHoldings.reduce((a, r) => a + r.unrealized_pnl, 0))}
              </td>
            </tr>
          </tfoot>
        </table>
      </div>
    );
  }

  return null;
}
