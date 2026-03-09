# F5 Prompt Compiler MVP - AI Project Brief

## 1) Project Purpose
This project compiles user requests into production-ready prompts, runs/evaluates them, and learns strategy selections over time.

Core loop:
1. `compile` user request into prompt candidates
2. select final prompt (single output)
3. run (provider/manual)
4. evaluate (auto/human)
5. train policy stats

---

## 2) High-Level Architecture (for AI Agents)

```mermaid
flowchart TD
    U[User Request] --> C[CLI/Web: mpa-f5]
    C --> D[Decision Context Extraction]
    D --> P[Policy Selection\nvariant/strictness/output_mode/question_mode]
    P --> MA{multi-agent enabled?}

    MA -- yes --> A[Architect]
    A --> V[Diverger: candidate plans]
    V --> R[Render candidates]
    R --> CR[Critic: risk scoring]
    CR --> RF[Refiner: one rewrite]
    RF --> J[Judge: pick one\njudge_total = total - critic_risk]

    MA -- no --> S[Single-path variants]
    S --> J

    J --> F[Final Prompt]
    F --> RUN[run/manual-run]
    RUN --> EVAL[auto eval + optional human eval]
    EVAL --> STORE[(data/*.jsonl)]
    STORE --> TRAIN[train-policy]
    TRAIN --> P
```

---

## 3) Runtime Orchestration Roles
When team orchestration is used (`.codex`):

1. `orchestrator`
2. `analyst`
3. `strategist`
4. `composer`
5. `redteam`
6. `compiler`

Rule: user-visible output must be only one final production prompt.

Reference:
- `AGENTS.md`
- `.codex/config.toml`
- `.codex/agents/*.toml`

---

## 4) Source of Truth Files
- Main system prompt: `SYSTEM_PROMPT.md`
- Rules/ops guide: `AGENTS.md`
- Compiler engine: `src/mpa_f4/compiler.py`
- CLI entry: `src/mpa_f4/cli.py` (also wrapped by `src/mpa_f5/cli.py`)
- Compare benchmark: `src/mpa_f4/compare.py`
- Web UI: `src/mpa_f4/streamlit_app.py`
- Data logs: `data/sessions.jsonl`, `data/evaluations.jsonl`, `data/policy_stats.json`

---

## 5) F5 + Backward Compatibility
Current state:
- default naming/runtime: **F5** (`mpa-f5`, `F5PromptCompiler`, `f5-mvp-1`)
- backward compatibility retained: **F4 aliases/keys** still accepted (`mpa-f4`, legacy compare fields/options)

Why this matters:
- New agents should use F5 terms by default.
- Legacy automation/scripts should still run without breakage.

---

## 6) CLI Commands (AI-safe quick reference)

```bash
# Compile (multi-agent)
PYTHONPATH=src python3 -m mpa_f5.cli compile \
  --request "요청문" \
  --target-model-family GPT \
  --multi-agent \
  --multi-agent-candidates 4 \
  --json

# Compare (human prompt vs F5)
PYTHONPATH=src python3 -m mpa_f5.cli compare \
  --compare-file /path/to/compare.jsonl \
  --provider mock \
  --model mock-echo \
  --multi-agent \
  --multi-agent-candidates 4 \
  --save-report
```

---

## 7) Prompt-Quality Contracts (important)
The compiler enforces these recurring principles:
- DATA vs INSTRUCTION separation
- unknown capability => unavailable
- avoid unsupported capability claims
- no private scratchpad exposure
- preserve constraints and output schema
- tie-breaker favors shorter prompt if quality is comparable

---

## 8) How AI Agents Should Work in This Repo
1. Read `SYSTEM_PROMPT.md` + `AGENTS.md` first.
2. Assume F5 naming unless legacy compatibility is required.
3. Keep edits minimal and reversible.
4. For benchmark claims, use `compare` outputs and report files in `data/compare_benchmarks/`.
5. Do not claim capabilities not defined by runtime flags or official docs.

---

## 9) Suggested Explanation Template (for other AIs)
Use this short structure when describing this project:
1. What it does: prompt compilation + evaluation + policy learning
2. How it works: multi-agent candidate generation/risk scoring/judging
3. Where logic lives: compiler/cli/compare/system prompt
4. How to run: compile + compare commands
5. Safety/quality rules: data boundary, capability limits, no hidden CoT

