# JSON Recovery Report (--main prompt files)

깨진 JSON/JSON-fragment 파일에 대해 자동 복구를 시도한 결과입니다.

## 글쓰기용프롬프트/고양이 글쓰기 프롬프트 ver.2
- Direct parse: invalid_json_fragment
- Error: Invalid control character at (line 320, col 37)
- Recovered: True
- Strategy: suffix_object_salvage
- Recovered top-level keys: style_purpose_matrix, instructions, no_sample_fallback
- Suffix object start line: 321
- Note: original root object remains broken; recovered only appended valid suffix object
- Outputs:
  - /root/work/f4_prompt_compiler_mvp/data/benchmarks/main_local_human_prompts/recovery/ver.2.recovered_suffix_object.json
  - /root/work/f4_prompt_compiler_mvp/data/benchmarks/main_local_human_prompts/recovery/ver.2.break_snippet.md
- Break context:
```text
 318:         "focus": "다양한 관점 통합, 균형 잡힌 평가",
 319:         "structure": "다차원적 평가 기준, 비교 분석",
 320:         "expression": "균형 잡힌 어조, 다각적 <--
 321: {
 322:   "style_purpose_matrix": {
```

## 글쓰기용프롬프트/실험용 11
- Direct parse: invalid_json_fragment
- Error: Extra data (line 1, col 20)
- Recovered: True
- Strategy: top_level_fragment_split
- Recovered top-level keys: system_role, user_input_format, output_format
- Note: top-level sequence split recovered one or more JSON fragments
- Outputs:
  - /root/work/f4_prompt_compiler_mvp/data/benchmarks/main_local_human_prompts/recovery/11.fragment_recovery.json
  - /root/work/f4_prompt_compiler_mvp/data/benchmarks/main_local_human_prompts/recovery/11.recovered_primary.json
  - /root/work/f4_prompt_compiler_mvp/data/benchmarks/main_local_human_prompts/recovery/11.recovery_diff.txt

## 글쓰기용프롬프트/프롬프트 실험용 12
- Direct parse: invalid_json_fragment
- Error: Extra data (line 1, col 20)
- Recovered: True
- Strategy: top_level_fragment_split
- Recovered top-level keys: system_role, user_input_format, output_format
- Note: top-level sequence split recovered one or more JSON fragments
- Outputs:
  - /root/work/f4_prompt_compiler_mvp/data/benchmarks/main_local_human_prompts/recovery/12.fragment_recovery.json
  - /root/work/f4_prompt_compiler_mvp/data/benchmarks/main_local_human_prompts/recovery/12.recovered_primary.json
  - /root/work/f4_prompt_compiler_mvp/data/benchmarks/main_local_human_prompts/recovery/12.recovery_diff.txt
