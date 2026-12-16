"""Prompt Compiler and Requirement Validation Service (Feature 1)."""
import re
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field
from ipdpo.models.schemas import TaskType


class PromptSpecification(BaseModel):
    objective: str
    functional_requirements: List[str] = Field(default_factory=list)
    technology_constraints: List[str] = Field(default_factory=list)
    prohibited_actions: List[str] = Field(default_factory=list)
    expected_deliverables: List[str] = Field(default_factory=list)


class RequirementCheck(BaseModel):
    requirement: str
    category: str
    status: Literal["pass", "fail", "unknown"]
    mandatory: bool = True
    evidence: str = ""


class ValidationReport(BaseModel):
    is_eligible: bool
    needs_user_review: bool = False
    preservation_score: float = Field(ge=0.0, le=100.0)
    passed_count: int = 0
    failed_count: int = 0
    unknown_count: int = 0
    checks: List[RequirementCheck] = Field(default_factory=list)
    detected_issues: List[str] = Field(default_factory=list)
    specification: PromptSpecification


KNOWN_TECH_KEYWORDS = (
    "python", "fastapi", "django", "flask", "sqlite", "postgresql", "postgres",
    "mysql", "mongodb", "redis", "react", "vue", "angular", "node.js", "express",
    "java", "spring", "go", "rust", "docker", "kubernetes", "pydantic", "jinja2",
    "typer", "pytest", "sqlalchemy", "jwt", "bcrypt", "chromadb",
)


