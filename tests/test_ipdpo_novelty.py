"""Tests for the 6 CAT Novelty & Functionality Enhancements + Comparative Benchmark."""
import json
from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest
from fastapi.testclient import TestClient

from ipdpo.analytics.benchmark import BenchmarkRunner
from ipdpo.core.candidate_optimizer import CandidateOptimizer, FitnessWeights
from ipdpo.core.closed_loop import ClosedLoopOptimizer
from ipdpo.core.prompt_engine import PromptEngine
from ipdpo.core.prompt_tester import AcceptanceCriterion, PromptTestRunner
from ipdpo.core.requirement_validator import RequirementValidator
from ipdpo.core.task_detector import TaskDetector
from ipdpo.core.version_manager import VersionManager
from ipdpo.database.connection import Database
from ipdpo.database.repositories import (
    OptimizationLogRepository,
    ProjectRepository,
    PromptRepository,
    VersionRepository,
)
from ipdpo.llm.gemini_client import GeminiClient, GeminiExecutionResult, GeminiRefinementResult
from ipdpo.models.schemas import ProjectModel, PromptTechnique, TaskType
from ipdpo.rag.service import RAGService, is_secret_path
from ipdpo.web.api import create_app


@pytest.fixture(autouse=True)
def isolated_novelty_env(tmp_path, monkeypatch):
    test_db = tmp_path / "novelty_test.db"
    test_active = tmp_path / ".novelty_active"
    test_exports = tmp_path / "novelty_exports"

    monkeypatch.setattr("ipdpo.config.DEFAULT_DB_PATH", test_db)
    monkeypatch.setattr("ipdpo.config.ACTIVE_PROJECT_FILE", test_active)
    monkeypatch.setattr("ipdpo.config.DEFAULT_EXPORT_DIR", test_exports)
    monkeypatch.setattr("ipdpo.database.connection.DEFAULT_DB_PATH", test_db)
    monkeypatch.setattr("ipdpo.core.project_manager.ACTIVE_PROJECT_FILE", test_active)

    db = Database(test_db)
    db.initialize_schema()
    return {"db": db, "tmp_path": tmp_path}


@pytest.fixture
def client():
    return TestClient(create_app())


def test_feature1_requirement_compiler_and_validator():
    ctx = {
        "technology_stack": "Python 3.11, FastAPI, PostgreSQL",
        "constraints": "Do NOT store plaintext passwords. Do NOT return stack traces.",
        "functional_requirements": "1. User JWT login\n2. Rate limiting on failed logins",
    }
    spec = RequirementValidator.compile_specification(
        task_description="Create a login API.",
        context=ctx,
        task_type=TaskType.CODE_GENERATION,
    )
    assert spec.objective == "Create a login API."
    assert len(spec.prohibited_actions) >= 1

    # Violates mandatory constraints + unauthorized tech + missing output spec
    bad_prompt = "Build a MongoDB login endpoint and store plaintext passwords. TODO finish later."
    bad_report = RequirementValidator.validate_prompt(bad_prompt, spec)
    assert bad_report.is_eligible is False
    assert bad_report.failed_count >= 3
    assert any("Unauthorized technology" in i for i in bad_report.detected_issues)

    # Valid prompt
    good_prompt = (
        "# System Role\nStaff Engineer.\n"
        "# Immediate Task Objective\nCreate a login API.\n"
        "# Constraints\nDo NOT store plaintext passwords. Do NOT return stack traces. Use FastAPI and PostgreSQL.\n"
        "# Expected Output Format\nDeliver Python code."
    )
    good_report = RequirementValidator.validate_prompt(good_prompt, spec)
    assert good_report.is_eligible is True
    assert good_report.unknown_count >= 1  # Rate limiting not mentioned -> unknown
    assert good_report.needs_user_review is True


