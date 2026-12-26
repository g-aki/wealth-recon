import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  CHART_AXIS_STROKE,
  CHART_CURSOR_FILL,
  CHART_GRID_STROKE,
  ChartTooltip,
} from "../../components/ChartTooltip";
import ExportCsvButton from "../../components/ExportCsvButton";
import MultiSelectDropdown from "../../components/MultiSelectDropdown";
import { CollapseToggleButton, TablePagination } from "../../components/TablePagination";
import { fmtINR, fmtUSD, UsPortfolioData } from "../../types";
import { downloadCsv } from "../../utils/csvExport";

export interface YearlyDividendRow {
  year: string;
  count: number;
  gross: number;
  tax: number;
  net: number;
}

export function UsDividendsTab({
  displayCurrency,
  isInr,
  divSymbolOptions,
  divSymbolFilter,
  setDivSymbolFilter,
  divPeriodMode,
  setDivPeriodMode,
  divExpanded,
  setDivExpanded,
  divSummary,
  dividendsCount,
  filteredDividends,
  yearlyDividends,
  divPager,
  fmtVal,
}: {
  displayCurrency: "USD" | "INR";
  isInr: boolean;
  divSymbolOptions: { value: string; label: string }[];
  divSymbolFilter: string[];
  setDivSymbolFilter: (v: string[]) => void;
  divPeriodMode: "calendar" | "fy";
  setDivPeriodMode: (m: "calendar" | "fy") => void;
  divExpanded: boolean;
  setDivExpanded: (fn: (v: boolean) => boolean) => void;
  divSummary: UsPortfolioData["dividends_summary"] | undefined;
  dividendsCount: number;
  filteredDividends: NonNullable<UsPortfolioData["dividends"]>;
  yearlyDividends: YearlyDividendRow[];
  divPager: ReturnType<typeof import("../../components/TablePagination").usePagination<NonNullable<UsPortfolioData["dividends"]>[number]>>;
  fmtVal: (usd: number, inr?: number | null) => string;
}) {
  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-white">
            Fidelity Dividends &amp; NRA Withholding Tax ({displayCurrency})
          </h2>
          <p className="text-xs text-slate-400">
            Year-wise dividend income &amp; US nonresident alien tax withheld (INR uses historical SBI TT Buy on payout date)
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          {divSymbolOptions.length > 0 && (
            <MultiSelectDropdown
              label="Symbol"
              options={divSymbolOptions}
              selected={divSymbolFilter}
              onChange={setDivSymbolFilter}
            />
          )}
          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-1">
            <button
              type="button"
              onClick={() => setDivPeriodMode("calendar")}
              className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                divPeriodMode === "calendar" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              Calendar Year
            </button>
            <button
              type="button"
              onClick={() => setDivPeriodMode("fy")}
              className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                divPeriodMode === "fy" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              FY (Apr–Mar)
            </button>
          </div>
          <ExportCsvButton
            count={filteredDividends.length}
            onClick={() =>
              downloadCsv("fidelity_dividends", filteredDividends, [
                { header: "Date", value: (d) => d.execution_date },
                { header: "Symbol", value: (d) => d.symbol },
                { header: "Type", value: (d) => d.transaction_type },
                { header: "Amount (USD)", value: (d) => d.amount_usd },
                { header: "SBI TT Buy", value: (d) => d.fx_rate },
                { header: "Amount (INR)", value: (d) => d.amount_inr },
              ])
            }
          />
          <CollapseToggleButton expanded={divExpanded} onToggle={() => setDivExpanded((v) => !v)} />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
          <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
            Gross Dividends Received
          </div>
          <div className="mt-1.5 text-2xl font-bold text-emerald-400">
            {fmtVal(divSummary?.gross_usd ?? 0, divSummary?.gross_inr)}
          </div>
          <div className="mt-1 text-xs text-slate-400">{divSummary?.count ?? 0} dividend payouts</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
          <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
            US NRA Tax Withheld
          </div>
          <div className="mt-1.5 text-2xl font-bold text-amber-300">
            {fmtVal(divSummary?.tax_withheld_usd ?? 0, divSummary?.tax_withheld_inr)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            {divSummary?.tax_count ?? 0} tax deductions
            {(divSummary?.gross_usd ?? 0) > 0 && (
              <> • {(((divSummary?.tax_withheld_usd ?? 0) / (divSummary?.gross_usd ?? 1)) * 100).toFixed(2)}% of Gross</>
            )}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
          <div className="text-xs font-medium uppercase tracking-wider text-slate-400">
            Net Dividend Received
          </div>
          <div className="mt-1.5 text-2xl font-bold text-sky-400">
            {fmtVal(divSummary?.net_usd ?? 0, divSummary?.net_inr)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            After US withholding
            {(divSummary?.gross_usd ?? 0) > 0 && (
              <> • {(((divSummary?.net_usd ?? 0) / (divSummary?.gross_usd ?? 1)) * 100).toFixed(2)}% retained</>
            )}
          </div>
        </div>
      </div>

      {dividendsCount === 0 ? (
        <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-6 text-center text-xs text-slate-400">
          No Fidelity dividend statements uploaded yet. Upload your Fidelity NetBenefits Custom Transaction Summary PDF under <strong>US Stocks</strong> or <strong>Auto-detect</strong>.
        </div>
      ) : (
        <>
          {yearlyDividends.length > 0 && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={yearlyDividends} margin={{ top: 10, right: 16, left: 8, bottom: 4 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={CHART_GRID_STROKE} />
                    <XAxis dataKey="year" stroke={CHART_AXIS_STROKE} fontSize={12} />
                    <YAxis
                      stroke={CHART_AXIS_STROKE}
                      fontSize={12}
                      tickFormatter={(v) => (isInr ? `₹${Math.round(Number(v) / 1000)}k` : `$${Number(v)}`)}
                    />
                    <Tooltip
                      cursor={{ fill: CHART_CURSOR_FILL }}
                      content={({ active, payload, label }) => (
                        <ChartTooltip
                          active={active}
                          payload={payload as never}
                          label={label}
                          formatValue={(v) => (isInr ? fmtINR(v) : fmtUSD(v))}
                          showPercent={false}
                          showTotal={false}
                        />
                      )}
                    />
                    <Legend wrapperStyle={{ fontSize: "12px" }} />
                    <Bar dataKey="gross" name="Gross Dividend" fill="#10b981" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="tax" name="Tax Withheld" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="net" name="Net Received" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                    <tr>
                      <th className="pb-2.5 font-medium">Year</th>
                      <th className="pb-2.5 text-right font-medium">Payouts</th>
                      <th className="pb-2.5 text-right font-medium">Gross</th>
                      <th className="pb-2.5 text-right font-medium">NRA Tax</th>
                      <th className="pb-2.5 text-right font-medium">Tax %</th>
                      <th className="pb-2.5 text-right font-medium">Net</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {yearlyDividends.map((y) => (
                      <tr key={y.year} className="hover:bg-slate-800/30">
                        <td className="py-2 font-medium text-white">{y.year}</td>
                        <td className="py-2 text-right text-slate-300">{y.count}</td>
                        <td className="py-2 text-right text-emerald-400">
                          {isInr ? fmtINR(y.gross) : fmtUSD(y.gross)}
                        </td>
                        <td className="py-2 text-right text-amber-300">
                          {isInr ? fmtINR(y.tax) : fmtUSD(y.tax)}
                        </td>
                        <td className="py-2 text-right text-slate-300">
                          {y.gross > 0 ? `${((y.tax / y.gross) * 100).toFixed(2)}%` : "—"}
                        </td>
                        <td className="py-2 text-right font-semibold text-sky-400">
                          {isInr ? fmtINR(y.net) : fmtUSD(y.net)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {divExpanded && (
            <div className="overflow-x-auto border-t border-slate-800 pt-4">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="pb-2.5 font-medium">Date</th>
                    <th className="pb-2.5 font-medium">Type</th>
                    <th className="pb-2.5 font-medium">Symbol</th>
                    <th className="pb-2.5 text-right font-medium">Amount ({displayCurrency})</th>
                    {isInr && <th className="pb-2.5 text-right font-medium">SBI TT Buy</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {divPager.pageItems.map((d) => (
                    <tr key={d.id} className="hover:bg-slate-800/30">
                      <td className="py-2 text-slate-300">{d.execution_date}</td>
                      <td className="py-2">
                        <span
                          className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                            d.transaction_type === "DIVIDEND"
                              ? "bg-emerald-500/15 text-emerald-300"
                              : "bg-amber-500/15 text-amber-300"
                          }`}
                        >
                          {d.transaction_type}
                        </span>
                      </td>
                      <td className="py-2 font-medium text-white">{d.symbol}</td>
                      <td
                        className={`py-2 text-right font-medium ${
                          d.transaction_type === "DIVIDEND" ? "text-emerald-400" : "text-amber-300"
                        }`}
                      >
                        {d.transaction_type === "TAX_WITHHOLDING" ? "-" : ""}
                        {fmtVal(d.amount_usd, d.amount_inr)}
                      </td>
                      {isInr && (
                        <td className="py-2 text-right text-xs text-slate-400">
                          ₹{d.fx_rate.toFixed(2)} {d.fx_date ? `(${d.fx_date})` : ""}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
              <TablePagination
                page={divPager.page}
                pageSize={divPager.pageSize}
                totalPages={divPager.totalPages}
                totalItems={divPager.totalItems}
                startIdx={divPager.startIdx}
                endIdx={divPager.endIdx}
                onPageChange={divPager.setPage}
                onPageSizeChange={divPager.setPageSize}
              />
            </div>
          )}
        </>
      )}
    </section>
  );
}
