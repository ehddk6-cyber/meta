Architecture Overview
- Target: meta repository (PromptBench DSPy based) located at repo root. Primary focus is on meta prompt compilation and template gallery.
- Core Modules (in src/):
  - meta_prompt_engine.py: Orchestrates LM management, compilation, metric evaluation, artifact registry. Acts as facade for compile/run cycle.
  - meta_prompt_factory.py: CLI orchestrator for DSPy meta-prompt compilation; builds CompileConfig and runs compile_once; handles progress dashboards.
  - template_gallery.py: Manages a gallery of pre-compiled templates; supports load/save, search, filter, usage stats, and persistence to disk.
  - registry.py: Artifact and prompt registry; records metadata for artifacts and templates; provides lookup/filter utilities.
  - config_manager.py / lm_utils.py / optimizers.py / evaluator.py (and other supporting modules under src):
    - config_manager.py: Central LM/api config objects and validation helpers.
    - lm_utils.py: LM/Model management helpers, environment-based defaults.
    - optimizers.py: Build/compile-time optimizers for prompts.
    - metrics.py, signatures.py: Quality scoring and prompt generation interfaces.
  - supporting utilities: batch_compiler.py, profiler.py, progress.py, ab_testing.py, etc.
- Data Flow (simplified):
  1) User/CLI triggers compile via MetaPromptFactory or MetaPromptEngine.
  2) Config LMManager creates/loads LM configuration; CompileConfig built with selected optimizer and options.
  3) Optimizer builds prompts; a Prompts pipeline (MetaPromptGenerator or AgentPromptGenerator) compiles to an ArtifactRecord.
  4) Compiled artifacts saved to artifacts_dir; metadata recorded in registry.
  5) generate path then used by inference/llm calls or offline inference.
- Runtime/environment considerations:
  - API keys are read from environment variables like PRIMARY_API_KEY, GEMINI_API_KEY, and others across modules. Sensitive keys should be managed via environment/config, not committed.
  - External MVP components under external/ may depend on system-level tools (ollama, docker, etc.).

Notes
- This document is a starter architecture reference. If you want, we can generate a visual diagram (Graphviz/Mermaid) from an import graph.
