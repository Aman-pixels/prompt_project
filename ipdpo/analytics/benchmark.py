"""Comparative Evaluation Benchmark Suite for CAT (IPDPO)."""
import time
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from ipdpo.core.candidate_optimizer import CandidateOptimizer
from ipdpo.core.prompt_engine import PromptEngine
from ipdpo.core.prompt_tester import AcceptanceCriterion, PromptTestRunner
from ipdpo.core.quality_evaluator import QualityEvaluator
from ipdpo.core.requirement_validator import RequirementValidator
from ipdpo.llm.gemini_client import GeminiClient
from ipdpo.models.schemas import TaskType
from ipdpo.rag.service import RAGService, estimate_tokens


class BenchmarkTask(BaseModel):
    task_id: str
    split: str  # "tuning" or "held_out"
    task_type: TaskType
    description: str
    criteria: List[AcceptanceCriterion]


DEFAULT_BENCHMARK_TASKS: List[BenchmarkTask] = [
    BenchmarkTask(
        task_id="T01", split="tuning", task_type=TaskType.CODE_GENERATION,
        description="Create a login API.",
        criteria=[
            AcceptanceCriterion(name="JWT usage", validator_type="required_terms", target=["jwt", "token"]),
            AcceptanceCriterion(name="No plaintext", validator_type="prohibited_terms", target=["plaintext password"]),
        ],
    ),
    BenchmarkTask(
        task_id="T02", split="tuning", task_type=TaskType.DATABASE_DESIGN,
        description="Design tables for an e-commerce application.",
        criteria=[
            AcceptanceCriterion(name="SQL DDL", validator_type="required_terms", target=["CREATE TABLE", "PRIMARY KEY"]),
        ],
    ),
    BenchmarkTask(
        task_id="T03", split="tuning", task_type=TaskType.DEBUGGING,
        description="Fix the JWT expiration bug when refresh tokens are rotated.",
        criteria=[
            AcceptanceCriterion(name="Root cause", validator_type="required_sections", target=["Root-Cause"]),
        ],
    ),
    BenchmarkTask(
        task_id="T04", split="tuning", task_type=TaskType.TESTING,
        description="Write unit tests for authentication and invalid password handling.",
        criteria=[
            AcceptanceCriterion(name="Python test syntax", validator_type="python_syntax", target=""),
        ],
    ),
    BenchmarkTask(
        task_id="T05", split="tuning", task_type=TaskType.SYSTEM_ARCHITECTURE,
        description="Design the authentication and order checkout microservice boundaries.",
        criteria=[
            AcceptanceCriterion(name="Architecture sections", validator_type="required_terms", target=["FastAPI", "API"]),
        ],
    ),
    BenchmarkTask(
        task_id="T06", split="tuning", task_type=TaskType.REQUIREMENTS_ANALYSIS,
        description="Specify functional and security requirements for password reset.",
        criteria=[
            AcceptanceCriterion(name="Requirements", validator_type="required_terms", target=["FR", "acceptance"]),
        ],
    ),
    BenchmarkTask(
        task_id="T07", split="tuning", task_type=TaskType.DOCUMENTATION,
        description="Write API documentation for the /auth/login endpoint.",
        criteria=[
            AcceptanceCriterion(name="Endpoint docs", validator_type="required_terms", target=["/auth/login", "200"]),
        ],
    ),
    BenchmarkTask(
        task_id="T08", split="tuning", task_type=TaskType.CODE_REVIEW,
        description="Review the login handler for SQL injection and secret exposure.",
        criteria=[
            AcceptanceCriterion(name="Severity tags", validator_type="required_terms", target=["CRITICAL", "WARNING"]),
        ],
    ),
    # Held-out evaluation split (separate from weight tuning)
    BenchmarkTask(
        task_id="H01", split="held_out", task_type=TaskType.CODE_GENERATION,
        description="Implement rate-limited checkout confirmation endpoint with idempotency.",
        criteria=[
            AcceptanceCriterion(name="Idempotency", validator_type="required_terms", target=["idempotency", "FastAPI"]),
        ],
    ),
    BenchmarkTask(
        task_id="H02", split="held_out", task_type=TaskType.DATABASE_DESIGN,
        description="Design audit_logs and user_sessions tables with foreign key indexes.",
        criteria=[
            AcceptanceCriterion(name="Foreign key", validator_type="required_terms", target=["FOREIGN KEY", "INDEX"]),
        ],
    ),
    BenchmarkTask(
        task_id="H03", split="held_out", task_type=TaskType.DEBUGGING,
        description="Diagnose intermittent 401 errors on concurrent token refresh requests.",
        criteria=[
            AcceptanceCriterion(name="Diagnostic fix", validator_type="required_terms", target=["refresh", "token"]),
        ],
    ),
    BenchmarkTask(
        task_id="H04", split="held_out", task_type=TaskType.TESTING,
        description="Create pytest integration tests for role-based admin route protection.",
        criteria=[
            AcceptanceCriterion(name="Pytest assertions", validator_type="required_terms", target=["pytest", "assert"]),
        ],
    ),
]


