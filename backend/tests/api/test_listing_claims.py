"""The evidence panel is read-only; matching text cannot stand in for human validation."""
from hashlib import sha256
from io import BytesIO

import fitz
from openpyxl import Workbook
import pytest

from app.domain.listing_claims import extract_claims
from app.storage.repository import get_repository

LISTING = "SC-500 · 316 stainless steel\n容量 500 mL\n保冷 18 小时"
INFO = {"product": "SC-500 316 不锈钢杯", "params": "容量 0.5 L，杯身 SUS316", "selling_points": "双层隔热，保温 18 小时"}


def seed():
    repo = get_repository()
    task_id = repo.create_task(owner_id="someone")
    repo.update_task(task_id, status="done", info=INFO)
    repo.append_result(task_id, listing=LISTING, product="保冷 18 小时")
    repo.set_current_version(task_id, "listing", 3)
    return task_id, f"/api/v1/tasks/{task_id}/listing-claims"


def locate(client, path, data, suffix="csv", *, version=3, digest=None):
    fingerprint = digest if digest is not None else sha256(LISTING.encode()).hexdigest()
    return client.post(path + f"/locate?format={suffix}&listing_version={version}", content=data,
                       headers={"If-Match": '"' + fingerprint + '"', "Content-Type": "application/octet-stream",
                                "Origin": "http://testserver"})


def test_exact_inputs_not_generated_sections(client):
    task_id, url = seed()
    prior = get_repository().get_task(task_id)
    response = client.get(url)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    result = response.json()
    assert result["task_id"] == task_id and result["listing_version"] == 3
    assert result["content_sha256"] == sha256(LISTING.encode()).hexdigest()
    assert "listing" not in result
    cold, size, steel = result["claims"]
    assert cold["status"] == "missing" and cold["sources"] == [] and cold["kind"] == "thermal_cold"
    assert size["value"] == "500 mL" and size["status"] == "self_reported"
    assert steel["value"] == "316 不锈钢" and steel["status"] == "self_reported"
    for claim in result["claims"]:
        assert claim["quote"] in LISTING.splitlines()[claim["line_no"] - 1]
        assert all(s["quote"] in INFO[s["field"]] for s in claim["sources"])
    assert get_repository().get_task(task_id) == prior


@pytest.mark.parametrize(("source", "listing", "status"), [
    ("0.5 L", "５００毫升", "self_reported"),
    ("0.28 kg", "净重 280g", "self_reported"),
    ("保冷 1080 分钟", "Keeps cold for up to 18 hours.", "self_reported"),
    ("保冷 1080 分钟", "Keeps hot for up to 18 hours.", "missing"),
    ("不保证保冷 18 小时", "保冷 18 小时", "missing"),
    ("双层隔热", "保冷 18 小时", "missing"),
    ("500 mL", "容量 750 mL", "conflict"),
    ("500mL / 750mL", "750mL", "ambiguous"),
    ("SUS316L", "316 stainless steel", "conflict"),
    ("SKU 316", "316L stainless steel", "missing"),
    ("竞争对手容量 500 mL", "500mL", "missing"),
    ("Packing carton volume: 750 mL", "750mL", "missing"),
    ("毛重 280 g", "重量 280g", "missing"),
])
def test_matching_only_explicit_same_kind_values(source, listing, status):
    rows = extract_claims({"params": source}, listing)
    assert len(rows) == 1 and rows[0]["status"] == status


def test_no_promises_from_disclaimers_packaging_or_unrelated_numbers():
    assert not extract_claims({}, "保温杯 SKU-316 \n待核实：保冷 18 小时\n18 小时行程\n含包装重量 280g\n竞品容量 500mL")


def test_does_not_accept_old_versions_or_leak_private_tasks(client, monkeypatch):
    _, url = seed()
    assert locate(client, url, b"500 mL", version=2).status_code == 409
    assert locate(client, url, b"500 mL", digest="stale").status_code == 409
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "secret")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    assert client.get(url).status_code == 404
    assert locate(client, url, b"500 mL").status_code == 404


@pytest.mark.parametrize("suffix", ["csv", "tsv", "xlsx"])
def test_real_rows_and_columns_are_preserved_without_returning_other_fields(client, suffix):
    task_id, url = seed()
    original = get_repository().get_task(task_id)
    data = [["name", "spec", "包装箱容量"], [], ["secret", "500 mL", "500 mL"], ["竞品", "500 mL", "500 mL"]]
    if suffix == "xlsx":
        workbook = Workbook()
        for row in data:
            workbook.active.append(row)
        file = BytesIO()
        workbook.save(file)
        raw = file.getvalue()
    else:
        sep = "," if suffix == "csv" else "\t"
        raw = "\n".join(sep.join(row) for row in data).encode()
    response = locate(client, url, raw, suffix)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    hits = response.json()["matches"]
    assert len(hits) == 1
    assert hits[0]["location"].endswith("第 3 行 · 第 2 列")
    assert "secret" not in response.text and "verified" not in response.text
    assert get_repository().get_task(task_id) == original


def test_real_pdf_page_and_no_promoting_packaging(client):
    _, url = seed()
    with fitz.open() as doc:
        doc.new_page().insert_text((55, 70), "Packing carton volume: 500 mL")
        doc.new_page().insert_text((55, 70), "SC-500: 0.5 L\nInner shell: 316 stainless steel")
        response = locate(client, url, doc.tobytes(), "pdf")
    matches = response.json()["matches"]
    assert {item["kind"] for item in matches} == {"capacity", "steel"}
    assert all(item["location"] == "第 2 页" for item in matches)
    assert "Packing" not in response.text


def test_bad_files_are_rejected_without_ocr_or_external_services(client):
    _, url = seed()
    assert locate(client, url, b"").status_code == 400
    assert locate(client, url, b"text", "pdf").status_code == 400
    assert locate(client, url, b"a" * (8 * 1024 * 1024 + 1)).status_code == 413
    with fitz.open() as doc:
        doc.new_page()
        response = locate(client, url, doc.tobytes(), "pdf")
    assert response.status_code == 400 and "扫描页" in response.text
