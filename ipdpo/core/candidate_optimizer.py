"""Multi-Candidate Prompt Optimization Engine (Feature 3)."""
from typing import Dict, List, Optional
from pydantic import BaseModel, Field
from ipdpo.core.prompt_engine import PromptEngine
from ipdpo.core.quality_evaluator import QualityEvaluator
from ipdpo.core.requirement_validator import (
    PromptSpecification,
    RequirementValidator,
    ValidationReport,
)
from ipdpo.models.schemas import (
    FewShotExample,
    PromptTechnique,
    QualityEvaluationResult,
    TaskType,
)
from ipdpo.rag.service import estimate_tokens


class FitnessWeights(BaseModel):
    w_quality: float = Field(default=0.35, ge=0.0, le=1.0)
    w_requirement: float = Field(default=0.30, ge=0.0, le=1.0)
    w_context: float = Field(default=0.20, ge=0.0, le=1.0)
    w_efficiency: float = Field(default=0.15, ge=0.0, le=1.0)


class CandidateScoreBreakdown(BaseModel):
    quality_q: float = Field(ge=0.0, le=100.0)
    requirement_r: float = Field(ge=0.0, le=100.0)
    context_c: float = Field(ge=0.0, le=100.0)
    efficiency_e: float = Field(ge=0.0, le=100.0)
    fitness_f: float = Field(ge=0.0, le=100.0)


class PromptCandidate(BaseModel):
    candidate_id: str
    label: str
    techniques: List[PromptTechnique]
    prompt_content: str
    estimated_tokens: int
    scores: CandidateScoreBreakdown
    evaluation: QualityEvaluationResult
    validation: ValidationReport
    is_eligible: bool
    needs_user_review: bool
    selection_reason: str = ""


class MultiCandidateResult(BaseModel):
    selected_candidate_id: str
    selection_explanation: str
    disclaimer: str = (
        "Fitness F = 0.35Q + 0.30R + 0.20C + 0.15E is a structural heuristic; "
        "a higher structural score does not guarantee the best external LLM response."
    )
    weights: FitnessWeights
    specification: PromptSpecification
    candidates: List[PromptCandidate]


