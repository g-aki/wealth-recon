"""Phase 5 security & privacy boundary tests: path traversal rejection, CORS origins, and PII masking."""

from pathlib import Path
import sys

from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app  # noqa: E402
from app.privacy import mask_identifier  # noqa: E402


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