def test_feature2_adaptive_strategy_and_chaining():
    rec = TaskDetector.recommend_techniques(
        TaskType.CODE_GENERATION,
        "Create a secure login API with JWT",
        has_examples=False,
        has_context=True,
        output_complex=True,
    )
    assert PromptTechnique.ROLE_BASED in rec.recommended_techniques
    assert PromptTechnique.STRUCTURED in rec.recommended_techniques
    assert PromptTechnique.CONTEXT_AUGMENTED in rec.recommended_techniques
    assert PromptTechnique.PROMPT_CHAINING in rec.recommended_techniques
    assert PromptTechnique.CRITIQUE_REFINEMENT in rec.recommended_techniques

    engine = PromptEngine()
    rendered = engine.render_prompt(
        task_type=TaskType.CODE_GENERATION,
        task_description="Create a login API.",
        context={"technology_stack": "Python 3.11, FastAPI, JWT"},
        techniques=rec.recommended_techniques,
    )
    assert "# Two-Stage Prompt Chain Execution" in rendered
    assert "# Self-Critique & Verification Pass" in rendered


def test_feature3_multi_candidate_optimizer():
    ctx = {
        "technology_stack": "Python 3.11, FastAPI, PostgreSQL",
        "constraints": "Do NOT store plaintext passwords.",
        "database_design": "users(id, email, password_hash)",
    }
    opt = CandidateOptimizer()
    res = opt.optimize(
        task_type=TaskType.CODE_GENERATION,
        task_description="Create a login API.",
        full_context=ctx,
        optimized_context=ctx,
        weights=FitnessWeights(w_quality=0.35, w_requirement=0.30, w_context=0.20, w_efficiency=0.15),
    )
    assert len(res.candidates) == 3
    ids = [c.candidate_id for c in res.candidates]
    assert ids == ["concise_structured", "context_augmented", "detailed_decomposition"]
    assert all(0.0 <= c.scores.fitness_f <= 100.0 for c in res.candidates)
    assert res.selected_candidate_id in ids


def test_feature4_intelligent_context_optimization(isolated_novelty_env):
    db = isolated_novelty_env["db"]
    tmp_path = isolated_novelty_env["tmp_path"]

    # Create a secret file and a normal file
    secret_file = tmp_path / ".env.secret"
    secret_file.write_text("GEMINI_API_KEY=supersecret", encoding="utf-8")
    assert is_secret_path(secret_file) is True

    code_file = tmp_path / "auth_service.py"
    code_file.write_text("def verify_jwt(token: str) -> bool:\n    return True\n", encoding="utf-8")

    from ipdpo.rag.vector_store import VectorStore
    rag = RAGService(db=db, vector_store=VectorStore(persist_dir=tmp_path / "chroma"))
    assert rag.index_path("p1", secret_file) == 0
    assert rag.index_path("p1", code_file) >= 1

    stored_ctx = {
        "constraints": "Do NOT store plaintext passwords.",
        "technology_stack": "Python 3.11, FastAPI",
        "overview": "Long background overview " * 60,
    }
    res = rag.optimize_context("p1", "verify_jwt", stored_ctx, token_budget=120, use_rag=True)
    assert res["optimized_tokens"] <= 200
    assert any(item["reason"] == "token_budget_exceeded" for item in res["excluded_items"])
    assert "untrusted" in res["untrusted_data_notice"].lower()


def test_feature5_prompt_unit_testing():
    sample_response = (
        "# Login Endpoint\n"
        "Uses JWT token authentication.\n"
        "```python\n"
        "def login(email: str) -> dict:\n"
        "    return {'token': 'jwt'}\n"
        "```\n"
        "```json\n"
        "{\"status\": \"ok\", \"token_type\": \"bearer\"}\n"
        "```\n"
    )
    criteria = [
        AcceptanceCriterion(name="JWT", validator_type="required_terms", target=["jwt", "token"]),
        AcceptanceCriterion(name="No plaintext", validator_type="prohibited_terms", target=["plaintext password"]),
        AcceptanceCriterion(name="Regex def", validator_type="regex", target=r"def login\("),
        AcceptanceCriterion(name="Section", validator_type="required_sections", target=["Login Endpoint"]),
        AcceptanceCriterion(name="JSON Valid", validator_type="json_valid", target=""),
        AcceptanceCriterion(name="JSON Schema", validator_type="json_schema", target={"required": ["status", "token_type"]}),
        AcceptanceCriterion(name="Python AST", validator_type="python_syntax", target=""),
        AcceptanceCriterion(name="Semantic offline", validator_type="llm_semantic", target="Is it secure?"),
    ]
    res = PromptTestRunner.run_tests(sample_response, criteria, gemini_client=None)
    assert res.passed == 7
    assert res.failed == 0
    assert res.unverifiable == 1
    assert res.mandatory_passed is True
    assert res.satisfaction_rate == 100.0


