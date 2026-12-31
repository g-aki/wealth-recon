import { FxWarningsPayload } from "./components/FxWarningBanner";

export interface KPIs {
  total_invested: number;
  groww_direct_invested: number;
  paytm_external_invested: number;
  paytm_stocks_invested: number;
  zerodha_invested: number;
  zerodha_value: number;
  zerodha_count: number;
  zerodha_tx_count: number;
  groww_direct_count: number;
  paytm_external_count: number;
  current_value: number;
  paytm_stocks_value: number;
  paytm_stocks_count: number;
  groww_cash_balance: number;
  paytm_cash_balance: number;
  unrealized_pnl: number;
  pnl_pct: number;
  holdings_count: number;
  transactions_count: number;
  paytm_tx_count: number;
  cams_tx_count: number;
  total_tx_all_sources: number;
  using_cdsl_cas_fallback?: boolean;
  cdsl_cas_as_of_date?: string | null;
}

export interface AssetAllocation {
  asset_class: string;
  holdings_count: number;
  invested_value: number;
  current_value: number;
  unrealized_pnl: number;
  pnl_pct: number;
  allocation_pct: number;
}

export interface SourceFile {
  id: number;
  filename: string;
  statement_type: string;
  file_hash: string;
  rows_parsed: number;
  imported_at: string;
}

export interface Holding {
  id: number;
  source_system: string;
  asset_class: string;
  instrument_name: string;
  isin: string | null;
  amc_or_exchange: string | null;
  category: string | null;
  sub_category: string | null;
  folio_no: string | null;
  source_platform: string;
  quantity: string;
  avg_buy_price: string | null;
  invested_value: string;
  current_price: string | null;
  current_value: string;
  unrealized_pnl: string;
  xirr_pct: string | null;
  as_of_date: string | null;
  is_current_holding?: boolean;
}

export interface Transaction {
  id: number;
  source_system: string;
  asset_class: string;
  instrument_name: string;
  isin: string | null;
  symbol: string | null;
  folio_no: string | null;
  transaction_type: string;
  quantity: string;
  unit_price: string;
  gross_amount: string;
  exchange: string | null;
  external_order_id: string | null;
  execution_date: string;
  order_status: string;
}

export interface ComparisonRow {
  status: string;
  folio_no: string;
  groww_scheme: string | null;
  cams_scheme: string | null;
  isin: string | null;
  source: string | null;
  groww_units: number | null;
  cams_units: number | null;
  unit_diff: number | null;
  groww_invested: number | null;
  cams_cost: number | null;
  cost_diff: number | null;
  groww_value: number | null;
  cams_value: number | null;
  value_diff: number | null;
}

export interface ComparisonData {
  holdings_summary: {
    groww_count: number;
    cams_pdf_count: number;
    paytm_pdf_count: number;
    groww_total_invested: number;
    cams_total_cost: number;
    groww_total_value: number;
    cams_total_value: number;
    paytm_total_invested: number;
    paytm_total_value: number;
    status_counts: Record<string, number>;
  };
  transactions_overlap: {
    groww_mf_orders: number;
    cams_pdf_orders: number;
    cams_xls_orders: number;
    paytm_pdf_orders: number;
    groww_confirmed_in_cams_pdf: number;
    cams_xls_duplicated_in_cams_pdf: number;
    paytm_confirmed_in_cams_pdf: number;
    only_in_groww_orders: number;
  };
  holdings_comparison: ComparisonRow[];
}

export interface FundLedgerRow {
  id: number;
  source_platform: string;
  transaction_date: string;
  settlement_date: string | null;
  segment_type: string | null;
  transaction_type: string | null;
  narration: string | null;
  bill_no: string | null;
  voucher_no: string | null;
  debit: string;
  credit: string;
  balance: string;
}

export interface LinkedMFOccurrence {
  source_system: string;
  instrument_name: string;
  folio_no: string | null;
  quantity: number;
  unit_price: number;
  gross_amount: number;
  exchange: string | null;
}

