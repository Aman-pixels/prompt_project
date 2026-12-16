"""Core package exports."""
from ipdpo.core.candidate_optimizer import CandidateOptimizer, FitnessWeights, MultiCandidateResult
from ipdpo.core.closed_loop import ClosedLoopOptimizer, ClosedLoopResult
from ipdpo.core.context_manager import TASK_RELEVANCE_MATRIX, ContextManager
from ipdpo.core.export_manager import ExportManager
from ipdpo.core.project_manager import ProjectManager
from ipdpo.core.prompt_engine import PromptEngine
from ipdpo.core.prompt_tester import AcceptanceCriterion, PromptTestRunner, TestSuiteResult
from ipdpo.core.quality_evaluator import QualityEvaluator
from ipdpo.core.requirement_validator import (
    PromptSpecification,
    RequirementCheck,
    RequirementValidator,
    ValidationReport,
)
from ipdpo.core.task_detector import TaskDetector
from ipdpo.core.task_manager import TaskManager
from ipdpo.core.version_manager import VersionManager

__all__ = [
    "ContextManager",
    "ExportManager",
    "ProjectManager",
    "PromptEngine",
    "PromptSpecification",
    "QualityEvaluator",
    "RequirementCheck",
    "RequirementValidator",
    "TASK_RELEVANCE_MATRIX",
    "TaskDetector",
    "TaskManager",
    "ValidationReport",
    "VersionManager",
]
