"""Deterministic synthetic demo portfolio seeder (zero PII)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict

USD_INR_RATE = 84.0

EXPECTED: Dict[str, Any] = {
    "fx_rate": USD_INR_RATE,
    # Overview (unified via load_current_holdings — includes Paytm_PDF Mutual Fund)
    "overview_invested_inr": 390000.0,
    "overview_current_inr": 535000.0,
    "overview_pnl_inr": 145000.0,
    "groww_idle_cash_inr": 10000.0,
    "paytm_idle_cash_inr": 5000.0,
    # Full Indian holdings including Paytm_PDF Mutual Fund (60,000)
    "india_all_current_inr": 535000.0,
    "paytm_mf_gap_inr": 0.0,
    # US stocks at 84.00 INR/USD
    "us_cost_usd": 1500.0,
    "us_market_usd": 2600.0,
    "us_gain_usd": 1100.0,
    "us_market_inr": 218400.0,
    # Dividends (Indian 2,000 + US gross 100 * 84 - WHT 25 * 84 + refund 5 * 84 = 8,720)
    "div_india_gross_inr": 2000.0,
    "div_us_gross_usd": 100.0,
    "div_us_wht_usd": 20.0,
    "div_us_net_usd": 80.0,
    "div_total_net_inr": 8720.0,
    # EPF (1 active account: EE 100k + ER 80k + Int 20k = 200k; EPS 15k separate)
    "epf_net_balance_inr": 200000.0,
    "epf_eps_pension_inr": 15000.0,
    # Tax simulation (India LT 95k incl. Paytm MF < 1.25L -> 0, ST 50k * 20% = 10k; US LT 84k * 12.5% + ST 8.4k * 30% = 13,020)
    "tax_india_lt_gain_inr": 95000.0,
    "tax_india_st_gain_inr": 50000.0,
    "tax_india_est_inr": 10000.0,
    "tax_us_lt_gain_inr": 84000.0,
    "tax_us_st_gain_inr": 8400.0,
    "tax_us_est_inr": 13020.0,
    # Balance sheet (non-market: FD 300k + Gold 50k + 50% RE 2,000k = 2,350k; Debt: 50% loan 500k; Insurance: 10M separate)
    "bs_non_market_assets_inr": 2350000.0,
    "bs_liabilities_inr": 500000.0,
    "bs_insurance_coverage_inr": 10000000.0,
    # Balance Sheet totals (unified via load_current_holdings)
    "bs_gross_assets_inr": 3303400.0,  # 535k + 218.4k + 200k + 2,350k
    "bs_net_worth_inr": 2803400.0,     # 3,303.4k - 500k
    # Current Rebalance totals (includes Paytm MF!)
    "rebalance_indian_equity_inr": 535000.0,
    "rebalance_us_equity_inr": 218400.0,
    "rebalance_debt_retirement_inr": 500000.0,  # 200k EPF + 300k FD
    "rebalance_gold_inr": 50000.0,
    "rebalance_real_estate_other_inr": 2000000.0,
    "rebalance_gross_assets_inr": 3303400.0,    # 535k + 218.4k + 200k + 2,350k
    "rebalance_net_worth_inr": 2803400.0,       # 3,303.4k - 500k
}


def seed_synthetic_portfolio(conn, user_id: int) -> None:
    """Populate a single user with deterministic synthetic records across all domains."""
    today = date.today()
    lt_buy_dt = (today - timedelta(days=500)).isoformat()
    st_buy_dt = (today - timedelta(days=120)).isoformat()
    us_lt_dt = (today - timedelta(days=900)).isoformat()
    us_st_dt = (today - timedelta(days=100)).isoformat()

    # Deterministic FX rate = 84.00 for every date used in the fixture (and today)
    for dt_s in {lt_buy_dt, st_buy_dt, us_lt_dt, us_st_dt, "2025-06-15", "2025-06-20", "2025-07-10", today.isoformat()}:
        conn.execute(
            """
            INSERT INTO fx_rates (rate_date, currency, tt_buy, tt_sell, source)
            VALUES (?, 'USD', ?, ?, 'SBI_TT')
            ON CONFLICT (rate_date, currency, source)
            DO UPDATE SET tt_buy = EXCLUDED.tt_buy, tt_sell = EXCLUDED.tt_sell
            """,
            (dt_s, USD_INR_RATE, USD_INR_RATE + 1.0),
        )

    sf_id = conn.execute(
        """
        INSERT INTO source_files (user_id, filename, file_path, statement_type, file_hash, rows_parsed)
        VALUES (?, 'synthetic.csv', '/tmp/synthetic.csv', 'groww_stocks_holdings', 'hash_synthetic_portfolio', 20)
        """,
        (user_id,),
    ).lastrowid

    # 1. Indian holdings: Groww (150k), Zerodha (250k), Paytm Equity (75k), Paytm MF (60k)
    holdings = [
        ("Groww", "Equity", "SYNTH GROWW CO", "INE000000001", "SGRW", "Groww", 100, 1000, 100000, 1500, 150000, 50000),
        ("Zerodha", "Equity", "SYNTH ZERODHA CO", "INE000000002", "SZRD", "Zerodha", 200, 1000, 200000, 1250, 250000, 50000),
        ("Paytm_PDF", "Equity", "SYNTH PAYTM EQ", "INE000000003", "SPTM", "Paytm Money", 50, 1000, 50000, 1500, 75000, 25000),
        ("Paytm_PDF", "Mutual Fund", "SYNTH PAYTM MF", "INF000000004", None, "Paytm Money", 400, 100, 40000, 150, 60000, 20000),
    ]
    for src, ac, name, isin, sym, plat, qty, avg, inv, cur_p, cur_v, pnl in holdings:
        conn.execute(
            """
            INSERT INTO consolidated_holdings (
                user_id, source_file_id, source_system, asset_class, instrument_name, isin, symbol,
                source_platform, quantity, avg_buy_price, invested_value, current_price, current_value, unrealized_pnl,
                market, currency
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'IN', 'INR')
            """,
            (user_id, sf_id, src, ac, name, isin, sym, plat, qty, avg, inv, cur_p, cur_v, pnl),
        )

    # Matching BUY trades for holding-horizon LT/ST split (incl. Paytm_PDF MF & matching CAMS_PDF mirror for audit)
    txs = [
        ("Groww", "Equity", "SYNTH GROWW CO", "INE000000001", "SGRW", None, "BUY", 100, 1000, 100000, lt_buy_dt, "IN", "INR"),
        ("Zerodha", "Equity", "SYNTH ZERODHA CO", "INE000000002", "SZRD", None, "BUY", 200, 1000, 200000, st_buy_dt, "IN", "INR"),
        ("Paytm_EQ", "Equity", "SYNTH PAYTM EQ", "INE000000003", "SPTM", None, "BUY", 50, 1000, 50000, lt_buy_dt, "IN", "INR"),
        ("Paytm_PDF", "Mutual Fund", "SYNTH PAYTM MF", "INF000000004", None, "9000001/01", "BUY", 400, 100, 40000, lt_buy_dt, "IN", "INR"),
        ("CAMS_PDF", "Mutual Fund", "SYNTH PAYTM MF", "INF000000004", None, "9000001/01", "BUY", 400, 100, 40000, lt_buy_dt, "IN", "INR"),
        # Dividends & withholding (including refund); IN dividend predates BUY intentionally to verify B6
        ("Groww", "Equity", "SYNTH GROWW CO", "INE000000001", "SGRW", None, "DIVIDEND", 1, 2000, 2000, "2025-07-10", "IN", "INR"),
        ("US_Fidelity", "Equity", "ACME", None, "ACME", None, "DIVIDEND", 1, 100, 100, "2025-06-15", "US", "USD"),
        ("US_Fidelity", "Equity", "ACME", None, "ACME", None, "TAX_WITHHOLDING", 1, 25, 25, "2025-06-15", "US", "USD"),
        ("US_Fidelity", "Equity", "ACME", None, "ACME", None, "TAX_WITHHOLDING", 1, 5, -5, "2025-06-20", "US", "USD"),
    ]
    for src, ac, name, isin, sym, folio, tt, qty, up, gross, dt_s, mkt, ccy in txs:
        conn.execute(
            """
            INSERT INTO consolidated_transactions (
                user_id, source_file_id, source_system, asset_class, instrument_name, isin, symbol, folio_no,
                transaction_type, quantity, unit_price, gross_amount, execution_date, market, currency
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, sf_id, src, ac, name, isin, sym, folio, tt, qty, up, gross, dt_s, mkt, ccy),
        )

    # Matching CAMS_PDF MF holding (ignored by load_current_holdings; populates Paytm MF Audit -> MATCHED: 1)
    conn.execute(
        """
        INSERT INTO consolidated_holdings (
            user_id, source_file_id, source_system, asset_class, instrument_name, isin, folio_no,
            source_platform, quantity, avg_buy_price, invested_value, current_price, current_value, unrealized_pnl,
            market, currency
        ) VALUES (?, ?, 'CAMS_PDF', 'Mutual Fund', 'SYNTH PAYTM MF', 'INF000000004', '9000001/01',
                  'CAMS', 400, 100, 40000, 150, 60000, 20000, 'IN', 'INR')
        """,
        (user_id, sf_id),
    )

    # 2. Broker fund ledgers (deposits funding equity purchases + idle cash on 2025-07-01)
    for plat, dt_s, ttype, narr, dr, cr, bal in (
        ("Groww", "2025-06-25", "DEPOSIT", "UPI STOCKS FUNDING", 0, 100000, 100000),
        ("Groww", "2025-06-25", "SETTLEMENT", "EQUITY SETTLEMENT", 100000, 0, 0),
        ("Groww", "2025-07-01", "DEPOSIT", "CASH", 0, 10000, 10000),
        ("Paytm Money", "2025-06-25", "DEPOSIT", "UPI STOCKS FUNDING", 0, 50000, 50000),
        ("Paytm Money", "2025-06-25", "SETTLEMENT", "EQUITY SETTLEMENT", 50000, 0, 0),
        ("Paytm Money", "2025-07-01", "DEPOSIT", "CASH", 0, 5000, 5000),
    ):
        conn.execute(
            """
            INSERT INTO broker_fund_ledger (
                user_id, source_file_id, source_platform, transaction_date, transaction_type, narration, debit, credit, balance
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, sf_id, plat, dt_s, ttype, narr, dr, cr, bal),
        )

    # 3. US stock lots (LT RSU + ST ESPP)
    us_lots = [
        ("US_RSU", "Fidelity", "Equity", "ACME", "ACME Corp", "RS", us_lt_dt, 10, 100, 1000, 200, 2000, 1000, "Long Term"),
        ("US_ESPP", "Schwab", "Equity", "ACME", "ACME Corp", "ESPP", us_st_dt, 5, 100, 500, 120, 600, 100, "Short Term"),
    ]
    for src, broker, ac, sym, name, s_src, acq, qty, cps, cb, cp, mv, gl, hp in us_lots:
        conn.execute(
            """
            INSERT INTO us_stock_lots (
                user_id, source_file_id, source_system, broker_platform, asset_class, symbol,
                instrument_name, share_source, acquired_date, quantity, cost_per_share, cost_basis,
                current_price, market_value, gain_loss, holding_period, currency
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'USD')
            """,
            (user_id, sf_id, src, broker, ac, sym, name, s_src, acq, qty, cps, cb, cp, mv, gl, hp),
        )

    # 4. EPF passbook (EE 100k + ER 80k + Int 20k = 200k; EPS 15k)
    conn.execute(
        """
        INSERT INTO epf_passbook_entries (
            user_id, source_file_id, uan, member_id, company_name, financial_year,
            wage_month, transaction_date, particulars, tx_type,
            ee_deposit, er_deposit, eps_contribution, ee_withdrawal, er_withdrawal,
            ee_balance, er_balance, pension_balance
        ) VALUES
        (?, ?, '100000000001', 'APHYD00000000000000001', 'Sample Corp', 'FY 2024-25', 'Mar-2025', '2025-03-31', 'Cont For Due-Month', 'CONTRIBUTION', 100000, 80000, 15000, 0, 0, 100000, 80000, 15000),
        (?, ?, '100000000001', 'APHYD00000000000000001', 'Sample Corp', 'FY 2024-25', NULL, '2025-03-31', 'Int. Updated upto 31/03/2025', 'INTEREST', 11000, 9000, 0, 0, 0, 111000, 89000, 15000)
        """,
        (user_id, sf_id, user_id, sf_id),
    )

    # 5. Balance sheet items
    bs_items = [
        ("FIXED_INCOME", "BANK_FD", "Sample FD", 300000, 300000, 0, None, 100),
        ("GOLD", "SGB", "Sample Gold", 50000, 50000, 0, None, 100),
        ("REAL_ESTATE", "REAL_ESTATE", "Sample Home", 3500000, 4000000, 0, None, 50),
        ("LIABILITY", "HOME_LOAN", "Sample Loan", 0, 0, 1000000, None, 50),
        ("INSURANCE", "TERM_INSURANCE", "Term Cover", 0, 0, 0, 10000000, 100),
    ]
    for cat, sub, name, cost, val, debt, cov, own in bs_items:
        conn.execute(
            """
            INSERT INTO balance_sheet_items (
                user_id, category, sub_type, name, principal_or_cost, current_value,
                outstanding_balance, coverage_amount, ownership_pct
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, cat, sub, name, cost, val, debt, cov, own),
        )

    # 6. Bank transactions (Audit & Recon 3-way cashflow + Salary recon; dividend row matches IN dividend so deduped)
    bank_sf_id = conn.execute(
        """
        INSERT INTO source_files (user_id, filename, file_path, statement_type, file_hash, rows_parsed, period_start, period_end)
        VALUES (?, 'synthetic_bank.csv', '/tmp/synthetic_bank.csv', 'bank_statement', 'hash_synthetic_bank', 6, '2025-04-01', '2025-07-31')
        """,
        (user_id,),
    ).lastrowid
    us_lt_date = date.fromisoformat(us_lt_dt)
    us_lt_pay_dt = f"{us_lt_date.year:04d}-{us_lt_date.month:02d}-28"
    bank_rows = [
        ("HDFC", us_lt_pay_dt, "NEFT CR SAMPLE CORP SALARY RSU", "SALRSU", 0, 150000, 150000, "SALARY", None),
        ("HDFC", "2025-04-30", "NEFT CR SAMPLE CORP SALARY APR", "SAL202504", 0, 150000, 300000, "SALARY", None),
        ("HDFC", "2025-05-31", "NEFT CR SAMPLE CORP SALARY MAY", "SAL202505", 0, 150000, 450000, "SALARY", None),
        ("HDFC", "2025-06-30", "NEFT CR SAMPLE CORP SALARY JUN", "SAL202506", 0, 150000, 600000, "SALARY", None),
        ("HDFC", "2025-07-01", "UPI GROWW DEPOSIT", "GRW202507", 10000, 0, 590000, "BROKER_TRANSFER", "Groww"),
        ("HDFC", "2025-07-10", "ACH DIV SYNTH GROWW CO", "DIV202507", 0, 2000, 592000, "DIVIDEND", None),
        ("HDFC", "2025-07-15", "UPI ZERODHA UNMATCHED", "ZRD202507", 5000, 0, 587000, "BROKER_TRANSFER", "Zerodha"),
    ]
    for bname, bdt, narr, ref, dr, cr, bal, cat, plat in bank_rows:
        conn.execute(
            """
            INSERT INTO bank_transactions (
                user_id, source_file_id, bank_name, transaction_date, narration, reference_no,
                debit, credit, balance, category, matched_platform
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, bank_sf_id, bname, bdt, narr, ref, dr, cr, bal, cat, plat),
        )

    # 7. CDSL CAS snapshot matching Groww + Zerodha (ignored by totals since primary brokers exist; populates Audit -> CDSL CAS)
    cas_sf_id = conn.execute(
        """
        INSERT INTO source_files (user_id, filename, file_path, statement_type, file_hash, rows_parsed, period_start, period_end)
        VALUES (?, 'synthetic_cdsl_cas.pdf', '/tmp/synthetic_cdsl_cas.pdf', 'cdsl_cas', 'hash_synthetic_cas', 2, ?, ?)
        """,
        (user_id, today.isoformat(), today.isoformat()),
    ).lastrowid
    for name, isin, qty, avg, inv, cur_p, cur_v, pnl in (
        ("SYNTH GROWW CO", "INE000000001", 100, 1000, 100000, 1500, 150000, 50000),
        ("SYNTH ZERODHA CO", "INE000000002", 200, 1000, 200000, 1250, 250000, 50000),
    ):
        conn.execute(
            """
            INSERT INTO consolidated_holdings (
                user_id, source_file_id, source_system, asset_class, instrument_name, isin,
                source_platform, quantity, avg_buy_price, invested_value, current_price, current_value, unrealized_pnl,
                as_of_date, market, currency
            ) VALUES (?, ?, 'CDSL_CAS', 'Equity', ?, ?, 'CDSL_CAS', ?, ?, ?, ?, ?, ?, ?, 'IN', 'INR')
            """,
            (user_id, cas_sf_id, name, isin, qty, avg, inv, cur_p, cur_v, pnl, today.isoformat()),
        )

    # 8. Salary employer, 4 monthly payslips (incl. one aligned with US RSU vest month), and components
    sal_sf_id = conn.execute(
        """
        INSERT INTO source_files (user_id, filename, file_path, statement_type, file_hash, rows_parsed)
        VALUES (?, 'synthetic_payslips.pdf', '/tmp/synthetic_payslips.pdf', 'salary_payslip', 'hash_synthetic_sal', 4)
        """,
        (user_id,),
    ).lastrowid
    emp_id = conn.execute(
        """
        INSERT INTO salary_employers (user_id, employer_name, legal_entity, payroll_provider, doj)
        VALUES (?, 'Sample Corp', 'Sample Corp India Pvt Ltd', 'Synthetic Payroll', '2022-04-01')
        """,
        (user_id,),
    ).lastrowid
    us_lt_period = f"{us_lt_date.year:04d}-{us_lt_date.month:02d}"
    for yr, mo, pay_dt, period, has_rsu in (
        (us_lt_date.year, us_lt_date.month, us_lt_pay_dt, us_lt_period, True),
        (2025, 4, "2025-04-30", "2025-04", False),
        (2025, 5, "2025-05-31", "2025-05", False),
        (2025, 6, "2025-06-30", "2025-06", False),
    ):
        rec_id = conn.execute(
            """
            INSERT INTO salary_records (
                user_id, employer_id, source_file_id, pay_period, payslip_month, payslip_year, payment_date,
                designation, department, location, employee_id_masked, pan_masked, uan_masked,
                total_earnings, total_deductions, net_salary, employer_contributions_total,
                parser_name, parser_version, format_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'Senior Engineer', 'Engineering', 'Bengaluru', 'EMP****01', 'XXXXX1234X', 'XXXXXXXX0001',
                      180000, 30000, 150000, 9600, 'demo_seed', '1.0', 'synthetic_v1')
            """,
            (user_id, emp_id, sal_sf_id, period, mo, yr, pay_dt),
        ).lastrowid
        comps = [
            ("Basic Salary", "Basic", "basic", "EARNING", 80000),
            ("House Rent Allowance", "HRA", "hra", "EARNING", 40000),
            ("Special Allowance", "Special Allowance", "allowance", "EARNING", 60000),
            ("Provident Fund", "Employee PF", "employee_pf", "DEDUCTION", 9600),
            ("Income Tax (TDS)", "TDS", "income_tax", "DEDUCTION", 20400),
            ("Employer PF", "Employer PF", "employer_pf", "EMPLOYER_CONTRIBUTION", 9600),
        ]
        if has_rsu:
            comps.append(("RSU Perquisite", "RSU Perquisite", "rsu_perquisite_value", "STATUTORY_SUMMARY", 84000))
        for orig, norm, cat, ctype, amt in comps:
            conn.execute(
                """
                INSERT INTO salary_components (
                    user_id, salary_record_id, original_label, normalized_name, category, component_type, amount
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, rec_id, orig, norm, cat, ctype, amt),
            )

    # 9. Corporate action, data quality issue, goals, and fund disclosures (Audit, Goals & Portfolio Intel)
    conn.execute(
        """
        INSERT INTO corporate_actions (
            user_id, symbol, isin, instrument_name, action_type, ex_date,
            ratio_numerator, ratio_denominator, status, source, notes
        ) VALUES (?, 'SGRW', 'INE000000001', 'SYNTH GROWW CO', 'SPLIT', '2025-08-01', 2, 1, 'PENDING_APPROVAL', 'MANUAL', 'Synthetic sample split')
        """,
        (user_id,),
    )
    conn.execute(
        """
        INSERT INTO data_quality_issues (
            user_id, issue_key, rule_id, severity, category, title, description,
            affected_entity, affected_id, status
        ) VALUES (
            ?, 'DQ_UNMATCHED_CF:HDFC:Zerodha:2025-07-15:TO_BROKER:5000.0', 'DQ_UNMATCHED_BANK_CASHFLOW',
            'LOW', 'CASHFLOW', 'Unmatched bank transfer (Zerodha)',
            'Synthetic HDFC debit of 5000 on 2025-07-15 has no matching broker ledger entry.',
            'bank_transactions', 'HDFC:2025-07-15:5000.0', 'OPEN'
        )
        """,
        (user_id,),
    )
    conn.execute(
        """
        INSERT INTO financial_goals (
            user_id, name, category, target_amount, target_date, allocated_corpus, monthly_contribution,
            expected_return_pct, inflation_pct, earmarked_bucket
        ) VALUES
        (?, 'Retirement Corpus', 'RETIREMENT', 20000000, '2045-03-31', 1500000, 50000, 12.0, 6.0, 'Indian Equity'),
        (?, 'Emergency Fund', 'EMERGENCY', 1000000, '2027-06-30', 300000, 25000, 6.5, 5.0, 'Debt & Retirement')
        """,
        (user_id, user_id),
    )
    conn.execute(
        """
        INSERT INTO fund_disclosures (
            user_id, fund_name, fund_isin, disclosure_date, stock_name, stock_isin, stock_symbol, sector, weight_pct
        ) VALUES
        (?, 'SYNTH PAYTM MF', 'INF000000004', '2025-06-30', 'SYNTH GROWW CO', 'INE000000001', 'SGRW', 'Technology', 15.0),
        (?, 'SYNTH PAYTM MF', 'INF000000004', '2025-06-30', 'SYNTH ZERODHA CO', 'INE000000002', 'SZRD', 'Financials', 10.0)
        """,
        (user_id, user_id),
    )


