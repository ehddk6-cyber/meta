# Shared Golden Examples

이 폴더는 DSPy 학습 산출물/수작업 고품질 프롬프트를 공용 JSONL로 관리합니다.

권장 JSONL 스키마 (1줄=1샘플):

```json
{"request":"...","response_text":"...","domain":"coding|marketing|...","target_model_family":"GPT|CLAUDE|GEMINI|GROK|GENERAL","intent_class":"CODING|CREATIVE|ANALYSIS|...","overall_score":9.8,"tags":["golden","v1"]}
```

필수:
- `request`
- `response_text` (또는 `gold_prompt`, `prompt`)

권장:
- `domain`/`domain_playbook`, `target_model_family`/`model_overlay`, `intent_class`, `overall_score`, `tags`
