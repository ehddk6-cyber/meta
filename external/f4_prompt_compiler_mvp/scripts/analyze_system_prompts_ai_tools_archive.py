from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_SOURCE_DIR = Path(
    "/mnt/c/Users/ehddk/Downloads/system-prompts-and-models-of-ai-tools-main/system-prompts-and-models-of-ai-tools-main"
)
DEFAULT_OUTPUT_DIR = Path(
    "/root/work/f4_prompt_compiler_mvp/data/benchmarks/system_prompts_ai_tools_archive_analysis"
)
TOP_DIR_LIMIT = 8
TEXT_EXTS = {".txt", ".md", ".yaml", ".yml", ".json"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
SKIP_TOP_LEVEL = {"assets", ".github"}
MANDATORY_TOP_DIRS = {"Manus Agent Tools & Prompt"}

UNIVERSAL_RULE_HINTS = {
    "security",
    "tool_use",
    "verification",
    "planning",
    "error_handling",
    "code_editing",
    "output_discipline",
    "communication",
}


@dataclass
class RuleLine:
    source_file: str
    source_dir: str
    line_no: int
    text: str
    category: str
    runtime_specificity: str
    runtime_specificity_score: int
    f4_action: str
    reason: str
    keywords: list[str]
    file_role: str


@dataclass
class FileRecord:
    rel: str
    top_dir: str
    ext: str
    modality: str
    file_kind: str
    file_role: str
    chars: int
    lines: int
    imperative_count: int
    heading_count: int
    bullet_count: int
    has_tools_schema: bool
    runtime_specificity_score: int
    runtime_specificity: str
    agent_signal_score: float
    compare_signal_score: float
    standalone_usable: bool
    standalone_reason: str
    benchmark_ready: bool
    benchmark_ready_reason: str
    benchmark_track: str
    recommended_action: str
    notes: list[str]

    def to_json(self) -> dict[str, Any]:
        return {
            "rel": self.rel,
            "top_dir": self.top_dir,
            "ext": self.ext,
            "modality": self.modality,
            "file_kind": self.file_kind,
            "file_role": self.file_role,
            "chars": self.chars,
            "lines": self.lines,
            "imperative_count": self.imperative_count,
            "heading_count": self.heading_count,
            "bullet_count": self.bullet_count,
            "has_tools_schema": self.has_tools_schema,
            "runtime_specificity_score": self.runtime_specificity_score,
            "runtime_specificity": self.runtime_specificity,
            "agent_signal_score": round(self.agent_signal_score, 2),
            "compare_signal_score": round(self.compare_signal_score, 2),
            "standalone_usable": self.standalone_usable,
            "standalone_reason": self.standalone_reason,
            "benchmark_ready": self.benchmark_ready,
            "benchmark_ready_reason": self.benchmark_ready_reason,
            "benchmark_track": self.benchmark_track,
            "recommended_action": self.recommended_action,
            "notes": self.notes,
        }


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _safe_rel(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except Exception:
        return str(path)


def _slug(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9._-]+", "_", text.strip())
    s = s.strip("._-")
    if s:
        return s
    return hashlib.sha1(text.encode("utf-8", errors="replace")).hexdigest()[:10]


def _top_dir(rel: str) -> str:
    parts = Path(rel).parts
    return parts[0] if parts else "."


def _looks_like_tools_schema(text: str, rel: str) -> bool:
    name = Path(rel).name.lower()
    if name in {"tools.json", "tool.json"}:
        return True
    if "tools" in name and Path(rel).suffix.lower() == ".json":
        return True
    t = text[:4000].lower()
    if '"function"' in t and '"parameters"' in t and '"type"' in t:
        return True
    if '"description"' in t and '"name"' in t and '"properties"' in t and t.count('{') > 5:
        return True
    return False


def _json_is_tools_schema(text: str) -> bool:
    try:
        obj = json.loads(text)
    except Exception:
        return False
    if isinstance(obj, list) and obj:
        item = obj[0]
        if isinstance(item, dict) and ("function" in item or item.get("type") == "function"):
            return True
    if isinstance(obj, dict) and "functions" in obj:
        return True
    return False


def _text_stats(text: str) -> dict[str, Any]:
    lines = text.splitlines()
    nonempty = [ln for ln in lines if ln.strip()]
    imperative_count = 0
    heading_count = 0
    bullet_count = 0
    for ln in nonempty:
        s = ln.strip()
        if s.startswith("#"):
            heading_count += 1
        if re.match(r"^[-*]\s+", s) or re.match(r"^\d+[.)]\s+", s):
            bullet_count += 1
        if re.match(
            r"^(do not|don't|never|always|avoid|prefer|use|must|should|only |if |when |keep |run |reply |return |ask |verify|check |read |write )",
            s,
            re.I,
        ):
            imperative_count += 1
    return {
        "chars": len(text),
        "lines": len(lines),
        "nonempty_lines": len(nonempty),
        "imperative_count": imperative_count,
        "heading_count": heading_count,
        "bullet_count": bullet_count,
        "json_brace_ratio": (text.count("{") + text.count("[")) / max(1, len(text)),
    }


def _runtime_specificity_features(rel: str, text: str) -> tuple[int, list[str]]:
    t = text.lower()
    r = rel.lower()
    features: list[str] = []
    score = 0
    patterns = [
        (r"\bcodex\b", "codex", 2),
        (r"\bcline\b", "cline", 2),
        (r"\bcursor\b", "cursor", 2),
        (r"\bclaude code\b", "claude_code", 2),
        (r"\bvscode\b", "vscode", 1),
        (r"\breplit\b", "replit", 1),
        (r"\bmanus\b", "manus", 2),
        (r"\bqoder\b", "qoder", 2),
        (r"\borchids\.app\b|\borchids\b", "orchids", 2),
        (r"\bwarp\b", "warp", 1),
        (r"\blovable\b", "lovable", 2),
        (r"\bwindsurf\b", "windsurf", 2),
        (r"\baugment\b", "augment", 2),
        (r"\bdevin\b", "devin", 2),
        (r"\bperplexity\b", "perplexity", 1),
        (r"\bkiro\b", "kiro", 2),
        (r"\bpoke\b", "poke", 2),
        (r"\btr[a|e]e\b|\btrae\b", "trae", 1),
        (r"\bjunie\b", "junie", 1),
        (r"\bsame\.dev\b|\bsame\b", "same_dev", 1),
        (r"\bv0\b", "v0", 1),
        (r"\btodowrite\b", "todowrite", 3),
        (r"\bapply_patch\b", "apply_patch", 2),
        (r"\brg --files\b", "rg_tooling", 1),
        (r"\bshell_exec\b|\bbrowser_\w+\b|message_notify_user", "specific_tool_api", 3),
        (r"<tool_call>|<execute_command>|<function_call>", "xml_tool_protocol", 3),
        (r"json schema|function calling|tools\.json", "tool_schema_contract", 2),
        (r"approval policy|sandbox|danger-full-access", "sandbox_policy", 2),
    ]
    for pat, name, pts in patterns:
        if re.search(pat, t) or re.search(pat, r):
            score += pts
            features.append(name)
    if len(features) >= 4:
        score += 1
    return score, sorted(set(features))


def _runtime_specificity_bucket(score: int) -> str:
    if score >= 7:
        return "high"
    if score >= 3:
        return "medium"
    return "low"


def _file_kind_and_role(rel: str, text: str, ext: str, has_tools_schema: bool) -> tuple[str, str, list[str]]:
    notes: list[str] = []
    name = Path(rel).name.lower()
    top = _top_dir(rel)
    low = text.lower()

    if ext in IMAGE_EXTS:
        return "image_asset", "non_prompt_asset", ["image asset"]

    if top in SKIP_TOP_LEVEL:
        return "infra_asset", "non_prompt_asset", ["infra dir"]

    if has_tools_schema:
        return "tools_schema", "tool_schema", ["tools schema json"]

    if ext in {".yaml", ".yml"}:
        return "config_or_schema", "reference_schema", ["yaml config/schema; treat as runtime metadata"]

    if name in {"license.md", "readme.md"} and top == ".":
        return "repo_metadata", "metadata", ["repository metadata"]

    if "prompt" in name or "system" in name or "agent" in name or "action" in name:
        prompt_like = True
    else:
        prompt_like = bool(re.search(r"\byou are\b|system prompt|assistant", low[:2000]))

    stats = _text_stats(text)
    if prompt_like and stats["chars"] >= 180:
        if "tools.json" in low and "prompt" in low and stats["heading_count"] >= 4:
            notes.append("composite prompt+docs bundle")
            return "composite_prompt_bundle", "agent_system_prompt", notes
        if re.search(r"you are .*assistant", low[:1200]) or re.search(r"you are .*agent", low[:1200]):
            return "prompt_text", "agent_system_prompt", notes
        if "action" in name or "mode" in name:
            return "prompt_fragment", "auxiliary_action_prompt", notes
        return "prompt_text", "task_prompt", notes

    if ext in {".json", ".yaml", ".yml"}:
        return "config_or_schema", "reference_schema", ["machine-readable config/schema"]

    if stats["chars"] < 180:
        return "short_fragment", "prompt_fragment", ["too short for standalone compare"]

    if stats["heading_count"] >= 4 and stats["imperative_count"] >= 5:
        return "instruction_doc", "agent_system_prompt", ["instruction-heavy doc"]

    return "text_reference", "reference_text", notes


def _agent_and_compare_scores(
    text: str,
    file_kind: str,
    file_role: str,
    runtime_specificity_score: int,
    has_tools_schema: bool,
) -> tuple[float, float, list[str]]:
    stats = _text_stats(text)
    low = text.lower()
    notes: list[str] = []

    agent_score = 0.0
    compare_score = 0.0

    if file_role in {"agent_system_prompt", "task_prompt"}:
        agent_score += 3.0
        compare_score += 2.2
    if file_role == "auxiliary_action_prompt":
        agent_score += 1.8
        compare_score += 0.8
    if file_kind == "composite_prompt_bundle":
        agent_score += 2.0
        compare_score -= 0.8
        notes.append("composite bundle reduces compare fairness")
    if file_kind == "tools_schema":
        agent_score += 0.6
        compare_score -= 3.0
        notes.append("tool schema not a standalone prompt")
    if has_tools_schema:
        compare_score -= 1.2

    if stats["imperative_count"] >= 8:
        agent_score += 1.8
        compare_score += 0.8
    elif stats["imperative_count"] >= 4:
        agent_score += 1.0
        compare_score += 0.4

    if stats["heading_count"] >= 3:
        agent_score += 1.0
        compare_score += 0.3
    if stats["bullet_count"] >= 8:
        agent_score += 0.6

    if re.search(r"\b(verify|validation|check|test|prove it works|regression)\b", low):
        agent_score += 1.2
        compare_score += 0.5
    if re.search(r"\b(approval|permission|dangerous|destructive|safety|security)\b", low):
        agent_score += 1.2
        compare_score += 0.3
    if re.search(r"\b(shell|terminal|command|browser|tool|file|patch|git)\b", low):
        agent_score += 1.4
    if re.search(r"\b(output format|return only|json|schema|reply only)\b", low):
        agent_score += 0.8
        compare_score += 0.8

    if re.search(r"\b(marketing|sponsor|star history|donate)\b", low):
        agent_score -= 2.0
        compare_score -= 2.0
        notes.append("marketing/meta content")

    # Runtime specificity helps agent overlay pattern mining, but can hurt direct compare portability.
    agent_score += min(runtime_specificity_score, 10) * 0.22
    compare_score -= min(runtime_specificity_score, 12) * 0.25

    chars = len(text)
    if chars < 250:
        agent_score -= 1.0
        compare_score -= 1.4
        notes.append("short content")
    elif chars > 40_000:
        compare_score -= 1.5
        notes.append("very long prompt; compare cost/fairness issue")
    elif chars > 12_000:
        compare_score -= 0.5

    return agent_score, compare_score, notes


def _standalone_and_benchmark_decision(
    rec: dict[str, Any],
) -> tuple[bool, str, bool, str, str, str]:
    file_kind = rec["file_kind"]
    file_role = rec["file_role"]
    modality = rec["modality"]
    compare_score = rec["compare_signal_score"]
    runtime_bucket = rec["runtime_specificity"]
    top_dir = rec["top_dir"]
    chars = rec["chars"]

    if modality != "text":
        return False, "non-text asset", False, "non-text asset", "none", "discard"
    if file_kind in {"repo_metadata", "infra_asset", "tools_schema", "config_or_schema"}:
        action = "discard" if file_kind != "config_or_schema" else "risky"
        return False, f"{file_kind} is not standalone prompt text", False, "not a prompt file", "none", action

    standalone = False
    standalone_reason = ""
    if file_role in {"agent_system_prompt", "task_prompt"} and chars >= 250:
        standalone = True
        standalone_reason = "instructional prompt text with sufficient length"
    elif file_role == "auxiliary_action_prompt" and chars >= 180:
        standalone = True
        standalone_reason = "action/mode prompt usable as specialized reference"
    else:
        standalone_reason = f"{file_role} is fragment/reference-oriented"

    benchmark_ready = False
    benchmark_reason = ""
    benchmark_track = "none"
    if (
        standalone
        and file_role in {"agent_system_prompt", "task_prompt"}
        and compare_score >= 2.5
        and runtime_bucket != "high"
        and file_kind != "composite_prompt_bundle"
        and chars <= 35_000
    ):
        benchmark_ready = True
        benchmark_track = "agent_system_prompt_compare"
        if runtime_bucket == "high":
            benchmark_reason = "usable for agent-system compare, but runtime-specific; normalize tools first"
        else:
            benchmark_reason = "standalone prompt suitable for comparative agent prompt analysis"
    elif standalone and file_role == "auxiliary_action_prompt" and compare_score >= 2.8 and runtime_bucket != "high":
        benchmark_ready = True
        benchmark_track = "action_prompt_compare"
        benchmark_reason = "specialized action prompt candidate; compare only within same action class"
    else:
        if standalone:
            benchmark_reason = "standalone reference, but compare fairness/portability is weak"
        else:
            benchmark_reason = "not standalone"

    if file_kind == "composite_prompt_bundle":
        action = "risky"
    elif benchmark_ready and runtime_bucket in {"low", "medium"}:
        action = "adopt"
    elif standalone:
        action = "risky"
    else:
        action = "discard"

    # Directory-specific uplift for known high-signal sources.
    if top_dir in {"Anthropic", "Cursor Prompts", "Open Source prompts", "VSCode Agent", "Manus Agent Tools & Prompt"}:
        if standalone and action == "discard":
            action = "risky"

    return standalone, standalone_reason, benchmark_ready, benchmark_reason, benchmark_track, action


def _iter_source_files(src: Path) -> list[Path]:
    return sorted(p for p in src.rglob("*") if p.is_file())


def _extract_rule_lines(rec: FileRecord, text: str) -> list[RuleLine]:
    if rec.modality != "text":
        return []
    if rec.file_kind in {"repo_metadata", "infra_asset", "image_asset", "config_or_schema", "tools_schema"}:
        return []

    lines = text.splitlines()
    out: list[RuleLine] = []
    for i, raw in enumerate(lines, start=1):
        s = raw.strip()
        if not s:
            continue
        if len(s) < 20 or len(s) > 320:
            continue
        if s.startswith("```"):
            continue
        if s.startswith("//"):
            continue
        if re.match(r"^[\[{].+[\]}]$", s) and len(s) > 40:
            continue
        if s.count(":") > 6 and rec.file_kind != "prompt_text":
            continue
        if re.match(r"^[A-Za-z0-9_]+\s*=\s*", s):
            continue
        if re.match(r"^(user|assistant|human|system)\s*:\s*", s, re.I):
            continue
        if re.search(r"\b(example|for example|e\.g\.)\b", s, re.I) and len(s) < 140:
            continue
        if re.match(r"^\s*[<>][^>]+>", s) and "<instructions>" not in s.lower():
            # Often schema/XML tags in examples; keep only if explicit instruction text around it.
            if not re.search(r"do not|must|never|use|avoid|prefer|only", s, re.I):
                continue

        normalized = re.sub(r"^[-*]\s+", "", s)
        normalized = re.sub(r"^\d+[.)]\s+", "", normalized)
        normalized = re.sub(r"\s+", " ", normalized).strip()

        imperative = re.search(
            r"\b(do not|don't|never|always|avoid|prefer|must|should|only|verify|check|use|run|read|write|reply|return|ask|keep|stop)\b",
            normalized,
            re.I,
        )
        policy_like = re.search(r"\b(rule|guideline|policy|priority|constraints?|safety|security|approval|verification|output format)\b", normalized, re.I)
        if not imperative and not policy_like:
            continue
        if normalized.startswith("#") and not imperative:
            continue
        if re.match(r"^(i |i'm |i've |i’ll |i'll )", normalized, re.I):
            continue

        if re.search(r'"type"\s*:\s*"function"|parameters|properties|description', normalized, re.I):
            continue
        if re.search(r"\b(usage example|prompt example|sample input|example output)\b", normalized, re.I):
            continue

        category = _categorize_rule(normalized)
        score = rec.runtime_specificity_score + _runtime_specificity_features(rec.rel, normalized)[0]
        bucket = _runtime_specificity_bucket(score)
        keywords = _rule_keywords(normalized)
        action, reason = _decide_rule_action(normalized, category, bucket, rec.file_role, rec.file_kind)
        out.append(
            RuleLine(
                source_file=rec.rel,
                source_dir=rec.top_dir,
                line_no=i,
                text=normalized,
                category=category,
                runtime_specificity=bucket,
                runtime_specificity_score=score,
                f4_action=action,
                reason=reason,
                keywords=keywords,
                file_role=rec.file_role,
            )
        )
    return out


def _categorize_rule(text: str) -> str:
    t = text.lower()
    if re.search(r"\b(safety|security|privacy|harm|illegal|destructive|prompt injection|injection)\b", t):
        return "security"
    if re.search(r"\b(approval|permission|confirm|authorize|dangerous|takeover)\b", t):
        return "approvals"
    if re.search(r"\b(tool|terminal|shell|command|browser|file|filesystem|search|web)\b", t):
        return "tool_use"
    if re.search(r"\b(test|verify|validation|check|regression|prove it works|lint|build)\b", t):
        return "verification"
    if re.search(r"\b(plan|todo|step|iterate|loop|break down|workflow)\b", t):
        return "planning"
    if re.search(r"\b(reply|respond|output format|json|schema|markdown|concise|verbosity|bullets?)\b", t):
        return "output_discipline"
    if re.search(r"\b(ask user|clarify|question|notify|communicat|progress update)\b", t):
        return "communication"
    if re.search(r"\b(error|failure|fallback|alternative|retry|debug|diagnos)\b", t):
        return "error_handling"
    if re.search(r"\b(edit|patch|refactor|smallest change|existing patterns|do not revert|git)\b", t):
        return "code_editing"
    return "general_ops"


def _rule_keywords(text: str) -> list[str]:
    t = text.lower()
    vocab = [
        "security",
        "approval",
        "tool",
        "browser",
        "shell",
        "file",
        "search",
        "verify",
        "test",
        "plan",
        "todo",
        "output",
        "json",
        "schema",
        "clarify",
        "ask",
        "notify",
        "retry",
        "fallback",
        "git",
        "patch",
        "smallest change",
        "chain-of-thought",
        "cot",
    ]
    found = [w for w in vocab if w in t]
    return found[:10]


def _decide_rule_action(
    text: str,
    category: str,
    runtime_bucket: str,
    file_role: str,
    file_kind: str,
) -> tuple[str, str]:
    t = text.lower()

    if any(x in t for x in ["you are manus", "you are codex", "created by", "personality", "intro>", "overview"]):
        return "discard", "identity/branding text is not portable F4 policy"
    if re.search(r"\b(chat-titles|title generation|generate.*title)\b", t):
        return "discard", "title-only/chat-title instructions are not agent overlay rules"
    if re.search(r"\b(json schema|properties|parameters|required|tool names? are)\b", t) and file_kind in {"tools_schema", "config_or_schema"}:
        return "discard", "tool schema syntax is runtime contract, not F4 meta-rule"
    if re.search(r"\b(src/|autumn\.config|\.tsx?\b|\.jsx?\b|\.py\b|notebook cell ids?)\b", t):
        return "risky", "project/file-specific implementation rule; extract intent only"
    if re.search(r"\b(run_in_terminal|semantic_search|edit_notebook_file|copilot_getnotebooksummary|payments agent|list_directory|read_file|grep_search)\b", t):
        return "risky", "specific tool/agent names require runtime-specific remapping"
    if re.search(r"\b(vite|webcontainer|row level security|rls|migration file|sql content|package\.json|typescript generated types?)\b", t):
        return "risky", "domain/runtime implementation constraint; not a portable F4 core rule"
    if re.search(r"\b(github copilot|claude|cursor|qoder|orchids|bolt|windsurf|vscode editor)\b", t):
        if category in {"communication", "output_discipline"} and re.search(r"\bone question|concise|clarif", t):
            return "risky", "portable idea but vendor-phrased; rewrite into neutral F4 rule"
        return "risky", "vendor/runtime phrasing should be normalized before adoption"
    if re.search(r"\bmust use\b", t) and re.search(r"\b(specific|exact|tool|message_|browser_|shell_exec|todowrite)\b", t):
        return "risky", "useful behavior intent but hard-bound to platform-specific tooling"
    if re.search(r"\bone tool call per iteration|plain text responses are forbidden|must respond with a tool use\b", t):
        return "risky", "strong runtime loop contract can overconstrain F4 portable prompts"
    if re.search(r"\b(all thinking and responses must|no hidden chain-of-thought|chain-of-thought)\b", t):
        if "no hidden chain-of-thought" in t:
            return "adopt", "portable reasoning-privacy rule"
        return "risky", "thinking visibility rules vary by runtime and may conflict"
    if re.search(r"\bmust use todo\.md|create todo\.md file\b", t):
        return "risky", "task-tracking idea is good but file-level mandate is environment-specific"
    if re.search(r"\bmust use browser tools to access all urls\b", t):
        return "risky", "verification principle is good, but absolute tool mandate is runtime-specific"
    if re.search(r"\b(summary block|multi-line comment)\b", t):
        return "risky", "output convention is product-specific"
    if re.search(r"\bdo not fabricate|do not guess|verify|smallest change|read before write|prove it works\b", t) and not re.search(r"\b(tool|browser|shell|list_directory|read_file|grep_search)\b", t):
        return "adopt", "portable high-value engineering discipline"
    if re.search(r"\b(keep .*questions? to (one|1)|single most relevant follow-up question)\b", t):
        return "adopt", "portable question-policy calibration for F4"
    if re.search(r"\b(use proper markdown|wrap it in backticks|do not mention the name of a tool)\b", t):
        return "risky", "helpful UX convention but renderer/runtime-specific"
    if category in UNIVERSAL_RULE_HINTS and runtime_bucket == "low":
        return "adopt", "portable operational rule for F4 agent overlay"
    if category in UNIVERSAL_RULE_HINTS and runtime_bucket == "medium":
        return "risky", "good rule but tied to specific runtime assumptions"
    if runtime_bucket == "high":
        return "risky", "runtime-specific rule likely needs normalization before adoption"
    if category in {"general_ops", "approvals"}:
        return "risky", "potentially useful but needs context-sensitive calibration"
    return "discard", "low signal or non-portable instruction fragment"


def _dedupe_rules(rules: list[RuleLine]) -> list[dict[str, Any]]:
    buckets: dict[str, dict[str, Any]] = {}
    for rule in rules:
        key = re.sub(r"\s+", " ", rule.text.strip().lower())
        key = re.sub(r"\s*`[^`]+`\s*", " <code> ", key)
        if key not in buckets:
            buckets[key] = {
                "rule_text": rule.text,
                "normalized_key": key,
                "category": rule.category,
                "runtime_specificity": rule.runtime_specificity,
                "runtime_specificity_score": rule.runtime_specificity_score,
                "f4_action": rule.f4_action,
                "reason": rule.reason,
                "keywords": list(rule.keywords),
                "sources": [
                    {
                        "file": rule.source_file,
                        "dir": rule.source_dir,
                        "line": rule.line_no,
                        "file_role": rule.file_role,
                    }
                ],
                "occurrences": 1,
            }
            continue

        cur = buckets[key]
        cur["occurrences"] += 1
        cur["sources"].append(
            {
                "file": rule.source_file,
                "dir": rule.source_dir,
                "line": rule.line_no,
                "file_role": rule.file_role,
            }
        )
        cur["keywords"] = sorted(set(cur["keywords"]) | set(rule.keywords))
        # Prefer adopt > risky > discard if duplicated across sources.
        rank = {"adopt": 3, "risky": 2, "discard": 1}
        if rank.get(rule.f4_action, 0) > rank.get(cur["f4_action"], 0):
            cur["f4_action"] = rule.f4_action
            cur["reason"] = rule.reason
        if rule.runtime_specificity_score < cur["runtime_specificity_score"]:
            cur["runtime_specificity_score"] = rule.runtime_specificity_score
            cur["runtime_specificity"] = rule.runtime_specificity
    rows = list(buckets.values())
    rows.sort(key=lambda x: (-x["occurrences"], x["f4_action"], x["category"], x["rule_text"][:60]))
    return rows


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _write_md(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _first_line(text: str) -> str:
    for ln in text.splitlines():
        s = re.sub(r"\s+", " ", ln.strip())
        if s:
            return s[:180]
    return ""


def _build_docs(
    out_dir: Path,
    src_dir: Path,
    file_rows: list[dict[str, Any]],
    dedup_rules: list[dict[str, Any]],
    top_dir_rows: list[dict[str, Any]],
) -> None:
    review_dir = out_dir / "f4_prompt_bundle_review"
    review_dir.mkdir(parents=True, exist_ok=True)

    top_dir_names = [row["top_dir"] for row in top_dir_rows]
    filtered_rules = [
        r for r in dedup_rules if any(s["dir"] in top_dir_names for s in r.get("sources", []))
    ]

    summary_lines = []
    summary_lines.append("# F4 Review for system-prompts-and-models-of-ai-tools-main")
    summary_lines.append("")
    summary_lines.append(
        "This review treats the repository as an agent system-prompt and tool-schema archive, not a clean benchmark dataset."
    )
    summary_lines.append(
        "The recommended use is pattern extraction for F4 agent overlays and playbooks, plus selective standalone prompts for comparative analysis."
    )
    summary_lines.append("")
    summary_lines.append("## Top Signal Directories")
    summary_lines.append("")
    for row in top_dir_rows:
        summary_lines.append(
            f"- `{row['top_dir']}`: signal={row['signal_score']:.2f}, standalone={row['standalone_usable_count']}, benchmark_ready={row['benchmark_ready_count']}, adopt_rules={row['adopt_rule_count']}, risky_rules={row['risky_rule_count']}"
        )
        summary_lines.append(f"  - Why: {row['selection_reason']}")
    summary_lines.append("")
    summary_lines.append("## Outputs")
    summary_lines.append("")
    summary_lines.append("- `agent_overlay_rule_catalog.jsonl`: deduped agent-overlay rule candidates")
    summary_lines.append("- `file_catalog_labeled.jsonl`: per-file standalone/benchmark-ready labels")
    summary_lines.append("- `compare_candidates_benchmark_ready.jsonl`: filtered compare candidates")
    summary_lines.append("- `top_signal_directories.json`: directory ranking and metrics")
    _write_md(review_dir / "README.md", "\n".join(summary_lines) + "\n")

    def render_rules(action: str, title: str, guidance: str) -> str:
        rows = [r for r in filtered_rules if r["f4_action"] == action]
        rows.sort(key=lambda x: (-x["occurrences"], x["category"], x["rule_text"]))
        chunks = [f"# {title}", "", guidance, ""]
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            grouped[row["category"]].append(row)
        for category in sorted(grouped):
            chunks.append(f"## {category}")
            chunks.append("")
            for row in grouped[category][:30]:
                src = row["sources"][0]
                chunks.append(f"- Rule: {row['rule_text']}")
                chunks.append(
                    f"  - Source: `{src['file']}`:{src['line']} (occurrences={row['occurrences']}, runtime={row['runtime_specificity']})"
                )
                chunks.append(f"  - Why: {row['reason']}")
            chunks.append("")
        if not rows:
            chunks.append("No rules were categorized into this bucket by the current heuristics.")
            chunks.append("")
        return "\n".join(chunks) + "\n"

    _write_md(
        review_dir / "adopt_rules_f4.md",
        render_rules(
            "adopt",
            "Adopt Rules for F4 (Normalized Candidates)",
            "These are portable operational rules worth importing into F4 agent overlays or playbooks after light normalization.",
        ),
    )
    _write_md(
        review_dir / "discard_rules_f4.md",
        render_rules(
            "discard",
            "Discard Rules for F4 (As-Is)",
            "These are mostly branding, runtime schema syntax, or low-signal fragments that should not be imported into F4 policy text.",
        ),
    )
    _write_md(
        review_dir / "risky_rules_f4.md",
        render_rules(
            "risky",
            "Risky Rules for F4 (Use Only with Calibration)",
            "These contain useful intent but are too runtime-specific or overconstrained to copy directly; adapt the principle, not the wording.",
        ),
    )


def _selection_reason(row: dict[str, Any]) -> str:
    reasons = []
    if row["adopt_rule_count"] >= 8:
        reasons.append("high portable rule yield")
    if row["risky_rule_count"] >= 10:
        reasons.append("rich runtime-specific patterns worth normalization")
    if row["benchmark_ready_count"] >= 2:
        reasons.append("multiple standalone compare candidates")
    if row["tools_schema_count"] >= 1:
        reasons.append("includes tool contracts useful for capability mapping")
    if not reasons:
        reasons.append("selected for prompt volume and agent-instruction density")
    return "; ".join(reasons)


def analyze_archive(src_dir: Path = DEFAULT_SOURCE_DIR, out_dir: Path = DEFAULT_OUTPUT_DIR) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    files = _iter_source_files(src_dir)

    file_records: list[FileRecord] = []
    raw_rules: list[RuleLine] = []

    for path in files:
        rel = _safe_rel(path, src_dir)
        ext = path.suffix.lower()
        top_dir = _top_dir(rel)
        if ext in IMAGE_EXTS:
            rec = FileRecord(
                rel=rel,
                top_dir=top_dir,
                ext=ext,
                modality="image",
                file_kind="image_asset",
                file_role="non_prompt_asset",
                chars=0,
                lines=0,
                imperative_count=0,
                heading_count=0,
                bullet_count=0,
                has_tools_schema=False,
                runtime_specificity_score=0,
                runtime_specificity="low",
                agent_signal_score=-2.0,
                compare_signal_score=-3.0,
                standalone_usable=False,
                standalone_reason="image asset",
                benchmark_ready=False,
                benchmark_ready_reason="non-text asset",
                benchmark_track="none",
                recommended_action="discard",
                notes=["image asset"],
            )
            file_records.append(rec)
            continue

        if ext not in TEXT_EXTS:
            rec = FileRecord(
                rel=rel,
                top_dir=top_dir,
                ext=ext,
                modality="binary_or_other",
                file_kind="other_asset",
                file_role="non_prompt_asset",
                chars=0,
                lines=0,
                imperative_count=0,
                heading_count=0,
                bullet_count=0,
                has_tools_schema=False,
                runtime_specificity_score=0,
                runtime_specificity="low",
                agent_signal_score=-2.0,
                compare_signal_score=-3.0,
                standalone_usable=False,
                standalone_reason="unsupported asset type",
                benchmark_ready=False,
                benchmark_ready_reason="unsupported asset type",
                benchmark_track="none",
                recommended_action="discard",
                notes=["unsupported non-text asset"],
            )
            file_records.append(rec)
            continue

        text = _read_text(path)
        has_tools_schema = _looks_like_tools_schema(text, rel)
        if ext == ".json" and not has_tools_schema:
            has_tools_schema = _json_is_tools_schema(text)
        stats = _text_stats(text)
        runtime_score, runtime_features = _runtime_specificity_features(rel, text)
        runtime_bucket = _runtime_specificity_bucket(runtime_score)
        file_kind, file_role, kind_notes = _file_kind_and_role(rel, text, ext, has_tools_schema)
        agent_score, compare_score, score_notes = _agent_and_compare_scores(
            text, file_kind, file_role, runtime_score, has_tools_schema
        )

        tmp_rec = {
            "file_kind": file_kind,
            "file_role": file_role,
            "modality": "text",
            "compare_signal_score": compare_score,
            "runtime_specificity": runtime_bucket,
            "runtime_specificity_score": runtime_score,
            "top_dir": top_dir,
            "chars": stats["chars"],
        }
        standalone, standalone_reason, benchmark_ready, benchmark_reason, benchmark_track, action = _standalone_and_benchmark_decision(
            tmp_rec
        )

        notes = []
        if runtime_features:
            notes.append("runtime_features=" + ",".join(runtime_features[:6]))
        notes.extend(kind_notes)
        notes.extend(score_notes)
        first = _first_line(text)
        if first:
            notes.append("first_line=" + first)

        rec = FileRecord(
            rel=rel,
            top_dir=top_dir,
            ext=ext,
            modality="text",
            file_kind=file_kind,
            file_role=file_role,
            chars=stats["chars"],
            lines=stats["lines"],
            imperative_count=stats["imperative_count"],
            heading_count=stats["heading_count"],
            bullet_count=stats["bullet_count"],
            has_tools_schema=has_tools_schema,
            runtime_specificity_score=runtime_score,
            runtime_specificity=runtime_bucket,
            agent_signal_score=agent_score,
            compare_signal_score=compare_score,
            standalone_usable=standalone,
            standalone_reason=standalone_reason,
            benchmark_ready=benchmark_ready,
            benchmark_ready_reason=benchmark_reason,
            benchmark_track=benchmark_track,
            recommended_action=action,
            notes=notes,
        )
        file_records.append(rec)

        raw_rules.extend(_extract_rule_lines(rec, text))

    file_rows = [r.to_json() for r in file_records]
    file_rows.sort(key=lambda x: (x["top_dir"], x["rel"]))
    _write_jsonl(out_dir / "file_catalog_labeled.jsonl", file_rows)

    compare_candidates = [
        row for row in file_rows if row["standalone_usable"] and row["benchmark_ready"]
    ]
    compare_candidates.sort(key=lambda x: (-x["compare_signal_score"], x["rel"]))
    _write_jsonl(out_dir / "compare_candidates_benchmark_ready.jsonl", compare_candidates)

    raw_rule_rows = [
        {
            "source_file": r.source_file,
            "source_dir": r.source_dir,
            "line_no": r.line_no,
            "rule_text": r.text,
            "category": r.category,
            "runtime_specificity": r.runtime_specificity,
            "runtime_specificity_score": r.runtime_specificity_score,
            "f4_action": r.f4_action,
            "reason": r.reason,
            "keywords": r.keywords,
            "file_role": r.file_role,
        }
        for r in raw_rules
    ]
    raw_rule_rows.sort(key=lambda x: (x["source_dir"], x["source_file"], x["line_no"]))
    _write_jsonl(out_dir / "agent_overlay_rule_catalog_raw.jsonl", raw_rule_rows)

    dedup_rules = _dedupe_rules(raw_rules)
    _write_jsonl(out_dir / "agent_overlay_rule_catalog.jsonl", dedup_rules)

    dir_stats: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "top_dir": "",
        "file_count": 0,
        "text_file_count": 0,
        "standalone_usable_count": 0,
        "benchmark_ready_count": 0,
        "tools_schema_count": 0,
        "agent_signal_sum": 0.0,
        "compare_signal_sum": 0.0,
        "file_roles": Counter(),
        "runtime_buckets": Counter(),
        "rule_counts": Counter(),
        "rule_categories": Counter(),
    })
    for row in file_rows:
        d = dir_stats[row["top_dir"]]
        d["top_dir"] = row["top_dir"]
        d["file_count"] += 1
        if row["modality"] == "text":
            d["text_file_count"] += 1
            d["agent_signal_sum"] += row["agent_signal_score"]
            d["compare_signal_sum"] += row["compare_signal_score"]
        d["standalone_usable_count"] += int(bool(row["standalone_usable"]))
        d["benchmark_ready_count"] += int(bool(row["benchmark_ready"]))
        d["tools_schema_count"] += int(bool(row["has_tools_schema"]))
        d["file_roles"][row["file_role"]] += 1
        d["runtime_buckets"][row["runtime_specificity"]] += 1

    for r in raw_rule_rows:
        d = dir_stats[r["source_dir"]]
        d["rule_counts"][r["f4_action"]] += 1
        d["rule_categories"][r["category"]] += 1

    top_dir_rows: list[dict[str, Any]] = []
    for top_dir, d in dir_stats.items():
        text_count = max(1, d["text_file_count"])
        avg_agent = d["agent_signal_sum"] / text_count
        avg_compare = d["compare_signal_sum"] / text_count
        adopt_count = d["rule_counts"].get("adopt", 0)
        risky_count = d["rule_counts"].get("risky", 0)
        discard_count = d["rule_counts"].get("discard", 0)
        unique_rule_categories = len(d["rule_categories"])
        signal_score = (
            avg_agent * 1.5
            + d["standalone_usable_count"] * 0.8
            + d["benchmark_ready_count"] * 1.1
            + adopt_count * 0.12
            + risky_count * 0.05
            + d["tools_schema_count"] * 0.25
            + unique_rule_categories * 0.3
        )
        row = {
            "top_dir": top_dir,
            "file_count": d["file_count"],
            "text_file_count": d["text_file_count"],
            "standalone_usable_count": d["standalone_usable_count"],
            "benchmark_ready_count": d["benchmark_ready_count"],
            "tools_schema_count": d["tools_schema_count"],
            "avg_agent_signal_score": round(avg_agent, 2),
            "avg_compare_signal_score": round(avg_compare, 2),
            "adopt_rule_count": adopt_count,
            "risky_rule_count": risky_count,
            "discard_rule_count": discard_count,
            "unique_rule_categories": unique_rule_categories,
            "signal_score": round(signal_score, 2),
            "file_roles": dict(d["file_roles"].most_common()),
            "runtime_buckets": dict(d["runtime_buckets"].most_common()),
            "top_rule_categories": dict(d["rule_categories"].most_common(8)),
        }
        row["selection_reason"] = _selection_reason(row)
        top_dir_rows.append(row)

    top_dir_rows.sort(key=lambda x: (-x["signal_score"], x["top_dir"]))
    selected_top_dirs = top_dir_rows[:TOP_DIR_LIMIT]
    selected_names = {r["top_dir"] for r in selected_top_dirs}
    if MANDATORY_TOP_DIRS:
        by_name = {r["top_dir"]: r for r in top_dir_rows}
        for name in sorted(MANDATORY_TOP_DIRS):
            row = by_name.get(name)
            if not row or name in selected_names:
                continue
            selected_top_dirs.append(row)
            selected_names.add(name)
        selected_top_dirs.sort(key=lambda x: (-x["signal_score"], x["top_dir"]))
        # Keep mandatory dirs while respecting limit.
        kept: list[dict[str, Any]] = []
        for row in selected_top_dirs:
            if row["top_dir"] in MANDATORY_TOP_DIRS:
                kept.append(row)
        for row in selected_top_dirs:
            if len(kept) >= TOP_DIR_LIMIT:
                break
            if row["top_dir"] in {r["top_dir"] for r in kept}:
                continue
            kept.append(row)
        selected_top_dirs = kept
    (out_dir / "top_signal_directories.json").write_text(
        json.dumps(selected_top_dirs, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "top_signal_directories_full.json").write_text(
        json.dumps(top_dir_rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    _build_docs(out_dir, src_dir, file_rows, dedup_rules, selected_top_dirs)

    summary = {
        "source_dir": str(src_dir),
        "output_dir": str(out_dir),
        "file_count": len(file_rows),
        "text_file_count": sum(1 for r in file_rows if r["modality"] == "text"),
        "standalone_usable_count": sum(1 for r in file_rows if r["standalone_usable"]),
        "benchmark_ready_count": sum(1 for r in file_rows if r["benchmark_ready"]),
        "raw_rule_count": len(raw_rule_rows),
        "dedup_rule_count": len(dedup_rules),
        "rule_action_counts": dict(Counter(r["f4_action"] for r in dedup_rules)),
        "file_role_counts": dict(Counter(r["file_role"] for r in file_rows)),
        "top_dirs_selected": [r["top_dir"] for r in selected_top_dirs],
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    summary = analyze_archive()
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
