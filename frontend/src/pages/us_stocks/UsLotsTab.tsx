import { Search } from "lucide-react";
import ExportCsvButton from "../../components/ExportCsvButton";
import MultiSelectDropdown from "../../components/MultiSelectDropdown";
import { CollapseToggleButton, TablePagination } from "../../components/TablePagination";
import { fmtNum, fmtUSD, UsLot, UsPosition } from "../../types";
import { downloadCsv } from "../../utils/csvExport";

export function UsLotsTab({
  subTab,
  setSubTab,
  groupBySymbol,
  setGroupBySymbol,
  tableExpanded,
  setTableExpanded,
  search,
  setSearch,
  assetFilter,
  setAssetFilter,
  sourceFilter,
  setSourceFilter,
  hpFilter,
  setHpFilter,
  consolidatedPositions,
  filteredLots,
  lotsCount,
  posPager,
  lotsPager,
  isInr,
  fmtVal,
}: {
  subTab: "positions" | "lots";
  setSubTab: (t: "positions" | "lots") => void;
  groupBySymbol: boolean;
  setGroupBySymbol: (fn: (v: boolean) => boolean) => void;
  tableExpanded: boolean;
  setTableExpanded: (fn: (v: boolean) => boolean) => void;
  search: string;
  setSearch: (s: string) => void;
  assetFilter: string[];
  setAssetFilter: (v: string[]) => void;
  sourceFilter: string[];
  setSourceFilter: (v: string[]) => void;
  hpFilter: string[];
  setHpFilter: (v: string[]) => void;
  consolidatedPositions: UsPosition[];
  filteredLots: UsLot[];
  lotsCount: number;
  posPager: ReturnType<typeof import("../../components/TablePagination").usePagination<UsPosition>>;
  lotsPager: ReturnType<typeof import("../../components/TablePagination").usePagination<UsLot>>;
  isInr: boolean;
  fmtVal: (usd: number, inr?: number | null) => string;
}) {
  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/60">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 px-5 py-4">
        <div className="flex items-center gap-2">
          {[
            { id: "positions", label: `Holdings Summary (${consolidatedPositions.length})` },
            { id: "lots", label: `Tax Lots & Vesting History (${lotsCount})` },
          ].map((t) => (
            <button
              key={t.id}
              onClick={() => setSubTab(t.id as "positions" | "lots")}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                subTab === t.id
                  ? "bg-sky-600 text-white"
                  : "bg-slate-950 text-slate-400 hover:text-white"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {subTab === "positions" && (
            <button
              type="button"
              onClick={() => setGroupBySymbol((v) => !v)}
              className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                groupBySymbol
                  ? "border-sky-500/60 bg-sky-500/15 text-sky-300"
                  : "border-slate-700 bg-slate-950 text-slate-300 hover:text-white"
              }`}
            >
              {groupBySymbol ? "Grouped by Symbol" : "Group by Symbol"}
            </button>
          )}
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search symbol, plan, source..."
              className="rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
            />
          </div>
          <MultiSelectDropdown
            label="Asset Class"
            options={[
              { value: "Equity", label: "US Equity" },
              { value: "ETF", label: "US ETF" },
            ]}
            selected={assetFilter}
            onChange={setAssetFilter}
          />
          <MultiSelectDropdown
            label="Broker"
            options={[
              { value: "Schwab", label: "Charles Schwab" },
              { value: "Fidelity", label: "Fidelity" },
            ]}
            selected={sourceFilter}
            onChange={setSourceFilter}
          />
          {subTab === "lots" && (
            <MultiSelectDropdown
              label="Horizon"
              options={[
                { value: "Short Term", label: "Short Term" },
                { value: "Long Term", label: "Long Term" },
              ]}
              selected={hpFilter}
              onChange={setHpFilter}
            />
          )}
          <ExportCsvButton
            count={subTab === "positions" ? consolidatedPositions.length : filteredLots.length}
            onClick={() =>
              subTab === "positions"
                ? downloadCsv("us_positions_usd", consolidatedPositions, [
                    { header: "Symbol", value: (p) => p.symbol },
                    { header: "Asset Class", value: (p) => p.asset_class },
                    { header: "Source", value: (p) => p.broker_platform },
                    { header: "Lots", value: (p) => p.lots_count },
                    { header: "Shares", value: (p) => p.quantity },
                    { header: "Avg Cost (USD)", value: (p) => p.avg_cost_usd },
                    { header: "Current Price (USD)", value: (p) => p.current_price_usd },
                    { header: "Cost Basis (USD)", value: (p) => p.cost_basis_usd },
                    { header: "Market Value (USD)", value: (p) => p.market_value_usd },
                    { header: "Gain/Loss (USD)", value: (p) => p.gain_loss_usd },
                    { header: "Gain/Loss (%)", value: (p) => p.gain_loss_pct },
                  ])
                : downloadCsv("us_tax_lots_usd", filteredLots, [
                    { header: "Acquired Date", value: (l) => l.acquired_date },
                    { header: "Symbol", value: (l) => l.symbol },
                    { header: "Asset Class", value: (l) => l.asset_class },
                    { header: "Broker / Source", value: (l) => l.broker_platform },
                    { header: "Share Source", value: (l) => l.share_source },
                    { header: "Plan ID", value: (l) => l.plan_id },
                    { header: "Holding Period", value: (l) => l.holding_period },
                    { header: "Shares", value: (l) => l.quantity },
                    { header: "Cost/Share (USD)", value: (l) => l.cost_per_share },
                    { header: "Cost Basis (USD)", value: (l) => l.cost_basis },
                    { header: "Price (USD)", value: (l) => l.current_price },
                    { header: "Market Value (USD)", value: (l) => l.market_value },
                    { header: "Gain/Loss (USD)", value: (l) => l.gain_loss },
                    { header: "Holding Period Met Date", value: (l) => l.holding_period_met_date },
                  ])
            }
          />
          <CollapseToggleButton expanded={tableExpanded} onToggle={() => setTableExpanded((v) => !v)} />
        </div>
      </div>

      {tableExpanded && (
        <div className="overflow-x-auto p-5">
          {subTab === "positions" ? (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-3 font-medium">Symbol</th>
                  <th className="pb-3 font-medium">Source</th>
                  <th className="pb-3 font-medium">Asset</th>
                  <th className="pb-3 text-right font-medium">Lots</th>
                  <th className="pb-3 text-right font-medium">Shares</th>
                  <th className="pb-3 text-right font-medium">Avg Cost</th>
                  <th className="pb-3 text-right font-medium">Price</th>
                  <th className="pb-3 text-right font-medium">Cost Basis</th>
                  <th className="pb-3 text-right font-medium">Market Value</th>
                  <th className="pb-3 text-right font-medium">Gain / Loss</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {posPager.pageItems.map((p) => (
                  <tr key={`${p.symbol}-${p.broker_platform}`} className="hover:bg-slate-800/30">
                    <td className="py-3 font-semibold text-white">{p.symbol}</td>
                    <td className="py-3">
                      <span className="rounded-md bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                        {p.broker_platform}
                      </span>
                    </td>
                    <td className="py-3">
                      <span className="rounded-md bg-sky-500/15 px-2 py-0.5 text-xs text-sky-300">
                        {p.asset_class}
                      </span>
                    </td>
                    <td className="py-3 text-right text-slate-300">{p.lots_count}</td>
                    <td className="py-3 text-right text-slate-300">{fmtNum(p.quantity, 4)}</td>
                    <td className="py-3 text-right text-slate-300">
                      {fmtVal(p.avg_cost_usd, p.avg_cost_inr)}
                    </td>
                    <td className="py-3 text-right text-slate-300">
                      {fmtVal(p.current_price_usd, p.current_price_inr)}
                    </td>
                    <td className="py-3 text-right text-slate-300">
                      {fmtVal(p.cost_basis_usd, p.cost_basis_inr)}
                    </td>
                    <td className="py-3 text-right font-medium text-white">
                      {fmtVal(p.market_value_usd, p.market_value_inr)}
                    </td>
                    <td
                      className={`py-3 text-right font-medium ${
                        (isInr ? (p.gain_loss_inr ?? p.gain_loss_usd) : p.gain_loss_usd) >= 0
                          ? "text-emerald-400"
                          : "text-rose-400"
                      }`}
                    >
                      {fmtVal(p.gain_loss_usd, p.gain_loss_inr)} ({p.gain_loss_pct >= 0 ? "+" : ""}
                      {Number(p.gain_loss_pct).toFixed(2)}%)
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
                <tr>
                  <td colSpan={4} className="py-3 pr-4 text-right text-xs uppercase text-slate-400">
                    Filtered Totals ({consolidatedPositions.length} positions)
                  </td>
                  <td className="py-3 text-right text-slate-200">
                    {fmtNum(consolidatedPositions.reduce((a, p) => a + p.quantity, 0), 4)}
                  </td>
                  <td colSpan={2} />
                  <td className="py-3 text-right text-slate-200">
                    {fmtUSD(consolidatedPositions.reduce((a, p) => a + p.cost_basis_usd, 0))}
                  </td>
                  <td className="py-3 text-right text-white">
                    {fmtUSD(consolidatedPositions.reduce((a, p) => a + p.market_value_usd, 0))}
                  </td>
                  <td
                    className={`py-3 text-right ${
                      consolidatedPositions.reduce((a, p) => a + p.gain_loss_usd, 0) >= 0
                        ? "text-emerald-400"
                        : "text-rose-400"
                    }`}
                  >
                    {fmtUSD(consolidatedPositions.reduce((a, p) => a + p.gain_loss_usd, 0))}
                  </td>
                </tr>
              </tfoot>
            </table>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <tr>
                  <th className="pb-3 font-medium">Acquired</th>
                  <th className="pb-3 font-medium">Symbol</th>
                  <th className="pb-3 font-medium">Source / Plan</th>
                  <th className="pb-3 font-medium">Horizon</th>
                  <th className="pb-3 text-right font-medium">Shares</th>
                  <th className="pb-3 text-right font-medium">Cost/Sh</th>
                  <th className="pb-3 text-right font-medium">Cost Basis</th>
                  <th className="pb-3 text-right font-medium">Market Value</th>
                  <th className="pb-3 text-right font-medium">Gain / Loss</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {lotsPager.pageItems.map((l) => {
                  const gl = Number(l.gain_loss);
                  return (
                    <tr key={l.id} className="hover:bg-slate-800/30">
                      <td className="py-2.5 text-slate-300">{l.acquired_date}</td>
                      <td className="py-2.5 font-medium text-white">
                        {l.symbol}{" "}
                        <span className="text-xs text-slate-400">({l.asset_class})</span>
                      </td>
                      <td className="py-2.5 text-xs text-slate-300">
                        <div>{l.broker_platform}</div>
                        <div className="text-slate-500">
                          {l.plan_id || l.share_source || ""}
                          {l.holding_period_met_date ? ` • Met: ${l.holding_period_met_date}` : ""}
                        </div>
                      </td>
                      <td className="py-2.5">
                        <span
                          className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                            l.holding_period.toLowerCase().includes("long")
                              ? "bg-emerald-500/15 text-emerald-300"
                              : "bg-amber-500/15 text-amber-300"
                          }`}
                        >
                          {l.holding_period}
                        </span>
                      </td>
                      <td className="py-2.5 text-right text-slate-300">{fmtNum(l.quantity, 4)}</td>
                      <td className="py-2.5 text-right text-slate-300">
                        {fmtVal(Number(l.cost_per_share), l.acq_fx_rate ? Number(l.cost_per_share) * l.acq_fx_rate : undefined)}
                      </td>
                      <td className="py-2.5 text-right text-slate-300">
                        <div>{fmtVal(Number(l.cost_basis), l.cost_basis_inr)}</div>
                        {isInr && l.acq_fx_rate && (
                          <div className="text-[10px] text-slate-500">@ ₹{l.acq_fx_rate.toFixed(2)}</div>
                        )}
                      </td>
                      <td className="py-2.5 text-right font-medium text-white">
                        {fmtVal(Number(l.market_value), l.market_value_inr)}
                      </td>
                      <td
                        className={`py-2.5 text-right font-medium ${
                          (isInr ? (l.gain_loss_inr ?? gl) : gl) >= 0 ? "text-emerald-400" : "text-rose-400"
                        }`}
                      >
                        {fmtVal(gl, l.gain_loss_inr)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
              <tfoot className="border-t-2 border-slate-700 bg-slate-900/80 text-sm font-semibold text-white">
                <tr>
                  <td colSpan={4} className="py-3 pr-4 text-right text-xs uppercase text-slate-400">
                    Filtered Totals ({filteredLots.length} lots)
                  </td>
                  <td className="py-3 text-right text-slate-200">
                    {fmtNum(filteredLots.reduce((a, l) => a + Number(l.quantity), 0), 4)}
                  </td>
                  <td />
                  <td className="py-3 text-right text-slate-200">
                    {fmtUSD(filteredLots.reduce((a, l) => a + Number(l.cost_basis), 0))}
                  </td>
                  <td className="py-3 text-right text-white">
                    {fmtUSD(filteredLots.reduce((a, l) => a + Number(l.market_value), 0))}
                  </td>
                  <td
                    className={`py-3 text-right ${
                      filteredLots.reduce((a, l) => a + Number(l.gain_loss), 0) >= 0
                        ? "text-emerald-400"
                        : "text-rose-400"
                    }`}
                  >
                    {fmtUSD(filteredLots.reduce((a, l) => a + Number(l.gain_loss), 0))}
                  </td>
                </tr>
              </tfoot>
            </table>
          )}
          <TablePagination
            page={subTab === "positions" ? posPager.page : lotsPager.page}
            pageSize={subTab === "positions" ? posPager.pageSize : lotsPager.pageSize}
            totalPages={subTab === "positions" ? posPager.totalPages : lotsPager.totalPages}
            totalItems={subTab === "positions" ? posPager.totalItems : lotsPager.totalItems}
            startIdx={subTab === "positions" ? posPager.startIdx : lotsPager.startIdx}
            endIdx={subTab === "positions" ? posPager.endIdx : lotsPager.endIdx}
            onPageChange={subTab === "positions" ? posPager.setPage : lotsPager.setPage}
            onPageSizeChange={subTab === "positions" ? posPager.setPageSize : lotsPager.setPageSize}
          />
        </div>
      )}
    </section>
  );
}