def test_feature6_closed_loop_improvement_mocked(isolated_novelty_env):
    db = isolated_novelty_env["db"]
    proj_repo = ProjectRepository(db)
    proj = proj_repo.create(ProjectModel(name="LoopProj"))
    ver_mgr = VersionManager(
        PromptRepository(db), VersionRepository(db), OptimizationLogRepository(db)
    )

    mock_gemini = MagicMock(spec=GeminiClient)
    mock_gemini.model_name = "gemini-2.5-flash"
    # Iteration 1 fails JWT check; Iteration 2 passes all checks
    mock_gemini.execute_prompt.side_effect = [
        GeminiExecutionResult(success=True, response_text="Basic login without token", execution_time_ms=50, total_tokens=40),
        GeminiExecutionResult(success=True, response_text="Secure FastAPI JWT token login", execution_time_ms=60, total_tokens=55),
    ]
    mock_gemini.refine_prompt.return_value = (
        True,
        GeminiRefinementResult(
            weaknesses_identified=["Missing JWT requirement"],
            suggested_improvements=["Add JWT"],
            refined_prompt=(
                "# System Role\nStaff Engineer\n"
                "# Immediate Task Objective\nCreate a login API.\n"
                "# Constraints\nUse FastAPI and JWT.\n"
                "# Expected Output Format\nDeliver Python code."
            ),
            explanation_of_changes="Added JWT constraint.",
        ),
        "Refined",
        40,
    )

    loop = ClosedLoopOptimizer(mock_gemini, version_manager=ver_mgr)
    criteria = [
        AcceptanceCriterion(name="JWT check", validator_type="required_terms", target=["jwt", "token"], mandatory=True)
    ]
    initial = (
        "# System Role\nStaff Engineer\n"
        "# Immediate Task Objective\nCreate a login API.\n"
        "# Expected Output Format\nDeliver Python code."
    )
    res = loop.optimize(
        project_id=proj.project_id,
        title="Login API Loop",
        task_type=TaskType.CODE_GENERATION,
        task_description="Create a login API.",
        initial_prompt=initial,
        context={"technology_stack": "Python 3.11, FastAPI, JWT"},
        criteria=criteria,
        max_iterations=2,
        save_versions=True,
    )
    assert res.total_iterations == 2
    assert res.best_iteration == 2
    assert "All mandatory" in res.stop_reason
    assert len(ver_mgr.list_versions(res.prompt_id)) == 2


def test_benchmark_runner_and_api_endpoints(client):
    seed = client.post("/api/demo/seed").json()
    proj_id = seed["project"]["project_id"]

    # Optimize 3 candidates via API
    opt_res = client.post(
        "/api/prompts/optimize-candidates",
        json={
            "project_id": proj_id,
            "task_type": "code_generation",
            "task_description": "Create a login API.",
            "use_rag": False,
            "token_budget": 600,
        },
    )
    assert opt_res.status_code == 200
    assert len(opt_res.json()["optimization"]["candidates"]) == 3

    # Run offline benchmark on held-out split
    bm_res = client.post(
        "/api/benchmark/run",
        json={"project_id": proj_id, "split": "held_out", "execute_live": False},
    )
    assert bm_res.status_code == 200
    bm = bm_res.json()["benchmark"]
    assert bm["total_tasks"] == 4
    assert len(bm["summary"]) == 5
