import ExportCsvButton from "../../components/ExportCsvButton";
import { TablePagination } from "../../components/TablePagination";
import { CdslCasReconciliation, fmtINR, fmtNum } from "../../types";
import { downloadCsv } from "../../utils/csvExport";

export function AuditCdslCasTab({
  cdslCasRecon,
  filteredCasItems,
  casPager,
}: {
  cdslCasRecon: CdslCasReconciliation;
  filteredCasItems: CdslCasReconciliation["items"];
  casPager: ReturnType<typeof import("../../components/TablePagination").usePagination<CdslCasReconciliation["items"][number]>>;
}) {
  if (!cdslCasRecon.has_cdsl_cas) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-8 text-center text-sm text-slate-400">
        No CDSL CAS PDFs imported yet. Upload CDSL CAS PDFs under the <code>CDSL_CAS</code> folder to cross-verify Demat &amp; MF holdings.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
          <div className="text-xs uppercase text-slate-400">
            CDSL CAS Snapshot ({cdslCasRecon.as_of_date})
          </div>
          <div className="mt-1.5 text-2xl font-bold text-white">
            {fmtINR(cdslCasRecon.summary.cas_total_value)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            {cdslCasRecon.summary.cas_count} holdings (Demat + CAMS + KFintech)
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
          <div className="text-xs uppercase text-slate-400">Broker Statements Total</div>
          <div className="mt-1.5 text-2xl font-bold text-sky-400">
            {fmtINR(cdslCasRecon.summary.broker_total_value)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            {cdslCasRecon.summary.broker_count} holdings across Groww + Paytm + Zerodha
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
          <div className="text-xs uppercase text-slate-400">Reconciliation Status</div>
          <div className="mt-2 flex flex-wrap gap-2 text-xs">
            <span className="rounded-md bg-emerald-500/15 px-2.5 py-1 text-emerald-300">
              Matched: {cdslCasRecon.summary.status_counts.MATCHED ?? 0}
            </span>
            <span className="rounded-md bg-amber-500/15 px-2.5 py-1 text-amber-300">
              Qty Diff: {cdslCasRecon.summary.status_counts.QTY_DIFF ?? 0}
            </span>
            <span className="rounded-md bg-sky-500/15 px-2.5 py-1 text-sky-300">
              Only CAS: {cdslCasRecon.summary.status_counts.ONLY_IN_CDSL_CAS ?? 0}
            </span>
            <span className="rounded-md bg-slate-700 px-2.5 py-1 text-slate-300">
              Only Broker: {cdslCasRecon.summary.status_counts.ONLY_IN_BROKER ?? 0}
            </span>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {cdslCasRecon.summary.by_asset_class.map((ac) => (
          <div key={ac.asset_class} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-white">{ac.asset_class}</span>
              <span className="text-emerald-400">
                {ac.matched} / {ac.total} matched
              </span>
            </div>
            <div className="mt-2 space-y-1 text-xs">
              <div className="flex justify-between text-slate-400">
                <span>CDSL CAS:</span>
                <span className="text-slate-200">{fmtINR(ac.cas_value)}</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Brokers:</span>
                <span className="text-slate-200">{fmtINR(ac.broker_value)}</span>
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-white">
          CDSL CAS ↔ Broker Holdings ({filteredCasItems.length} / {cdslCasRecon.items.length})
        </h3>
        <ExportCsvButton
          count={filteredCasItems.length}
          onClick={() =>
            downloadCsv("cdsl_cas_reconciliation", filteredCasItems, [
              { header: "Status", value: (r) => r.status },
              { header: "Asset Class", value: (r) => r.asset_class },
              { header: "DP / Source", value: (r) => r.dp_or_source },
              { header: "Broker", value: (r) => r.broker_source },
              { header: "ISIN", value: (r) => r.isin },
              { header: "Folio / DP", value: (r) => r.folio_no },
              { header: "Instrument", value: (r) => r.instrument_name },
              { header: "Broker Qty", value: (r) => r.broker_qty },
              { header: "CAS Qty", value: (r) => r.cas_qty },
              { header: "Qty Diff", value: (r) => r.qty_diff },
              { header: "Broker Value", value: (r) => r.broker_value },
              { header: "CAS Value", value: (r) => r.cas_value },
            ])
          }
        />
      </div>

      <table className="w-full text-left text-sm">
        <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
          <tr>
            <th className="pb-2.5 font-medium">Status</th>
            <th className="pb-2.5 font-medium">Asset</th>
            <th className="pb-2.5 font-medium">DP / Source</th>
            <th className="pb-2.5 font-medium">Instrument</th>
            <th className="pb-2.5 text-right font-medium">Broker Qty</th>
            <th className="pb-2.5 text-right font-medium">CAS Qty</th>
            <th className="pb-2.5 text-right font-medium">Qty Diff</th>
            <th className="pb-2.5 text-right font-medium">Broker Val</th>
            <th className="pb-2.5 text-right font-medium">CAS Val</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-800/70">
          {casPager.pageItems.map((r, i) => (
            <tr key={i} className="hover:bg-slate-800/30">
              <td className="py-2.5 pr-3">
                <span
                  className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                    r.status === "MATCHED"
                      ? "bg-emerald-500/15 text-emerald-300"
                      : r.status === "QTY_DIFF"
                      ? "bg-amber-500/15 text-amber-300"
                      : r.status === "ONLY_IN_CDSL_CAS"
                      ? "bg-sky-500/15 text-sky-300"
                      : "bg-slate-700 text-slate-300"
                  }`}
                >
                  {r.status}
                </span>
              </td>
              <td className="py-2.5 pr-3 text-xs text-slate-300">{r.asset_class}</td>
              <td className="py-2.5 pr-3 text-xs text-slate-300">
                <div>{r.dp_or_source}</div>
                {r.broker_source !== "—" && r.broker_source !== r.dp_or_source && (
                  <div className="text-[11px] text-slate-500">Broker: {r.broker_source}</div>
                )}
              </td>
              <td className="py-2.5 pr-4">
                <div className="font-medium text-white">{r.instrument_name}</div>
                <div className="text-xs text-slate-400">
                  {r.isin || "—"}
                  {r.folio_no ? ` • ${r.folio_no}` : ""}
                </div>
              </td>
              <td className="py-2.5 text-right text-slate-300">{fmtNum(r.broker_qty, 3)}</td>
              <td className="py-2.5 text-right text-slate-300">{fmtNum(r.cas_qty, 3)}</td>
              <td
                className={`py-2.5 text-right font-medium ${
                  Math.abs(r.qty_diff) <= 0.01 ? "text-slate-400" : "text-amber-300"
                }`}
              >
                {fmtNum(r.qty_diff, 3)}
              </td>
              <td className="py-2.5 text-right text-slate-200">{fmtINR(r.broker_value)}</td>
              <td className="py-2.5 text-right font-medium text-white">{fmtINR(r.cas_value)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <TablePagination
        page={casPager.page}
        pageSize={casPager.pageSize}
        totalPages={casPager.totalPages}
        totalItems={casPager.totalItems}
        startIdx={casPager.startIdx}
        endIdx={casPager.endIdx}
        onPageChange={casPager.setPage}
        onPageSizeChange={casPager.setPageSize}
      />
    </div>
  );
}
