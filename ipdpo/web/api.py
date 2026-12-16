"""FastAPI backend exposing IPDPO core services for the Web Dashboard UI."""
import difflib
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ipdpo import __version__, config
from ipdpo.analytics.benchmark import BenchmarkRunner
from ipdpo.analytics.reports import AnalyticsEngine
from ipdpo.core.candidate_optimizer import CandidateOptimizer, FitnessWeights
from ipdpo.core.closed_loop import ClosedLoopOptimizer
from ipdpo.core.context_manager import TASK_RELEVANCE_MATRIX, ContextManager
from ipdpo.core.export_manager import ExportManager
from ipdpo.core.project_manager import ProjectManager
from ipdpo.core.prompt_engine import PromptEngine
from ipdpo.core.prompt_tester import AcceptanceCriterion, PromptTestRunner
from ipdpo.core.quality_evaluator import QualityEvaluator
from ipdpo.core.requirement_validator import RequirementValidator
from ipdpo.core.task_detector import TaskDetector
from ipdpo.core.task_manager import TaskManager
from ipdpo.core.version_manager import VersionManager
from ipdpo.database.connection import Database
from ipdpo.database.repositories import (
    ContextRepository,
    OptimizationLogRepository,
    ProjectRepository,
    PromptRepository,
    TaskRepository,
    VersionRepository,
)
from ipdpo.llm.gemini_client import GeminiClient
from ipdpo.models.schemas import (
    ContextCategory,
    FewShotExample,
    GenerationMethod,
    PromptTechnique,
    TaskType,
)
from ipdpo.rag.service import RAGService

STATIC_DIR = Path(__file__).resolve().parent / "static"


# --- Request Schemas ---

class CreateProjectRequest(BaseModel):
    name: str
    description: str = ""


class SetContextRequest(BaseModel):
    content: str


class PreviewPromptRequest(BaseModel):
    project_id: str
    task_type: TaskType
    task_description: str
    supplementary_input: str = ""
    use_rag: bool = False
    rag_limit: int = Field(default=3, ge=1, le=10)
    included_categories: Optional[List[str]] = None
    techniques: Optional[List[PromptTechnique]] = None
    few_shot_examples: Optional[List[FewShotExample]] = None


class DetectTaskRequest(BaseModel):
    task_description: str
    use_gemini_fallback: bool = False


class RecommendTechniquesRequest(BaseModel):
    task_type: TaskType
    task_description: str
    has_examples: bool = False
    has_context: bool = False
    output_complex: bool = False


class ValidatePromptRequest(BaseModel):
    project_id: str
    task_type: TaskType
    task_description: str
    prompt_content: str
    supplementary_input: str = ""


class OptimizeCandidatesRequest(BaseModel):
    project_id: str
    task_type: TaskType
    task_description: str
    supplementary_input: str = ""
    use_rag: bool = False
    rag_limit: int = Field(default=4, ge=1, le=10)
    token_budget: int = Field(default=900, ge=200, le=4000)
    included_categories: Optional[List[str]] = None
    few_shot_examples: Optional[List[FewShotExample]] = None
    weights: Optional[FitnessWeights] = None


class PromptTestRequest(BaseModel):
    response_text: str
    criteria: List[AcceptanceCriterion]
    use_llm_semantic: bool = False


class ClosedLoopRequest(BaseModel):
    project_id: str
    title: str
    task_type: TaskType
    task_description: str
    initial_prompt: str
    criteria: List[AcceptanceCriterion]
    supplementary_input: str = ""
    max_iterations: int = Field(default=2, ge=1, le=3)
    confirm_send: bool = False
    save_versions: bool = True


class BenchmarkRunRequest(BaseModel):
    project_id: str
    split: str = "all"
    execute_live: bool = False
    confirm_send: bool = False
    token_budget: int = Field(default=900, ge=200, le=4000)


class PlaygroundExecuteRequest(BaseModel):
    prompt_content: str
    temperature: float = Field(default=0.2, ge=0.0, le=1.0)
    confirm_send: bool = False