export interface LinkedMFItem {
  link_id: string;
  execution_date: string;
  transaction_type: string;
  instrument_name: string;
  isin: string | null;
  folio_no: string | null;
  quantity: number;
  unit_price: number;
  gross_amount: number;
  sources: string[];
  source_count: number;
  link_status: string;
  has_amount_diff: boolean;
  occurrences: LinkedMFOccurrence[];
}

export interface LinkedMFSummary {
  raw_rows: number;
  unique_events: number;
  linked_multi_source: number;
  single_source_only: number;
}

export interface MissingGap {
  statement_type: string;
  gap_start: string;
  gap_end: string;
  days_missing: number;
  unmatched_settlements_count: number;
  sample_settlement_dates: string[];
}

export interface BankTimelineCoverage {
  bank_name: string;
  expected_window: { start: string; end: string };
  files: {
    filename: string;
    statement_type: string;
    period_start: string;
    period_end: string;
    rows_parsed: number;
    fy_label: string;
  }[];
  covered_intervals: { start: string; end: string }[];
  covered_fys: string[];
  missing_gaps: MissingGap[];
}

export interface TimelineCoverage {
  paytm_eq_tradebook: {
    expected_window: { start: string; end: string };
    files: { filename: string; period_start: string; period_end: string; rows_parsed: number }[];
    covered_intervals: { start: string; end: string }[];
    missing_gaps: MissingGap[];
  };
  paytm_fund_ledger: {
    files: { filename: string; period_start: string; period_end: string; rows_parsed: number }[];
    covered_intervals: { start: string; end: string }[];
    missing_gaps: MissingGap[];
  };
  bank_statements?: BankTimelineCoverage[];
}

export interface PaytmReconciliation {
  summary: {
    demat_holdings_count: number;
    exact_qty_matches: number;
    total_derived_invested: number;
    total_current_value: number;
    trade_days_total: number;
    trade_days_matched_to_ledger: number;
    ledger_settlements_total: number;
  };
  holdings_audit: {
    instrument_name: string;
    isin: string;
    asset_class: string;
    demat_qty: number;
    fifo_qty: number;
    qty_diff: number;
    derived_invested: number;
    current_value: number;
    unrealized_pnl: number;
    status: string;
    note: string;
  }[];
  trade_ledger_links: {
    trade_date: string;
    tradebook_net: number;
    settlement_date: string | null;
    ledger_net: number | null;
    charges_diff: number | null;
    narration: string | null;
    status: string;
  }[];
}

export interface GrowwStocksAudit {
  summary: {
    holdings_count: number;
    orders_count: number;
    exact_qty_matches: number;
    exact_cost_matches: number;
    total_reported_cost: number;
    total_fifo_cost: number;
    total_current_value: number;
  };
  items: {
    instrument_name: string;
    isin: string;
    asset_class: string;
    holding_qty: number;
    fifo_qty: number;
    qty_diff: number;
    reported_cost: number;
    fifo_cost: number;
    cost_diff: number;
    current_value: number;
    status: string;
  }[];
}

export interface PaytmMfAudit {
  summary: {
    paytm_count: number;
    paytm_total_value: number;
    paytm_total_invested: number;
    status_counts: Record<string, number>;
    paytm_orders_count: number;
    paytm_confirmed_in_cams: number;
  };
  items: {
    status: string;
    folio_no: string;
    paytm_scheme: string;
    cams_scheme: string | null;
    isin: string | null;
    paytm_units: number;
    cams_units: number | null;
    unit_diff: number | null;
    paytm_value: number;
    cams_value: number | null;
  }[];
}

export interface HorizonBucket {
  lt_invested: number;
  lt_current: number;
  lt_pnl: number;
  lt_pct: number;
  st_invested: number;
  st_current: number;
  st_pnl: number;
  st_pct: number;
  unclassified_current: number;
}

export interface HorizonItem {
  platform: string;
  asset_class: string;
  instrument_name: string;
  lt_invested: number;
  lt_current: number;
  lt_pnl: number;
  st_invested: number;
  st_current: number;
  st_pnl: number;
  unclassified_current: number;
}

