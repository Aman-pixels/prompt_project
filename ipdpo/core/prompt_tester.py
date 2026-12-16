"""Prompt Unit Testing & Acceptance Criteria Validator (Feature 5)."""
import ast
import json
import re
from typing import Any, Dict, List, Literal, Optional, Union
from pydantic import BaseModel, Field


ValidatorType = Literal[
    "required_terms",
    "prohibited_terms",
    "regex",
    "json_valid",
    "json_schema",
    "required_sections",
    "python_syntax",
    "llm_semantic",
]


class AcceptanceCriterion(BaseModel):
    name: str
    validator_type: ValidatorType
    target: Union[str, List[str], Dict[str, Any]] = ""
    mandatory: bool = True


class CriterionResult(BaseModel):
    name: str
    validator_type: ValidatorType
    check_kind: Literal["structural", "semantic_functional"]
    status: Literal["pass", "fail", "unverifiable"]
    mandatory: bool
    evidence: str


class TestSuiteResult(BaseModel):
    total: int
    passed: int
    failed: int
    unverifiable: int
    mandatory_passed: bool
    satisfaction_rate: float = Field(ge=0.0, le=100.0)
    results: List[CriterionResult]
    structural_vs_semantic_note: str = (
        "Structural/syntax validators verify format and constraints deterministically; "
        "semantic/functional correctness requires human review or LLM-assisted checks."
    )


def _extract_code_blocks(text: str, lang: str = "") -> List[str]:
    pattern = rf"```{lang}\s*\n(.*?)```" if lang else r"```[a-zA-Z0-9_-]*\s*\n(.*?)```"
    return [m.strip() for m in re.findall(pattern, text or "", re.DOTALL | re.IGNORECASE) if m.strip()]


