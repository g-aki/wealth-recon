"""Phase 5 security & privacy boundary tests: path traversal rejection, CORS origins, and PII masking."""

from pathlib import Path
import sys

from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app  # noqa: E402
from app.privacy import (  # noqa: E402
    mask_balance_sheet_item_for_output,
    mask_epf_entries_for_output,
    mask_epf_particulars,
    mask_identifier,
)


def test_upload_batch_id_rejects_path_traversal():
    client = TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)

    for bad_batch in ("../../etc", "abc", "../staging", "1234-5678"):
        r1 = client.delete(f"/api/users/1/upload/preview/{bad_batch}")
        assert r1.status_code in (400, 404)

        r2 = client.post(
            "/api/users/1/upload/commit",
            json={"batch_id": bad_batch, "platform": "Auto", "approved_files": []},
        )
        assert r2.status_code == 400

        r3 = client.post(
            "/api/users/1/salary/upload/commit",
            json={"batch_id": bad_batch, "approved_files": []},
        )
        assert r3.status_code == 400


def test_trusted_host_rejects_non_local_hosts():
    # Default TestClient host ("testserver") must be rejected
    assert TestClient(app).get("/api/health").status_code == 400
    # DNS rebinding / external Host header must be rejected
    assert TestClient(app, base_url="http://evil.example").get("/api/health").status_code == 400
    # Local loopback hosts with or without port must be allowed
    assert TestClient(app, base_url="http://localhost:8000").get("/api/health").status_code == 200
    assert TestClient(app, base_url="http://127.0.0.1:8000").get("/api/health").status_code == 200


def test_cors_restricted_to_local_origins():
    cors_middlewares = [m for m in app.user_middleware if m.cls is CORSMiddleware]
    assert len(cors_middlewares) == 1
    origins = cors_middlewares[0].kwargs.get("allow_origins", [])
    assert "*" not in origins
    assert set(origins) == {"http://localhost:5173", "http://127.0.0.1:5173"}


def test_mask_identifier_never_exposes_raw_prefix():
    masked_uan = mask_identifier("100000009999")
    assert masked_uan is not None
    assert "10000000" not in masked_uan
    assert masked_uan.endswith("9999")


def test_mask_epf_particulars_and_balance_sheet_item():
    raw_mid = "APHYD00000000000000101"
    raw_slash = "AB/CDE/1234567/000/1234567"
    raw_uan = "100000009999"

    p1 = mask_epf_particulars(f"TRANSFER IN (Old Member Id- :{raw_mid} )")
    assert raw_mid not in p1
    assert "XXXXXXXXXXXXXXXXXX0101" in p1

    p2 = mask_epf_particulars(f"Transfer from {raw_slash} UAN: {raw_uan}")
    assert raw_slash not in p2
    assert raw_uan not in p2
    assert p2.endswith("9999")

    # Normal text (months, dates, FY) must remain intact
    normal = "Cont. For Due-Month 052023 / Int. Updated upto 31/03/2026"
    assert mask_epf_particulars(normal) == normal

    entries = mask_epf_entries_for_output(
        [{"uan": raw_uan, "member_id": raw_mid, "particulars": f"Old Member Id- :{raw_mid}"}]
    )
    assert raw_mid not in entries[0]["particulars"]
    assert raw_mid not in entries[0]["member_id"]
    assert raw_uan not in entries[0]["uan"]

    bs_masked = mask_balance_sheet_item_for_output(
        {"id": 1, "name": "FD", "account_or_policy_no": "HDFCFD9988776655"}
    )
    assert bs_masked["has_account_or_policy_no"] is True
    assert bs_masked["account_or_policy_no"] == "XXXXXXXXXXXX6655"

    bs_empty = mask_balance_sheet_item_for_output({"id": 2, "name": "Cash", "account_or_policy_no": None})
    assert bs_empty["has_account_or_policy_no"] is False
    assert bs_empty["account_or_policy_no"] is None


def test_local_api_token_blocks_cross_site_posts_and_bootstrap_no_store(monkeypatch):
    from app.main import API_TOKEN_HEADER

    monkeypatch.setenv("REQUIRE_API_TOKEN", "1")
    client = TestClient(app, base_url="http://127.0.0.1")

    # Read-only health check remains accessible
    assert client.get("/api/health").status_code == 200

    # Bootstrap returns per-launch token with Cache-Control: no-store
    boot = client.get("/api/bootstrap")
    assert boot.status_code == 200
    assert boot.headers.get("cache-control") == "no-store"
    token = boot.json()["api_token"]
    assert isinstance(token, str) and len(token) >= 20

    # Mutating requests without token or with wrong token are rejected with 403
    assert client.post("/api/users", json={"name": "Bad"}).status_code == 403
    assert client.post(
        "/api/users",
        json={"name": "Bad"},
        headers={API_TOKEN_HEADER: "wrong-token"},
    ).status_code == 403
    assert client.delete("/api/users/1/upload/preview/deadbeefdeadbeef").status_code == 403

    # Valid token passes middleware (reaches route handler normally)
    ok_res = client.delete(
        "/api/users/1/upload/preview/not-valid-batch",
        headers={API_TOKEN_HEADER: token},
    )
    assert ok_res.status_code == 400  # passed auth, rejected by route batch_id validation
