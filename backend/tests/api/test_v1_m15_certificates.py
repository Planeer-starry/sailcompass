"""M15 第2轮：证书核验（识别 / verify / reviews）测试。

覆盖：文件缺失/类型/过大、PDF 加密与页数、演示识别、verify 不可达必为 unverified+unknown、
reviews 的 HTTPS 来源与账号隔离、报告上下文归属。
"""
import base64

import fitz
import pytest
from fastapi.testclient import TestClient

from app import auth
from app.api.v1 import certificates_v1 as cert_mod
from app.main import app
from app.storage.db import build_engine
from app.storage.repository import SqlRepository, get_repository, set_repository

ORIGIN = "http://testserver"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
RECOGNIZE = "/api/v1/certificates/recognize"
VERIFY = "/api/v1/certificates/verify"
REVIEWS = "/api/v1/certificates/reviews"
HISTORY = "/api/v1/certificates/history"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "secret")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    monkeypatch.delenv("SECURITY_APP_KEY", raising=False)
    monkeypatch.delenv("SECURITY_RATE_LIMIT", raising=False)
    return monkeypatch


def _client() -> TestClient:
    return TestClient(app, base_url=ORIGIN)


def _login(client: TestClient, username: str, password: str):
    return client.post(
        "/api/v1/auth/session",
        json={"username": username, "password": password},
        headers={"Origin": ORIGIN},
    )


def _uid(client: TestClient) -> str:
    return client.get("/api/v1/auth/session").json()["user"]["id"]


def _upload(client, data: bytes, filename="cert.png", mime="image/png", headers=None):
    return client.post(RECOGNIZE, files={"file": (filename, data, mime)}, headers=headers or {})


def _pdf(pages: int = 1, encrypted: bool = False) -> bytes:
    doc = fitz.open()
    for _ in range(pages):
        doc.new_page()
    kwargs = {}
    if encrypted:
        kwargs = {
            "encryption": fitz.PDF_ENCRYPT_AES_256,
            "owner_pw": "owner-pass",
            "user_pw": "user-pass",
        }
    data = doc.tobytes(**kwargs)
    doc.close()
    return data


def _certificate(**overrides) -> dict:
    data = {
        "scheme": "fcc",
        "number": "000123-AB",
        "issuer": "FCC",
        "holder": "北岸日用",
        "model": "SC-500",
        "issued_on": "2024-01-02",
        "expires_on": "",
    }
    data.update(overrides)
    return data


# ---------------------------------------------------------------------------
# 识别
# ---------------------------------------------------------------------------
def test_recognize_missing_file_returns_400():
    with _client() as client:
        resp = client.post(RECOGNIZE)
    assert resp.status_code == 400


def test_recognize_unsupported_signature_returns_415():
    with _client() as client:
        resp = _upload(client, b"not-an-image", "cert.txt", "text/plain")
    assert resp.status_code == 415


def test_recognize_demo_returns_uncertain_and_warnings():
    with _client() as client:
        resp = _upload(client, PNG)
    body = resp.json()
    assert resp.status_code == 200
    assert body["demo"] is True
    assert body["uncertain"]
    assert body["warnings"]


def test_recognize_oversize_returns_413():
    huge = b"\x89PNG" + b"\x00" * (20 * 1024 * 1024)
    with _client() as client:
        resp = _upload(client, huge)
    assert resp.status_code == 413


def test_recognize_encrypted_pdf_returns_400(env):
    with _client() as client:
        resp = _upload(client, _pdf(encrypted=True), "cert.pdf", "application/pdf")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "PDF_ENCRYPTED"


def test_recognize_pdf_too_many_pages_returns_400():
    with _client() as client:
        resp = _upload(client, _pdf(pages=11), "cert.pdf", "application/pdf")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "PDF_TOO_MANY_PAGES"


def test_recognize_real_path_normalizes_fields(env, monkeypatch):
    monkeypatch.setenv("VISION_BASE_URL", "https://vision.example/v1")
    monkeypatch.setenv("VISION_API_KEY", "sk-v")
    monkeypatch.setenv("VISION_MODEL", "vision-model")

    def fake_recognize(image_bytes, mime, cfg=None):
        return {
            "fields": {"scheme": "fcc", "number": "0001", "issued_on": "2026-13-01"},
            "uncertain": ["holder"],
            "warnings": ["部分字符模糊"],
        }

    monkeypatch.setattr(cert_mod, "recognize_certificate", fake_recognize)
    with _client() as client:
        _login(client, "admin", "secret")
        resp = _upload(client, PNG, headers={"Origin": ORIGIN})
    body = resp.json()
    assert resp.status_code == 200
    assert body["demo"] is False
    assert body["fields"]["number"] == "0001"
    assert "issued_on" in body["uncertain"]
    assert "holder" in body["uncertain"]