class RequirementValidator:
    """Extracts a structured specification and validates prompt candidates against it."""

    @staticmethod
    def compile_specification(
        task_description: str,
        context: Dict[str, Optional[str]],
        task_type: TaskType,
        supplementary_input: str = "",
    ) -> PromptSpecification:
        objective = (task_description or "").strip()

        func_reqs: List[str] = []
        raw_fr = context.get("functional_requirements") or ""
        for line in raw_fr.splitlines():
            clean = re.sub(r"^\s*[\d\.\-\*]+\s*", "", line).strip()
            if clean:
                func_reqs.append(clean)

        tech_constraints: List[str] = []
        raw_tech = context.get("technology_stack") or ""
        if raw_tech.strip():
            for token in re.split(r"[,;\n]+", raw_tech):
                t = token.strip()
                if t:
                    tech_constraints.append(t)

        prohibited: List[str] = []
        raw_constraints = context.get("constraints") or ""
        for sent in re.split(r"[\.\n]+", raw_constraints):
            s = sent.strip()
            if s and re.search(r"\b(do not|don't|never|avoid|prohibit|no\s+raw|no\s+plaintext)\b", s, re.IGNORECASE):
                prohibited.append(s)

        deliverables_map = {
            TaskType.REQUIREMENTS_ANALYSIS: ["Functional Requirements", "Acceptance Criteria"],
            TaskType.SYSTEM_ARCHITECTURE: ["Component Architecture", "Data Flow"],
            TaskType.DATABASE_DESIGN: ["SQL DDL", "ER Diagram"],
            TaskType.CODE_GENERATION: ["Production Code Implementation", "Verification"],
            TaskType.DEBUGGING: ["Root-Cause Analysis", "Recommended Fix"],
            TaskType.TESTING: ["Test Strategy", "Test Implementation"],
            TaskType.DOCUMENTATION: ["Usage Guide", "Reference"],
            TaskType.CODE_REVIEW: ["Review Findings", "Severity"],
        }

        return PromptSpecification(
            objective=objective,
            functional_requirements=func_reqs[:6],
            technology_constraints=tech_constraints[:10],
            prohibited_actions=prohibited[:6],
            expected_deliverables=deliverables_map.get(task_type, ["Expected Output"]),
        )

    @classmethod
    def validate_prompt(
        cls,
        prompt_text: str,
        spec: PromptSpecification,
        gemini_client=None,
        use_semantic: bool = False,
    ) -> ValidationReport:
        text_lower = (prompt_text or "").lower()
        checks: List[RequirementCheck] = []
        issues: List[str] = []

        # 1. Objective preservation (Mandatory)
        obj_words = [w.lower() for w in re.findall(r"\b[a-zA-Z]{3,}\b", spec.objective)]
        if not spec.objective:
            checks.append(RequirementCheck(
                requirement="User Objective", category="objective",
                status="unknown", mandatory=True, evidence="Original objective is empty."
            ))
        elif not obj_words:
            checks.append(RequirementCheck(
                requirement=spec.objective, category="objective",
                status="pass" if spec.objective.lower() in text_lower else "fail",
                mandatory=True, evidence="Checked literal objective presence."
            ))
        else:
            matched_obj = [w for w in obj_words if w in text_lower]
            ratio = len(matched_obj) / len(obj_words)
            if ratio >= 0.6:
                checks.append(RequirementCheck(
                    requirement=f"Preserve objective: {spec.objective}",
                    category="objective", status="pass", mandatory=True,
                    evidence=f"Matched {len(matched_obj)}/{len(obj_words)} objective terms."
                ))
            else:
                checks.append(RequirementCheck(
                    requirement=f"Preserve objective: {spec.objective}",
                    category="objective", status="fail", mandatory=True,
                    evidence=f"Only {len(matched_obj)}/{len(obj_words)} objective terms preserved."
                ))
                issues.append("Missing or diluted user objective.")

        # 2. Output specification check (Mandatory)
        has_output_spec = bool(re.search(r"(#+\s*expected output|deliver your response|output format)", text_lower))
        checks.append(RequirementCheck(
            requirement="Explicit Output Specification",
            category="output_specification",
            status="pass" if has_output_spec else "fail",
            mandatory=True,
            evidence="Found output format section." if has_output_spec else "Missing explicit expected output section.",
        ))
        if not has_output_spec:
            issues.append("Missing output specification.")

        # 3. Placeholder / unsupported assumption check (Mandatory)
        placeholders = re.findall(r"(TODO|<fill>|<insert>|FIXME|\bTBD\b|\bXXX\b)", prompt_text, re.IGNORECASE)
        if placeholders:
            checks.append(RequirementCheck(
                requirement="No unresolved placeholders or unsupported assumptions",
                category="assumptions", status="fail", mandatory=True,
                evidence=f"Found unresolved placeholders: {', '.join(set(placeholders))}",
            ))
            issues.append(f"Unsupported placeholders detected: {', '.join(set(placeholders))}.")
        else:
            checks.append(RequirementCheck(
                requirement="No unresolved placeholders",
                category="assumptions", status="pass", mandatory=True,
                evidence="No placeholder tokens detected.",
            ))

        # 4. Unauthorized technology change check (Mandatory when tech stack is defined)
        if spec.technology_constraints:
            approved_lower = (" ".join(spec.technology_constraints) + " " + spec.objective).lower()
            approved_set = {t for t in KNOWN_TECH_KEYWORDS if t in approved_lower}
            if approved_set:
                # Look for known technologies mentioned outside approved set and outside negative constraints
                unauthorized = []
                for tech in KNOWN_TECH_KEYWORDS:
                    if tech not in approved_set and re.search(rf"\b{re.escape(tech)}\b", text_lower):
                        # Ignore if preceded by negation ("do not use mongodb")
                        if not re.search(rf"(do not|avoid|never|not use)\s+[^.\n]*\b{re.escape(tech)}\b", text_lower):
                            unauthorized.append(tech)
                if unauthorized:
                    checks.append(RequirementCheck(
                        requirement=f"Adhere to approved tech stack ({', '.join(sorted(approved_set))})",
                        category="technology_constraint", status="fail", mandatory=True,
                        evidence=f"Unauthorized technologies introduced: {', '.join(unauthorized)}.",
                    ))
                    issues.append(f"Unauthorized technology changes: {', '.join(unauthorized)}.")
                else:
                    checks.append(RequirementCheck(
                        requirement="Adhere to approved technology stack",
                        category="technology_constraint", status="pass", mandatory=True,
                        evidence="No unauthorized technologies introduced.",
                    ))

        # 5. Mandatory prohibited actions / constraints preservation
        for rule in spec.prohibited_actions:
            rule_terms = [w.lower() for w in re.findall(r"\b[a-zA-Z]{4,}\b", rule) if w.lower() not in {"must", "only", "that", "with", "from", "this"}]
            if not rule_terms:
                continue
            matched_r = [w for w in rule_terms if w in text_lower]
            # Check for direct contradiction ("store plaintext", "ignore constraints")
            contradicted = False
            for term in ("plaintext", "stack traces", "credit card"):
                if term in rule.lower() and re.search(rf"\b(store|return|include|expose)\s+{re.escape(term)}\b", text_lower):
                    if not re.search(rf"(do not|don't|never|not)\s+(store|return|include|expose)\s+{re.escape(term)}\b", text_lower):
                        contradicted = True

            if contradicted:
                checks.append(RequirementCheck(
                    requirement=rule, category="prohibited_action", status="fail",
                    mandatory=True, evidence=f"Prompt contradicts mandatory rule '{rule}'."
                ))
                issues.append(f"Violated mandatory constraint: {rule}")
            elif len(matched_r) / len(rule_terms) >= 0.4:
                checks.append(RequirementCheck(
                    requirement=rule, category="prohibited_action", status="pass",
                    mandatory=True, evidence="Mandatory constraint preserved in prompt."
                ))
            else:
                checks.append(RequirementCheck(
                    requirement=rule, category="prohibited_action", status="fail",
                    mandatory=True, evidence="Mandatory constraint omitted from prompt."
                ))
                issues.append(f"Missing mandatory constraint: {rule}")

        # 6. Functional requirements (non-mandatory or unknown if semantic verification unavailable)
        for fr in spec.functional_requirements[:3]:
            fr_terms = [w.lower() for w in re.findall(r"\b[a-zA-Z]{4,}\b", fr)]
            if not fr_terms:
                continue
            matched_fr = [w for w in fr_terms if w in text_lower]
            if len(matched_fr) >= 1:
                checks.append(RequirementCheck(
                    requirement=fr, category="functional_requirement", status="pass",
                    mandatory=False, evidence=f"Referenced terms: {', '.join(matched_fr[:3])}."
                ))
            else:
                checks.append(RequirementCheck(
                    requirement=fr, category="functional_requirement", status="unknown",
                    mandatory=False, evidence="Cannot reliably verify alignment without semantic check."
                ))

        passed = sum(1 for c in checks if c.status == "pass")
        failed = sum(1 for c in checks if c.status == "fail")
        unknown = sum(1 for c in checks if c.status == "unknown")
        mandatory_failed = any(c.mandatory and c.status == "fail" for c in checks)

        verifiable_total = passed + failed
        preservation_score = round((passed / verifiable_total) * 100.0, 1) if verifiable_total > 0 else 50.0

        return ValidationReport(
            is_eligible=not mandatory_failed,
            needs_user_review=unknown > 0,
            preservation_score=preservation_score,
            passed_count=passed,
            failed_count=failed,
            unknown_count=unknown,
            checks=checks,
            detected_issues=issues,
            specification=spec,
        )
