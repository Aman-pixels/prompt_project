"""Integration tests for the IPDPO Web Dashboard FastAPI backend."""
import pytest
from fastapi.testclient import TestClient

from ipdpo.database.connection import Database
from ipdpo.web.api import create_app


@pytest.fixture(autouse=True)
def isolated_web_env(tmp_path, monkeypatch):
    test_db = tmp_path / "web_test.db"
    test_active = tmp_path / ".web_active"
    test_exports = tmp_path / "web_exports"

    monkeypatch.setattr("ipdpo.config.DEFAULT_DB_PATH", test_db)
    monkeypatch.setattr("ipdpo.config.ACTIVE_PROJECT_FILE", test_active)
    monkeypatch.setattr("ipdpo.config.DEFAULT_EXPORT_DIR", test_exports)
    monkeypatch.setattr("ipdpo.database.connection.DEFAULT_DB_PATH", test_db)
    monkeypatch.setattr("ipdpo.core.project_manager.ACTIVE_PROJECT_FILE", test_active)

    db = Database(test_db)
    db.initialize_schema()


@pytest.fixture
def client():
    app = create_app()
    return TestClient(app)


def test_dashboard_root_and_health(client):
    res_root = client.get("/")
    assert res_root.status_code == 200
    assert "IPDPO" in res_root.text

    res_health = client.get("/api/health")
    assert res_health.status_code == 200
    data = res_health.json()
    assert data["status"] == "ok"
    assert "code_generation" in data["task_types"]


def test_web_project_context_prompt_and_diff_flow(client):
    # 1. Seed Demo Project
    seed_res = client.post("/api/demo/seed")
    assert seed_res.status_code == 200
    proj_id = seed_res.json()["project"]["project_id"]
    assert seed_res.json()["seeded_categories"] == 10

    # 2. Check Context
    ctx_res = client.get(f"/api/projects/{proj_id}/context")
    assert ctx_res.status_code == 200
    assert ctx_res.json()["populated_count"] == 10

    # 3. Preview & Evaluate Prompt
    prev_res = client.post(
        "/api/prompts/preview",
        json={
            "project_id": proj_id,
            "task_type": "debugging",
            "task_description": "Debug intermittent Redis lock timeout during concurrent refund requests",
            "supplementary_input": "TimeoutError: Lock wait exceeded 5000ms",
            "use_rag": False,
        },
    )
    assert prev_res.status_code == 200
    prev_data = prev_res.json()
    assert "# System Role" in prev_data["prompt_content"]
    assert prev_data["evaluation"]["overall_score"] > 50

    # 4. Save v1
    save_v1 = client.post(
        "/api/prompts/save",
        json={
            "project_id": proj_id,
            "title": "Redis Lock Timeout Fix",
            "task_type": "debugging",
            "prompt_content": prev_data["prompt_content"],
            "task_description": "Debug intermittent Redis lock timeout",
            "generation_method": "local_template",
        },
    )
    assert save_v1.status_code == 200
    prompt_id = save_v1.json()["version"]["prompt_id"]
    assert save_v1.json()["version"]["version_number"] == 1

    # 5. Save v2 (edited)
    save_v2 = client.post(
        "/api/prompts/save",
        json={
            "project_id": proj_id,
            "prompt_id": prompt_id,
            "title": "Redis Lock Timeout Fix",
            "task_type": "debugging",
            "prompt_content": prev_data["prompt_content"] + "\n\n# Extra Constraint\nUse exponential backoff.",
            "task_description": "Debug intermittent Redis lock timeout",
            "generation_method": "user_edited",
        },
    )
    assert save_v2.status_code == 200
    assert save_v2.json()["version"]["version_number"] == 2

    # 6. Diff v1 vs v2
    diff_res = client.get(f"/api/prompts/{prompt_id}/diff?v1=1&v2=2")
    assert diff_res.status_code == 200
    assert "exponential backoff" in diff_res.json()["unified_diff"]

    # 7. Export Markdown
    exp_res = client.get(f"/api/prompts/{prompt_id}/export?format=md")
    assert exp_res.status_code == 200
    assert "Redis Lock Timeout Fix" in exp_res.text

    # 8. Analytics Summary
    ana_res = client.get(f"/api/analytics/summary/{proj_id}")
    assert ana_res.status_code == 200
    assert ana_res.json()["total_prompts"] == 1
    assert ana_res.json()["total_versions"] == 2
