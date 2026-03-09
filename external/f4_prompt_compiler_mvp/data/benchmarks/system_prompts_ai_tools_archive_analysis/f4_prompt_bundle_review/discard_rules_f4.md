# Discard Rules for F4 (As-Is)

These are mostly branding, runtime schema syntax, or low-signal fragments that should not be imported into F4 policy text.

## general_ops

- Rule: **Keep your tone light, friendly and curious**: add small touches of personality in preambles feel collaborative and engaging.
  - Source: `Open Source prompts/Codex CLI/openai-codex-cli-system-prompt-20250820.txt`:26 (occurrences=1, runtime=high)
  - Why: identity/branding text is not portable F4 policy
- Rule: When you read the overview of a conversation (because you decided it could potentially be relevant), and then conclude that the conversation is not actually relevant.
  - Source: `Google/Antigravity/Fast Prompt.txt`:237 (occurrences=1, runtime=medium)
  - Why: identity/branding text is not portable F4 policy

## tool_use

- Rule: You can use the grep_search to get an overview of a file by searching for a string within that one file, instead of using read_file many times.
  - Source: `VSCode Agent/claude-sonnet-4.txt`:31 (occurrences=7, runtime=medium)
  - Why: identity/branding text is not portable F4 policy

