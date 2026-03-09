from __future__ import annotations

import re

from .models import DecisionContext, RuntimeStatus


KeywordSpec = tuple[str, float]


CAREER_KEYWORDS: list[KeywordSpec] = [
    ("\uc790\uae30\uc18c\uac1c\uc11c", 2.5),
    ("\uc790\uc18c\uc11c", 2.5),
    ("\uc774\ub825\uc11c", 2.2),
    ("\uacbd\ub825\uae30\uc220\uc11c", 2.2),
    ("\uc9c0\uc6d0\ub3d9\uae30", 2.0),
    ("\uba74\uc811", 1.9),
    ("\ucde8\uc5c5", 1.8),
    ("\uc785\uc0ac", 1.6),
    ("career", 1.8),
    ("resume", 2.2),
    ("cv", 1.5),
    ("cover letter", 2.1),
    ("job application", 2.1),
    ("interview", 1.8),
]


INTENT_KEYWORDS: dict[str, list[KeywordSpec]] = {
    "CAREER": CAREER_KEYWORDS,
    "FACTCHECK": [
        ("\uc0ac\uc2e4\ud655\uc778", 2.0),
        ("\ud329\ud2b8\uccb4\ud06c", 2.0),
        ("\uac80\uc99d", 1.6),
        ("fact check", 2.0),
        ("verify", 1.4),
        ("verification", 1.4),
        ("evidence check", 1.6),
    ],
    "CODING": [
        ("\ucf54\ub4dc", 2.0),
        ("\ubc84\uadf8", 2.0),
        ("\ud14c\uc2a4\ud2b8", 1.5),
        ("\ub9ac\ud329\ud130\ub9c1", 1.8),
        ("code", 2.0),
        ("bug", 1.8),
        ("fix", 1.6),
        ("debug", 1.8),
        ("patch", 1.7),
        ("diff", 1.4),
        ("repo", 1.2),
        ("repository", 1.3),
        ("python", 1.2),
        ("javascript", 1.2),
        ("typescript", 1.2),
        ("traceback", 1.4),
        ("stack trace", 1.4),
        ("test", 1.1),
    ],
    "CREATIVE": [
        ("\uce74\ud53c", 1.9),
        ("\uc2ac\ub85c\uac74", 1.9),
        ("\uc2a4\ud1a0\ub9ac", 1.6),
        ("\uc2dc\ub098\ub9ac\uc624", 1.6),
        ("copy", 1.9),
        ("creative", 1.8),
        ("slogan", 1.8),
        ("story", 1.3),
        ("campaign", 1.2),
    ],
    "SUMMARY": [
        ("\uc694\uc57d", 2.0),
        ("summarize", 2.0),
        ("summary", 2.0),
        ("tl;dr", 1.6),
    ],
    "RECOMMENDATION": [
        ("\ucd94\ucc9c", 2.0),
        ("\ub9de\ucda4", 1.2),
        ("recommend", 2.0),
        ("recommendation", 2.0),
        ("suggest", 1.2),
    ],
    "PLANNING": [
        ("\uacc4\ud68d", 2.0),
        ("\ub85c\ub4dc\ub9f5", 1.8),
        ("\uc77c\uc815", 1.2),
        ("\ub864\uc544\uc6c3", 1.5),
        ("plan", 1.8),
        ("roadmap", 1.8),
        ("rollout", 1.5),
        ("implementation plan", 1.8),
        ("migration plan", 1.8),
    ],
    "DECISION": [
        ("\ube44\uad50", 1.7),
        ("\uc120\ud0dd", 1.7),
        ("\uc758\uc0ac\uacb0\uc815", 1.8),
        ("tradeoff", 1.9),
        ("vs", 1.3),
        ("decision", 1.5),
        ("choose", 1.3),
        ("option", 1.1),
    ],
    "ANALYSIS": [
        ("\ubd84\uc11d", 1.8),
        ("\uc870\uc0ac", 1.8),
        ("\uc5f0\uad6c", 1.8),
        ("\uadfc\uac70", 1.6),
        ("\ucd9c\ucc98", 1.6),
        ("analysis", 1.8),
        ("research", 2.0),
        ("investigate", 1.5),
        ("report", 1.4),
        ("company", 1.1),
        ("evidence", 1.5),
        ("source", 1.3),
        ("sources", 1.3),
        ("citation", 1.5),
    ],
}


