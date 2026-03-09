# AGENTS.md (f4_prompt_compiler_mvp)

## F5 Operating Rule
- This project runs the Rev F5 prompt-compiler workflow.
- Always load `SYSTEM_PROMPT.md` and `META_PROMPT_ARCHITECT_F5.md` at the start.
- Keep DATA and INSTRUCTIONS separated.
- Treat unknown capability as unavailable.
- Return only one final production prompt.

## Codex Team Orchestration
- If `.codex/config.toml` defines roles, follow this sequence only:
`orchestrator -> analyst -> strategist -> composer -> redteam -> compiler`
- Do not run `Architect/Diverger/Critic/Refiner/Judge` loop unless explicitly requested by the user.
- Hide intermediate analysis, scores, and handoff notes from final user output.

## Multi-Agent Modes (CLI Engine)
- `codex_team`: single pipeline with one selected variant and one red-team/refine pass. (default)
- `portfolio`: multi-candidate planning/scoring loop, then select one by `judge_total`.
- `native8`: 8-agent forge lane(E1/E2/E3/W1/E4/M1/W2/O) simulated on current runtime.

## Runtime Flags
- `--multi-agent`: enable multi-agent path.
- `--multi-agent-mode codex_team|portfolio`: choose orchestration strategy.
- `--multi-agent-candidates N`: candidate count for `portfolio` mode (2-8).
- `--f5-strict-contract`: enforce F5 contract defaults (including `STRUCTURED_4BLOCK` output mode). (default on)
- `--no-f5-strict-contract`: disable strict-contract override when needed.

## Quick Start
```bash
cd /root/work/f4_prompt_compiler_mvp
PYTHONPATH=src python3 -m mpa_f5.cli compile \
  --request "요청문" \
  --target-model-family GPT \
  --multi-agent \
  --multi-agent-mode codex_team \
  --f5-strict-contract \
  --json
```

## Verification Points
- `prompt_ir.multi_agent_trace.enabled == true`
- `prompt_ir.multi_agent_trace.mode` is `codex_team` or `portfolio`
- `prompt_ir.source_of_truth_check.ok == true`
- `prompt_ir` includes F5 core fields plus:
`dynamic_examples_policy`, `self_check_spec`, `tool_contract`, `recovery_signature`, `policy_trace_min`
