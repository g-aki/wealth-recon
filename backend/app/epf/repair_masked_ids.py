"""Local CLI to repair EPF passbook rows previously stored with masked member_id / uan.

Dry-run is the default — pass --apply to commit verified repairs in a single transaction.
Reports only counts and source_file_id status so no PII is ever printed to stdout.

Usage (from backend/):
    .venv/bin/python -m app.epf.repair_masked_ids
    .venv/bin/python -m app.epf.repair_masked_ids --user-id 1 --apply
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.db import get_connection
from app.ingest import _parse_any_file, _sha256, restore_raw_epf_identifiers
from app.privacy import is_masked_identifier, mask_identifier


def _can_replace_masked(current_val: Optional[str], candidate_val: Optional[str]) -> bool:
    """Only replace a masked DB value when candidate is unmasked and reproduces the exact mask."""
    if not is_masked_identifier(current_val):
        return False
    if not candidate_val:
        return False
    cand = str(candidate_val).strip()
    if not cand or is_masked_identifier(cand):
        return False
    return (mask_identifier(cand) or "") == str(current_val).strip()


def repair_masked_epf_rows(
    conn,
    user_id: Optional[int] = None,
    apply: bool = False,
) -> Dict[str, Any]:
    """Scan epf_passbook_entries for masked member_id/uan values and repair from original files.

    When apply=False (default), performs zero database writes and reports planned changes only.
    When apply=True, updates verified rows inside a single transaction and commits.
    """
    where_clause = "WHERE e.user_id = ?" if user_id is not None else ""
    params: tuple[Any, ...] = (user_id,) if user_id is not None else ()

    all_rows = [
        dict(r)
        for r in conn.execute(
            f"""
            SELECT e.id, e.user_id, e.source_file_id, e.uan, e.member_id,
                   e.financial_year, e.wage_month, e.transaction_date,
                   e.tx_type, e.ee_deposit, e.er_deposit,
                   sf.file_path, sf.file_hash, sf.statement_type
            FROM epf_passbook_entries e
            JOIN source_files sf ON sf.id = e.source_file_id
            {where_clause}
            ORDER BY e.source_file_id ASC, e.id ASC
            """,
            params,
        ).fetchall()
    ]

    by_source_file: Dict[int, List[Dict[str, Any]]] = {}
    for row in all_rows:
        by_source_file.setdefault(int(row["source_file_id"]), []).append(row)

    file_reports: List[Dict[str, Any]] = []
    pending_updates: List[tuple[Any, ...]] = []
    total_masked_rows = 0
    total_repaired_rows = 0
    total_member_id_repaired = 0
    total_uan_repaired = 0
    total_unresolved_rows = 0

    for sf_id, rows in by_source_file.items():
        masked_rows = [
            r for r in rows if is_masked_identifier(r.get("member_id")) or is_masked_identifier(r.get("uan"))
        ]
        if not masked_rows:
            continue

        total_masked_rows += len(masked_rows)
        first = rows[0]
        file_path = Path(str(first["file_path"]))
        expected_hash = str(first.get("file_hash") or "").strip()

        if not file_path.is_file():
            total_unresolved_rows += len(masked_rows)
            file_reports.append(
                {
                    "source_file_id": sf_id,
                    "user_id": int(first["user_id"]),
                    "status": "missing_file",
                    "rows_with_masked_ids": len(masked_rows),
                    "rows_repaired": 0,
                    "member_id_repaired": 0,
                    "uan_repaired": 0,
                    "rows_unresolved": len(masked_rows),
                }
            )
            continue

        if expected_hash:
            actual_hash = _sha256(file_path)
            if actual_hash != expected_hash:
                total_unresolved_rows += len(masked_rows)
                file_reports.append(
                    {
                        "source_file_id": sf_id,
                        "user_id": int(first["user_id"]),
                        "status": "hash_mismatch",
                        "rows_with_masked_ids": len(masked_rows),
                        "rows_repaired": 0,
                        "member_id_repaired": 0,
                        "uan_repaired": 0,
                        "rows_unresolved": len(masked_rows),
                    }
                )
                continue

        try:
            parsed = _parse_any_file(file_path)
        except Exception as exc:
            total_unresolved_rows += len(masked_rows)
            file_reports.append(
                {
                    "source_file_id": sf_id,
                    "user_id": int(first["user_id"]),
                    "status": "parse_error",
                    "error_type": type(exc).__name__,
                    "rows_with_masked_ids": len(masked_rows),
                    "rows_repaired": 0,
                    "member_id_repaired": 0,
                    "uan_repaired": 0,
                    "rows_unresolved": len(masked_rows),
                }
            )
            continue

        if not parsed.epf_entries:
            total_unresolved_rows += len(masked_rows)
            file_reports.append(
                {
                    "source_file_id": sf_id,
                    "user_id": int(first["user_id"]),
                    "status": "no_epf_entries_in_file",
                    "rows_with_masked_ids": len(masked_rows),
                    "rows_repaired": 0,
                    "member_id_repaired": 0,
                    "uan_repaired": 0,
                    "rows_unresolved": len(masked_rows),
                }
            )
            continue

        # Pass all rows for this source file so same-length positional matching stays aligned
        restored = restore_raw_epf_identifiers(rows, parsed.epf_entries)
        sf_repaired = 0
        sf_mid_repaired = 0
        sf_uan_repaired = 0
        sf_unresolved = 0

        for orig, cand in zip(rows, restored):
            mid_masked = is_masked_identifier(orig.get("member_id"))
            uan_masked = is_masked_identifier(orig.get("uan"))
            if not mid_masked and not uan_masked:
                continue

            new_mid = orig["member_id"]
            new_uan = orig.get("uan")
            fixed_any = False
            still_masked = False

            if mid_masked:
                if _can_replace_masked(orig.get("member_id"), cand.get("member_id")):
                    new_mid = str(cand["member_id"]).strip()
                    sf_mid_repaired += 1
                    fixed_any = True
                else:
                    still_masked = True

            if uan_masked:
                if _can_replace_masked(orig.get("uan"), cand.get("uan")):
                    new_uan = str(cand["uan"]).strip()
                    sf_uan_repaired += 1
                    fixed_any = True
                else:
                    still_masked = True

            if fixed_any:
                sf_repaired += 1
                pending_updates.append((new_mid, new_uan, int(orig["id"])))
            if still_masked:
                sf_unresolved += 1

        total_repaired_rows += sf_repaired
        total_member_id_repaired += sf_mid_repaired
        total_uan_repaired += sf_uan_repaired
        total_unresolved_rows += sf_unresolved

        status = "repaired" if (apply and sf_unresolved == 0) else (
            "would_repair" if (not apply and sf_unresolved == 0) else (
                "partially_repaired" if (apply and sf_repaired > 0) else (
                    "would_partially_repair" if sf_repaired > 0 else "unresolved"
                )
            )
        )
        file_reports.append(
            {
                "source_file_id": sf_id,
                "user_id": int(first["user_id"]),
                "status": status,
                "rows_with_masked_ids": len(masked_rows),
                "rows_repaired": sf_repaired,
                "member_id_repaired": sf_mid_repaired,
                "uan_repaired": sf_uan_repaired,
                "rows_unresolved": sf_unresolved,
            }
        )

    if apply and pending_updates:
        conn.executemany(
            "UPDATE epf_passbook_entries SET member_id = ?, uan = ? WHERE id = ?",
            pending_updates,
        )
        conn.commit()

    return {
        "mode": "apply" if apply else "dry_run",
        "files_checked": len(file_reports),
        "rows_with_masked_ids": total_masked_rows,
        "rows_repaired": total_repaired_rows,
        "member_id_repaired": total_member_id_repaired,
        "uan_repaired": total_uan_repaired,
        "rows_unresolved": total_unresolved_rows,
        "files": file_reports,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Repair epf_passbook_entries rows stored with masked member_id/uan by re-reading original files."
    )
    parser.add_argument("--user-id", type=int, default=None, help="Restrict repair to a single user_id.")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit verified updates in a single transaction. Omit for read-only dry-run.",
    )
    args = parser.parse_args(argv)

    conn = get_connection()
    try:
        report = repair_masked_epf_rows(conn, user_id=args.user_id, apply=args.apply)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    print(
        f"Mode: {report['mode']} | Files with masked rows: {report['files_checked']} | "
        f"Masked rows: {report['rows_with_masked_ids']} | "
        f"{'Repaired' if args.apply else 'Would repair'}: {report['rows_repaired']} "
        f"(member_id={report['member_id_repaired']}, uan={report['uan_repaired']}) | "
        f"Unresolved: {report['rows_unresolved']}"
    )
    for item in report["files"]:
        extra = f" error_type={item['error_type']}" if item.get("error_type") else ""
        print(
            f"  source_file_id={item['source_file_id']} user_id={item['user_id']} "
            f"status={item['status']} masked={item['rows_with_masked_ids']} "
            f"repaired={item['rows_repaired']} unresolved={item['rows_unresolved']}{extra}"
        )
    if not args.apply and report["rows_repaired"] > 0:
        print("Dry-run only: no database changes were written. Re-run with --apply to commit.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