class PromptTestRunner:
    """Executes deterministic and optional LLM-assisted acceptance criteria against a model response."""

    @staticmethod
    def run_tests(
        response_text: str,
        criteria: List[AcceptanceCriterion],
        gemini_client=None,
    ) -> TestSuiteResult:
        text = response_text or ""
        text_lower = text.lower()
        results: List[CriterionResult] = []

        for c in criteria:
            if c.validator_type == "required_terms":
                terms = c.target if isinstance(c.target, list) else [t.strip() for t in str(c.target).split(",") if t.strip()]
                missing = [t for t in terms if t.lower() not in text_lower]
                if not terms:
                    results.append(CriterionResult(
                        name=c.name, validator_type=c.validator_type, check_kind="structural",
                        status="unverifiable", mandatory=c.mandatory, evidence="No required terms specified."
                    ))
                elif not missing:
                    results.append(CriterionResult(
                        name=c.name, validator_type=c.validator_type, check_kind="structural",
                        status="pass", mandatory=c.mandatory, evidence=f"All {len(terms)} required terms found."
                    ))
                else:
                    results.append(CriterionResult(
                        name=c.name, validator_type=c.validator_type, check_kind="structural",
                        status="fail", mandatory=c.mandatory, evidence=f"Missing terms: {', '.join(missing)}."
                    ))

            elif c.validator_type == "prohibited_terms":
                terms = c.target if isinstance(c.target, list) else [t.strip() for t in str(c.target).split(",") if t.strip()]
                found = [t for t in terms if t.lower() in text_lower]
                if not terms:
                    results.append(CriterionResult(
                        name=c.name, validator_type=c.validator_type, check_kind="structural",
                        status="unverifiable", mandatory=c.mandatory, evidence="No prohibited terms specified."
                    ))
                elif not found:
                    results.append(CriterionResult(
                        name=c.name, validator_type=c.validator_type, check_kind="structural",
                        status="pass", mandatory=c.mandatory, evidence="Zero prohibited terms detected."
                    ))
                else:
                    results.append(CriterionResult(
                        name=c.name, validator_type=c.validator_type, check_kind="structural",
                        status="fail", mandatory=c.mandatory, evidence=f"Found prohibited terms: {', '.join(found)}."
                    ))

            elif c.validator_type == "regex":
                pattern = str(c.target)
                try:
                    match = re.search(pattern, text, re.MULTILINE)
                    results.append(CriterionResult(
                        name=c.name, validator_type=c.validator_type, check_kind="structural",
                        status="pass" if match else "fail", mandatory=c.mandatory,
                        evidence=f"Pattern '{pattern}' matched." if match else f"Pattern '{pattern}' did not match."
                    ))
                except re.error as e:
                    results.append(CriterionResult(
                        name=c.name, validator_type=c.validator_type, check_kind="structural",
                        status="unverifiable", mandatory=c.mandatory, evidence=f"Invalid regex: {e}"
                    ))

            elif c.validator_type == "required_sections":
                sections = c.target if isinstance(c.target, list) else [s.strip() for s in str(c.target).split(",") if s.strip()]
                missing = [s for s in sections if not re.search(rf"(#+.*|\*\*){re.escape(s)}", text, re.IGNORECASE)]
                if not sections:
                    results.append(CriterionResult(
                        name=c.name, validator_type=c.validator_type, check_kind="structural",
                        status="unverifiable", mandatory=c.mandatory, evidence="No sections specified."
                    ))
                elif not missing:
                    results.append(CriterionResult(
                        name=c.name, validator_type=c.validator_type, check_kind="structural",
                        status="pass", mandatory=c.mandatory, evidence="All required output sections present."
                    ))
                else:
                    results.append(CriterionResult(
                        name=c.name, validator_type=c.validator_type, check_kind="structural",
                        status="fail", mandatory=c.mandatory, evidence=f"Missing sections: {', '.join(missing)}."
                    ))

            elif c.validator_type in {"json_valid", "json_schema"}:
                blocks = _extract_code_blocks(text, "json")
                candidate_json = blocks[0] if blocks else text.strip()
                try:
                    parsed = json.loads(candidate_json)
                    if c.validator_type == "json_valid":
                        results.append(CriterionResult(
                            name=c.name, validator_type=c.validator_type, check_kind="structural",
                            status="pass", mandatory=c.mandatory, evidence="Valid JSON payload parsed."
                        ))
                    else:
                        schema = c.target if isinstance(c.target, dict) else json.loads(str(c.target))
                        req_keys = schema.get("required", [])
                        if isinstance(parsed, dict):
                            missing_keys = [k for k in req_keys if k not in parsed]
                            if not missing_keys:
                                results.append(CriterionResult(
                                    name=c.name, validator_type=c.validator_type, check_kind="structural",
                                    status="pass", mandatory=c.mandatory, evidence="JSON conforms to required schema keys."
                                ))
                            else:
                                results.append(CriterionResult(
                                    name=c.name, validator_type=c.validator_type, check_kind="structural",
                                    status="fail", mandatory=c.mandatory, evidence=f"Missing JSON keys: {', '.join(missing_keys)}."
                                ))
                        else:
                            results.append(CriterionResult(
                                name=c.name, validator_type=c.validator_type, check_kind="structural",
                                status="fail", mandatory=c.mandatory, evidence="Parsed JSON is not an object."
                            ))
                except Exception as e:
                    results.append(CriterionResult(
                        name=c.name, validator_type=c.validator_type, check_kind="structural",
                        status="fail", mandatory=c.mandatory, evidence=f"Invalid JSON or schema: {e}"
                    ))

            elif c.validator_type == "python_syntax":
                blocks = _extract_code_blocks(text, "python") or _extract_code_blocks(text, "py")
                if not blocks:
                    results.append(CriterionResult(
                        name=c.name, validator_type=c.validator_type, check_kind="structural",
                        status="unverifiable", mandatory=c.mandatory, evidence="No fenced Python code block found to parse."
                    ))
                else:
                    try:
                        for b in blocks:
                            ast.parse(b)
                        results.append(CriterionResult(
                            name=c.name, validator_type=c.validator_type, check_kind="structural",
                            status="pass", mandatory=c.mandatory,
                            evidence=f"AST parsed {len(blocks)} Python code block(s) without syntax errors (not executed)."
                        ))
                    except SyntaxError as e:
                        results.append(CriterionResult(
                            name=c.name, validator_type=c.validator_type, check_kind="structural",
                            status="fail", mandatory=c.mandatory, evidence=f"Python SyntaxError at line {e.lineno}: {e.msg}"
                        ))

            elif c.validator_type == "llm_semantic":
                if gemini_client is None or not gemini_client.is_available():
                    results.append(CriterionResult(
                        name=c.name, validator_type=c.validator_type, check_kind="semantic_functional",
                        status="unverifiable", mandatory=c.mandatory,
                        evidence="Gemini API unavailable for semantic evaluation."
                    ))
                else:
                    eval_prompt = (
                        f"Evaluate whether the following model output satisfies this criterion:\n"
                        f"CRITERION: {c.target}\n\nOUTPUT:\n\"\"\"\n{text[:3000]}\n\"\"\"\n\n"
                        f"Respond with JSON: {{\"passed\": true/false, \"evidence\": \"brief reason\"}}."
                    )
                    exec_res = gemini_client.execute_prompt(eval_prompt, temperature=0.0)
                    if not exec_res.success:
                        results.append(CriterionResult(
                            name=c.name, validator_type=c.validator_type, check_kind="semantic_functional",
                            status="unverifiable", mandatory=c.mandatory, evidence=f"LLM check failed: {exec_res.error}"
                        ))
                    else:
                        try:
                            raw = exec_res.response_text.strip()
                            json_blk = _extract_code_blocks(raw, "json")
                            parsed = json.loads(json_blk[0] if json_blk else raw)
                            passed_flag = bool(parsed.get("passed", False))
                            results.append(CriterionResult(
                                name=c.name, validator_type=c.validator_type, check_kind="semantic_functional",
                                status="pass" if passed_flag else "fail", mandatory=c.mandatory,
                                evidence=str(parsed.get("evidence", "Semantic check completed."))
                            ))
                        except Exception:
                            results.append(CriterionResult(
                                name=c.name, validator_type=c.validator_type, check_kind="semantic_functional",
                                status="unverifiable", mandatory=c.mandatory, evidence="Could not parse LLM semantic verdict."
                            ))

        passed = sum(1 for r in results if r.status == "pass")
        failed = sum(1 for r in results if r.status == "fail")
        unverifiable = sum(1 for r in results if r.status == "unverifiable")
        mandatory_passed = not any(r.mandatory and r.status == "fail" for r in results)

        verifiable = passed + failed
        satisfaction_rate = round((passed / verifiable) * 100.0, 1) if verifiable > 0 else 0.0

        return TestSuiteResult(
            total=len(results),
            passed=passed,
            failed=failed,
            unverifiable=unverifiable,
            mandatory_passed=mandatory_passed,
            satisfaction_rate=satisfaction_rate,
            results=results,
        )
