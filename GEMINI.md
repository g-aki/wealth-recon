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

---

# Dependency Governance Policy

All contributors and AI agents MUST follow these rules when adding, updating, or removing dependencies:

1. **Standard Library & Existing Packages First:** Before adding any dependency, verify whether the Python/Node standard library or an already-installed package covers the need.
2. **Justify New Dependencies:** Document why a new package is necessary (and avoid duplicate capabilities such as multiple PDF/Excel/charting libraries for the same format).
3. **Separate Runtime and Dev Requirements:** Keep runtime dependencies in `backend/requirements.txt` and `frontend/package.json` (`dependencies`), and test/build/lint tools in `backend/requirements-dev.txt` and `devDependencies`. Never capture `pip freeze` environment artifacts (`pip`, `setuptools`, unused CLI tools) into `requirements.txt`.
4. **License & Security Review:** Check license compatibility (prefer permissive licenses such as MIT, BSD, ISC, Apache-2.0; note LGPL/GPL implications) and run `npm audit` / `pip-audit` when modifying manifests.
5. **Preserve Lockfiles & Verify:** Keep `frontend/package-lock.json` committed for reproducible builds, avoid unreviewed major-version bumps, and run backend (`pytest`) and frontend (`npm test`, `tsc`, `vite build`) regression checks after any dependency change.
