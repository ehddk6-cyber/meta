# Test Plan (Phase 5)

- Objectives
- Ensure core functionality remains correct across the meta prompt pipeline; improve test coverage for critical paths.
- Scope
- Units: config/LM management, prompt generation, compilation, artifact registry; Integration: compile path + generate path, cache, and gallery usage.

- Prerequisites
- Install dependencies from requirements.txt; ensure environment variables for API keys are safe (use dummy keys in tests).

- Test Suite Outline
- 1) Unit tests for config_manager.py: validate LMConfig creation and validation paths
- 2) Unit tests for template_gallery.py: load/save, list/filter, usage recording
- 3) Unit tests for registry.py: artifact records and metadata handling
- 4) Integration tests for compile path: ensure compile returns path to artifact and saves it
- 5) Integration tests for generate path (offline mode if available): ensure InferenceResult is produced
- 6) End-to-end test: minimal flow from compile to registry update

- Coverage targets
- Aim for at least 70-80% coverage on core modules; identify gaps and propose tests to cover.

- CI considerations
- Add a lightweight CI step to run tests and collect coverage; fail on critical errors.
