export interface SalaryComponentItem {
  original_label: string;
  normalized_name: string;
  category: string;
  component_type: string;
  amount: number;
  arrear_amount?: number | null;
  ytd_amount?: number | null;
  is_non_cash_perq?: boolean;
  is_unknown?: boolean;
}

export interface ValidationIssueItem {
  rule_id: string;
  severity: string;
  title: string;
  description: string;
}

export interface StagedPayslipItem {
  filename: string;
  status: string;
  parser_name?: string;
  format_id?: string;
  metadata?: {
    employer_name?: string | null;
    pay_period?: string | null;
  };
  total_earnings?: number;
  total_deductions?: number;
  net_salary?: number;
  earnings?: SalaryComponentItem[];
  deductions?: SalaryComponentItem[];
  edit_history?: { field: string; old_value: number; new_value: number }[];
  issues?: ValidationIssueItem[];
}

export interface SavedSalaryRecord {
  id: number;
  employer_id?: number;
  employer_name: string;
  pay_period: string;
  payslip_month?: number;
  payslip_year?: number;
  designation: string | null;
  total_earnings: number;
  total_deductions: number;
  net_salary: number;
  parser_name: string;
  format_id: string;
  parse_status: string;
}

export interface SalaryAnalyticsPayload {
  filters: {
    employers: { id: number; name: string }[];
    financial_years: string[];
    calendar_years: number[];
  };
  overview: {
    records_count: number;
    months_covered: number;
    latest_period: string | null;
    latest_gross: number;
    latest_net: number;
    total_earnings: number;
    total_deductions: number;
    total_net: number;
    total_employer_contributions: number;
    total_tds: number;
    total_employee_epf: number;
    total_vpf: number;
    total_bonus: number;
    total_arrears: number;
    total_espp_deduction: number;
    total_non_cash_perq: number;
    take_home_pct: number;
    effective_tds_pct: number;
    deduction_pct: number;
    annualized_estimate_gross: number;
    annualized_estimate_net: number;
  };
  monthly_series: {
    record_id: number;
    pay_period: string;
    employer_name: string;
    gross: number;
    deductions: number;
    net: number;
    take_home_pct: number;
    basic: number;
    hra: number;
    special_allowance: number;
    bonus: number;
    arrears: number;
    other_earnings: number;
    tds: number;
    epf: number;
    pt: number;
    espp: number;
    other_deductions: number;
    mom_gross_change_pct: number | null;
  }[];
  fy_summary: {
    financial_year: string;
    months_count: number;
    is_partial_year: boolean;
    missing_months?: string[];
    total_gross: number;
    total_deductions: number;
    total_net: number;
    total_tds: number;
    total_epf: number;
    effective_tds_pct: number;
    yoy_gross_change_pct: number | null;
  }[];
  calendar_year_summary?: {
    year: number;
    months_count: number;
    is_partial_year: boolean;
    missing_months?: string[];
    total_gross: number;
    total_deductions: number;
    total_net: number;
    total_tds: number;
  }[];
  component_breakdown: {
    earnings: { category: string; name: string; total_amount: number; share_pct: number }[];
    deductions: { category: string; name: string; total_amount: number; share_pct: number }[];
  };
  employer_progression: {
    employer_id: number;
    employer_name: string;
    first_period: string;
    last_period: string;
    months_count: number;
    avg_monthly_gross: number;
    avg_monthly_net: number;
    min_monthly_gross: number;
    max_monthly_gross: number;
    first_monthly_gross?: number;
    last_monthly_gross?: number;
    tenure_growth_pct?: number | null;
    cagr_pct?: number | null;
    total_gross: number;
    total_deductions?: number;
    total_net: number;
    total_tds?: number;
    total_epf?: number;
    total_espp?: number;
    total_bonus?: number;
    take_home_pct?: number;
    effective_tax_pct?: number;
    designations: string[];
  }[];
  overall_cagr_pct: number | null;
}