def reset_demo_database() -> int:
    """Truncate and re-seed the isolated DEMO database. Refuses to run outside demo mode."""
    from app import db as db_mod
    from app import fx_rates as fx_mod

    if db_mod.get_current_db_mode() != "demo":
        raise RuntimeError("reset_demo_database() may only run when db mode is 'demo'.")
    db_name = db_mod.get_demo_db_name()
    if not db_name or db_name == "wealth_recon_db" or db_name == db_mod.PG_DATABASE:
        raise RuntimeError(f"Refusing to reset unsafe demo database target: {db_name!r}")

    db_mod.init_db()
    conn = db_mod.get_connection()
    try:
        conn.executescript(
            """
            TRUNCATE TABLE
                salary_components,
                salary_records,
                salary_employers,
                data_quality_issues,
                corporate_actions,
                balance_sheet_items,
                allocation_targets,
                epf_passbook_entries,
                us_stock_lots,
                broker_fund_ledger,
                consolidated_transactions,
                consolidated_holdings,
                source_files,
                fx_rates,
                users
            RESTART IDENTITY CASCADE;
            """
        )
        uid = conn.execute(
            "INSERT INTO users (name, slug, email) VALUES (?, ?, ?)",
            ("Golden Fixture", "golden-fixture", "golden@example.com"),
        ).lastrowid
        seed_synthetic_portfolio(conn, uid)
        conn.commit()
    finally:
        conn.close()
    # Mark demo FX rates as seeded so ensure_fx_rates_seeded() keeps the deterministic 84.00 rates
    fx_mod._FX_SEEDED_MODES.add("demo")
    return uid
