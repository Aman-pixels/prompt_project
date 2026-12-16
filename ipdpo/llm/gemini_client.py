"""Gemini API client adapter using official google-genai SDK."""
import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field
from ipdpo.config import GEMINI_API_KEY, GEMINI_MODEL
from ipdpo.models.schemas import TaskType

logger = logging.getLogger(__name__)


class GeminiRefinementResult(BaseModel):
    weaknesses_identified: List[str] = Field(
        default_factory=list,
        description="Ambiguities, missing requirements/constraints, unclear outputs, or redundancies detected.",
    )
    suggested_improvements: List[str] = Field(
        default_factory=list,
        description="Concrete improvements recommended before/during refinement.",
    )
    refined_prompt: str = Field(
        description="The polished, highly-structured prompt preserving original objective and project context."
    )
    explanation_of_changes: str = Field(
        default="",
        description="Concise summary explaining what was changed and why.",
    )
    improvements_made: List[str] = Field(
        default_factory=list,
        description="Backward-compatible list of explicit enhancements applied.",
    )


class GeminiTaskClassification(BaseModel):
    task_type: TaskType
    reason: str = Field(description="Brief explanation for selecting this development stage.")


class GeminiExecutionResult(BaseModel):
    success: bool
    response_text: str = ""
    model_name: str = ""
    execution_time_ms: int = 0
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    error: Optional[str] = None


class GeminiClient:
    """
    Adapter encapsulating Google Gemini API interactions.
    Provides graceful fallbacks when offline or unconfigured.
    """

    def __init__(self, api_key: Optional[str] = None, model_name: Optional[str] = None):
        self.api_key = api_key if api_key is not None else GEMINI_API_KEY
        self.model_name = model_name if model_name else GEMINI_MODEL
        self._client = None

        if self.api_key:
            try:
                from google import genai
                self._client = genai.Client(api_key=self.api_key)
            except Exception as e:
                logger.warning(f"Could not initialize Google GenAI Client: {e}")
                self._client = None

    def is_available(self) -> bool:
        """Returns True only if an API key is present and SDK initialized."""
        return self._client is not None

    def refine_prompt(
        self,
        draft_prompt: str,
        task_type: str,
        context_summary: str = "",
        evaluator_findings: Optional[List[str]] = None,
    ) -> Tuple[bool, Optional[GeminiRefinementResult], str, int]:
        """
        Analyzes and refines a prompt using Gemini with structured JSON validation.
        Returns: (success, result, error_or_notes, latency_ms)
        """
        if not self.is_available():
            return (
                False,
                None,
                "Gemini API key is not configured or client failed to initialize. Set GEMINI_API_KEY in .env.",
                0,
            )

        system_instruction = (
            "You are a senior prompt engineering specialist for software development. "
            "First, analyze the draft prompt for: (1) ambiguous instructions, (2) missing requirements, "
            "(3) missing constraints, (4) unclear expected output, (5) redundant instructions, and "
            "(6) insufficient project context. "
            "Then refine the prompt to fix those weaknesses while STRICTLY preserving the original user objective, "
            "explicit requirements, and approved project context. Do NOT invent fake project facts. "
            "Return structured JSON conforming to the schema."
        )

        findings_block = ""
        if evaluator_findings:
            findings_block = "LOCAL EVALUATOR FINDINGS:\n- " + "\n- ".join(evaluator_findings) + "\n\n"

        user_content = (
            f"TASK CATEGORY: {task_type}\n\n"
            f"{findings_block}"
            f"DRAFT PROMPT TO ANALYZE & REFINE:\n\"\"\"\n{draft_prompt}\n\"\"\"\n\n"
            f"Analyze weaknesses, suggest improvements, produce the refined prompt, and explain changes."
        )

        start_time = time.time()
        try:
            response = self._client.models.generate_content(
                model=self.model_name,
                contents=user_content,
                config={
                    "system_instruction": system_instruction,
                    "response_mime_type": "application/json",
                    "response_schema": GeminiRefinementResult,
                    "temperature": 0.2,
                },
            )
            latency_ms = int((time.time() - start_time) * 1000)

            data = json.loads(response.text)
            parsed = GeminiRefinementResult(**data)
            if not parsed.improvements_made and parsed.suggested_improvements:
                parsed.improvements_made = list(parsed.suggested_improvements)
            return True, parsed, "Successfully analyzed and refined by Gemini", latency_ms

        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            err_msg = str(e)
            logger.error(f"Gemini refinement failed: {err_msg}")
            return False, None, f"Gemini API Error: {err_msg}", latency_ms

    def classify_task(self, task_description: str) -> Tuple[bool, Optional[TaskType], str]:
        """Optional semantic classification fallback for ambiguous task descriptions."""
        if not self.is_available():
            return False, None, "Gemini unavailable for task classification."

        try:
            response = self._client.models.generate_content(
                model=self.model_name,
                contents=(
                    f"Classify this software development request into one of the 8 TaskTypes:\n"
                    f"\"{task_description}\""
                ),
                config={
                    "response_mime_type": "application/json",
                    "response_schema": GeminiTaskClassification,
                    "temperature": 0.0,
                },
            )
            data = json.loads(response.text)
            parsed = GeminiTaskClassification(**data)
            return True, parsed.task_type, parsed.reason
        except Exception as e:
            logger.warning(f"Gemini task classification failed: {e}")
            return False, None, str(e)

    def execute_prompt(
        self,
        prompt_text: str,
        temperature: float = 0.2,
    ) -> GeminiExecutionResult:
        """
        Executes a prompt in the Playground or Comparison view using Gemini.
        Never fabricates token usage or timings.
        """
        if not self.is_available():
            return GeminiExecutionResult(
                success=False,
                model_name=self.model_name,
                error="Gemini API key is not configured or client failed to initialize.",
            )

        start_time = time.time()
        try:
            response = self._client.models.generate_content(
                model=self.model_name,
                contents=prompt_text,
                config={"temperature": temperature},
            )
            latency_ms = int((time.time() - start_time) * 1000)

            usage = getattr(response, "usage_metadata", None)
            p_tok = getattr(usage, "prompt_token_count", None) if usage else None
            c_tok = getattr(usage, "candidates_token_count", None) if usage else None
            t_tok = getattr(usage, "total_token_count", None) if usage else None

            return GeminiExecutionResult(
                success=True,
                response_text=response.text or "",
                model_name=self.model_name,
                execution_time_ms=latency_ms,
                prompt_tokens=p_tok,
                completion_tokens=c_tok,
                total_tokens=t_tok,
            )
        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            logger.error(f"Gemini prompt execution failed: {e}")
            return GeminiExecutionResult(
                success=False,
                model_name=self.model_name,
                execution_time_ms=latency_ms,
                error=f"Gemini API Error: {e}",
            )