export interface HoldingHorizonAnalysis {
  cutoff_date: string;
  summary: {
    All: HorizonBucket;
    Groww: HorizonBucket;
    "Paytm Money": HorizonBucket;
    Zerodha: HorizonBucket;
  };
  items: HorizonItem[];
}

export type BrokerTabId = "all" | "groww" | "paytm" | "zerodha" | "cams" | "cdsl_cas";
export type PageId = "all" | "brokers" | "us_stocks" | "epf" | "salary" | "balance_sheet" | "wealth_history" | "intelligence" | "planning" | "forecasting" | "audit" | "transactions";

export interface UsPosition {
  symbol: string;
  instrument_name: string;
  asset_class: string;
  broker_platform: string;
  source_system: string;
  quantity: number;
  avg_cost_usd: number;
  current_price_usd: number;
  cost_basis_usd: number;
  market_value_usd: number;
  gain_loss_usd: number;
  gain_loss_pct: number;
  lots_count: number;
  st_value_usd: number;
  lt_value_usd: number;
  avg_cost_inr?: number;
  current_price_inr?: number;
  cost_basis_inr?: number;
  market_value_inr?: number;
  gain_loss_inr?: number;
}

export interface UsLot {
  id: number;
  source_system: string;
  broker_platform: string;
  asset_class: string;
  symbol: string;
  instrument_name: string;
  plan_id: string | null;
  share_source: string | null;
  acquired_date: string;
  grant_date: string | null;
  holding_period_met_date: string | null;
  quantity: string | number;
  available_to_sell: string | number | null;
  cost_per_share: string | number;
  cost_basis: string | number;
  current_price: string | number;
  market_value: string | number;
  gain_loss: string | number;
  gain_loss_pct: string | number | null;
  holding_period: string;
  india_holding_period?: string;
  currency: string;
  acq_fx_rate?: number;
  acq_fx_date?: string | null;
  acq_fx_status?: string;
  cost_basis_inr?: number;
  market_value_inr?: number;
  gain_loss_inr?: number;
}

export interface UsPortfolioData {
  currency: string;
  summary: {
    total_invested_usd: number;
    current_value_usd: number;
    unrealized_pnl_usd: number;
    pnl_pct: number;
    total_shares: number;
    positions_count: number;
    lots_count: number;
    st_invested_usd: number;
    st_current_usd: number;
    st_pnl_usd: number;
    st_pct: number;
    lt_invested_usd: number;
    lt_current_usd: number;
    lt_pnl_usd: number;
    lt_pct: number;
    cutoff_date?: string;
    total_invested_inr?: number;
    current_value_inr?: number;
    unrealized_pnl_inr?: number;
    pnl_pct_inr?: number;
    st_invested_inr?: number;
    st_current_inr?: number;
    lt_invested_inr?: number;
    lt_current_inr?: number;
    current_fx_rate?: number;
    current_fx_date?: string | null;
    current_fx_status?: string;
    rate_type?: string;
  };
  by_asset_class: {
    asset_class: string;
    invested_usd: number;
    current_usd: number;
    pnl_usd: number;
    invested_inr?: number;
    current_inr?: number;
    pnl_inr?: number;
    pct_of_portfolio: number;
    lots_count: number;
  }[];
  by_source: {
    source: string;
    invested_usd: number;
    current_usd: number;
    pnl_usd: number;
    invested_inr?: number;
    current_inr?: number;
    pnl_inr?: number;
    pct_of_portfolio: number;
    lots_count: number;
  }[];
  positions: UsPosition[];
  lots: UsLot[];
  dividends_summary?: {
    gross_usd: number;
    tax_withheld_usd: number;
    net_usd: number;
    gross_inr: number;
    tax_withheld_inr: number;
    net_inr: number;
    count: number;
    tax_count: number;
  };
  dividends?: Array<{
    id: number;
    source_system: string;
    symbol: string;
    instrument_name: string;
    transaction_type: "DIVIDEND" | "TAX_WITHHOLDING";
    execution_date: string;
    amount_usd: number;
    fx_rate: number;
    fx_date: string | null;
    fx_status: string;
    amount_inr: number;
  }>;
  realized_capital_gains?: {
    summary: {
      total_stcg_usd: number;
      total_ltcg_usd: number;
      total_gain_usd: number;
      total_stcg_inr: number;
      total_ltcg_inr: number;
      total_gain_inr: number;
      lots_count: number;
      unmatched_sells_count: number;
    };
    by_fy: {
      financial_year: string;
      lots_count: number;
      stcg_usd: number;
      ltcg_usd: number;
      total_usd: number;
      stcg_inr: number;
      ltcg_inr: number;
      total_inr: number;
    }[];
    realized_lots: {
      financial_year: string;
      symbol: string;
      buy_date: string;
      sell_date: string;
      holding_days: number;
      term: "STCG" | "LTCG";
      quantity: number;
      buy_usd: number;
      sell_usd: number;
      gain_usd: number;
      buy_inr: number;
      sell_inr: number;
      gain_inr: number;
    }[];
    unmatched_sells: {
      financial_year: string;
      symbol: string;
      sell_date: string;
      unmatched_qty: number;
      sell_usd: number;
    }[];
    fx_warnings?: FxWarningsPayload;
  };
  fx_warnings?: FxWarningsPayload;
}

