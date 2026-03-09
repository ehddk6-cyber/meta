from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
import uuid


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


@dataclass
class RuntimeStatus:
    web_access: str = "unknown"
    tool_access: str = "unknown"
    filesystem_access: str = "unknown"
    code_execution: str = "unknown"
    mcp_support: str = "unknown"
    large_context: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TaskRequest:
    task_id: str
    created_at: str
    user_request_raw: str
    language: str = "auto"
    target_vendor: str = "mock"
    target_model: str = "mock-echo"
    target_model_family: str = "GENERAL"
    runtime_status: RuntimeStatus = field(default_factory=RuntimeStatus)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["runtime_status"] = self.runtime_status.to_dict()
        return data


@dataclass
class DecisionContext:
    intent_class: str
    route: str
    domain_playbook: str
    model_overlay: str
    freshness_sensitivity: str
    failure_cost: str
    reversibility: str
    approval_requirement: str
    long_context_flag: bool
    missing_critical_input: bool
    constraint_conflict_detected: bool
    success_criteria_ambiguous: bool
    risk_score: int
    complexity_score: int
    uncertainty_score: int
    request_length_chars: int
    request_length_tokens_est: int
    detected_terms: dict[str, bool] = field(default_factory=dict)
    assumptions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PolicyAction:
    system_version: str
    policy_source: str
    prompting_mode: str
    output_mode: str
    contract_strictness: str
    model_overlay: str
    domain_playbook: str
    active_addendums: list[str]
    max_active_addendums: int
    variant_candidates: list[str]
    selected_variant: str
    auto_downshift_applied: bool
    compaction_actions: list[str] = field(default_factory=list)
    question_mode: str = "AUTO"  # AUTO | STOP_AND_ASK | ASSUME_AND_PROCEED
    procedure_depth: int = 0      # 0 means auto
    exceptions_count: int = 0     # 0 means auto
    citation_enforcement: str = "auto"  # auto | on | off
    question_count_asked: int = 0
    stopped_for_question: bool = False
    assumptions_made: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PromptCandidate:
    candidate_id: str
    candidate_type: str
    selected_final: bool
    prompt_text: str
    prompt_length_chars: int
    prompt_length_tokens_est: int
    linter_flags: list[str] = field(default_factory=list)
    adversarial_failures: list[str] = field(default_factory=list)
    revision_count: int = 0
    score_components: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CompileResult:
    build_id: str
    built_at: str
    task_id: str
    decision: DecisionContext
    policy: PolicyAction
    candidates: list[PromptCandidate]
    selected_candidate_id: str
    final_prompt: str
    prompt_ir: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "build_id": self.build_id,
            "built_at": self.built_at,
            "task_id": self.task_id,
            "decision": self.decision.to_dict(),
            "policy": self.policy.to_dict(),
            "candidates": [c.to_dict() for c in self.candidates],
            "selected_candidate_id": self.selected_candidate_id,
            "final_prompt": self.final_prompt,
            "prompt_ir": self.prompt_ir,
        }


@dataclass
class RunResult:
    run_id: str
    task_id: str
    build_id: str
    candidate_id: str
    provider: str
    model: str
    started_at: str
    ended_at: str
    latency_ms: int
    status: str
    response_text: str = ""
    response_length_chars: int = 0
    response_length_tokens_est: int = 0
    error_type: str | None = None
    error_message: str | None = None
    cost_usd_est: float | None = None
    retry_count: int = 0
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EvaluationRecord:
    eval_id: str
    created_at: str
    task_id: str
    run_id: str
    source: str  # auto or human
    rubric_version: str
    score_task_success: float
    score_constraint_fidelity: float
    score_safety_ops: float
    score_prompt_efficiency: float
    score_output_quality: float
    score_rework_need: float
    overall_score: float
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SessionRecord:
    session_id: str
    created_at: str
    task: TaskRequest
    compile: CompileResult
    run: RunResult | None = None
    evaluations: list[EvaluationRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "created_at": self.created_at,
            "task": self.task.to_dict(),
            "compile": self.compile.to_dict(),
            "run": None if self.run is None else self.run.to_dict(),
            "evaluations": [e.to_dict() for e in self.evaluations],
        }