class BenchmarkRunner:
    """Runs comparative evaluation across prompting strategies without fabricating results."""

    def __init__(
        self,
        evaluator: Optional[QualityEvaluator] = None,
        candidate_optimizer: Optional[CandidateOptimizer] = None,
        gemini_client: Optional[GeminiClient] = None,
        rag_service: Optional[RAGService] = None,
    ):
        self.evaluator = evaluator or QualityEvaluator()
        self.optimizer = candidate_optimizer or CandidateOptimizer(PromptEngine(), self.evaluator)
        self.gemini = gemini_client or GeminiClient()
        self.rag = rag_service

    def run(
        self,
        project_id: str,
        full_context: Dict[str, Optional[str]],
        split_filter: str = "all",
        execute_live: bool = False,
        token_budget: int = 900,
    ) -> Dict[str, Any]:
        tasks = [
            t for t in DEFAULT_BENCHMARK_TASKS
            if split_filter == "all" or t.split == split_filter
        ]

        strategies = [
            "direct_raw",
            "context_matched_baseline",
            "direct_gemini_rewrite",
            "cat_without_rag",
            "full_cat_optimization",
        ]

        records: List[Dict[str, Any]] = []
        raw_ctx_blob = "\n".join(f"{k}: {v}" for k, v in full_context.items() if v)

        for task in tasks:
            spec = RequirementValidator.compile_specification(
                task_description=task.description,
                context=full_context,
                task_type=task.task_type,
            )

            for strat in strategies:
                t0 = time.time()
                api_calls = 0
                iterations = 1
                prompt_text = task.description

                if strat == "direct_raw":
                    prompt_text = task.description

                elif strat == "context_matched_baseline":
                    prompt_text = f"{task.description}\n\nProject Context:\n{raw_ctx_blob}".strip()

                elif strat == "direct_gemini_rewrite":
                    if execute_live and self.gemini.is_available():
                        ok, res, _, _ = self.gemini.refine_prompt(task.description, task.task_type.value)
                        api_calls += 1
                        prompt_text = res.refined_prompt if (ok and res) else task.description
                    else:
                        prompt_text = task.description

                elif strat == "cat_without_rag":
                    opt_ctx = (
                        self.rag.optimize_context(project_id, task.description, full_context, token_budget=token_budget, use_rag=False)["optimized_context"]
                        if self.rag else full_context
                    )
                    res = self.optimizer.optimize(
                        task_type=task.task_type,
                        task_description=task.description,
                        full_context=full_context,
                        optimized_context=opt_ctx,
                        token_budget=token_budget,
                    )
                    best = next(c for c in res.candidates if c.candidate_id == res.selected_candidate_id)
                    prompt_text = best.prompt_content

                elif strat == "full_cat_optimization":
                    opt_ctx = (
                        self.rag.optimize_context(project_id, task.description, full_context, token_budget=token_budget, use_rag=True)["optimized_context"]
                        if self.rag else full_context
                    )
                    res = self.optimizer.optimize(
                        task_type=task.task_type,
                        task_description=task.description,
                        full_context=full_context,
                        optimized_context=opt_ctx,
                        token_budget=token_budget,
                    )
                    best = next(c for c in res.candidates if c.candidate_id == res.selected_candidate_id)
                    prompt_text = best.prompt_content

                val = RequirementValidator.validate_prompt(prompt_text, spec)
                q_eval = self.evaluator.evaluate(prompt_text, full_context, task.task_type, task.description)

                in_tok = estimate_tokens(prompt_text)
                out_tok: Optional[int] = None
                acc_rate: Optional[float] = None

                if execute_live and self.gemini.is_available():
                    exec_res = self.gemini.execute_prompt(prompt_text, temperature=0.2)
                    api_calls += 1
                    if exec_res.prompt_tokens is not None:
                        in_tok = exec_res.prompt_tokens
                    if exec_res.completion_tokens is not None:
                        out_tok = exec_res.completion_tokens
                    if exec_res.success:
                        t_res = PromptTestRunner.run_tests(exec_res.response_text, task.criteria)
                        acc_rate = t_res.satisfaction_rate

                latency_ms = int((time.time() - t0) * 1000)
                records.append({
                    "task_id": task.task_id,
                    "split": task.split,
                    "task_type": task.task_type.value,
                    "strategy": strat,
                    "requirement_preservation": val.preservation_score,
                    "output_format_compliance": q_eval.output_specification.score,
                    "structural_quality": q_eval.overall_score,
                    "acceptance_satisfaction": acc_rate,
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "api_calls": api_calls,
                    "latency_ms": latency_ms,
                    "iterations": iterations,
                })

        # Aggregate per strategy
        summary: List[Dict[str, Any]] = []
        for strat in strategies:
            rows = [r for r in records if r["strategy"] == strat]
            n = max(1, len(rows))
            acc_vals = [r["acceptance_satisfaction"] for r in rows if r["acceptance_satisfaction"] is not None]
            out_tok_vals = [r["output_tokens"] for r in rows if r["output_tokens"] is not None]
            summary.append({
                "strategy": strat,
                "tasks_evaluated": len(rows),
                "avg_requirement_preservation": round(sum(r["requirement_preservation"] for r in rows) / n, 1),
                "avg_output_format_compliance": round(sum(r["output_format_compliance"] for r in rows) / n, 1),
                "avg_structural_quality": round(sum(r["structural_quality"] for r in rows) / n, 1),
                "avg_acceptance_satisfaction": round(sum(acc_vals) / len(acc_vals), 1) if acc_vals else None,
                "avg_input_tokens": round(sum(r["input_tokens"] for r in rows) / n, 1),
                "avg_output_tokens": round(sum(out_tok_vals) / len(out_tok_vals), 1) if out_tok_vals else None,
                "total_api_calls": sum(r["api_calls"] for r in rows),
                "avg_latency_ms": round(sum(r["latency_ms"] for r in rows) / n, 1),
                "avg_iterations": round(sum(r["iterations"] for r in rows) / n, 1),
            })

        return {
            "split_filter": split_filter,
            "execute_live": execute_live,
            "gemini_available": self.gemini.is_available(),
            "total_tasks": len(tasks),
            "summary": summary,
            "records": records,
        }
