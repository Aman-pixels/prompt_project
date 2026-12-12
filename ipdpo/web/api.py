"""FastAPI backend exposing IPDPO core services for the Web Dashboard UI."""
import difflib
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ipdpo import __version__, config
from ipdpo.analytics.reports import AnalyticsEngine
from ipdpo.core.context_manager import TASK_RELEVANCE_MATRIX, ContextManager
from ipdpo.core.export_manager import ExportManager
from ipdpo.core.project_manager import ProjectManager
from ipdpo.core.prompt_engine import PromptEngine
from ipdpo.core.quality_evaluator import QualityEvaluator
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
from ipdpo.models.schemas import ContextCategory, GenerationMethod, TaskType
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
        )
        evaluation = svc["evaluator"].evaluate(
            prompt_text=rendered,
            context=relevant_ctx,
            task_type=req.task_type,
            task_description=req.task_description,
            supplementary_input=req.supplementary_input,
        )

        return {
            "prompt_content": rendered,
            "evaluation": evaluation.model_dump(),
            "missing_categories": missing,
            "rag_hits": rag_hits,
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
        success, result, notes, latency = svc["gemini"].refine_prompt(
            draft_prompt=req.prompt_content,
            task_type=req.task_type.value,
        )
        if not success or not result:
            return {
                "success": False,
                "message": notes,
                "latency_ms": latency,
                "refined_prompt": req.prompt_content,
                "weaknesses_identified": [],
                "improvements_made": [],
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
            "improvements_made": result.improvements_made,
            "evaluation": new_eval.model_dump(),
        }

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
    def seed_demo_project():
        """Creates a rich, presentation-ready sample project if not already present."""
        svc = _get_services()
        demo_name = "FinTrack Payment Gateway"
        existing = svc["proj_mgr"].get_project_by_name(demo_name)
        if existing:
            svc["proj_mgr"].set_active_project(existing.project_id)
            proj = existing
        else:
            proj = svc["proj_mgr"].create_project(
                name=demo_name,
                description="High-reliability payment processing & ledger microservice for student/teacher demo.",
            )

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

        for cat, content in sample_contexts.items():
            svc["ctx_mgr"].set_context(proj.project_id, cat, content)

        return {"project": proj.model_dump(), "seeded_categories": len(sample_contexts)}

    return app


app = create_app()
