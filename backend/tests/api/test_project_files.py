from datetime import date, timedelta

import pytest

from app import auth
from app.storage.db import build_engine
from app.storage.repository import SqlRepository, get_repository, set_repository


@pytest.fixture(params=["memory", "sql"])
def project(client, request, tmp_path, monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    if request.param == "sql":
        set_repository(SqlRepository(build_engine(f"sqlite:///{tmp_path / 'project.db'}")))
    owner = auth.create_user("project-owner", "test-pass", role="user")["id"]
    other = auth.create_user("another-owner", "other-pass", role="user")["id"]
    client.headers["Origin"] = "http://testserver"
    login = client.post("/api/v1/auth/session", json={"username": "project-owner", "password": "test-pass"})
    assert login.status_code == 200
    repo = get_repository()
    task = repo.create_task(owner_id=owner)
    repo.update_task(task, info={"product": "旅行杯", "market": "美国", "platform": "Amazon"}, status="done")
    return f"/api/v1/projects/{task}", task, repo, owner, other


def test_project_assets_are_private_and_live(client, project):
    url, task, repo, owner, other = project
    foreign = repo.create_task(owner_id=other)
    assert client.get(f"/api/v1/projects/{foreign}").status_code == 404
    asset = repo.add_image("main", "home", "/api/v1/images/1/content/original.png", False, owner_id=owner)["id"]
    hidden = repo.add_image("scene", "home", "", False, owner_id=other)["id"]
    assert client.post(url + "/images", json={"ids": [asset, hidden]}).status_code == 404
    assert not client.get(url).json()["images"]
    assert client.post(url + "/images", json={"ids": [asset, asset]}).status_code == 204
    assert [row["id"] for row in client.get(url).json()["images"]] == [asset]
    assert client.get("/api/v1/projects/overview").json()["projects"][0]["cover"]
    repo.soft_delete_images([asset])
    assert not client.get(url).json()["images"]
    assert client.post(url + "/reports", json={"id": foreign}).status_code == 404
    repo.delete_task(task, owner)
    assert client.get(url).status_code == 404
    assert client.post(url + "/images", json={"ids": [asset]}).status_code == 404


def test_archive_survives_reopen(client, project):
    url, _, repo, owner, _ = project
    plan = {"brief": {"product": "旅行杯"}, "plan": {"plan_markdown": "第一周", "demo": True}}
    assert client.post(url + "/brand", json=plan).status_code == 204
    plan["brief"]["product"] = "另一件商品"
    assert client.post(url + "/brand", json=plan).status_code == 422
    operation = {"id": "plan-1", "day": "第1天", "title": "整理素材", "channel": "官网", "status": "pending"}
    assert client.post(url + "/operations", json=operation).status_code == 204
    assert client.get("/api/v1/projects/overview").json()["projects"][0]["actions"] == 1
    operation["status"] = "done"
    assert client.post(url + "/operations", json=operation).status_code == 204
    assert client.post(url + "/documents", files={"file": ("spec.csv", b"sku,vol\na,200")}).status_code == 204
    assert client.post(url + "/documents", files={"file": ("x.exe", b"wrong")}).status_code == 415
    assert client.post(url + "/research", json={"id": "absent"}).status_code == 404
    item = {"product": "旅行杯", "summary": "核对规格", "names": ["甲"], "sources": ["javascript:bad"], "demo": True}
    assert client.post(url + "/comparisons", json=item).status_code == 422
    item["sources"] = ["https://example.org/"]
    assert client.post(url + "/comparisons", json=item).status_code == 204
    if isinstance(repo, SqlRepository):
        set_repository(SqlRepository(repo._engine))
    result = client.get(url).json()
    assert result["brand"]["brief"]["product"] == "旅行杯"
    assert result["brand"]["plan"]["demo"]
    assert [op["status"] for op in result["operations"]] == ["done"]
    assert "200" in result["documents"][0]["text"]
    assert result["comparisons"][0]["summary"] == "核对规格"
    assert owner not in str(result)


def test_estimates_require_complete_data(client, project):
    url, task, *_ = project
    endpoint = "/api/v1/selection/forecast?project_id=" + task
    payload = {"product": "旅行杯", "market": "美国", "platform": "Amazon", "horizon": 7,
               "source": "用户录入", "sales": []}
    assert client.post(endpoint, json=payload).status_code == 400
    assert not client.get(url).json()["forecasts"]
    payload["sales"] = [{"day": (date.today() - timedelta(days=i)).isoformat(), "units": 3} for i in range(1, 15)]
    answer = client.post(endpoint, json=payload)
    assert answer.status_code == 200, answer.text
    snapshot = client.get(url).json()["forecasts"][0]
    assert snapshot["units_estimate"] == 21 and snapshot["observations"] == 14


def test_guests_cannot_access_private_projects(client):
    assert client.get("/api/v1/projects/overview").status_code == 401
    assert client.get("/api/v1/projects/any").status_code == 401


def test_overview_archive_counts_only_owned_real_items(client, project):
    """overview.archive 只统计本人、非演示、未删除的已完成报告与生成图（source 原图不计）。"""
    url, task, repo, owner, other = project
    demo = repo.create_task(owner_id=owner)
    repo.update_task(demo, status="done", demo=True)
    foreign = repo.create_task(owner_id=other)
    repo.update_task(foreign, status="done")
    running = repo.create_task(owner_id=owner)
    repo.update_task(running, status="running")
    gone = repo.create_task(owner_id=owner)
    repo.update_task(gone, status="done")
    repo.delete_task(gone, owner)

    repo.add_image("main", "home", "/api/v1/images/1/content/original.png", False, owner_id=owner)
    repo.add_image("source", "home", "/api/v1/images/2/content/original.png", False, owner_id=owner)
    repo.add_image("scene", "home", "/api/v1/images/3/content/original.png", True, owner_id=owner)
    repo.add_image("scene", "home", "/api/v1/images/4/content/original.png", False, owner_id=other)
    dead = repo.add_image("scene", "home", "/api/v1/images/5/content/original.png", False, owner_id=owner)["id"]
    repo.soft_delete_images([dead])

    data = client.get("/api/v1/projects/overview").json()
    assert data["archive"] == {"reports": 1, "images": 1}

    # 换一个账号登录：只能看到自己的存档计数（其完成报告 1 份、生成图 1 张），互不串号
    client.cookies.clear()
    login = client.post("/api/v1/auth/session", json={"username": "another-owner", "password": "other-pass"})
    assert login.status_code == 200
    other_data = client.get("/api/v1/projects/overview").json()
    assert other_data["archive"] == {"reports": 1, "images": 1}