class ComparePromptsRequest(BaseModel):
    project_id: str
    task_type: TaskType
    task_description: str
    original_prompt: str
    optimized_prompt: str
    supplementary_input: str = ""
    execute_both: bool = False
    temperature: float = Field(default=0.2, ge=0.0, le=1.0)
    confirm_send: bool = False


class EvaluatePromptRequest(BaseModel):
    project_id: str
    task_type: TaskType
    task_description: str
    prompt_content: str
    supplementary_input: str = ""


class RefinePromptRequest(BaseModel):
    project_id: str
    task_type: TaskType
    task_description: str
    prompt_content: str
    supplementary_input: str = ""


class SavePromptRequest(BaseModel):
    project_id: str
    prompt_id: Optional[str] = None
    title: str
    task_type: TaskType
    prompt_content: str
    task_description: str = ""
    supplementary_input: str = ""
    generation_method: GenerationMethod = GenerationMethod.LOCAL_TEMPLATE
    model_name: Optional[str] = None
    refinement_notes: Optional[Dict[str, Any]] = None
    execution_time_ms: int = 0


class RagIndexRequest(BaseModel):
    project_id: str
    path: str


class RagQueryRequest(BaseModel):
    project_id: str
    query: str
    limit: int = Field(default=4, ge=1, le=15)


# --- Service Wiring ---