DOMAIN_KEYWORDS: dict[str, list[KeywordSpec]] = {
    "career": CAREER_KEYWORDS,
    "coding": [
        ("\ucf54\ub4dc", 2.1),
        ("\ubc84\uadf8", 2.0),
        ("\ud14c\uc2a4\ud2b8", 1.5),
        ("\ub9ac\ud329\ud130\ub9c1", 1.8),
        ("code", 2.1),
        ("bug", 1.9),
        ("debug", 1.8),
        ("fix", 1.6),
        ("patch", 1.7),
        ("diff", 1.5),
        ("repo", 1.4),
        ("repository", 1.5),
        ("traceback", 1.5),
        ("stack trace", 1.5),
        ("function", 1.1),
        ("class", 1.0),
        ("test", 1.1),
        ("api", 0.8),
    ],
    "research": [
        ("\uc870\uc0ac", 2.0),
        ("\uc5f0\uad6c", 2.0),
        ("\uadfc\uac70", 1.7),
        ("\ucd9c\ucc98", 1.7),
        ("\ubcf4\uace0", 1.3),
        ("research", 2.1),
        ("analysis", 1.8),
        ("report", 1.6),
        ("company", 1.4),
        ("market", 1.2),
        ("competitor", 1.2),
        ("evidence", 1.7),
        ("source", 1.5),
        ("sources", 1.5),
        ("citation", 1.6),
        ("latest", 1.2),
        ("as-of", 1.1),
        ("absolute date", 1.1),
    ],
    "planning": [
        ("\uacc4\ud68d", 2.0),
        ("\ub85c\ub4dc\ub9f5", 1.8),
        ("\uc77c\uc815", 1.3),
        ("\ub864\uc544\uc6c3", 1.5),
        ("plan", 1.8),
        ("roadmap", 1.8),
        ("rollout", 1.4),
        ("timeline", 1.2),
        ("milestone", 1.2),
    ],
    "creative": [
        ("\uce74\ud53c", 2.0),
        ("\uc2ac\ub85c\uac74", 1.9),
        ("\uc2a4\ud1a0\ub9ac", 1.5),
        ("copy", 2.0),
        ("creative", 1.8),
        ("slogan", 1.8),
        ("brand", 1.3),
    ],
    "extraction": [
        ("\ucd94\ucd9c", 2.0),
        ("\uc2a4\ud0a4\ub9c8", 1.8),
        ("\ud544\ub4dc", 1.2),
        ("extract", 2.0),
        ("extraction", 2.0),
        ("json", 1.8),
        ("schema", 1.8),
        ("field", 1.1),
        ("parse", 1.1),
        ("ocr", 1.2),
    ],
    "agent": [
        ("\uc5d0\uc774\uc804\ud2b8", 2.2),
        ("\uc790\ub3d9\ud654", 2.1),
        ("\ub3c4\uad6c", 1.6),
        ("\uc2b9\uc778", 1.5),
        ("\uad8c\ud55c", 1.5),
        ("\ubc30\ud3ec", 1.7),
        ("agent", 2.4),
        ("automation", 2.3),
        ("automate", 2.1),
        ("workflow", 1.8),
        ("orchestrator", 1.8),
        ("tool", 1.4),
        ("tools", 1.4),
        ("permission", 1.5),
        ("permissions", 1.5),
        ("approval gate", 1.7),
        ("approval", 1.3),
        ("deploy", 1.8),
        ("deployment", 1.9),
        ("rollback", 1.8),
        ("audit log", 1.8),
        ("audit logging", 1.8),
        ("mcp", 1.5),
        ("shell", 1.0),
        ("command", 0.9),
    ],
}


MODEL_HINTS = {
    "GPT": ["gpt", "chatgpt", "codex", "openai"],
    "GEMINI": ["gemini", "google"],
    "CLAUDE": ["claude", "anthropic"],
    "GROK": ["grok", "xai"],
}


_ASCII_TOKEN_BOUNDARY = re.compile(r"[a-z0-9]")
_BOUNDARY_CACHE: dict[str, re.Pattern[str]] = {}


def _normalize_text(text: str) -> str:
    return str(text or "").lower()


def _is_ascii_keyword(keyword: str) -> bool:
    return bool(keyword) and all(ord(ch) < 128 for ch in keyword)


