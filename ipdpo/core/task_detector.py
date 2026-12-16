"""Automatic software development task classification and prompt technique recommendation."""
import re
from typing import Dict, List, Optional, Tuple
from ipdpo.models.schemas import (
    PromptTechnique,
    TaskDetectionResult,
    TaskType,
    TechniqueRecommendation,
)

# Weighted keyword rules: (phrase_or_word, weight)
TASK_KEYWORD_RULES: Dict[TaskType, List[Tuple[str, float]]] = {
    TaskType.DEBUGGING: [
        ("traceback", 3.5), ("stack trace", 3.5), ("root cause", 3.5),
        ("bug", 3.0), ("fix", 2.5), ("debug", 3.0), ("error", 2.5),
        ("exception", 3.0), ("crash", 3.0), ("failing", 2.5), ("failed", 2.0),
        ("deadlock", 3.0), ("timeout", 2.5), ("memory leak", 3.5), ("broken", 2.5),
        ("not working", 3.0), ("doesn't work", 3.0), ("not aligned", 2.5),
        ("issue", 1.5), ("500", 2.0), ("404", 2.0), ("expiration bug", 3.5),
    ],
    TaskType.DATABASE_DESIGN: [
        ("database design", 4.0), ("data model", 3.5), ("er diagram", 3.5),
        ("foreign key", 3.5), ("schema", 3.0), ("table", 2.5), ("tables", 2.5),
        ("sql", 2.5), ("database", 2.5), ("sqlite", 2.0), ("postgres", 2.0),
        ("postgresql", 2.0), ("mysql", 2.0), ("index", 2.0), ("migration", 2.5),
        ("normalization", 3.0), ("entity", 2.0), ("erd", 3.0),
    ],
    TaskType.TESTING: [
        ("unit test", 4.0), ("unit tests", 4.0), ("integration test", 4.0),
        ("integration tests", 4.0), ("test suite", 3.5), ("test case", 3.5),
        ("pytest", 3.5), ("mock", 2.5), ("fixture", 2.5), ("coverage", 2.5),
        ("assert", 2.0), ("tdd", 3.0), ("test", 2.0), ("testing", 2.5),
        ("edge cases", 2.0), ("boundary", 1.5),
    ],
    TaskType.SYSTEM_ARCHITECTURE: [
        ("system architecture", 4.0), ("architecture", 3.5), ("microservice", 3.0),
        ("microservices", 3.0), ("system design", 3.5), ("data flow", 3.0),
        ("mermaid", 2.5), ("scalability", 2.5), ("load balancer", 3.0),
        ("component boundary", 3.5), ("adr", 2.5), ("distributed", 2.0),
        ("design pattern", 2.5),
    ],
    TaskType.REQUIREMENTS_ANALYSIS: [
        ("requirements analysis", 4.0), ("requirement", 3.0), ("requirements", 3.0),
        ("user story", 3.5), ("user stories", 3.5), ("acceptance criteria", 3.5),
        ("gherkin", 3.5), ("srs", 3.5), ("stakeholder", 3.0), ("specification", 2.5),
        ("functional requirement", 4.0), ("non-functional", 3.5),
    ],
    TaskType.DOCUMENTATION: [
        ("documentation", 4.0), ("readme", 3.5), ("api docs", 3.5),
        ("docstring", 3.0), ("docstrings", 3.0), ("onboarding guide", 3.5),
        ("user manual", 3.5), ("runbook", 3.0), ("tutorial", 2.5),
        ("document", 2.0), ("guide", 1.5),
    ],
    TaskType.CODE_REVIEW: [
        ("code review", 4.0), ("security audit", 3.5), ("review", 2.5),
        ("audit", 3.0), ("refactor", 2.5), ("vulnerability", 3.0),
        ("code quality", 3.0), ("inspect", 2.0), ("solid principles", 2.5),
    ],
    TaskType.CODE_GENERATION: [
        ("create", 1.5), ("build", 1.5), ("implement", 2.0), ("develop", 1.5),
        ("generate", 1.5), ("write", 1.0), ("add", 1.0), ("endpoint", 2.5),
        ("api", 2.0), ("login", 2.0), ("page", 2.0), ("responsive", 2.0),
        ("ui", 2.0), ("dashboard", 2.0), ("component", 2.0), ("function", 2.0),
        ("class", 1.5), ("module", 1.5), ("feature", 1.5),
    ],
}


