"""Tests for IPDPO/CAT enhancements: task detection, techniques, refinement, playground, comparison."""
import json
from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest
from fastapi.testclient import TestClient

from ipdpo.core.prompt_engine import PromptEngine
from ipdpo.core.task_detector import TaskDetector
from ipdpo.database.connection import Database
from ipdpo.llm.gemini_client import GeminiClient, GeminiRefinementResult
from ipdpo.models.schemas import FewShotExample, PromptTechnique, TaskType
from ipdpo.web.api import create_app


@pytest.fixture(autouse=True)
def isolated_enh_env(tmp_path, monkeypatch):
    test_db = tmp_path / "enh_test.db"
    test_active = tmp_path / ".enh_active"
    test_exports = tmp_path / "enh_exports"

    monkeypatch.setattr("ipdpo.config.DEFAULT_DB_PATH", test_db)
    monkeypatch.setattr("ipdpo.config.ACTIVE_PROJECT_FILE", test_active)
    monkeypatch.setattr("ipdpo.config.DEFAULT_EXPORT_DIR", test_exports)
    monkeypatch.setattr("ipdpo.database.connection.DEFAULT_DB_PATH", test_db)
    monkeypatch.setattr("ipdpo.core.project_manager.ACTIVE_PROJECT_FILE", test_active)

    db = Database(test_db)
    db.initialize_schema()


@pytest.fixture
def client():
    return TestClient(create_app())


def test_automatic_task_detection_keyword_rules():
    assert TaskDetector.detect_offline("Fix the JWT expiration bug").task_type == TaskType.DEBUGGING
    assert TaskDetector.detect_offline("Design tables for an e-commerce application").task_type == TaskType.DATABASE_DESIGN
    assert TaskDetector.detect_offline("Create a responsive login page").task_type == TaskType.CODE_GENERATION
    assert TaskDetector.detect_offline("Write unit tests for authentication").task_type == TaskType.TESTING
    assert TaskDetector.detect_offline("Create a login API.").task_type == TaskType.CODE_GENERATION


def test_task_detection_gemini_fallback_when_ambiguous():
    mock_gemini = MagicMock()
    mock_gemini.is_available.return_value = True
    mock_gemini.classify_task.return_value = (True, TaskType.SYSTEM_ARCHITECTURE, "Classified as architecture.")

    res = TaskDetector.detect(
        "Need help organizing modules",
        gemini_client=mock_gemini,
        use_gemini_fallback=True,
    )
    assert res.task_type == TaskType.SYSTEM_ARCHITECTURE
    assert res.method == "gemini"


def test_prompt_technique_recommendation_and_few_shot_rendering():
    rec = TaskDetector.recommend_techniques(
        TaskType.CODE_GENERATION,
        "Create a secure login API with JWT refresh tokens",
        has_examples=True,
    )
    assert PromptTechnique.ROLE_BASED in rec.recommended_techniques
    assert PromptTechnique.FEW_SHOT in rec.recommended_techniques
    assert PromptTechnique.TASK_DECOMPOSITION in rec.recommended_techniques
    assert PromptTechnique.ZERO_SHOT not in rec.recommended_techniques
    assert len(rec.explanation) > 10

    engine = PromptEngine()
    rendered = engine.render_prompt(
        task_type=TaskType.CODE_GENERATION,
        task_description="Create a login API.",
        context={"technology_stack": "Python 3.11, FastAPI"},
        techniques=[PromptTechnique.ROLE_BASED, PromptTechnique.FEW_SHOT, PromptTechnique.TASK_DECOMPOSITION],
        few_shot_examples=[FewShotExample(input="POST /login valid", output="200 OK {access_token}")],
    )
    assert "# System Role" in rendered
    assert "# Few-Shot Reference Examples" in rendered
    assert "POST /login valid" in rendered
    assert "200 OK {access_token}" in rendered
    assert "# Task Decomposition & Ordered Deliverables" in rendered