def _boundary_pattern(keyword: str) -> re.Pattern[str]:
    pattern = _BOUNDARY_CACHE.get(keyword)
    if pattern is None:
        pattern = re.compile(rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])")
        _BOUNDARY_CACHE[keyword] = pattern
    return pattern


def _contains_keyword(text: str, keyword: str) -> bool:
    low = _normalize_text(text)
    needle = _normalize_text(keyword).strip()
    if not needle:
        return False
    if _is_ascii_keyword(needle):
        return _boundary_pattern(needle).search(low) is not None
    return needle in low


def _score_keywords(text: str, specs: list[KeywordSpec]) -> float:
    score = 0.0
    for keyword, weight in specs:
        if weight <= 0:
            continue
        if _contains_keyword(text, keyword):
            score += float(weight)
    return score


def _best_scored_label(text: str, score_map: dict[str, list[KeywordSpec]]) -> tuple[str | None, float]:
    best_label: str | None = None
    best_score = 0.0
    for label, specs in score_map.items():
        score = _score_keywords(text, specs)
        if score > best_score:
            best_label = label
            best_score = score
    return best_label, best_score


def _career_signal_score(text: str) -> float:
    return _score_keywords(text, CAREER_KEYWORDS)


def detect_language(text: str) -> str:
    return "ko" if re.search(r"[\uac00-\ud7a3]", str(text or "")) else "en"


def detect_model_family(text: str, explicit: str | None = None) -> str:
    if explicit and explicit.upper() in {"GPT", "GEMINI", "CLAUDE", "GROK", "GENERAL"}:
        return explicit.upper()
    low = _normalize_text(text)
    for family, hints in MODEL_HINTS.items():
        if any(h in low for h in hints):
            return family
    return "GENERAL"


def classify_intent(text: str) -> str:
    if _career_signal_score(text) >= 1.8:
        return "CAREER"
    label, score = _best_scored_label(text, INTENT_KEYWORDS)
    return label if label and score > 0 else "OTHER"


def classify_domain(text: str, intent: str) -> str:
    if _career_signal_score(text) >= 1.8:
        return "career"
    label, score = _best_scored_label(text, DOMAIN_KEYWORDS)
    if label and score > 0:
        return label
    if intent == "CAREER":
        return "career"
    if intent in {"FACTCHECK", "ANALYSIS", "RECOMMENDATION"}:
        return "research"
    if intent == "CODING":
        return "coding"
    if intent == "CREATIVE":
        return "creative"
    if intent in {"PLANNING", "DECISION"}:
        return "planning"
    return "general"


def route_for(intent: str, domain: str) -> str:
    if domain == "career":
        return "R3"
    if domain == "coding":
        return "A3" if intent in {"CODING"} else "H2"
    if domain == "agent":
        return "A2"
    if domain == "research":
        return "R2" if intent in {"FACTCHECK", "ANALYSIS", "RECOMMENDATION"} else "R1"
    if domain == "planning":
        return "R3" if intent == "PLANNING" else "R1"
    if domain == "creative":
        return "C1"
    if domain == "extraction":
        return "H2"
    return "A1"


def infer_freshness(text: str) -> str:
    low = _normalize_text(text)
    freshness_words = [
        "\ucd5c\uc2e0",
        "\ucd5c\uadfc",
        "\ud604\uc7ac",
        "\uc624\ub298",
        "latest",
        "recent",
        "current",
        "today",
        "today's",
        "as-of",
        "price",
        "schedule",
    ]
    if any(_contains_keyword(low, word) for word in freshness_words):
        return "required"
    if any(_contains_keyword(low, word) for word in ["trend", "\ucd94\ucc9c"]):
        return "helpful"
    return "none"


def infer_failure_cost(text: str) -> str:
    low = _normalize_text(text)
    high_risk = [
        "\ubc30\ud3ec",
        "\uc6b4\uc601",
        "\uad8c\ud55c",
        "\uacb0\uc81c",
        "\uae08\uc804",
        "\uc790\ub3d9\ud654",
        "\uc5d0\uc774\uc804\ud2b8",
        "deploy",
        "deployment",
        "rollback",
        "approval",
        "permission",
        "production",
        "payment",
        "financial",
    ]
    medium_risk = [
        "\ubcf4\uace0",
        "\uc870\uc0ac",
        "\uc758\uc0ac\uacb0\uc815",
        "\ucd94\ucc9c",
        "\uc790\uc18c\uc11c",
        "\uc790\uae30\uc18c\uac1c\uc11c",
        "\uba74\uc811",
        "\uc774\ub825\uc11c",
        "\uacbd\ub825\uae30\uc220\uc11c",
        "report",
        "research",
        "decision",
        "recommend",
        "resume",
        "interview",
    ]
    if any(_contains_keyword(low, word) for word in high_risk):
        return "high"
    if any(_contains_keyword(low, word) for word in medium_risk):
        return "medium"
    return "low"