def _get_services():
    db = Database()
    db.initialize_schema()
    proj_repo = ProjectRepository(db)
    ctx_repo = ContextRepository(db)
    task_repo = TaskRepository(db)
    prompt_repo = PromptRepository(db)
    version_repo = VersionRepository(db)
    log_repo = OptimizationLogRepository(db)

    return {
        "db": db,
        "proj_mgr": ProjectManager(proj_repo, active_file=config.ACTIVE_PROJECT_FILE),
        "ctx_mgr": ContextManager(ctx_repo),
        "task_mgr": TaskManager(task_repo),
        "prompt_engine": PromptEngine(),
        "evaluator": QualityEvaluator(),
        "version_mgr": VersionManager(prompt_repo, version_repo, log_repo),
        "export_mgr": ExportManager(export_dir=config.DEFAULT_EXPORT_DIR),
        "gemini": GeminiClient(),
        "rag": RAGService(db),
        "analytics": AnalyticsEngine(db),
        "prompt_repo": prompt_repo,
    }


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="IPDPO Web Dashboard",
        description="Interactive Project Development Prompt Optimizer Web UI",
        version=__version__,
    )

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_dashboard():
        index_path = STATIC_DIR / "index.html"
        if not index_path.exists():
            raise HTTPException(status_code=404, detail="Dashboard frontend not found.")
        return FileResponse(str(index_path))

    @app.get("/api/health")
    def health_check():
        svc = _get_services()
        return {
            "status": "ok",
            "version": __version__,
            "gemini_available": svc["gemini"].is_available(),
            "gemini_model": svc["gemini"].model_name,
            "categories": [c.value for c in ContextCategory],
            "task_types": [t.value for t in TaskType],
        }

    # --- Projects ---

    @app.get("/api/projects")
    def list_projects(include_archived: bool = True):
        svc = _get_services()
        projects = svc["proj_mgr"].list_projects(include_archived=include_archived)
        active_id = svc["proj_mgr"].get_active_project_id()
        return {"projects": projects, "active_project_id": active_id}

    @app.post("/api/projects")
    def create_project(req: CreateProjectRequest):
        svc = _get_services()
        try:
            proj = svc["proj_mgr"].create_project(req.name, req.description)
            return {"project": proj.model_dump(), "active_project_id": proj.project_id}
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.post("/api/projects/{project_id}/select")
    def select_project(project_id: str):
        svc = _get_services()
        try:
            svc["proj_mgr"].set_active_project(project_id)
            return {"active_project_id": project_id}
        except ValueError as e:
            raise HTTPException(status_code=404, detail=str(e))

    @app.post("/api/projects/{project_id}/archive")
    def archive_project(project_id: str):
        svc = _get_services()
        proj = svc["proj_mgr"].archive_project(project_id)
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found.")
        return {"project": proj.model_dump()}

    @app.delete("/api/projects/{project_id}")
    def delete_project(project_id: str):
        svc = _get_services()
        deleted = svc["proj_mgr"].delete_project(project_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Project not found.")
        return {"deleted": True}

    # --- Context ---

    @app.get("/api/projects/{project_id}/context")
    def get_project_context(project_id: str):
        svc = _get_services()
        if not svc["proj_mgr"].get_project(project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        stored = svc["ctx_mgr"].get_all_context(project_id)
        categories = [
            {
                "category": cat.value,
                "content": stored.get(cat.value, ""),
                "is_set": bool(stored.get(cat.value)),
            }
            for cat in ContextCategory
        ]
        populated = sum(1 for item in categories if item["is_set"])
        return {
            "project_id": project_id,
            "categories": categories,
            "populated_count": populated,
            "total_count": len(categories),
        }

    @app.put("/api/projects/{project_id}/context/{category}")
    def set_project_context(project_id: str, category: ContextCategory, req: SetContextRequest):
        svc = _get_services()
        if not svc["proj_mgr"].get_project(project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        try:
            ctx = svc["ctx_mgr"].set_context(project_id, category, req.content)
            return {"context": ctx.model_dump()}
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.delete("/api/projects/{project_id}/context/{category}")
    def delete_project_context(project_id: str, category: ContextCategory):
        svc = _get_services()
        cleared = svc["ctx_mgr"].delete_context(project_id, category)
        return {"cleared": cleared}

    @app.get("/api/projects/{project_id}/context/relevant/{task_type}")
    def get_relevant_context(project_id: str, task_type: TaskType):
        svc = _get_services()
        if not svc["proj_mgr"].get_project(project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        relevant = svc["ctx_mgr"].get_relevant_context(project_id, task_type)
        missing = svc["ctx_mgr"].get_missing_categories(project_id, task_type)
        return {
            "task_type": task_type.value,
            "expected_categories": [c.value for c in TASK_RELEVANCE_MATRIX.get(task_type, [])],
            "relevant_context": relevant,
            "missing_categories": missing,
        }

    # --- Task Detection & Technique Recommendation ---

    @app.post("/api/tasks/detect")
    def detect_task(req: DetectTaskRequest):
        svc = _get_services()
        detection = TaskDetector.detect(
            req.task_description,
            gemini_client=svc["gemini"],
            use_gemini_fallback=req.use_gemini_fallback,
        )
        recommendation = TaskDetector.recommend_techniques(
            detection.task_type,
            req.task_description,
            has_examples=False,
        )
        return {
            "detection": detection.model_dump(),
            "recommendation": recommendation.model_dump(),
        }

    @app.post("/api/tasks/recommend-techniques")
    def recommend_techniques(req: RecommendTechniquesRequest):
        rec = TaskDetector.recommend_techniques(
            req.task_type,
            req.task_description,
            has_examples=req.has_examples,
            has_context=req.has_context,
            output_complex=req.output_complex,
        )
        return {"recommendation": rec.model_dump()}

    @app.post("/api/prompts/validate")
    def validate_prompt(req: ValidatePromptRequest):
        svc = _get_services()
        if not svc["proj_mgr"].get_project(req.project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        relevant_ctx = svc["ctx_mgr"].get_relevant_context(req.project_id, req.task_type)
        spec = RequirementValidator.compile_specification(
            task_description=req.task_description,
            context=relevant_ctx,
            task_type=req.task_type,
            supplementary_input=req.supplementary_input,
        )
        report = RequirementValidator.validate_prompt(req.prompt_content, spec)
        return {"validation": report.model_dump()}

    @app.post("/api/prompts/optimize-candidates")
    def optimize_candidates(req: OptimizeCandidatesRequest):
        svc = _get_services()
        if not svc["proj_mgr"].get_project(req.project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        if not req.task_description.strip():
            raise HTTPException(status_code=400, detail="Task description cannot be empty.")

        relevant_ctx = svc["ctx_mgr"].get_relevant_context(req.project_id, req.task_type)
        if req.included_categories is not None:
            allowed = set(req.included_categories)
            relevant_ctx = {k: v for k, v in relevant_ctx.items() if k in allowed}

        ctx_opt = svc["rag"].optimize_context(
            project_id=req.project_id,
            query=req.task_description,
            stored_context=relevant_ctx,
            token_budget=req.token_budget,
            use_rag=req.use_rag,
            rag_limit=req.rag_limit,
        )

        optimizer = CandidateOptimizer(svc["prompt_engine"], svc["evaluator"])
        result = optimizer.optimize(
            task_type=req.task_type,
            task_description=req.task_description,
            full_context=relevant_ctx,
            optimized_context=ctx_opt["optimized_context"],
            supplementary_input=req.supplementary_input,
            few_shot_examples=req.few_shot_examples,
            weights=req.weights,
            token_budget=req.token_budget,
        )

        return {
            "optimization": result.model_dump(),
            "context_optimization": {
                k: v for k, v in ctx_opt.items() if k != "optimized_context"
            },
        }

    # --- Prompt Workbench ---

    @app.post("/api/prompts/preview")
    def preview_prompt(req: PreviewPromptRequest):
        svc = _get_services()
        if not svc["proj_mgr"].get_project(req.project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        if not req.task_description.strip():
            raise HTTPException(status_code=400, detail="Task description cannot be empty.")

        relevant_ctx = svc["ctx_mgr"].get_relevant_context(req.project_id, req.task_type)
        if req.included_categories is not None:
            allowed = set(req.included_categories)
            relevant_ctx = {k: v for k, v in relevant_ctx.items() if k in allowed}
        missing = svc["ctx_mgr"].get_missing_categories(req.project_id, req.task_type)

        rag_hits: List[Dict[str, Any]] = []
        if req.use_rag:
            rag_hits = svc["rag"].hybrid_search(
                req.project_id, req.task_description, limit=req.rag_limit
            )
            if rag_hits:
                relevant_ctx["rag_snippets"] = [
                    f"[{Path(h['source_file']).name} ({h['engine']})]:\n{h['content']}"
                    for h in rag_hits
                ]

        rendered = svc["prompt_engine"].render_prompt(
            task_type=req.task_type,
            task_description=req.task_description,
            context=relevant_ctx,
            supplementary_input=req.supplementary_input,
            techniques=req.techniques,
            few_shot_examples=req.few_shot_examples,
        )
        evaluation = svc["evaluator"].evaluate(
            prompt_text=rendered,
            context=relevant_ctx,
            task_type=req.task_type,
            task_description=req.task_description,
            supplementary_input=req.supplementary_input,
        )
        recommendation = TaskDetector.recommend_techniques(
            req.task_type,
            req.task_description,
            has_examples=bool(req.few_shot_examples),
        )

        return {
            "prompt_content": rendered,
            "evaluation": evaluation.model_dump(),
            "missing_categories": missing,
            "rag_hits": rag_hits,
            "recommendation": recommendation.model_dump(),
        }

    @app.post("/api/prompts/evaluate")
    def evaluate_prompt(req: EvaluatePromptRequest):
        svc = _get_services()
        relevant_ctx = svc["ctx_mgr"].get_relevant_context(req.project_id, req.task_type)
        evaluation = svc["evaluator"].evaluate(
            prompt_text=req.prompt_content,
            context=relevant_ctx,
            task_type=req.task_type,
            task_description=req.task_description,
            supplementary_input=req.supplementary_input,
        )
        return {"evaluation": evaluation.model_dump()}

    @app.post("/api/prompts/refine")
    def refine_prompt(req: RefinePromptRequest):
        svc = _get_services()
        relevant_ctx = svc["ctx_mgr"].get_relevant_context(req.project_id, req.task_type)
        original_eval = svc["evaluator"].evaluate(
            prompt_text=req.prompt_content,
            context=relevant_ctx,
            task_type=req.task_type,
            task_description=req.task_description,
            supplementary_input=req.supplementary_input,
        )
        evaluator_findings = list(original_eval.weaknesses) + list(original_eval.recommendations)

        success, result, notes, latency = svc["gemini"].refine_prompt(
            draft_prompt=req.prompt_content,
            task_type=req.task_type.value,
            evaluator_findings=evaluator_findings,
        )
        if not success or not result:
            return {
                "success": False,
                "message": notes,
                "latency_ms": latency,
                "refined_prompt": req.prompt_content,
                "weaknesses_identified": original_eval.weaknesses,
                "suggested_improvements": original_eval.recommendations,
                "explanation_of_changes": "",
                "improvements_made": [],
                "original_evaluation": original_eval.model_dump(),
                "evaluation": None,
            }

        new_eval = svc["evaluator"].evaluate(
            prompt_text=result.refined_prompt,
            context=relevant_ctx,
            task_type=req.task_type,
            task_description=req.task_description,
            supplementary_input=req.supplementary_input,
        )
        return {
            "success": True,
            "message": notes,
            "latency_ms": latency,
            "model_name": svc["gemini"].model_name,
            "refined_prompt": result.refined_prompt,
            "weaknesses_identified": result.weaknesses_identified,
            "suggested_improvements": result.suggested_improvements,
            "explanation_of_changes": result.explanation_of_changes,
            "improvements_made": result.improvements_made,
            "original_evaluation": original_eval.model_dump(),
            "evaluation": new_eval.model_dump(),
        }

    # --- Prompt Playground & Before/After Comparison ---

    @app.post("/api/playground/execute")
    def playground_execute(req: PlaygroundExecuteRequest):
        if not req.confirm_send:
            raise HTTPException(
                status_code=400,
                detail="Explicit user confirmation is required before transmitting prompt context to Gemini.",
            )
        if not req.prompt_content.strip():
            raise HTTPException(status_code=400, detail="Prompt content cannot be empty.")

        svc = _get_services()
        exec_result = svc["gemini"].execute_prompt(
            prompt_text=req.prompt_content,
            temperature=req.temperature,
        )
        return exec_result.model_dump()

    @app.post("/api/prompts/compare")
    def compare_prompts(req: ComparePromptsRequest):
        svc = _get_services()
        if not svc["proj_mgr"].get_project(req.project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        if not req.original_prompt.strip() or not req.optimized_prompt.strip():
            raise HTTPException(status_code=400, detail="Both original and optimized prompts are required.")

        relevant_ctx = svc["ctx_mgr"].get_relevant_context(req.project_id, req.task_type)
        orig_eval = svc["evaluator"].evaluate(
            prompt_text=req.original_prompt,
            context=relevant_ctx,
            task_type=req.task_type,
            task_description=req.task_description,
            supplementary_input=req.supplementary_input,
        )
        opt_eval = svc["evaluator"].evaluate(
            prompt_text=req.optimized_prompt,
            context=relevant_ctx,
            task_type=req.task_type,
            task_description=req.task_description,
            supplementary_input=req.supplementary_input,
        )

        dimension_deltas = {
            "clarity": round(opt_eval.clarity.score - orig_eval.clarity.score, 1),
            "context_completeness": round(opt_eval.context_completeness.score - orig_eval.context_completeness.score, 1),
            "task_specificity": round(opt_eval.task_specificity.score - orig_eval.task_specificity.score, 1),
            "constraint_definition": round(opt_eval.constraint_definition.score - orig_eval.constraint_definition.score, 1),
            "output_specification": round(opt_eval.output_specification.score - orig_eval.output_specification.score, 1),
            "overall": round(opt_eval.overall_score - orig_eval.overall_score, 1),
        }

        summary_improvements = [
            f"{k.replace('_', ' ').title()}: +{v} pts"
            for k, v in dimension_deltas.items()
            if k != "overall" and v > 0
        ]

        orig_exec = None
        opt_exec = None
        if req.execute_both:
            if not req.confirm_send:
                raise HTTPException(
                    status_code=400,
                    detail="Explicit user confirmation is required before transmitting prompts to Gemini.",
                )
            orig_exec = svc["gemini"].execute_prompt(req.original_prompt, temperature=req.temperature).model_dump()
            opt_exec = svc["gemini"].execute_prompt(req.optimized_prompt, temperature=req.temperature).model_dump()

        return {
            "original_prompt": req.original_prompt,
            "optimized_prompt": req.optimized_prompt,
            "original_evaluation": orig_eval.model_dump(),
            "optimized_evaluation": opt_eval.model_dump(),
            "dimension_deltas": dimension_deltas,
            "summary_improvements": summary_improvements,
            "original_execution": orig_exec,
            "optimized_execution": opt_exec,
        }

    @app.post("/api/playground/test")
    def run_prompt_unit_tests(req: PromptTestRequest):
        svc = _get_services()
        gem = svc["gemini"] if req.use_llm_semantic else None
        res = PromptTestRunner.run_tests(req.response_text, req.criteria, gemini_client=gem)
        return {"test_result": res.model_dump()}

    @app.post("/api/prompts/closed-loop")
    def run_closed_loop(req: ClosedLoopRequest):
        if not req.confirm_send:
            raise HTTPException(
                status_code=400,
                detail="Explicit authorization is required before sending local project context to Gemini.",
            )
        svc = _get_services()
        if not svc["proj_mgr"].get_project(req.project_id):
            raise HTTPException(status_code=404, detail="Project not found.")

        relevant_ctx = svc["ctx_mgr"].get_relevant_context(req.project_id, req.task_type)
        loop_opt = ClosedLoopOptimizer(
            gemini_client=svc["gemini"],
            evaluator=svc["evaluator"],
            version_manager=svc["version_mgr"],
        )
        result = loop_opt.optimize(
            project_id=req.project_id,
            title=req.title,
            task_type=req.task_type,
            task_description=req.task_description,
            initial_prompt=req.initial_prompt,
            context=relevant_ctx,
            criteria=req.criteria,
            supplementary_input=req.supplementary_input,
            max_iterations=req.max_iterations,
            save_versions=req.save_versions,
        )
        return {"closed_loop": result.model_dump()}

    @app.post("/api/benchmark/run")
    def run_benchmark(req: BenchmarkRunRequest):
        if req.execute_live and not req.confirm_send:
            raise HTTPException(
                status_code=400,
                detail="Explicit authorization is required before running live Gemini benchmark calls.",
            )
        svc = _get_services()
        if not svc["proj_mgr"].get_project(req.project_id):
            raise HTTPException(status_code=404, detail="Project not found.")

        full_ctx = svc["ctx_mgr"].get_all_context(req.project_id)
        runner = BenchmarkRunner(
            evaluator=svc["evaluator"],
            candidate_optimizer=CandidateOptimizer(svc["prompt_engine"], svc["evaluator"]),
            gemini_client=svc["gemini"],
            rag_service=svc["rag"],
        )
        report = runner.run(
            project_id=req.project_id,
            full_context=full_ctx,
            split_filter=req.split,
            execute_live=req.execute_live,
            token_budget=req.token_budget,
        )
        return {"benchmark": report}

    @app.post("/api/prompts/save")
    def save_prompt(req: SavePromptRequest):
        svc = _get_services()
        if not svc["proj_mgr"].get_project(req.project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        if not req.title.strip():
            raise HTTPException(status_code=400, detail="Prompt title cannot be empty.")

        relevant_ctx = svc["ctx_mgr"].get_relevant_context(req.project_id, req.task_type)
        evaluation = svc["evaluator"].evaluate(
            prompt_text=req.prompt_content,
            context=relevant_ctx,
            task_type=req.task_type,
            task_description=req.task_description or req.title,
            supplementary_input=req.supplementary_input,
        )

        if req.prompt_id:
            version = svc["version_mgr"].add_version(
                prompt_id=req.prompt_id,
                prompt_content=req.prompt_content,
                evaluation=evaluation,
                generation_method=req.generation_method,
                raw_input_task=req.task_description,
                model_name=req.model_name,
                refinement_notes=req.refinement_notes,
                execution_time_ms=req.execution_time_ms,
            )
        else:
            version = svc["version_mgr"].save_new_prompt(
                project_id=req.project_id,
                title=req.title,
                task_type=req.task_type,
                prompt_content=req.prompt_content,
                evaluation=evaluation,
                generation_method=req.generation_method,
                raw_input_task=req.task_description,
                model_name=req.model_name,
                refinement_notes=req.refinement_notes,
                execution_time_ms=req.execution_time_ms,
            )

        return {"version": version.model_dump(), "evaluation": evaluation.model_dump()}

    # --- History, Diff & Export ---

    @app.get("/api/projects/{project_id}/prompts")
    def list_project_prompts(project_id: str):
        svc = _get_services()
        prompts = svc["prompt_repo"].list_by_project(project_id)
        return {"prompts": prompts}

    @app.get("/api/prompts/{prompt_id}/versions")
    def list_prompt_versions(prompt_id: str):
        svc = _get_services()
        prompt = svc["prompt_repo"].get_by_id(prompt_id)
        if not prompt:
            raise HTTPException(status_code=404, detail="Prompt not found.")
        versions = svc["version_mgr"].list_versions(prompt_id)
        return {
            "prompt": prompt.model_dump(),
            "versions": [v.model_dump() for v in versions],
        }

    @app.get("/api/prompts/{prompt_id}/diff")
    def diff_prompt_versions(
        prompt_id: str,
        v1: int = Query(1, ge=1),
        v2: int = Query(2, ge=1),
    ):
        svc = _get_services()
        ver1 = svc["version_mgr"].get_version(prompt_id, v1)
        ver2 = svc["version_mgr"].get_version(prompt_id, v2)
        if not ver1 or not ver2:
            raise HTTPException(status_code=404, detail="Requested versions not found.")

        diff_lines = list(
            difflib.unified_diff(
                ver1.prompt_content.splitlines(keepends=True),
                ver2.prompt_content.splitlines(keepends=True),
                fromfile=f"v{v1} ({ver1.generation_method.value})",
                tofile=f"v{v2} ({ver2.generation_method.value})",
            )
        )
        return {
            "v1": ver1.model_dump(),
            "v2": ver2.model_dump(),
            "unified_diff": "".join(diff_lines),
        }

    @app.get("/api/prompts/{prompt_id}/export")
    def export_prompt(
        prompt_id: str,
        format: str = Query("md"),
        version: Optional[int] = Query(None),
    ):
        svc = _get_services()
        prompt = svc["prompt_repo"].get_by_id(prompt_id)
        if not prompt:
            raise HTTPException(status_code=404, detail="Prompt not found.")
        ver_num = version if version is not None else prompt.current_version
        ver_obj = svc["version_mgr"].get_version(prompt_id, ver_num)
        if not ver_obj:
            raise HTTPException(status_code=404, detail="Version not found.")

        context_data = svc["ctx_mgr"].get_all_context(prompt.project_id)
        try:
            path = svc["export_mgr"].export(
                prompt, ver_obj, format_type=format, context_data=context_data
            )
            content = path.read_text(encoding="utf-8")
            return PlainTextResponse(
                content=content,
                headers={"Content-Disposition": f'attachment; filename="{path.name}"'},
            )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    # --- RAG ---

    @app.post("/api/rag/index")
    def rag_index(req: RagIndexRequest):
        svc = _get_services()
        if not svc["proj_mgr"].get_project(req.project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        try:
            count = svc["rag"].index_path(req.project_id, Path(req.path))
            return {"indexed_chunks": count, "path": req.path}
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))

    @app.post("/api/rag/query")
    def rag_query(req: RagQueryRequest):
        svc = _get_services()
        hits = svc["rag"].hybrid_search(req.project_id, req.query, limit=req.limit)
        return {"hits": hits}

    @app.delete("/api/rag/{project_id}")
    def rag_clear(project_id: str):
        svc = _get_services()
        svc["rag"].clear_project_index(project_id)
        return {"cleared": True}

    # --- Analytics ---

    @app.get("/api/analytics/summary/{project_id}")
    def analytics_summary(project_id: str):
        svc = _get_services()
        return svc["analytics"].get_summary_metrics(project_id)

    @app.get("/api/analytics/global")
    def analytics_global():
        svc = _get_services()
        return svc["analytics"].get_global_metrics()

    # --- Demo Seeder (for Teacher Presentation) ---

    @app.post("/api/demo/seed")
    def seed_demo_project(preset: str = Query("ecommerce")):
        """Creates a rich, presentation-ready sample project (e-commerce default for academic demo)."""
        svc = _get_services()
        if preset == "fintrack":
            demo_name = "FinTrack Payment Gateway"
            demo_desc = "High-reliability payment processing & ledger microservice."
            sample_contexts = {
                ContextCategory.OVERVIEW: "FinTrack is a modular payment gateway handling card authorizations, idempotent refunds, and double-entry ledger reconciliation.",
                ContextCategory.OBJECTIVES: "Achieve 99.95% checkout uptime, strict idempotency on retries, and sub-120ms p95 API latency.",
                ContextCategory.FUNCTIONAL_REQUIREMENTS: "1. Authorize & capture payments.\n2. Idempotency-Key header enforcement.\n3. Webhook signature verification.",
                ContextCategory.NON_FUNCTIONAL_REQUIREMENTS: "PCI-DSS compliant logging (no raw PAN/CVV), zero-downtime migrations, 100% unit test coverage on ledger math.",
                ContextCategory.TECHNOLOGY_STACK: "Python 3.11, FastAPI, Pydantic v2, PostgreSQL 16, Redis 7, pytest.",
                ContextCategory.SYSTEM_ARCHITECTURE: "Layered Clean Architecture: API Routers -> PaymentService -> LedgerRepository -> External Gateway Adapter.",
                ContextCategory.DATABASE_DESIGN: "Tables: transactions(id, idempotency_key UNIQUE, amount_cents, status), ledger_entries(id, tx_id FK, account_id, delta_cents).",
                ContextCategory.DEVELOPMENT_PROGRESS: "Core authorization flow completed; currently debugging intermittent Redis lock timeouts on concurrent refunds.",
                ContextCategory.CONSTRAINTS: "Do NOT store raw credit card numbers. Do NOT use floating-point types for currency (use integer cents only).",
                ContextCategory.DESIGN_DECISIONS: "ADR-01: Use PostgreSQL SERIALIZABLE isolation for ledger balance updates. ADR-02: Use Pydantic strict mode for webhook payloads.",
            }
        else:
            demo_name = "ShopSphere E-Commerce Platform"
            demo_desc = "Sample e-commerce web application for context-aware prompt engineering demonstration."
            sample_contexts = {
                ContextCategory.OVERVIEW: "ShopSphere is a B2C e-commerce platform supporting user accounts, product catalog browsing, cart checkout, and order tracking.",
                ContextCategory.OBJECTIVES: "Deliver secure authentication, sub-150ms API responses, and modular REST endpoints.",
                ContextCategory.FUNCTIONAL_REQUIREMENTS: "1. User registration & JWT login API.\n2. Role-based access control (customer, admin).\n3. Product search & cart checkout.",
                ContextCategory.NON_FUNCTIONAL_REQUIREMENTS: "Bcrypt password hashing (cost >= 12), rate-limited login attempts, OWASP-compliant error messages, >= 85% pytest coverage.",
                ContextCategory.TECHNOLOGY_STACK: "Python 3.11, FastAPI, Pydantic v2, SQLAlchemy / SQLite, PyJWT, Passlib (bcrypt), pytest.",
                ContextCategory.SYSTEM_ARCHITECTURE: "Layered REST API: routers/auth_router.py -> services/auth_service.py -> repositories/user_repo.py.",
                ContextCategory.DATABASE_DESIGN: "Tables: users(user_id PK, email UNIQUE, password_hash, role, is_active, created_at), sessions(session_id PK, user_id FK, refresh_token_hash, expires_at).",
                ContextCategory.DEVELOPMENT_PROGRESS: "Database schema and user registration completed; login API and JWT refresh flow are next.",
                ContextCategory.CONSTRAINTS: "Do NOT store plaintext passwords. Do NOT return stack traces or password_hash in API responses. Use HTTPBearer JWT tokens.",
                ContextCategory.DESIGN_DECISIONS: "ADR-01: Short-lived access tokens (15m) + hashed refresh tokens. ADR-02: Return generic 'Invalid credentials' on failed login to prevent email enumeration.",
            }

        existing = svc["proj_mgr"].get_project_by_name(demo_name)
        if existing:
            svc["proj_mgr"].set_active_project(existing.project_id)
            proj = existing
        else:
            proj = svc["proj_mgr"].create_project(
                name=demo_name,
                description=demo_desc,
            )

        for cat, content in sample_contexts.items():
            svc["ctx_mgr"].set_context(proj.project_id, cat, content)

        return {"project": proj.model_dump(), "seeded_categories": len(sample_contexts)}

    return app


app = create_app()