export interface UserProfile {
  id: number;
  name: string;
  slug: string;
  email: string | null;
  created_at: string;
  files_count: number;
  holdings_count: number;
  transactions_count: number;
}

export interface PlatformXirr {
  invested: number;
  current_value: number;
  abs_return_pct: number;
  tx_xirr_pct: number | null;
  ledger_xirr_pct: number | null;
}

export interface HoldingXirrItem {
  instrument_name: string;
  platform: string;
  asset_class: string;
  invested_value: number;
  current_value: number;
  abs_return_pct: number;
  xirr_pct: number | null;
  first_buy_date: string | null;
  days_held: number | null;
}

export interface XirrAnalysis {
  as_of_date: string;
  portfolio_in: {
    invested: number;
    current_value: number;
    abs_return_pct: number;
    xirr_pct: number | null;
  };
  by_platform_in: {
    Groww: PlatformXirr;
    "Paytm Money": PlatformXirr;
    Zerodha: PlatformXirr;
  };
  portfolio_us: {
    invested_usd: number;
    current_value_usd: number;
    abs_return_pct: number;
    xirr_pct: number | null;
    by_symbol: {
      symbol: string;
      invested_usd: number;
      current_usd: number;
      abs_return_pct: number;
      xirr_pct: number | null;
    }[];
  };
  holdings: HoldingXirrItem[];
}

export interface CashflowReconciliation {
  has_bank_statements: boolean;
  leg1_bank: {
    bank_rows_count: number;
    transfers_to_brokers: number;
    transfers_from_brokers: number;
    net_bank_outflow: number;
    dividends_received: number;
    matched_transfers: number;
    unmatched_transfers: number;
  };
  leg2_broker_ledgers: {
    total_deposits: number;
    total_withdrawals: number;
    net_cash_deposited: number;
    total_idle_cash: number;
    by_platform: {
      platform: string;
      deposits: number;
      withdrawals: number;
      net_cash_in: number;
      latest_balance: number;
      entries_count: number;
    }[];
  };
  leg3_holdings: {
    total_invested: number;
    total_current_value: number;
    portfolio_plus_cash: number;
  };
  transfer_items: {
    bank_name: string;
    date: string;
    platform: string;
    direction: string;
    amount: number;
    narration: string;
    status: string;
  }[];
}

export const ASSET_COLORS: Record<string, string> = {
  "Mutual Fund": "#38bdf8",
  Equity: "#818cf8",
  ETF: "#34d399",
  Bond: "#fbbf24",
  "EPF & Retirement": "#10b981",
  "US Equities & ESPP": "#a855f7",
  "EPF (EPFO)": "#10b981",
  "US Brokers (Schwab/Fidelity)": "#a855f7",
};