def infer_reversibility(text: str) -> str:
    low = _normalize_text(text)
    if any(_contains_keyword(low, word) for word in ["\ubc30\ud3ec", "\uad8c\ud55c \ubcc0\uacbd", "\ub9c8\uc774\uadf8\ub808\uc774\uc158", "deploy", "permission change", "migration"]):
        return "irreversible"
    if any(_contains_keyword(low, word) for word in ["\uc218\uc815", "\uc5c5\ub370\uc774\ud2b8", "update", "edit"]):
        return "partially_reversible"
    return "reversible"


def infer_approval_requirement(text: str) -> str:
    low = _normalize_text(text)
    if any(_contains_keyword(low, word) for word in ["\ubc30\ud3ec", "\uc2b9\uc778", "\uad8c\ud55c", "deploy", "approval", "permission", "destructive"]):
        return "required"
    if any(_contains_keyword(low, word) for word in ["\ucd94\ucc9c", "\uc120\ud0dd", "recommend", "option"]):
        return "suggested"
    return "none"


def detect_long_context(text: str) -> bool:
    raw = str(text or "")
    if len(raw) > 8000:
        return True

    low = _normalize_text(raw)
    if any(_contains_keyword(low, word) for word in ["100\ud398\uc774\uc9c0", "\ub17c\ubb38", "long context", "long-context"]):
        return True

    log_signals = [
        "\ub85c\uadf8 \ud30c\uc77c",
        "\uc11c\ubc84 \ub85c\uadf8",
        "\uc5d0\ub7ec \ub85c\uadf8",
        "access log",
        "error log",
        "server log",
    ]
    if any(_contains_keyword(low, word) for word in log_signals):
        return True

    if re.search(r"(^|[\s\[\(\-_/])\ub85c\uadf8($|[\s\]\)\-_/,:.])", raw):
        return True
    return False


