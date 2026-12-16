"""Prompt construction engine using task-specific Jinja2 templates."""
from pathlib import Path
from typing import Dict, List, Optional
from jinja2 import Environment, FileSystemLoader, select_autoescape
from ipdpo.models.schemas import FewShotExample, PromptTechnique, TaskType

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"


class PromptEngine:
    """Renders deterministic, task-specific prompts from context and task descriptions."""

    def __init__(self, templates_dir: Path = TEMPLATES_DIR):
        self.templates_dir = templates_dir
        self.env = Environment(
            loader=FileSystemLoader(str(self.templates_dir)),
            autoescape=select_autoescape(default=False),
            trim_blocks=True,
            lstrip_blocks=True,
        )

    @staticmethod
    def detect_task_domain(task_description: str, supplementary_input: str = "") -> str:
        """Infer a lightweight domain hint from the user's task text."""
        combined = f"{task_description} {supplementary_input}".lower()
        ui_keywords = (
            "ui", "ux", "frontend", "css", "html", "navbar", "nav bar", "dashboard",
            "button", "layout", "theme", "monochromatic", "color", "react", "tailwind",
            "responsive", "alignment", "page", "component", "website", "design system"
        )
        if any(kw in combined for kw in ui_keywords):
            return "frontend_ui"
        return "general"

    def render_prompt(
        self,
        task_type: TaskType,
        task_description: str,
        context: Dict[str, Optional[str]],
        supplementary_input: Optional[str] = None,
        techniques: Optional[List[PromptTechnique]] = None,
        few_shot_examples: Optional[List[FewShotExample]] = None,
    ) -> str:
        """
        Renders the task-specific Jinja2 template with provided context,
        prompt engineering techniques, and user task details.
        """
        template_name = f"{task_type.value}.j2"
        try:
            template = self.env.get_template(template_name)
        except Exception as e:
            raise FileNotFoundError(
                f"Prompt template '{template_name}' not found in {self.templates_dir}: {e}"
            )

        active_techniques = (
            [t.value if isinstance(t, PromptTechnique) else str(t) for t in techniques]
            if techniques is not None
            else [PromptTechnique.ROLE_BASED.value, PromptTechnique.ZERO_SHOT.value]
        )

        # Format context including any dynamic RAG retrieved snippets
        enriched_context = dict(context)
        if "rag_snippets" in context and context["rag_snippets"]:
            # Append RAG excerpts under project context
            rag_header = "\n### Semantically Retrieved Project Snippets (RAG):\n"
            rag_body = "\n".join([f"- {s}" for s in context["rag_snippets"]])
            existing_overview = enriched_context.get("overview") or ""
            enriched_context["overview"] = f"{existing_overview}\n{rag_header}{rag_body}".strip()

        task_domain = self.detect_task_domain(task_description, supplementary_input or "")

        rendered = template.render(
            task_type=task_type.value,
            task_domain=task_domain,
            task_description=task_description.strip(),
            context=enriched_context,
            supplementary_input=supplementary_input.strip() if supplementary_input else "",
            techniques=active_techniques,
            use_role=PromptTechnique.ROLE_BASED.value in active_techniques,
            few_shot_examples=few_shot_examples or [],
        )
        return rendered.strip()