# ---------------------------------------------------------------------------
# 联网查询
# ---------------------------------------------------------------------------
def test_verify_missing_number_returns_400():
    with _client() as client:
        resp = client.post(VERIFY, json={"certificate": _certificate(number="")})
    assert resp.status_code == 400


def test_verify_invalid_date_returns_400():
    with _client() as client:
        resp = client.post(VERIFY, json={"certificate": _certificate(issued_on="2026-02-30")})
    assert resp.status_code == 400


def test_verify_visitor_demo_unverified_unknown():
    with _client() as client:
        resp = client.post(VERIFY, json={"certificate": _certificate()})
    body = resp.json()
    assert resp.status_code == 200
    assert body["demo"] is True
    assert body["id"] is None
    assert body["match"] == "unverified"
    assert body["validity"] == "unknown"
    assert body["record"] is None
    assert body["sources"] == [{"title": "FCC ID Search", "url": "https://www.fcc.gov/oet/ea/fccid"}]
    assert "暂未接入官方查询" in body["summary"]


def test_verify_user_unverified_not_mismatch(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        resp = client.post(VERIFY, json={"certificate": _certificate()}, headers={"Origin": ORIGIN})
    body = resp.json()
    assert resp.status_code == 200
    assert body["demo"] is False
    assert body["id"]
    assert body["match"] == "unverified"
    assert body["validity"] == "unknown"
    assert body["match"] != "mismatch"
    assert body["sources"] and body["sources"][0]["url"].startswith("https://www.fcc.gov/")


def test_verify_context_cross_account_returns_404(env):
    alice = auth.create_user("alice", "pw123", role="user")
    auth.create_user("bob", "pw456", role="user")
    task_id = get_repository().create_task(owner_id=alice["id"])
    with _client() as client:
        _login(client, "bob", "pw456")
        resp = client.post(
            VERIFY,
            json={"certificate": _certificate(), "context": {"task_id": task_id}},
            headers={"Origin": ORIGIN},
        )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# 人工复核
# ---------------------------------------------------------------------------
def test_review_http_source_url_returns_400(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        resp = client.post(
            REVIEWS,
            json={
                "certificate": _certificate(),
                "outcome": "inconclusive",
                "checked_fields": ["number"],
                "source_url": "http://example.com/cert",
                "note": "人工核对",
            },
            headers={"Origin": ORIGIN},
        )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_review_requires_number_or_holder(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        resp = client.post(
            REVIEWS,
            json={
                "certificate": _certificate(number="", holder=""),
                "outcome": "inconclusive",
                "checked_fields": ["number"],
                "note": "人工核对",
            },
            headers={"Origin": ORIGIN},
        )
    assert resp.status_code == 400


def test_review_visitor_returns_401():
    with _client() as client:
        resp = client.post(
            REVIEWS,
            json={
                "certificate": _certificate(),
                "outcome": "consistent",
                "checked_fields": ["number"],
                "note": "人工核对",
            },
        )
    assert resp.status_code == 401


def test_review_success_returns_201(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        resp = client.post(
            REVIEWS,
            json={
                "certificate": _certificate(),
                "outcome": "consistent",
                "checked_fields": ["number", "holder"],
                "source_url": "https://example.com/cert",
                "note": "已核对官网记录",
            },
            headers={"Origin": ORIGIN},
        )
    assert resp.status_code == 201
    body = resp.json()
    assert body["id"]
    assert body["created_at"]


def test_review_cross_account_lookup_returns_404(env):
    auth.create_user("alice", "pw123", role="user")
    auth.create_user("bob", "pw456", role="user")
    with _client() as ca:
        _login(ca, "alice", "pw123")
        lookup = ca.post(VERIFY, json={"certificate": _certificate()}, headers={"Origin": ORIGIN}).json()
        lookup_id = lookup["id"]
    with _client() as cb:
        _login(cb, "bob", "pw456")
        resp = cb.post(
            REVIEWS,
            json={
                "certificate": _certificate(),
                "lookup_id": lookup_id,
                "outcome": "consistent",
                "checked_fields": ["number"],
                "note": "人工核对",
            },
            headers={"Origin": ORIGIN},
        )
    assert resp.status_code == 404


@pytest.mark.parametrize("sqlite", [False, True])
def test_history_is_owner_and_project_scoped(env, tmp_path, sqlite):
    if sqlite:
        engine = build_engine("sqlite:///" + (tmp_path / "history.db").as_posix())
        set_repository(SqlRepository(engine))
    alice = auth.create_user("alice", "pw123", role="user")
    auth.create_user("bob", "pw456", role="user")
    repo = get_repository()
    task_id = repo.create_task(owner_id=alice["id"])
    another_id = repo.create_task(owner_id=alice["id"])
    headers = {"Origin": ORIGIN}
    certificate = _certificate(expires_on="2030-12-01")
    body = {"certificate": certificate, "context": {"task_id": task_id}}
    with _client() as client:
        assert client.get(HISTORY).status_code == 401
        _login(client, "alice", "pw123")
        lookup = client.post(VERIFY, json=body, headers=headers).json()
        review = {**body, "lookup_id": lookup["id"], "note": "核对证面", "outcome": "inconclusive"}
        wrong = {**review, "context": {"task_id": another_id}}
        assert client.post(REVIEWS, json=wrong, headers=headers).status_code == 400
        wrong = {**review, "certificate": _certificate(number="wrong-number")}
        assert client.post(REVIEWS, json=wrong, headers=headers).status_code == 400
        saved = client.post(REVIEWS, json=review, headers=headers).json()
        if sqlite:
            set_repository(SqlRepository(engine))
        history = client.get(HISTORY, params={"task_id": task_id}).json()
        assert len(history["lookups"]) == len(history["reviews"]) == 1
        assert history["lookups"][0]["match"] == "unverified"
        assert history["reviews"][0]["id"] == saved["id"]
        assert history["reviews"][0]["certificate"] == certificate
        assert history["reviews"][0]["created_at"] == saved["created_at"]
        assert "user_id" not in history["reviews"][0]
        assert client.get(HISTORY, params={"task_id": another_id}).json() == {"lookups": [], "reviews": []}
    with _client() as client:
        _login(client, "bob", "pw456")
        assert client.get(HISTORY).json() == {"lookups": [], "reviews": []}
        assert client.get(HISTORY, params={"task_id": task_id}).status_code == 404
    if sqlite:
        engine.dispose()

# ---------------------------------------------------------------------------
# M19：FCC 探测失败 → 各体系 sources 给官方人工入口，结论仍 unverified/unknown
# ---------------------------------------------------------------------------
OFFICIAL_ENTRY = {
    "fcc": "https://www.fcc.gov/oet/ea/fccid",
    "ul": "https://www.ul.com/software/product-sourcing-and-certifications-database",
    "ccc": "https://cx.cnca.cn/CertECloud/index/index/page",
    "ce": "https://europa.eu/youreurope/business/product-rules-compliance/general-product-compliance/ce-marking/index_en.htm",
    "rohs": "https://environment.ec.europa.eu/topics/waste-and-recycling/rohs-directive_en",
    "management": "https://support.iafcertsearch.org/verifiers/getting-started/certificate-verification-guide",
}


@pytest.mark.parametrize("scheme,entry", sorted(OFFICIAL_ENTRY.items()))
def test_verify_user_returns_official_source_per_scheme(env, scheme, entry):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        resp = client.post(
            VERIFY,
            json={"certificate": _certificate(scheme=scheme)},
            headers={"Origin": ORIGIN},
        )
    body = resp.json()
    assert resp.status_code == 200
    assert body["match"] == "unverified"
    assert body["validity"] == "unknown"
    assert body["match"] != "mismatch"
    urls = [item["url"] for item in body["sources"]]
    assert entry in urls
    for item in body["sources"]:
        assert set(item) == {"title", "url"}
        assert item["url"].startswith("https://")


def test_verify_ce_includes_notified_bodies_entry(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        resp = client.post(
            VERIFY,
            json={"certificate": _certificate(scheme="ce")},
            headers={"Origin": ORIGIN},
        )
    urls = [item["url"] for item in resp.json()["sources"]]
    assert (
        "https://single-market-economy.ec.europa.eu/single-market/goods/building-blocks/notified-bodies_en"
        in urls
    )
    assert len(urls) >= 2


def test_verify_other_scheme_has_no_official_source(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        resp = client.post(
            VERIFY,
            json={"certificate": _certificate(scheme="other")},
            headers={"Origin": ORIGIN},
        )
    body = resp.json()
    assert body["sources"] == []
    assert body["match"] == "unverified"


def test_verify_visitor_other_scheme_source_empty():
    with _client() as client:
        resp = client.post(VERIFY, json={"certificate": _certificate(scheme="other")})
    body = resp.json()
    assert body["sources"] == []
    assert body["demo"] is True


def test_verify_user_fcc_summary_points_to_official(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        resp = client.post(
            VERIFY,
            json={"certificate": _certificate(scheme="fcc")},
            headers={"Origin": ORIGIN},
        )
    body = resp.json()
    assert "FCC" in body["summary"]
    assert "人工核验" in body["summary"]


def test_verify_ccc_source_uses_cnca_portal(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        resp = client.post(
            VERIFY,
            json={"certificate": _certificate(scheme="ccc")},
            headers={"Origin": ORIGIN},
        )
    body = resp.json()
    assert body["match"] == "unverified"
    assert {"title": "国家认监委 CCC 证书查询", "url": "https://cx.cnca.cn/CertECloud/index/index/page"} in body["sources"]
