import { Fragment, useMemo, useState } from "react";
import { Search } from "lucide-react";
import ExportCsvButton from "../components/ExportCsvButton";
import MultiSelectDropdown from "../components/MultiSelectDropdown";
import { CollapseToggleButton, TablePagination, usePagination } from "../components/TablePagination";
import { LinkedMFItem, LinkedMFSummary, Transaction, fmtINR, fmtNum } from "../types";
import { downloadCsv } from "../utils/csvExport";

interface TransactionsPageProps {
  transactions: Transaction[];
  linkedMF: LinkedMFItem[];
  linkedMFSummary: LinkedMFSummary | null;
}

const ALL_SOURCES = ["Groww", "Paytm_PDF", "Paytm_EQ", "Paytm_ATS", "CAMS_PDF", "CAMS_XLS", "Zerodha"];
const ALL_ASSETS = ["Equity", "ETF", "Bond", "Mutual Fund"];
const ALL_TYPES = ["BUY", "SELL"];

export default function TransactionsPage({
  transactions,
  linkedMF,
  linkedMFSummary,
}: TransactionsPageProps) {
  const [view, setView] = useState<"linked_mf" | "raw">("linked_mf");
  const [sourceFilter, setSourceFilter] = useState<string[]>(ALL_SOURCES);
  const [assetFilter, setAssetFilter] = useState<string[]>(ALL_ASSETS);
  const [txTypeFilter, setTxTypeFilter] = useState<string[]>(ALL_TYPES);
  const [linkFilter, setLinkFilter] = useState<string[]>(["MULTI", "SINGLE"]);
  const [expandedLinkId, setExpandedLinkId] = useState<string | null>(null);
  const [tableExpanded, setTableExpanded] = useState(true);
  const [search, setSearch] = useState("");

  const filteredLinkedMF = useMemo(() => {
    return linkedMF.filter((item) => {
      const cat = item.source_count >= 2 ? "MULTI" : "SINGLE";
      if (linkFilter.length > 0 && !linkFilter.includes(cat)) return false;
      if (txTypeFilter.length > 0 && !txTypeFilter.includes(item.transaction_type)) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        const hay = `${item.instrument_name} ${item.isin ?? ""} ${item.folio_no ?? ""} ${item.sources.join(" ")}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [linkedMF, linkFilter, txTypeFilter, search]);

  const filteredRaw = useMemo(() => {
    return transactions.filter((t) => {
      if (sourceFilter.length > 0 && !sourceFilter.includes(t.source_system)) return false;
      if (assetFilter.length > 0 && !assetFilter.includes(t.asset_class)) return false;
      if (txTypeFilter.length > 0 && !txTypeFilter.includes(t.transaction_type)) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        const hay = `${t.instrument_name} ${t.isin ?? ""} ${t.symbol ?? ""} ${t.folio_no ?? ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [transactions, sourceFilter, assetFilter, txTypeFilter, search]);

  const linkedPager = usePagination(filteredLinkedMF, 25);
  const rawPager = usePagination(filteredRaw, 25);

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-800 bg-slate-900/60">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 px-5 py-4">
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => setView("linked_mf")}
              className={`rounded-lg px-3.5 py-2 text-xs font-medium transition ${
                view === "linked_mf"
                  ? "bg-sky-600 text-white shadow-sm"
                  : "border border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700 hover:text-white"
              }`}
            >
              Cross-Source MF Ledger ({filteredLinkedMF.length})
            </button>
            <button
              onClick={() => setView("raw")}
              className={`rounded-lg px-3.5 py-2 text-xs font-medium transition ${
                view === "raw"
                  ? "bg-sky-600 text-white shadow-sm"
                  : "border border-slate-800 bg-slate-950/60 text-slate-300 hover:border-slate-700 hover:text-white"
              }`}
            >
              All India Orders &amp; Trades ({filteredRaw.length})
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search scheme, stock, ISIN, folio..."
                className="rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>

            {view === "linked_mf" ? (
              <>
                <MultiSelectDropdown
                  label="Link"
                  options={[
                    { value: "MULTI", label: `Linked 2+ (${linkedMFSummary?.linked_multi_source ?? 0})` },
                    { value: "SINGLE", label: `Single (${linkedMFSummary?.single_source_only ?? 0})` },
                  ]}
                  selected={linkFilter}
                  onChange={setLinkFilter}
                />
                <MultiSelectDropdown
                  label="Type"
                  options={[
                    { value: "BUY", label: "BUY" },
                    { value: "SELL", label: "SELL" },
                  ]}
                  selected={txTypeFilter}
                  onChange={setTxTypeFilter}
                />
                <ExportCsvButton
                  count={filteredLinkedMF.length}
                  onClick={() =>
                    downloadCsv("linked_mf_purchases", filteredLinkedMF, [
                      { header: "Date", value: (r) => r.execution_date },
                      { header: "Scheme", value: (r) => r.instrument_name },
                      { header: "Folio", value: (r) => r.folio_no },
                      { header: "Type", value: (r) => r.transaction_type },
                      { header: "Sources", value: (r) => r.sources.join(" | ") },
                      { header: "Units", value: (r) => r.quantity },
                      { header: "NAV", value: (r) => r.unit_price },
                      { header: "Amount", value: (r) => r.gross_amount },
                    ])
                  }
                />
              </>
            ) : (
              <>
                <MultiSelectDropdown
                  label="Source"
                  options={ALL_SOURCES.map((s) => ({ value: s, label: s }))}
                  selected={sourceFilter}
                  onChange={setSourceFilter}
                />
                <MultiSelectDropdown
                  label="Asset Class"
                  options={[
                    { value: "Equity", label: "Stocks" },
                    { value: "ETF", label: "ETF" },
                    { value: "Bond", label: "Bond" },
                    { value: "Mutual Fund", label: "Mutual Fund" },
                  ]}
                  selected={assetFilter}
                  onChange={setAssetFilter}
                />
                <MultiSelectDropdown
                  label="Type"
                  options={[
                    { value: "BUY", label: "BUY" },
                    { value: "SELL", label: "SELL" },
                  ]}
                  selected={txTypeFilter}
                  onChange={setTxTypeFilter}
                />
                <ExportCsvButton
                  count={filteredRaw.length}
                  onClick={() =>
                    downloadCsv("transactions_filtered", filteredRaw, [
                      { header: "Date", value: (t) => t.execution_date },
                      { header: "Source", value: (t) => t.source_system },
                      { header: "Instrument", value: (t) => t.instrument_name },
                      { header: "ISIN", value: (t) => t.isin },
                      { header: "Folio", value: (t) => t.folio_no },
                      { header: "Asset Class", value: (t) => t.asset_class },
                      { header: "Type", value: (t) => t.transaction_type },
                      { header: "Quantity", value: (t) => t.quantity },
                      { header: "Price", value: (t) => t.unit_price },
                      { header: "Amount", value: (t) => t.gross_amount },
                      { header: "Exchange", value: (t) => t.exchange },
                      { header: "Order ID", value: (t) => t.external_order_id },
                    ])
                  }
                />
              </>
            )}
            <CollapseToggleButton expanded={tableExpanded} onToggle={() => setTableExpanded((v) => !v)} />
          </div>
        </div>

        {/* Filtered Buy/Sell Summary Strip */}
        {(() => {
          const rows =
            view === "linked_mf"
              ? filteredLinkedMF.map((r) => ({ type: r.transaction_type, amt: Number(r.gross_amount || 0) }))
              : filteredRaw.map((r) => ({ type: r.transaction_type, amt: Number(r.gross_amount || 0) }));
          const buyTotal = rows.filter((r) => r.type === "BUY").reduce((a, r) => a + r.amt, 0);
          const sellTotal = rows.filter((r) => r.type === "SELL").reduce((a, r) => a + r.amt, 0);
          return (
            <div className="grid grid-cols-2 gap-3 border-b border-slate-800 bg-slate-950/40 px-5 py-3 text-xs sm:grid-cols-4">
              <div>
                <span className="text-slate-400">Records Shown: </span>
                <span className="font-semibold text-white">{fmtNum(rows.length, 0)}</span>
              </div>
              <div>
                <span className="text-slate-400">Total Buy / Purchase: </span>
                <span className="font-semibold text-emerald-300">{fmtINR(buyTotal)}</span>
              </div>
              <div>
                <span className="text-slate-400">Total Sell / Redeem: </span>
                <span className="font-semibold text-amber-300">{fmtINR(sellTotal)}</span>
              </div>
              <div>
                <span className="text-slate-400">Net Inflow: </span>
                <span className="font-semibold text-sky-300">{fmtINR(buyTotal - sellTotal)}</span>
              </div>
            </div>
          );
        })()}

        {tableExpanded && (
        <div className="overflow-x-auto p-5">
          {view === "linked_mf" ? (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-3 font-medium">Link ID</th>
                  <th className="pb-3 font-medium">Date</th>
                  <th className="pb-3 font-medium">Scheme</th>
                  <th className="pb-3 font-medium">Type</th>
                  <th className="pb-3 font-medium">Linked Sources</th>
                  <th className="pb-3 text-right font-medium">Units</th>
                  <th className="pb-3 text-right font-medium">NAV</th>
                  <th className="pb-3 text-right font-medium">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {linkedPager.pageItems.map((item) => {
                  const isExpanded = expandedLinkId === item.link_id;
                  return (
                    <Fragment key={item.link_id}>
                      <tr
                        onClick={() => setExpandedLinkId(isExpanded ? null : item.link_id)}
                        className="cursor-pointer hover:bg-slate-800/40"
                      >
                        <td className="py-3 pr-3 whitespace-nowrap text-xs font-mono text-slate-400">
                          {isExpanded ? "▼" : "▶"} {item.link_id}
                        </td>
                        <td className="py-3 pr-3 whitespace-nowrap text-slate-300">
                          {item.execution_date}
                        </td>
                        <td className="py-3 pr-4">
                          <div className="font-medium text-white">{item.instrument_name}</div>
                          <div className="text-xs text-slate-400">
                            {item.folio_no ? `Folio: ${item.folio_no}` : ""}
                            {item.isin ? ` • ISIN: ${item.isin}` : ""}
                          </div>
                        </td>
                        <td className="py-3 pr-3">
                          <span
                            className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                              item.transaction_type === "BUY"
                                ? "bg-emerald-500/15 text-emerald-300"
                                : "bg-amber-500/15 text-amber-300"
                            }`}
                          >
                            {item.transaction_type}
                          </span>
                        </td>
                        <td className="py-3 pr-3">
                          <div className="flex flex-wrap gap-1">
                            {item.sources.map((src) => (
                              <span
                                key={src}
                                className="rounded bg-slate-800 px-1.5 py-0.5 text-[11px] text-sky-300"
                              >
                                {src === "Paytm_PDF" ? "Paytm" : src}
                              </span>
                            ))}
                          </div>
                        </td>
                        <td className="py-3 text-right text-slate-300">{fmtNum(item.quantity, 3)}</td>
                        <td className="py-3 text-right text-slate-300">{fmtINR(item.unit_price)}</td>
                        <td className="py-3 text-right font-medium text-white">
                          {fmtINR(item.gross_amount)}
                        </td>
                      </tr>
                      {isExpanded && (
                        <tr className="bg-slate-950/80">
                          <td colSpan={8} className="px-6 py-3">
                            <table className="w-full text-xs text-slate-300">
                              <thead>
                                <tr className="border-b border-slate-800 text-slate-500">
                                  <th className="pb-1.5 text-left">Source</th>
                                  <th className="pb-1.5 text-left">Scheme Name in File</th>
                                  <th className="pb-1.5 text-left">Folio</th>
                                  <th className="pb-1.5 text-right">Units</th>
                                  <th className="pb-1.5 text-right">NAV</th>
                                  <th className="pb-1.5 text-right">Amount</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-slate-800/50">
                                {item.occurrences.map((o, i) => (
                                  <tr key={i}>
                                    <td className="py-1.5 font-medium text-sky-300">{o.source_system}</td>
                                    <td className="py-1.5">{o.instrument_name}</td>
                                    <td className="py-1.5">{o.folio_no || "—"}</td>
                                    <td className="py-1.5 text-right">{fmtNum(o.quantity, 3)}</td>
                                    <td className="py-1.5 text-right">{fmtINR(o.unit_price)}</td>
                                    <td className="py-1.5 text-right font-medium text-white">
                                      {fmtINR(o.gross_amount)}
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
              <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
                <tr>
                  <td colSpan={7} className="py-3 pr-4 text-right text-xs uppercase text-slate-400">
                    Filtered Total ({filteredLinkedMF.length} events)
                  </td>
                  <td className="py-3 text-right">
                    {fmtINR(filteredLinkedMF.reduce((a, x) => a + x.gross_amount, 0))}
                  </td>
                </tr>
              </tfoot>
            </table>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-3 font-medium">Date</th>
                  <th className="pb-3 font-medium">Instrument</th>
                  <th className="pb-3 font-medium">Source</th>
                  <th className="pb-3 font-medium">Type</th>
                  <th className="pb-3 text-right font-medium">Qty</th>
                  <th className="pb-3 text-right font-medium">Price</th>
                  <th className="pb-3 text-right font-medium">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {rawPager.pageItems.map((t) => (
                  <tr key={t.id} className="hover:bg-slate-800/30">
                    <td className="py-2.5 pr-4 whitespace-nowrap text-slate-300">{t.execution_date}</td>
                    <td className="py-2.5 pr-4">
                      <div className="font-medium text-white">{t.instrument_name}</div>
                      <div className="text-xs text-slate-400">
                        {t.folio_no ? `Folio: ${t.folio_no} • ` : ""}
                        {t.isin || t.exchange || ""}
                      </div>
                    </td>
                    <td className="py-2.5">
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-sky-300">
                        {t.source_system}
                      </span>
                    </td>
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
                    Filtered Total ({filteredRaw.length} txns)
                  </td>
                  <td className="py-3 text-right">
                    {fmtINR(filteredRaw.reduce((a, t) => a + Number(t.gross_amount), 0))}
                  </td>
                </tr>
              </tfoot>
            </table>
          )}
          <TablePagination
            page={view === "linked_mf" ? linkedPager.page : rawPager.page}
            pageSize={view === "linked_mf" ? linkedPager.pageSize : rawPager.pageSize}
            totalPages={view === "linked_mf" ? linkedPager.totalPages : rawPager.totalPages}
            totalItems={view === "linked_mf" ? linkedPager.totalItems : rawPager.totalItems}
            startIdx={view === "linked_mf" ? linkedPager.startIdx : rawPager.startIdx}
            endIdx={view === "linked_mf" ? linkedPager.endIdx : rawPager.endIdx}
            onPageChange={view === "linked_mf" ? linkedPager.setPage : rawPager.setPage}
            onPageSizeChange={view === "linked_mf" ? linkedPager.setPageSize : rawPager.setPageSize}
          />
        </div>
        )}
      </section>
    </div>
  );
}
