import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import AssetAllocationSection, { computeAllocation } from "../components/AssetAllocationSection";
import ExportCsvButton from "../components/ExportCsvButton";
import MultiSelectDropdown from "../components/MultiSelectDropdown";
import { CollapseToggleButton, TablePagination, usePagination } from "../components/TablePagination";
import { Holding, Transaction, fmtINR, fmtNum } from "../types";
import { downloadCsv } from "../utils/csvExport";

interface CdslCasPageProps {
  holdings: Holding[];
  transactions: Transaction[];
}

export default function CdslCasPage({ holdings, transactions }: CdslCasPageProps) {
  const [search, setSearch] = useState("");
  const [assetFilter, setAssetFilter] = useState<string[]>([]);
  const [selectedDate, setSelectedDate] = useState<string>("");
  const [holdingsExpanded, setHoldingsExpanded] = useState(true);
  const [txExpanded, setTxExpanded] = useState(false);

  const allCasActive = useMemo(
    () =>
      holdings.filter(
        (h) => h.source_system === "CDSL_CAS" && Number(h.quantity || 0) > 0
      ),
    [holdings]
  );

  const snapshotDates = useMemo(
    () =>
      Array.from(
        new Set(allCasActive.map((h) => String(h.as_of_date ?? "")).filter(Boolean))
      )
        .sort()
        .reverse(),
    [allCasActive]
  );

  const activeDate =
    selectedDate && snapshotDates.includes(selectedDate)
      ? selectedDate
      : snapshotDates[0] ?? "";

  const casHoldings = useMemo(
    () =>
      activeDate
        ? allCasActive.filter((h) => String(h.as_of_date ?? "") === activeDate)
        : allCasActive,
    [allCasActive, activeDate]
  );

  const casTransactions = useMemo(
    () => transactions.filter((t) => t.source_system === "CDSL_CAS"),
    [transactions]
  );

  const allAssets = useMemo(
    () => Array.from(new Set(casHoldings.map((h) => h.asset_class))).sort(),
    [casHoldings]
  );

  const filteredHoldings = useMemo(() => {
    const q = search.trim().toLowerCase();
    return casHoldings.filter((h) => {
      if (assetFilter.length > 0 && !assetFilter.includes(h.asset_class)) return false;
      if (
        q &&
        !`${h.instrument_name} ${h.isin ?? ""} ${h.folio_no ?? ""}`.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [casHoldings, assetFilter, search]);

  const casAllocation = useMemo(() => computeAllocation(casHoldings), [casHoldings]);
  const totalValue = useMemo(
    () => casHoldings.reduce((acc, h) => acc + Number(h.current_value || 0), 0),
    [casHoldings]
  );

  const holdingsPager = usePagination(filteredHoldings, 25);
  const txPager = usePagination(casTransactions, 25);

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">CDSL CAS Valuation</div>
          <div className="mt-2 text-2xl font-bold text-white">{fmtINR(totalValue)}</div>
          <div className="mt-1 text-xs text-slate-400">
            {activeDate ? `Snapshot as of ${activeDate}` : "Depository snapshot value"}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">Active Depository Holdings</div>
          <div className="mt-2 text-2xl font-bold text-sky-400">{casHoldings.length}</div>
          <div className="mt-1 text-xs text-slate-400">{allAssets.length} asset classes</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">CAS Transactions</div>
          <div className="mt-2 text-2xl font-bold text-emerald-400">{casTransactions.length}</div>
          <div className="mt-1 text-xs text-slate-400">Depository &amp; RTA entries</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-xs uppercase text-slate-400">Authoritative Source</div>
          <div className="mt-2 text-lg font-bold text-white">CDSL / NSDL CAS</div>
          <div className="mt-1 text-xs text-slate-400">Reconciled in Audit &amp; Recon</div>
        </div>
      </section>

      <AssetAllocationSection allocation={casAllocation} title="CDSL CAS Asset Breakdown" />

      {/* Holdings Table */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/60">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-5 py-4">
          <h2 className="text-sm font-semibold text-white">
            CDSL CAS Depository Holdings ({filteredHoldings.length})
          </h2>
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search ISIN, symbol, name..."
                className="rounded-lg border border-slate-700 bg-slate-950 pl-8 pr-3 py-1.5 text-xs text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>
            {snapshotDates.length > 1 && (
              <select
                value={activeDate}
                onChange={(e) => setSelectedDate(e.target.value)}
                aria-label="CDSL CAS snapshot date"
                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white focus:border-sky-500 focus:outline-none"
              >
                {snapshotDates.map((d) => (
                  <option key={d} value={d}>
                    Snapshot: {d}
                  </option>
                ))}
              </select>
            )}
            <MultiSelectDropdown
              label="Asset"
              options={allAssets.map((a) => ({ value: a, label: a }))}
              selected={assetFilter}
              onChange={setAssetFilter}
            />
            <ExportCsvButton
              count={filteredHoldings.length}
              onClick={() =>
                downloadCsv("cdsl_cas_holdings", filteredHoldings, [
                  { header: "Instrument", value: (h) => h.instrument_name },
                  { header: "ISIN", value: (h) => h.isin ?? "" },
                  { header: "Asset Class", value: (h) => h.asset_class },
                  { header: "Quantity", value: (h) => h.quantity },
                  { header: "Current Price", value: (h) => h.current_price },
                  { header: "Current Value", value: (h) => h.current_value },
                ])
              }
            />
            <CollapseToggleButton
              expanded={holdingsExpanded}
              onToggle={() => setHoldingsExpanded((v) => !v)}
            />
          </div>
        </div>

        {holdingsExpanded && (
          <div className="overflow-x-auto p-5">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-3 font-medium">Instrument</th>
                  <th className="pb-3 font-medium">Asset Class</th>
                  <th className="pb-3 text-right font-medium">Qty / Units</th>
                  <th className="pb-3 text-right font-medium">Price</th>
                  <th className="pb-3 text-right font-medium">CAS Value</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {holdingsPager.pageItems.map((h) => (
                  <tr key={h.id} className="hover:bg-slate-800/30">
                    <td className="py-2.5 pr-4">
                      <div className="font-medium text-white">{h.instrument_name}</div>
                      <div className="text-xs text-slate-400">{h.isin || h.folio_no || "—"}</div>
                    </td>
                    <td className="py-2.5 pr-3 text-xs text-slate-300">{h.asset_class}</td>
                    <td className="py-2.5 text-right text-slate-300">{fmtNum(h.quantity, 3)}</td>
                    <td className="py-2.5 text-right text-slate-300">
                      {h.current_price ? fmtINR(h.current_price) : "—"}
                    </td>
                    <td className="py-2.5 text-right font-medium text-white">
                      {fmtINR(h.current_value)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <TablePagination
              page={holdingsPager.page}
              pageSize={holdingsPager.pageSize}
              totalPages={holdingsPager.totalPages}
              totalItems={holdingsPager.totalItems}
              startIdx={holdingsPager.startIdx}
              endIdx={holdingsPager.endIdx}
              onPageChange={holdingsPager.setPage}
              onPageSizeChange={holdingsPager.setPageSize}
            />
          </div>
        )}
      </section>

      {/* CAS Transactions Table */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/60">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-5 py-4">
          <h2 className="text-sm font-semibold text-white">
            CDSL CAS Statement Transactions ({casTransactions.length})
          </h2>
          <CollapseToggleButton
            expanded={txExpanded}
            onToggle={() => setTxExpanded((v) => !v)}
          />
        </div>

        {txExpanded && (
          <div className="overflow-x-auto p-5">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-2.5 font-medium">Date</th>
                  <th className="pb-2.5 font-medium">Instrument</th>
                  <th className="pb-2.5 font-medium">Asset</th>
                  <th className="pb-2.5 font-medium">Type</th>
                  <th className="pb-2.5 text-right font-medium">Qty</th>
                  <th className="pb-2.5 text-right font-medium">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {txPager.pageItems.map((t) => (
                  <tr key={t.id} className="hover:bg-slate-800/30">
                    <td className="py-2 pr-3 text-xs text-slate-300">{t.execution_date}</td>
                    <td className="py-2 pr-3 text-xs text-white">{t.instrument_name}</td>
                    <td className="py-2 pr-3 text-xs text-slate-400">{t.asset_class}</td>
                    <td className="py-2 pr-3 text-xs text-slate-300">{t.transaction_type}</td>
                    <td className="py-2 text-right text-xs text-slate-300">{fmtNum(t.quantity, 3)}</td>
                    <td className="py-2 text-right text-xs text-slate-200">{fmtINR(t.gross_amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <TablePagination
              page={txPager.page}
              pageSize={txPager.pageSize}
              totalPages={txPager.totalPages}
              totalItems={txPager.totalItems}
              startIdx={txPager.startIdx}
              endIdx={txPager.endIdx}
              onPageChange={txPager.setPage}
              onPageSizeChange={txPager.setPageSize}
            />
          </div>
        )}
      </section>
    </div>
  );
}