class CandidateOptimizer:
    """Generates, validates, scores, and ranks 3 prompt candidates."""

    def __init__(
        self,
        prompt_engine: Optional[PromptEngine] = None,
        evaluator: Optional[QualityEvaluator] = None,
    ):
        self.prompt_engine = prompt_engine or PromptEngine()
        self.evaluator = evaluator or QualityEvaluator()

    @staticmethod
    def _score_context_relevance(prompt_text: str, context: Dict[str, Optional[str]]) -> float:
        populated = [v for k, v in context.items() if v and k != "rag_snippets" and isinstance(v, str)]
        if not populated:
            return 100.0
        prompt_lower = prompt_text.lower()
        hits = 0
        for val in populated:
            snippet = val.strip()[:40].lower()
            if snippet and snippet in prompt_lower:
                hits += 1
        return round((hits / len(populated)) * 100.0, 1)

    @staticmethod
    def _score_token_efficiency(tokens: int, target_budget: int = 800) -> float:
        if tokens < 60:
            return round((tokens / 60.0) * 60.0, 1)
        if tokens <= target_budget:
            return 100.0
        overage_ratio = (tokens - target_budget) / max(1, target_budget)
        return round(max(20.0, 100.0 - overage_ratio * 50.0), 1)

    def optimize(
        self,
        task_type: TaskType,
        task_description: str,
        full_context: Dict[str, Optional[str]],
        optimized_context: Dict[str, Optional[str]],
        supplementary_input: str = "",
        few_shot_examples: Optional[List[FewShotExample]] = None,
        weights: Optional[FitnessWeights] = None,
        token_budget: int = 800,
    ) -> MultiCandidateResult:
        w = weights or FitnessWeights()
        spec = RequirementValidator.compile_specification(
            task_description=task_description,
            context=full_context,
            task_type=task_type,
            supplementary_input=supplementary_input,
        )

        # Compact context for Candidate 1 (Concise Structured)
        concise_ctx = {
            k: v for k, v in optimized_context.items()
            if k in {"constraints", "technology_stack", "database_design"}
        }

        candidate_configs = [
            (
                "concise_structured",
                "1. Concise Structured",
                [PromptTechnique.ROLE_BASED, PromptTechnique.ZERO_SHOT, PromptTechnique.STRUCTURED],
                concise_ctx,
            ),
            (
                "context_augmented",
                "2. Context-Augmented",
                [PromptTechnique.ROLE_BASED, PromptTechnique.CONTEXT_AUGMENTED, PromptTechnique.STRUCTURED],
                optimized_context,
            ),
            (
                "detailed_decomposition",
                "3. Detailed Task-Decomposition",
                (
                    [
                        PromptTechnique.ROLE_BASED,
                        PromptTechnique.TASK_DECOMPOSITION,
                        PromptTechnique.PROMPT_CHAINING,
                        PromptTechnique.CRITIQUE_REFINEMENT,
                    ]
                    + ([PromptTechnique.FEW_SHOT] if few_shot_examples else [])
                ),
                optimized_context,
            ),
        ]

        candidates: List[PromptCandidate] = []
        for cid, label, techs, ctx_slice in candidate_configs:
            rendered = self.prompt_engine.render_prompt(
                task_type=task_type,
                task_description=task_description,
                context=ctx_slice,
                supplementary_input=supplementary_input,
                techniques=techs,
                few_shot_examples=few_shot_examples,
            )
            evaluation = self.evaluator.evaluate(
                prompt_text=rendered,
                context=ctx_slice,
                task_type=task_type,
                task_description=task_description,
                supplementary_input=supplementary_input,
            )
            validation = RequirementValidator.validate_prompt(rendered, spec)
            tokens = estimate_tokens(rendered)

            q = evaluation.overall_score
            r = validation.preservation_score
            c = self._score_context_relevance(rendered, full_context)
            e = self._score_token_efficiency(tokens, target_budget=token_budget)

            fitness = round(
                w.w_quality * q + w.w_requirement * r + w.w_context * c + w.w_efficiency * e,
                1,
            )

            reason = (
                "Eligible candidate passing all mandatory requirement checks."
                if validation.is_eligible
                else f"Rejected: {'; '.join(validation.detected_issues)}"
            )

            candidates.append(
                PromptCandidate(
                    candidate_id=cid,
                    label=label,
                    techniques=techs,
                    prompt_content=rendered,
                    estimated_tokens=tokens,
                    scores=CandidateScoreBreakdown(
                        quality_q=q,
                        requirement_r=r,
                        context_c=c,
                        efficiency_e=e,
                        fitness_f=fitness,
                    ),
                    evaluation=evaluation,
                    validation=validation,
                    is_eligible=validation.is_eligible,
                    needs_user_review=validation.needs_user_review,
                    selection_reason=reason,
                )
            )

        eligible = [cand for cand in candidates if cand.is_eligible]
        pool = eligible if eligible else candidates
        best = max(pool, key=lambda x: x.scores.fitness_f)

        if eligible:
            explanation = (
                f"Selected '{best.label}' (F={best.scores.fitness_f}/100: "
                f"Q={best.scores.quality_q}, R={best.scores.requirement_r}, "
                f"C={best.scores.context_c}, E={best.scores.efficiency_e})."
            )
        else:
            explanation = (
                f"All candidates failed one or more mandatory checks; flagged '{best.label}' "
                f"(F={best.scores.fitness_f}) for manual user review."
            )

        return MultiCandidateResult(
            selected_candidate_id=best.candidate_id,
            selection_explanation=explanation,
            weights=w,
            specification=spec,
            candidates=candidates,
        )
