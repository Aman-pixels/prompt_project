"""Closed-Loop Prompt Improvement Pipeline (Feature 6)."""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from ipdpo.core.prompt_tester import AcceptanceCriterion, PromptTestRunner, TestSuiteResult
from ipdpo.core.quality_evaluator import QualityEvaluator
from ipdpo.core.requirement_validator import RequirementValidator
from ipdpo.core.version_manager import VersionManager
from ipdpo.llm.gemini_client import GeminiClient, GeminiExecutionResult
from ipdpo.models.schemas import GenerationMethod, QualityEvaluationResult, TaskType


class ClosedLoopIteration(BaseModel):
    iteration: int
    prompt_content: str
    quality_evaluation: QualityEvaluationResult
    execution: GeminiExecutionResult
    test_result: TestSuiteResult
    refinement_feedback: List[str] = Field(default_factory=list)
    version_number: Optional[int] = None


class ClosedLoopResult(BaseModel):
    prompt_id: Optional[str] = None
    best_iteration: int
    best_prompt_content: str
    stop_reason: str
    total_iterations: int
    total_api_calls: int
    iterations: List[ClosedLoopIteration]
    process_note: str = (
        "Iterative prompt refinement using acceptance-criteria feedback and deterministic validation "
        "(not model training or reinforcement learning)."
    )


class ClosedLoopOptimizer:
    """
    Executes the closed-loop pipeline:
    Generate/Start -> Execute -> Evaluate -> Identify failures -> Refine -> Re-execute -> Compare.
    """

    def __init__(
        self,
        gemini_client: GeminiClient,
        evaluator: Optional[QualityEvaluator] = None,
        version_manager: Optional[VersionManager] = None,
    ):
        self.gemini = gemini_client
        self.evaluator = evaluator or QualityEvaluator()
        self.version_manager = version_manager

    def optimize(
        self,
        project_id: str,
        title: str,
        task_type: TaskType,
        task_description: str,
        initial_prompt: str,
        context: Dict[str, Optional[str]],
        criteria: List[AcceptanceCriterion],
        supplementary_input: str = "",
        max_iterations: int = 2,
        token_budget: int = 12000,
        save_versions: bool = True,
    ) -> ClosedLoopResult:
        spec = RequirementValidator.compile_specification(
            task_description=task_description,
            context=context,
            task_type=task_type,
            supplementary_input=supplementary_input,
        )

        iterations: List[ClosedLoopIteration] = []
        current_prompt = initial_prompt
        total_api_calls = 0
        total_tokens_used = 0
        prompt_id: Optional[str] = None
        stop_reason = "Maximum iterations reached."

        best_idx = 0
        best_pass_rate = -1.0
        best_q_score = -1.0

        for it_num in range(1, max_iterations + 2):
            q_eval = self.evaluator.evaluate(
                prompt_text=current_prompt,
                context=context,
                task_type=task_type,
                task_description=task_description,
                supplementary_input=supplementary_input,
            )

            exec_res = self.gemini.execute_prompt(current_prompt, temperature=0.2)
            if exec_res.success or exec_res.error:
                total_api_calls += 1
            if exec_res.total_tokens:
                total_tokens_used += exec_res.total_tokens

            test_res = PromptTestRunner.run_tests(
                exec_res.response_text if exec_res.success else "",
                criteria,
                gemini_client=None,  # Keep loop tests deterministic & fast
            )

            saved_ver_num: Optional[int] = None
            if save_versions and self.version_manager is not None:
                method = GenerationMethod.LOCAL_TEMPLATE if it_num == 1 else GenerationMethod.GEMINI_REFINED
                if prompt_id is None:
                    ver = self.version_manager.save_new_prompt(
                        project_id=project_id,
                        title=title,
                        task_type=task_type,
                        prompt_content=current_prompt,
                        evaluation=q_eval,
                        generation_method=method,
                        raw_input_task=task_description,
                        model_name=self.gemini.model_name if it_num > 1 else None,
                        execution_time_ms=exec_res.execution_time_ms,
                    )
                    prompt_id = ver.prompt_id
                    saved_ver_num = ver.version_number
                else:
                    ver = self.version_manager.add_version(
                        prompt_id=prompt_id,
                        prompt_content=current_prompt,
                        evaluation=q_eval,
                        generation_method=method,
                        raw_input_task=task_description,
                        model_name=self.gemini.model_name,
                        execution_time_ms=exec_res.execution_time_ms,
                    )
                    saved_ver_num = ver.version_number

            failed_feedback = [
                f"{r.name}: {r.evidence}" for r in test_res.results if r.status == "fail"
            ]

            iterations.append(
                ClosedLoopIteration(
                    iteration=it_num,
                    prompt_content=current_prompt,
                    quality_evaluation=q_eval,
                    execution=exec_res,
                    test_result=test_res,
                    refinement_feedback=failed_feedback,
                    version_number=saved_ver_num,
                )
            )

            improved = (
                test_res.satisfaction_rate > best_pass_rate
                or (test_res.satisfaction_rate == best_pass_rate and q_eval.overall_score > best_q_score)
            )
            if improved:
                best_idx = len(iterations) - 1
                best_pass_rate = test_res.satisfaction_rate
                best_q_score = q_eval.overall_score

            # Stopping conditions
            if not exec_res.success:
                stop_reason = f"Stopped due to Gemini execution error: {exec_res.error}"
                break
            if test_res.mandatory_passed and test_res.failed == 0:
                stop_reason = "All mandatory and optional acceptance criteria passed."
                break
            if it_num > 1 and not improved:
                stop_reason = "No measurable improvement over previous best iteration."
                break
            if it_num > max_iterations:
                stop_reason = f"Reached maximum automatic refinement iterations ({max_iterations})."
                break
            if total_tokens_used >= token_budget:
                stop_reason = f"Token budget ({token_budget}) exhausted."
                break

            # Refine using failed acceptance criteria as explicit feedback
            findings = failed_feedback + list(q_eval.weaknesses)
            ok, refined_obj, err_msg, _ = self.gemini.refine_prompt(
                draft_prompt=current_prompt,
                task_type=task_type.value,
                evaluator_findings=findings,
            )
            total_api_calls += 1
            if not ok or not refined_obj:
                stop_reason = f"Refinement stopped: {err_msg}"
                break

            # Preserve original requirements: reject if mandatory constraint violated
            val_report = RequirementValidator.validate_prompt(refined_obj.refined_prompt, spec)
            if not val_report.is_eligible:
                stop_reason = (
                    "Refined candidate violated mandatory specification requirements; "
                    f"retained best validated prompt. Issues: {'; '.join(val_report.detected_issues)}"
                )
                break

            current_prompt = refined_obj.refined_prompt

        best_iter = iterations[best_idx]
        return ClosedLoopResult(
            prompt_id=prompt_id,
            best_iteration=best_iter.iteration,
            best_prompt_content=best_iter.prompt_content,
            stop_reason=stop_reason,
            total_iterations=len(iterations),
            total_api_calls=total_api_calls,
            iterations=iterations,
        )
