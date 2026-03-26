# Security Mitigation Plan (Phase 2-3)

- Summary of current findings: broad presence of API keys/token-like strings in codebase; many matches originate from sample data in external MVP assets and placeholders.
- Primary risks: accidental exposure of keys, hard-coded tokens, leakage via version control, and environment-specific configuration drift.

- Immediate mitigations
- 1) Do not keep real API keys in the repository. Ensure all keys are loaded from environment variables or a secrets manager at runtime.
- 2) Add gitignore rules to exclude any files/components that contain secrets or temporary credentials (e.g., *.json with keys, data dumps).
- 3) Introduce a central configuration layer for API keys (already partially present in config_manager.py). Ensure a single source of truth for keys and provide clear error messages when missing.
- 4) Add a CI step to run a secret scan (e.g., git-secrets, truffleHound, or gitleaks) to fail on any discovered keys.

- Long-term improvements
- 1) Normalize API key retrieval across modules to enforce consistent behavior and easier auditing.
- 2) Add unit tests for config_manager.make_lm and LMConfig API key handling to prevent regressions.
- 3) Document environment variable requirements in the developer guide and README.
- 4) Consider introducing a dedicated secrets vault (e.g., AWS Secrets Manager, Vault) for production deployments.

- Quick.win checklist for PRs
- Ensure no secrets are present in diffs; run local secret scan before PRs; add notes if any false positives are detected.
- Verify that all API integrations default to local/offline modes or mock values in tests.
