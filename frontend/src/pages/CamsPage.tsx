import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import ExportCsvButton from "../components/ExportCsvButton";
import MultiSelectDropdown from "../components/MultiSelectDropdown";
import { CollapseToggleButton, TablePagination, usePagination } from "../components/TablePagination";
import { Holding, Transaction, fmtINR, fmtNum } from "../types";
import { downloadCsv } from "../utils/csvExport";

interface CamsPageProps {
  holdings: Holding[];
  transactions: Transaction[];
}

export default function CamsPage({ holdings, transactions }: CamsPageProps) {
  const [subTab, setSubTab] = useState<"pdf_holdings" | "xls_holdings" | "pdf_tx" | "xls_tx">(
    "pdf_holdings"
  );
  const [tableExpanded, setTableExpanded] = useState(true);
  const [txTypeFilter, setTxTypeFilter] = useState<string[]>(["BUY", "SELL"]);
  const [search, setSearch] = useState("");

  const pdfHoldings = useMemo(() => {
    const all = holdings.filter((h) => h.source_system === "CAMS_PDF");
    const dates = all
      .map((h) => String(h.as_of_date ?? ""))
      .filter(Boolean)
      .sort();
    const latest = dates.pop() ?? "";
    return latest ? all.filter((h) => String(h.as_of_date ?? "") === latest) : all;
  }, [holdings]);
  const xlsHoldings = useMemo(() => {
    const all = holdings.filter((h) => h.source_system === "CAMS_XLS");
    const dates = all
      .map((h) => String(h.as_of_date ?? ""))
      .filter(Boolean)
      .sort();
    const latest = dates.pop() ?? "";
    return latest ? all.filter((h) => String(h.as_of_date ?? "") === latest) : all;
  }, [holdings]);
  const pdfTxs = useMemo(
    () => transactions.filter((t) => t.source_system === "CAMS_PDF"),
    [transactions]
  );
  const xlsTxs = useMemo(
    () => transactions.filter((t) => t.source_system === "CAMS_XLS"),
    [transactions]
  );

  const filterList = <T extends { instrument_name: string; folio_no?: string | null }>(list: T[]) => {
    if (!search.trim()) return list;
    const q = search.toLowerCase();
    return list.filter((x) =>
      `${x.instrument_name} ${x.folio_no ?? ""}`.toLowerCase().includes(q)
    );
  };

  const activeHoldings = subTab === "pdf_holdings" ? filterList(pdfHoldings) : filterList(xlsHoldings);
  const activeTxs = (subTab === "pdf_tx" ? filterList(pdfTxs) : filterList(xlsTxs)).filter(
    (t) => txTypeFilter.length === 0 || txTypeFilter.includes(t.transaction_type)
  );
  const holdingsPager = usePagination(activeHoldings, 25);
  const txsPager = usePagination(activeTxs, 25);

  const pdfCost = pdfHoldings.reduce((a, h) => a + Number(h.invested_value), 0);
  const pdfVal = pdfHoldings.reduce((a, h) => a + Number(h.current_value), 0);
  const xlsVal = xlsHoldings.reduce((a, h) => a + Number(h.current_value), 0);

  return (
    <div className="space-y-6">
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">CAMS CAS PDF Cost</div>
          <div className="mt-2 text-2xl font-bold text-white">{fmtINR(pdfCost)}</div>
          <div className="mt-1 text-xs text-slate-400">
            CAMS + KFintech ({pdfHoldings.length} folios)
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">CAMS CAS PDF Market Value</div>
          <div className="mt-2 text-2xl font-bold text-sky-400">{fmtINR(pdfVal)}</div>
          <div className="mt-1 text-xs text-emerald-400">P&amp;L: {fmtINR(pdfVal - pdfCost)}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">CAMS XLS Valuation</div>
          <div className="mt-2 text-2xl font-bold text-white">{fmtINR(xlsVal)}</div>
          <div className="mt-1 text-xs text-slate-400">
            CAMS-only AMCs ({xlsHoldings.length} folios)
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">CAMS Transactions</div>
          <div className="mt-2 text-2xl font-bold text-white">{pdfTxs.length + xlsTxs.length}</div>
          <div className="mt-1 text-xs text-slate-400">
            {pdfTxs.length} PDF + {xlsTxs.length} XLS
          </div>
        </div>
      </section>

      <section className="rounded-xl border border-slate-800 bg-slate-900/60">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 px-5 py-4">
          <div className="flex flex-wrap items-center gap-2">
            {[
              { id: "pdf_holdings", label: `CAS PDF Holdings (${pdfHoldings.length})` },
              { id: "xls_holdings", label: `CAMS XLS Holdings (${xlsHoldings.length})` },
              { id: "pdf_tx", label: `CAS PDF Txns (${pdfTxs.length})` },
              { id: "xls_tx", label: `CAMS XLS Txns (${xlsTxs.length})` },
            ].map((t) => (
              <button
                key={t.id}
                onClick={() => setSubTab(t.id as typeof subTab)}
                className={`rounded-lg px-3.5 py-2 text-xs font-medium transition ${
                  subTab === t.id
                    ? "bg-sky-600 text-white shadow-sm"
                    : "border border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700 hover:text-white"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search scheme or folio..."
                className="rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>
            {(subTab === "pdf_tx" || subTab === "xls_tx") && (
              <MultiSelectDropdown
                label="Type"
                options={[
                  { value: "BUY", label: "BUY" },
                  { value: "SELL", label: "SELL" },
                ]}
                selected={txTypeFilter}
                onChange={setTxTypeFilter}
              />
            )}
            <ExportCsvButton
              count={subTab === "pdf_holdings" || subTab === "xls_holdings" ? activeHoldings.length : activeTxs.length}
              onClick={() =>
                subTab === "pdf_holdings" || subTab === "xls_holdings"
                  ? downloadCsv(`cams_${subTab}`, activeHoldings, [
                      { header: "Scheme", value: (h) => h.instrument_name },
                      { header: "Folio", value: (h) => h.folio_no },
                      { header: "ISIN", value: (h) => h.isin },
                      { header: "Units", value: (h) => h.quantity },
                      { header: "Cost Value", value: (h) => h.invested_value },
                      { header: "Market Value", value: (h) => h.current_value },
                      { header: "Unrealized P&L", value: (h) => h.unrealized_pnl },
                    ])
                  : downloadCsv(`cams_${subTab}`, activeTxs, [
                      { header: "Date", value: (t) => t.execution_date },
                      { header: "Scheme", value: (t) => t.instrument_name },
                      { header: "Folio", value: (t) => t.folio_no },
                      { header: "Type", value: (t) => t.transaction_type },
                      { header: "Units", value: (t) => t.quantity },
                      { header: "NAV", value: (t) => t.unit_price },
                      { header: "Amount", value: (t) => t.gross_amount },
                    ])
              }
            />
            <CollapseToggleButton expanded={tableExpanded} onToggle={() => setTableExpanded((v) => !v)} />
          </div>
        </div>

        {tableExpanded && (
        <div className="overflow-x-auto p-5">
          {(subTab === "pdf_holdings" || subTab === "xls_holdings") && (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-3 font-medium">Scheme</th>
                  <th className="pb-3 font-medium">Folio / Registrar</th>
                  <th className="pb-3 text-right font-medium">Units</th>
                  <th className="pb-3 text-right font-medium">NAV</th>
                  <th className="pb-3 text-right font-medium">Cost Value</th>
                  <th className="pb-3 text-right font-medium">Market Value</th>
                  <th className="pb-3 text-right font-medium">P&amp;L</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {holdingsPager.pageItems.map((h) => {
                  const pnl = Number(h.unrealized_pnl);
                  return (
                    <tr key={h.id} className="hover:bg-slate-800/30">
                      <td className="py-3 pr-4">
                        <div className="font-medium text-white">{h.instrument_name}</div>
                        <div className="text-xs text-slate-400">{h.isin || h.amc_or_exchange}</div>
                      </td>
                      <td className="py-3 text-xs text-slate-300">
                        {h.folio_no} • {h.source_platform}
                      </td>
                      <td className="py-3 text-right text-slate-300">{fmtNum(h.quantity, 3)}</td>
                      <td className="py-3 text-right text-slate-300">{fmtINR(h.current_price)}</td>
                      <td className="py-3 text-right text-slate-300">{fmtINR(h.invested_value)}</td>
                      <td className="py-3 text-right font-medium text-white">
                        {fmtINR(h.current_value)}
                      </td>
                      <td
                        className={`py-3 text-right font-medium ${
                          pnl >= 0 ? "text-emerald-400" : "text-rose-400"
                        }`}
                      >
                        {fmtINR(pnl)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
              <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
                <tr>
                  <td colSpan={4} className="py-3 pr-4 text-right text-xs uppercase text-slate-400">
                    Totals ({activeHoldings.length} folios)
                  </td>
                  <td className="py-3 text-right">
                    {fmtINR(activeHoldings.reduce((a, h) => a + Number(h.invested_value), 0))}
                  </td>
                  <td className="py-3 text-right">
                    {fmtINR(activeHoldings.reduce((a, h) => a + Number(h.current_value), 0))}
                  </td>
                  <td className="py-3 text-right text-emerald-400">
                    {fmtINR(activeHoldings.reduce((a, h) => a + Number(h.unrealized_pnl), 0))}
                  </td>
                </tr>
              </tfoot>
            </table>
          )}

          {(subTab === "pdf_tx" || subTab === "xls_tx") && (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-3 font-medium">Date</th>
                  <th className="pb-3 font-medium">Scheme</th>
                  <th className="pb-3 font-medium">Folio</th>
                  <th className="pb-3 font-medium">Type</th>
                  <th className="pb-3 text-right font-medium">Units</th>
                  <th className="pb-3 text-right font-medium">NAV</th>
                  <th className="pb-3 text-right font-medium">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {txsPager.pageItems.map((t) => (
                  <tr key={t.id} className="hover:bg-slate-800/30">
                    <td className="py-2.5 pr-4 whitespace-nowrap text-slate-300">{t.execution_date}</td>
                    <td className="py-2.5 pr-4 text-white">{t.instrument_name}</td>
                    <td className="py-2.5 text-xs text-slate-400">{t.folio_no || "—"}</td>
                    <td className="py-2.5">
                      <span
                        className={`rounded px-2 py-0.5 text-xs font-medium ${
                          t.transaction_type === "BUY"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "bg-amber-500/15 text-amber-300"
                        }`}
                      >
                        {t.transaction_type}
                      </span>
                    </td>
                    <td className="py-2.5 text-right text-slate-300">{fmtNum(t.quantity, 3)}</td>
                    <td className="py-2.5 text-right text-slate-300">{fmtINR(t.unit_price)}</td>
                    <td className="py-2.5 text-right font-medium text-white">
                      {fmtINR(t.gross_amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
                <tr>
                  <td colSpan={6} className="py-3 pr-4 text-right text-xs uppercase text-slate-400">
                    Filtered Total ({activeTxs.length} txns)
                  </td>
                  <td className="py-3 text-right">
                    {fmtINR(activeTxs.reduce((a, t) => a + Number(t.gross_amount), 0))}
                  </td>
                </tr>
              </tfoot>
            </table>
          )}
          <TablePagination
            page={subTab === "pdf_holdings" || subTab === "xls_holdings" ? holdingsPager.page : txsPager.page}
            pageSize={subTab === "pdf_holdings" || subTab === "xls_holdings" ? holdingsPager.pageSize : txsPager.pageSize}
            totalPages={subTab === "pdf_holdings" || subTab === "xls_holdings" ? holdingsPager.totalPages : txsPager.totalPages}
            totalItems={subTab === "pdf_holdings" || subTab === "xls_holdings" ? holdingsPager.totalItems : txsPager.totalItems}
            startIdx={subTab === "pdf_holdings" || subTab === "xls_holdings" ? holdingsPager.startIdx : txsPager.startIdx}
            endIdx={subTab === "pdf_holdings" || subTab === "xls_holdings" ? holdingsPager.endIdx : txsPager.endIdx}
            onPageChange={subTab === "pdf_holdings" || subTab === "xls_holdings" ? holdingsPager.setPage : txsPager.setPage}
            onPageSizeChange={subTab === "pdf_holdings" || subTab === "xls_holdings" ? holdingsPager.setPageSize : txsPager.setPageSize}
          />
        </div>
        )}
      </section>
    </div>
  );
}