def test_structured_gemini_refinement_mocked():
    mock_sdk = MagicMock()
    payload = {
        "weaknesses_identified": ["Missing rate-limiting constraint"],
        "suggested_improvements": ["Add explicit HTTP 429 rate-limit requirement"],
        "refined_prompt": "# System Role\nStaff Engineer\n# Immediate Task Objective\nCreate a login API with rate limiting.",
        "explanation_of_changes": "Added explicit security constraints and output contract.",
        "improvements_made": ["Added rate limiting"],
    }
    mock_sdk.models.generate_content.return_value = SimpleNamespace(text=json.dumps(payload))

    client_llm = GeminiClient(api_key="fake-key", model_name="gemini-2.5-flash")
    client_llm._client = mock_sdk

    ok, result, msg, latency = client_llm.refine_prompt("Create a login API.", "code_generation")
    assert ok is True
    assert isinstance(result, GeminiRefinementResult)
    assert result.weaknesses_identified == ["Missing rate-limiting constraint"]
    assert result.explanation_of_changes.startswith("Added explicit")
    assert "rate limiting" in result.refined_prompt


def test_playground_execution_and_consent_guard(client, monkeypatch):
    # Requires explicit confirmation
    res_no_confirm = client.post(
        "/api/playground/execute",
        json={"prompt_content": "Hello", "confirm_send": False},
    )
    assert res_no_confirm.status_code == 400

    # Mock GeminiClient.execute_prompt
    def fake_execute(self, prompt_text, temperature=0.2):
        from ipdpo.llm.gemini_client import GeminiExecutionResult
        return GeminiExecutionResult(
            success=True,
            response_text="Mocked Gemini login API code",
            model_name="gemini-2.5-flash",
            execution_time_ms=120,
            prompt_tokens=40,
            completion_tokens=80,
            total_tokens=120,
        )

    monkeypatch.setattr(GeminiClient, "execute_prompt", fake_execute)
    res_ok = client.post(
        "/api/playground/execute",
        json={"prompt_content": "Create a login API.", "temperature": 0.2, "confirm_send": True},
    )
    assert res_ok.status_code == 200
    data = res_ok.json()
    assert data["success"] is True
    assert data["response_text"] == "Mocked Gemini login API code"
    assert data["total_tokens"] == 120


def test_before_after_comparison_and_offline_fallback(client, monkeypatch):
    seed = client.post("/api/demo/seed").json()
    proj_id = seed["project"]["project_id"]

    # Generate optimized prompt
    prev = client.post(
        "/api/prompts/preview",
        json={
            "project_id": proj_id,
            "task_type": "code_generation",
            "task_description": "Create a login API.",
            "techniques": ["role_based", "task_decomposition"],
        },
    ).json()

    # Mock execution for fair comparison
    def fake_execute(self, prompt_text, temperature=0.2):
        from ipdpo.llm.gemini_client import GeminiExecutionResult
        return GeminiExecutionResult(
            success=True,
            response_text=f"Response for len={len(prompt_text)}",
            model_name="gemini-2.5-flash",
            execution_time_ms=95,
            total_tokens=100,
        )

    monkeypatch.setattr(GeminiClient, "execute_prompt", fake_execute)

    cmp_res = client.post(
        "/api/prompts/compare",
        json={
            "project_id": proj_id,
            "task_type": "code_generation",
            "task_description": "Create a login API.",
            "original_prompt": "Create a login API.",
            "optimized_prompt": prev["prompt_content"],
            "execute_both": True,
            "confirm_send": True,
        },
    )
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.json()
    assert cmp_data["optimized_evaluation"]["overall_score"] > cmp_data["original_evaluation"]["overall_score"]
    assert cmp_data["dimension_deltas"]["overall"] > 0
    assert cmp_data["original_execution"]["success"] is True
    assert cmp_data["optimized_execution"]["success"] is True


def test_offline_fallback_without_api_key():
    offline_llm = GeminiClient(api_key="")
    ok, res, err, _ = offline_llm.refine_prompt("Create a login API.", "code_generation")
    assert ok is False
    assert res is None
    exec_off = offline_llm.execute_prompt("Create a login API.")
    assert exec_off.success is False
    assert "not configured" in exec_off.error
