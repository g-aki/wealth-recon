import ExportCsvButton from "../../components/ExportCsvButton";
import { TablePagination } from "../../components/TablePagination";
import { CashflowReconciliation, fmtINR } from "../../types";
import { downloadCsv } from "../../utils/csvExport";

export function AuditCashflowTab({
  cashflowRecon,
  filteredTransfers,
  transfersPager,
}: {
  cashflowRecon: CashflowReconciliation;
  filteredTransfers: CashflowReconciliation["transfer_items"];
  transfersPager: ReturnType<typeof import("../../components/TablePagination").usePagination<CashflowReconciliation["transfer_items"][number]>>;
}) {
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
          <div className="text-xs uppercase text-slate-400">Leg 1: Bank Statements</div>
          <div className="mt-1.5 text-2xl font-bold text-white">
            {cashflowRecon.has_bank_statements
              ? fmtINR(cashflowRecon.leg1_bank.net_bank_outflow)
              : "No Bank CSV/XLS"}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            {cashflowRecon.has_bank_statements
              ? `${cashflowRecon.leg1_bank.matched_transfers} matched • ${cashflowRecon.leg1_bank.unmatched_transfers} unmatched • Div: ${fmtINR(cashflowRecon.leg1_bank.dividends_received)}`
              : "Upload HDFC/ICICI/SBI Bank CSV/XLSX via Upload / Users to match transfers"}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
          <div className="text-xs uppercase text-slate-400">Leg 2: Broker Fund Ledgers</div>
          <div className="mt-1.5 text-2xl font-bold text-sky-400">
            {fmtINR(cashflowRecon.leg2_broker_ledgers.net_cash_deposited)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Deposits: {fmtINR(cashflowRecon.leg2_broker_ledgers.total_deposits)} • Withdrawals:{" "}
            {fmtINR(cashflowRecon.leg2_broker_ledgers.total_withdrawals)} • Idle Cash:{" "}
            {fmtINR(cashflowRecon.leg2_broker_ledgers.total_idle_cash)}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
          <div className="text-xs uppercase text-slate-400">Leg 3: Holdings + Idle Cash</div>
          <div className="mt-1.5 text-2xl font-bold text-emerald-400">
            {fmtINR(cashflowRecon.leg3_holdings.portfolio_plus_cash)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Invested: {fmtINR(cashflowRecon.leg3_holdings.total_invested)} • Market Value:{" "}
            {fmtINR(cashflowRecon.leg3_holdings.total_current_value)}
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
        <h3 className="mb-3 text-sm font-semibold text-white">
          Broker Fund Ledger Cashflow Breakdown (Leg 2)
        </h3>
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
            <tr>
              <th className="pb-2 font-medium">Broker</th>
              <th className="pb-2 text-right font-medium">Entries</th>
              <th className="pb-2 text-right font-medium">Total Deposits</th>
              <th className="pb-2 text-right font-medium">Total Withdrawals</th>
              <th className="pb-2 text-right font-medium">Net Cash Deposited</th>
              <th className="pb-2 text-right font-medium">Latest Idle Cash</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {cashflowRecon.leg2_broker_ledgers.by_platform.map((b) => (
              <tr key={b.platform} className="hover:bg-slate-800/30">
                <td className="py-2.5 font-medium text-white">{b.platform}</td>
                <td className="py-2.5 text-right text-slate-300">{b.entries_count}</td>
                <td className="py-2.5 text-right text-slate-300">{fmtINR(b.deposits)}</td>
                <td className="py-2.5 text-right text-slate-300">{fmtINR(b.withdrawals)}</td>
                <td className="py-2.5 text-right font-medium text-sky-300">{fmtINR(b.net_cash_in)}</td>
                <td className="py-2.5 text-right font-medium text-emerald-400">{fmtINR(b.latest_balance)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {cashflowRecon.transfer_items.length > 0 && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">
              Bank ↔ Broker Transfers ({filteredTransfers.length} / {cashflowRecon.transfer_items.length})
            </h3>
            <ExportCsvButton
              count={filteredTransfers.length}
              onClick={() =>
                downloadCsv("bank_broker_cashflow_audit", filteredTransfers, [
                  { header: "Date", value: (t) => t.date },
                  { header: "Bank", value: (t) => t.bank_name },
                  { header: "Broker", value: (t) => t.platform },
                  { header: "Direction", value: (t) => t.direction },
                  { header: "Amount", value: (t) => t.amount },
                  { header: "Status", value: (t) => t.status },
                  { header: "Narration", value: (t) => t.narration },
                ])
              }
            />
          </div>
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                <th className="pb-2 font-medium">Status</th>
                <th className="pb-2 font-medium">Date</th>
                <th className="pb-2 font-medium">Bank</th>
                <th className="pb-2 font-medium">Broker</th>
                <th className="pb-2 font-medium">Direction</th>
                <th className="pb-2 font-medium">Narration</th>
                <th className="pb-2 text-right font-medium">Amount</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {transfersPager.pageItems.map((t, i) => (
                <tr key={i} className="hover:bg-slate-800/30">
                  <td className="py-2">
                    <span
                      className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                        t.status === "MATCHED"
                          ? "bg-emerald-500/15 text-emerald-300"
                          : t.status === "SETTLED"
                          ? "bg-sky-500/15 text-sky-300"
                          : "bg-amber-500/15 text-amber-300"
                      }`}
                    >
                      {t.status}
                    </span>
                  </td>
                  <td className="py-2 text-slate-300">{t.date}</td>
                  <td className="py-2 text-slate-300">{t.bank_name}</td>
                  <td className="py-2 text-white font-medium">{t.platform}</td>
                  <td className="py-2 text-xs text-slate-400">{t.direction}</td>
                  <td className="py-2 text-xs text-slate-400 max-w-xs truncate">{t.narration}</td>
                  <td className="py-2 text-right font-medium text-white">{fmtINR(t.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <TablePagination
            page={transfersPager.page}
            pageSize={transfersPager.pageSize}
            totalPages={transfersPager.totalPages}
            totalItems={transfersPager.totalItems}
            startIdx={transfersPager.startIdx}
            endIdx={transfersPager.endIdx}
            onPageChange={transfersPager.setPage}
            onPageSizeChange={transfersPager.setPageSize}
          />
        </div>
      )}
    </div>
  );
}
