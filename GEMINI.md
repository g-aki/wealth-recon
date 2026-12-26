---
description: Strict privacy and PII protection rules for SmartAuditor — never read personal documents or send PII to external AI servers.
---

# Privacy & PII Protection Rules (Always Active)

SmartAuditor processes sensitive personal financial documents locally. To ensure personal data and PII are **never** sent to Google / LLM servers or committed to version control, the AI agent MUST strictly follow these rules:

## 1. Never Read Personal Documents or Raw Financial Files
- **Do NOT** use `read_file` or shell commands (`cat`, `head`, `tail`, `pdftotext`, `python`, `sqlite3`, etc.) to read or print the contents of:
  - Raw payslips, bank statements, tax filings, EPF passbooks, brokerage/RSU/ESPP statements, or any uploaded PDF/CSV/XLSX files.
  - Files inside `data/`, `private_docs/`, or any external personal folders (e.g., `~/Documents/...`).
  - Local SQLite databases (`*.db`) containing real user records.
- Only read and edit **application source code**, **migrations**, **synthetic/anonymized test fixtures**, and **public documentation**.

## 2. Never Print or Exfiltrate PII
- **Do NOT** query, log, echo, or include any real PII or personal financial data in tool outputs, responses, code, comments, commit messages, or test fixtures:
  - Names, PAN, Aadhaar, UAN, PF/EPF account numbers, bank account numbers, employee IDs, addresses, emails, phone numbers, or real salary/holding amounts.
- All unit tests and fixtures under `backend/tests/` and `frontend/` MUST use **synthetic, anonymized, or masked placeholder data** only.

## 3. Safe Debugging Workflow for Real Documents
- When the user reports an issue with a real document or database state:
  - **Do NOT** ask to see or read the raw file.
  - Instead, write a **reusable parser fix, validation check, or local diagnostic script/command** for the user to run locally on their machine, or ask for **redacted/structural descriptions** (e.g., column headers or masked layout patterns) with all PII and personal numbers removed.

## 4. Open-Source & Git Hygiene
- Ensure `private_docs/`, `data/`, `*.db`, and any raw statement files remain listed in `.gitignore` and are never staged or committed.