export const fmtINR = (val: number | string | null | undefined) => {
  if (val === null || val === undefined) return "—";
  const num = Number(val);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(num);
};

export const fmtUSD = (val: number | string | null | undefined) => {
  if (val === null || val === undefined) return "—";
  const num = Number(val);
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(num);
};

export interface CdslCasReconItem {
  status: string;
  asset_class: string;
  dp_or_source: string;
  broker_source: string;
  isin: string;
  folio_no: string;
  instrument_name: string;
  broker_qty: number;
  cas_qty: number;
  qty_diff: number;
  broker_value: number;
  cas_value: number;
  value_diff: number;
}

export interface CdslCasReconciliation {
  has_cdsl_cas: boolean;
  as_of_date: string | null;
  available_snapshots: string[];
  summary: {
    cas_count: number;
    broker_count: number;
    cas_total_value: number;
    broker_total_value: number;
    status_counts: Record<string, number>;
    by_asset_class: {
      asset_class: string;
      cas_value: number;
      broker_value: number;
      matched: number;
      total: number;
    }[];
  };
  items: CdslCasReconItem[];
}

export interface EpfCompanySummary {
  member_id: string;
  company_name: string;
  uan: string;
  fys_covered: string[];
  ee_contrib: number;
  er_contrib: number;
  interest: number;
  transfers_in: number;
  transfers_out: number;
  withdrawals: number;
  eps_pension: number;
  closing_balance: number;
  status: string;
}

export interface EpfFyRow {
  financial_year: string;
  ee_contrib: number;
  er_contrib: number;
  interest: number;
  transfers_in: number;
  transfers_out: number;
  withdrawals: number;
  eps_pension: number;
  net_change: number;
  closing_balance: number;
}

export interface EpfEntry {
  id: number;
  uan: string;
  member_id: string;
  company_name: string;
  financial_year: string;
  wage_month: string;
  transaction_date: string;
  particulars: string;
  tx_type: string;
  ee_deposit: number;
  er_deposit: number;
  eps_contribution: number;
  ee_withdrawal: number;
  er_withdrawal: number;
}

export interface EpfTransferAuditRow {
  from_member_id: string;
  from_company: string;
  to_member_id: string;
  to_company: string;
  transfer_out_amount: number;
  source_corpus_amount?: number;
  transfer_out_date: string | null;
  transfer_in_principal: number;
  transfer_in_interest: number;
  transfer_in_total: number;
  transfer_in_dates: string[];
  diff: number;
  status: "MATCHED" | "MISMATCH" | "MISSING_SOURCE" | "MISSING_DESTINATION";
  note: string;
}

export interface EpfMissingFy {
  member_id: string;
  company_name: string;
  expected_fy: string;
}

export interface EpfSummaryData {
  has_epf: boolean;
  summary: {
    net_epf_balance: number;
    total_ee_contrib: number;
    total_er_contrib: number;
    total_interest: number;
    total_eps_pension: number;
    total_withdrawals: number;
    total_transfers_in: number;
    total_transfers_out: number;
    unmatched_transfer_gap: number;
    companies_count: number;
    entries_count: number;
  };
  by_company: EpfCompanySummary[];
  by_fy: EpfFyRow[];
  entries: EpfEntry[];
  transfer_audit?: {
    transfers: EpfTransferAuditRow[];
    matched_count: number;
    mismatch_count: number;
    missing_source_count: number;
    missing_dest_count: number;
    matched_amount: number;
    unpaired_amount: number;
    missing_fys: EpfMissingFy[];
  };
  interest_audit?: {
    summary: {
      total_actual_interest: number;
      total_expected_completed: number;
      pending_interest_amount: number;
      pending_fys: string[];
      matched_fys_count: number;
      variance_fys_count: number;
      ongoing_ytd_accrued: number;
    };
    rows: {
      financial_year: string;
      rate_pct: number;
      actual_interest: number;
      expected_interest: number;
      transfer_interest: number;
      difference: number;
      status: "MATCHED" | "PENDING_CREDIT" | "ONGOING_FY" | "TRANSFER_TIMING" | "VARIANCE";
      note: string;
    }[];
  };
}

