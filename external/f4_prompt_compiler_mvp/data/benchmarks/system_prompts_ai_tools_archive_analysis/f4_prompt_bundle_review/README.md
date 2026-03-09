# F4 Review for system-prompts-and-models-of-ai-tools-main

This review treats the repository as an agent system-prompt and tool-schema archive, not a clean benchmark dataset.
The recommended use is pattern extraction for F4 agent overlays and playbooks, plus selective standalone prompts for comparative analysis.

## Top Signal Directories

- `Manus Agent Tools & Prompt`: signal=18.58, standalone=3, benchmark_ready=0, adopt_rules=2, risky_rules=74
  - Why: rich runtime-specific patterns worth normalization; includes tool contracts useful for capability mapping
- `Open Source prompts`: signal=49.69, standalone=7, benchmark_ready=3, adopt_rules=39, risky_rules=329
  - Why: high portable rule yield; rich runtime-specific patterns worth normalization; multiple standalone compare candidates
- `VSCode Agent`: signal=47.87, standalone=9, benchmark_ready=5, adopt_rules=4, risky_rules=353
  - Why: rich runtime-specific patterns worth normalization; multiple standalone compare candidates
- `Anthropic`: signal=45.97, standalone=4, benchmark_ready=1, adopt_rules=12, risky_rules=443
  - Why: high portable rule yield; rich runtime-specific patterns worth normalization; includes tool contracts useful for capability mapping
- `Cursor Prompts`: signal=40.71, standalone=6, benchmark_ready=4, adopt_rules=2, risky_rules=272
  - Why: rich runtime-specific patterns worth normalization; multiple standalone compare candidates; includes tool contracts useful for capability mapping
- `Google`: signal=36.28, standalone=3, benchmark_ready=1, adopt_rules=2, risky_rules=236
  - Why: rich runtime-specific patterns worth normalization
- `Qoder`: signal=36.19, standalone=3, benchmark_ready=3, adopt_rules=2, risky_rules=223
  - Why: rich runtime-specific patterns worth normalization; multiple standalone compare candidates
- `Comet Assistant`: signal=31.11, standalone=1, benchmark_ready=0, adopt_rules=3, risky_rules=242
  - Why: rich runtime-specific patterns worth normalization; includes tool contracts useful for capability mapping

## Outputs

- `agent_overlay_rule_catalog.jsonl`: deduped agent-overlay rule candidates
- `file_catalog_labeled.jsonl`: per-file standalone/benchmark-ready labels
- `compare_candidates_benchmark_ready.jsonl`: filtered compare candidates
- `top_signal_directories.json`: directory ranking and metrics