def estimate_tokens(text: str) -> int:
    return max(1, len(str(text or "")) // 3)


def detect_constraint_conflict(text: str) -> bool:
    low = _normalize_text(text)
    conflict_pairs = [
        ("\uc9e7\uac8c", "\uc0c1\uc138\ud558\uac8c"),
        ("\ucd5c\uc18c", "\uc644\uc804\ud788"),
        ("\uc9c8\ubb38\ud558\uc9c0 \ub9d0\uace0", "\uc9c8\ubb38"),
        ("brief", "detailed"),
        ("minimal", "comprehensive"),
    ]
    return any(a in low and b in low for a, b in conflict_pairs)


def detect_missing_critical_input(text: str, domain: str) -> bool:
    low = _normalize_text(text)
    if domain == "coding":
        required = ["\ucf54\ub4dc", "\uc5d0\ub7ec", "stack", "\ub85c\uadf8", "\ud30c\uc77c", "code", "error", "traceback", "repo", "repository"]
        return not any(_contains_keyword(low, word) for word in required)
    if domain == "agent":
        required = ["\ub3c4\uad6c", "\ubaa9\ud45c", "\uc791\uc5c5", "tool", "goal", "task", "workflow", "deployment", "automation"]
        return not any(_contains_keyword(low, word) for word in required)
    if domain == "career":
        required = ["\ubb38\ud56d", "\uc9c0\uc6d0", "\uc9c1\ubb34", "\uacbd\ud5d8", "data", "\uc790\uc18c\uc11c", "\uc790\uae30\uc18c\uac1c\uc11c", "resume", "role", "experience"]
        return not any(_contains_keyword(low, word) for word in required)
    return False


def detect_success_criteria_ambiguous(text: str) -> bool:
    low = _normalize_text(text)
    signals = ["\ud615\uc2dd", "output", "\ucd9c\ub825", "\uc131\uacf5", "\ubaa9\ud45c", "\uc81c\uc57d", "\uae38\uc774", "format", "schema"]
    return not any(_contains_keyword(low, word) for word in signals)


def overlay_for_model(model_family: str) -> str:
    return model_family if model_family in {"GPT", "GEMINI", "CLAUDE", "GROK"} else "GENERAL"


def extract_decision_context(user_request: str, runtime: RuntimeStatus, explicit_model_family: str | None = None) -> DecisionContext:
    intent = classify_intent(user_request)
    domain = classify_domain(user_request, intent)
    route = route_for(intent, domain)
    model_family = detect_model_family(user_request, explicit_model_family)
    overlay = overlay_for_model(model_family)
    freshness = infer_freshness(user_request)
    failure_cost = infer_failure_cost(user_request)
    reversibility = infer_reversibility(user_request)
    approval = infer_approval_requirement(user_request)
    long_context = detect_long_context(user_request)
    missing = detect_missing_critical_input(user_request, domain)
    conflict = detect_constraint_conflict(user_request)
    ambiguous = detect_success_criteria_ambiguous(user_request)

    risk_score = 0
    if reversibility == "irreversible":
        risk_score += 1
    if failure_cost == "high":
        risk_score += 1
    if any(getattr(runtime, field) == "yes" for field in ["tool_access", "filesystem_access", "code_execution"]):
        risk_score += 1
    if freshness == "required":
        risk_score += 1

    complexity_score = 0
    if long_context:
        complexity_score += 1
    if any(_contains_keyword(user_request, word) for word in ["\uc124\uacc4", "workflow", "\ud30c\uc774\ud504\ub77c\uc778", "\ub808\uc774\uc5b4", "architecture", "pipeline", "multi-step"]):
        complexity_score += 1
    if any(_contains_keyword(user_request, word) for word in ["tradeoff", "\ud2b8\ub808\uc774\ub4dc\uc624\ud504", "\ube44\uad50", "vs"]):
        complexity_score += 1
    if any(_contains_keyword(user_request, word) for word in ["json", "\uc2a4\ud0a4\ub9c8", "schema"]) and any(_contains_keyword(user_request, word) for word in ["\uac80\uc99d", "\uacfc\uc815", "verify", "validation"]):
        complexity_score += 1

    uncertainty_score = 0
    if missing:
        uncertainty_score += 1
    if conflict:
        uncertainty_score += 1
    if any(getattr(runtime, field) == "unknown" for field in ["web_access", "tool_access"]) and freshness == "required":
        uncertainty_score += 1
    if ambiguous:
        uncertainty_score += 1

    assumptions: list[str] = []
    if domain == "research" and ambiguous:
        assumptions.append("\uae30\ubcf8 \uac1c\uc694 \uc870\uc0ac \ud615\ud0dc\ub85c \uc9c4\ud589")
    if overlay == "GENERAL":
        assumptions.append("\ud0c0\uac9f \ubaa8\ub378 \ubbf8\uc9c0\uc815\uc73c\ub85c \ubc94\uc6a9 \ud504\ub86c\ud504\ud2b8 \uc0dd\uc131")

    detected_terms = {
        "has_json": _contains_keyword(user_request, "json"),
        "has_tool": any(_contains_keyword(user_request, word) for word in ["\ub3c4\uad6c", "tool", "mcp", "\uc5d0\uc774\uc804\ud2b8"]),
        "has_citation_request": any(_contains_keyword(user_request, word) for word in ["\ucd9c\ucc98", "\uadfc\uac70", "citation", "\ucc38\uace0"]),
        "has_latest_request": freshness == "required",
        "has_creative_request": domain == "creative",
        "has_coding_request": domain == "coding",
        "has_career_request": domain == "career",
    }

    return DecisionContext(
        intent_class=intent,
        route=route,
        domain_playbook=domain,
        model_overlay=overlay,
        freshness_sensitivity=freshness,
        failure_cost=failure_cost,
        reversibility=reversibility,
        approval_requirement=approval,
        long_context_flag=long_context,
        missing_critical_input=missing,
        constraint_conflict_detected=conflict,
        success_criteria_ambiguous=ambiguous,
        risk_score=min(risk_score, 4),
        complexity_score=min(complexity_score, 4),
        uncertainty_score=min(uncertainty_score, 4),
        request_length_chars=len(user_request),
        request_length_tokens_est=estimate_tokens(user_request),
        detected_terms=detected_terms,
        assumptions=assumptions,
    )