export interface IndianCapitalGainsData {
  summary: {
    total_stcg: number;
    total_ltcg: number;
    total_realized_gain: number;
    total_buy_cost: number;
    total_sell_proceeds: number;
    lots_count: number;
    unmatched_sells_count: number;
    unmatched_proceeds: number;
  };
  by_fy: {
    financial_year: string;
    lots_count: number;
    stcg_gain: number;
    ltcg_gain: number;
    total_gain: number;
    buy_cost: number;
    sell_proceeds: number;
  }[];
  by_fy_broker: {
    financial_year: string;
    broker: string;
    lots_count: number;
    stcg_gain: number;
    ltcg_gain: number;
    total_gain: number;
    buy_cost: number;
    sell_proceeds: number;
  }[];
  realized_lots: {
    financial_year: string;
    broker: string;
    asset_class: string;
    instrument_name: string;
    isin: string | null;
    buy_date: string;
    sell_date: string;
    holding_days: number;
    term: "STCG" | "LTCG";
    quantity: number;
    buy_value: number;
    sell_value: number;
    gain: number;
  }[];
  unmatched_sells: {
    financial_year: string;
    broker: string;
    asset_class: string;
    instrument_name: string;
    isin: string | null;
    sell_date: string;
    unmatched_qty: number;
    sell_value: number;
  }[];
}

export interface EpfEligibilityCard {
  category: string;
  eligibility_status:
    | "ELIGIBLE"
    | "NOT_ELIGIBLE"
    | "CONDITIONALLY_ELIGIBLE"
    | "INSUFFICIENT_DATA"
    | "REQUIRES_LEGAL_REVIEW";
  eligible_amount: number;
  restricted_amount: number;
  minimum_retained_amount: number;
  earliest_eligibility_date: string | null;
  applicable_rule: string;
  rule_version: string;
  calculation_breakdown: Record<string, any>;
  missing_information: string[];
  assumptions: string[];
  warnings: string[];
  source_references: string[];
}

export interface EpfEligibilityResponse {
  calculation_date: string;
  disclaimer: string;
  balances: {
    ee_share: number;
    er_epf_share: number;
    interest_earned: number;
    total_epf_balance: number;
    previous_withdrawals_amount: number;
    monthly_wage_estimate: number | null;
  };
  service_summary: {
    total_epf_service_months: number;
    total_epf_service_years: number;
    total_eps_service_months: number;
    total_eps_service_years: number;
    eps_pre_2014_months: number;
    eps_post_2014_months: number;
    continuous_service_for_tax_months: number;
    is_currently_employed: boolean | null;
    last_exit_date: string | null;
    unemployment_months: number | null;
    timeline: Array<{
      member_id: string;
      company_name: string;
      date_of_joining: string | null;
      date_of_exit: string | null;
      duration_months: number;
      eps_applicable: boolean;
      eps_months: number;
      transfer_status: string;
      transferred_to_member_id: string | null;
      doj_source: string;
      doe_source: string;
    }>;
    gaps: Array<{
      from_company: string;
      to_company: string;
      gap_start: string;
      gap_end: string;
      gap_days: number;
    }>;
  };
  cards: {
    partial_withdrawal: EpfEligibilityCard;
    final_settlement: EpfEligibilityCard;
    eps_withdrawal: EpfEligibilityCard;
    eps_pension: EpfEligibilityCard;
    tax_implications: EpfEligibilityCard;
  };
  missing_information: string[];
  pending_amendments: Array<{
    rule_id: string;
    legal_provision: string;
    summary: string;
    status: string;
    announcement_date: string | null;
  }>;
}

export const fmtNum = (val: number | string | null | undefined, digits = 2) => {
  if (val === null || val === undefined) return "—";
  const num = Number(val);
  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: digits,
  }).format(num);
};
