from app import auth
from app.storage.repository import get_repository


def test_report_archive_only_contains_current_accounts_visible_reports(client, monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-only-admin-password")
    alice = auth.create_user("alice", "test-only-user-password", role="user")
    bob = auth.create_user("bob", "test-only-user-password", role="user")
    admin = auth.ensure_admin_seeded()
    repo = get_repository()
    own = repo.create_task(owner_id=alice["id"])
    repo.update_task(own, info={"product": "保温杯"}, status="done", error="internal detail", product="示例报告")
    deleted = repo.create_task(owner_id=alice["id"])
    repo.update_task(deleted, status="done")
    assert repo.delete_task(deleted, owner_id=alice["id"]) == "deleted"
    other = repo.create_task(owner_id=bob["id"])
    anonymous = repo.create_task(owner_id="visitor")
    archive_path = "/api/v1/tasks/export-mine"

    assert client.get(archive_path).status_code == 401
    for account, password, expected in [
        (alice, "test-only-user-password", [own]),
        (admin, "test-only-admin-password", []),
    ]:
        response = client.post(
            "/api/v1/auth/session",
            headers={"Origin": str(client.base_url)},
            json={"username": account["username"], "password": password},
        )
        assert response.status_code == 200
        response = client.get(archive_path)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["content-disposition"].startswith("attachment;")
        data = response.json()
        assert [row["id"] for row in data["tasks"]] == expected
        assert data["task_count"] == len(expected)
        assert other not in response.text and anonymous not in response.text
        if expected:
            assert data["tasks"][0]["info"]["product"] == "保温杯"
            assert "sections" in data["tasks"][0] and "error" not in data["tasks"][0]