class TaskDetector:
    """Classifies natural-language developer tasks into the 8 IPDPO TaskTypes."""

    @staticmethod
    def detect_offline(text: str) -> TaskDetectionResult:
        """
        Lightweight deterministic keyword classifier for offline operation.
        """
        clean = (text or "").strip().lower()
        if not clean:
            return TaskDetectionResult(
                task_type=TaskType.CODE_GENERATION,
                confidence=0.25,
                method="keyword",
                reason="Empty input defaulted to Code Generation.",
                matched_keywords=[],
            )

        scores: Dict[TaskType, float] = {t: 0.0 for t in TaskType}
        matched: Dict[TaskType, List[str]] = {t: [] for t in TaskType}

        for task_type, rules in TASK_KEYWORD_RULES.items():
            for phrase, weight in rules:
                pattern = rf"\b{re.escape(phrase)}\b"
                if re.search(pattern, clean):
                    scores[task_type] += weight
                    matched[task_type].append(phrase)

        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        best_type, best_score = ranked[0]
        second_score = ranked[1][1] if len(ranked) > 1 else 0.0

        if best_score == 0.0:
            return TaskDetectionResult(
                task_type=TaskType.CODE_GENERATION,
                confidence=0.35,
                method="keyword",
                reason="No strong stage keywords matched; defaulted to Code Generation.",
                matched_keywords=[],
            )

        margin = best_score - second_score
        # Normalize confidence cleanly between 0.45 and 0.98
        raw_conf = 0.50 + min(0.30, best_score * 0.05) + min(0.18, margin * 0.06)
        confidence = round(min(0.98, max(0.45, raw_conf)), 2)

        kws = matched[best_type][:5]
        return TaskDetectionResult(
            task_type=best_type,
            confidence=confidence,
            method="keyword",
            reason=f"Matched {best_type.value} indicators: {', '.join(kws)}.",
            matched_keywords=kws,
        )

    @classmethod
    def detect(
        cls,
        text: str,
        gemini_client=None,
        use_gemini_fallback: bool = False,
    ) -> TaskDetectionResult:
        """
        Runs offline keyword classification first; optionally consults Gemini
        when the request is ambiguous (confidence < 0.60).
        """
        local_res = cls.detect_offline(text)
        if (
            local_res.confidence < 0.60
            and use_gemini_fallback
            and gemini_client is not None
            and gemini_client.is_available()
        ):
            ok, gem_type, reason = gemini_client.classify_task(text)
            if ok and gem_type is not None:
                return TaskDetectionResult(
                    task_type=gem_type,
                    confidence=0.85,
                    method="gemini",
                    reason=reason or "Classified semantically via Gemini.",
                    matched_keywords=local_res.matched_keywords,
                )
        return local_res

    @staticmethod
    def recommend_techniques(
        task_type: TaskType,
        task_description: str,
        has_examples: bool = False,
        has_context: bool = False,
        output_complex: bool = False,
    ) -> TechniqueRecommendation:
        """
        Adaptive technique selection algorithm across all 8 supported techniques
        based on task type, complexity, examples, project context, and output requirements.
        """
        techniques: List[PromptTechnique] = [
            PromptTechnique.ROLE_BASED,
            PromptTechnique.STRUCTURED,
        ]
        reasons: List[str] = [
            "Role-Based assigns an expert persona for the stage; Structured Prompting enforces clear Markdown deliverables."
        ]

        if has_examples:
            techniques.append(PromptTechnique.FEW_SHOT)
            reasons.append("Few-Shot anchors formatting using your input/output examples.")
        else:
            techniques.append(PromptTechnique.ZERO_SHOT)
            reasons.append("Zero-Shot keeps instructions direct without requiring manual examples.")

        if has_context:
            techniques.append(PromptTechnique.CONTEXT_AUGMENTED)
            reasons.append("Context-Augmented grounds the solution in your stored project stack and constraints.")

        words = len((task_description or "").split())
        complex_markers = (
            "and", "with", "api", "auth", "authentication", "login",
            "schema", "system", "pipeline", "flow", "architecture", "security"
        )
        is_complex = (
            words >= 10
            or output_complex
            or any(m in (task_description or "").lower() for m in complex_markers)
            or task_type in {
                TaskType.REQUIREMENTS_ANALYSIS,
                TaskType.SYSTEM_ARCHITECTURE,
                TaskType.DATABASE_DESIGN,
                TaskType.CODE_GENERATION,
                TaskType.TESTING,
            }
        )
        if is_complex:
            techniques.append(PromptTechnique.TASK_DECOMPOSITION)
            reasons.append("Task Decomposition breaks the multi-part objective into ordered steps.")

        if task_type in {TaskType.SYSTEM_ARCHITECTURE, TaskType.CODE_GENERATION, TaskType.DATABASE_DESIGN}:
            techniques.append(PromptTechnique.PROMPT_CHAINING)
            reasons.append("Two-Stage Prompt Chaining separates interface/plan verification from final generation.")

        if task_type in {TaskType.DEBUGGING, TaskType.CODE_REVIEW, TaskType.CODE_GENERATION}:
            techniques.append(PromptTechnique.CRITIQUE_REFINEMENT)
            reasons.append("Critique-Based Refinement adds a verification pass for constraints and edge cases.")

        return TechniqueRecommendation(
            recommended_techniques=techniques,
            explanation=" ".join(reasons),
        )