export interface SalaryReconPayload {
  summary: {
    matched: number;
    matched_with_timing_diff: number;
    amount_mismatch: number;
    missing_bank_credit: number;
    total_payslips: number;
    unmatched_salary_credits: number;
    bank_transactions_loaded: number;
  };
  items: {
    salary_record_id: number;
    pay_period: string;
    employer_name: string;
    net_salary: number;
    status: string;
    bank_name: string | null;
    bank_date: string | null;
    bank_credit: number | null;
    bank_narration: string | null;
    amount_diff: number | null;
    timing_diff_days: number | null;
  }[];
  unmatched_credits: {
    bank_tx_id: number;
    bank_name: string;
    bank_date: string;
    bank_credit: number;
    bank_narration: string;
  }[];
}

export interface SalaryInsightsPayload {
  tax: {
    disclaimer: string;
    by_financial_year: {
      financial_year: string;
      months_count: number;
      gross_earnings: number;
      tds_deducted: number;
      rsu_withholding_adjustment?: number;
      cash_tds_paid?: number;
      effective_tds_pct: number;
      professional_tax: number;
      non_cash_perquisites: number;
      rsu_perquisite_value?: number;
      espp_perquisite_value?: number;
      employer_contributions: number;
    }[];
  };
  total_compensation: {
    rules_note: string;
    by_financial_year: {
      financial_year: string;
      fixed_and_other_cash: number;
      cash_bonus: number;
      employer_contributions: number;
      non_cash_perquisites: number;
      espp_payroll_deductions: number;
      espp_perquisite_value?: number;
      rsu_vested_cost_basis_inr: number;
      total_compensation_inr: number;
    }[];
  };
  epf_cross_verification?: {
    financial_year: string;
    payslip_ee_epf: number;
    passbook_ee_epf: number;
    ee_diff: number;
    payslip_er_epf: number;
    passbook_er_epf: number;
    er_diff: number;
    status: string;
  }[];
  anomalies: {
    issue_key: string;
    rule_id: string;
    severity: string;
    pay_period: string | null;
    employer_name: string | null;
    title: string;
    description: string;
    status: string;
    resolution_notes?: string | null;
  }[];
}

export interface SalaryRsuReconPayload {
  summary: {
    matched: number;
    sell_to_cover_variance: number;
    variance: number;
    payslip_only: number;
    us_lots_only: number;
    total_payslip_rsu_inr: number;
    total_payslip_rsu_tax_inr: number;
    total_us_lots_rsu_inr: number;
    total_us_lots_rsu_usd: number;
    total_payslip_espp_taxable_inr: number;
    total_us_lots_espp_inr: number;
  };
  fy_summary: {
    financial_year: string;
    months_count: number;
    payslip_rsu_inr: number;
    payslip_rsu_tax_inr: number;
    us_lots_rsu_usd: number;
    us_lots_rsu_inr: number;
    rsu_diff_inr: number;
    payslip_espp_taxable_inr: number;
    us_lots_espp_usd: number;
    us_lots_espp_inr: number;
  }[];
  items: {
    pay_period: string;
    financial_year: string;
    employer_name: string;
    symbols: string;
    payslip_rsu_inr: number;
    payslip_rsu_tax_inr: number;
    payslip_rsu_adj_inr: number;
    payslip_net_rsu_after_tax_inr: number;
    post_tax_rsu_diff_inr?: number;
    us_lots_rsu_usd: number;
    us_lots_rsu_inr: number;
    rsu_diff_inr: number;
    payslip_espp_taxable_inr: number;
    payslip_espp_6m_deductions_inr?: number;
    us_lots_espp_usd: number;
    us_lots_espp_inr: number;
    espp_diff_inr?: number;
    avg_fx_rate: number | null;
    status: string;
  }[];
}

export type SalarySubTab =
  | "overview"
  | "earnings"
  | "growth"
  | "tax_comp"
  | "rsu_recon"
  | "reconciliation"
  | "anomalies"
  | "payslips"
  | "upload";

export const PIE_COLORS = ["#38bdf8", "#818cf8", "#34d399", "#fbbf24", "#f472b6", "#94a3b8", "#fb7185"];

export const fmtSalaryINR = (v: number | null | undefined) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(Number(v || 0));
