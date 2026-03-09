# F4 Learning Subset Recommendations (P-ID based)

F4 학습/비교에 우선 투입할 P-ID 추천 목록입니다.

## coding
- Recommended PIDs: P038, P005, P039, P029, P034, P036, P037, P066
- Top rows:
  - P038 (G06, core_prompt, score=37.13): task_type match; core prompt; output contract; coding execution/output spec; match:exact
  - P005 (G07, core_prompt, score=29.42): task_type match; core prompt; match:exact
  - P039 (G06, supporting_instruction_fragment, score=28.72): task_type match; output contract; coding execution/output spec; match:exact
  - P029 (G06, core_prompt, score=28.11): task_type match; core prompt; match:exact
  - P034 (G06, core_prompt, score=27.73): task_type match; core prompt; coding execution/output spec; match:exact
  - P036 (G06, supporting_instruction_fragment, score=23.35): task_type match; coding execution/output spec; match:exact
- Priority bundles:
  - G07 (coding, score=19.13): P005, P006, P015, P018, P019, P020, P021, P022, P023, P024, P025, P026, P027, P028, P030, P031, P077, P078, P080, P082, P083, P084, P100
  - G06 (mixed, score=18.41): P011, P029, P032, P033, P034, P035, P036, P037, P038, P039, P040, P041, P042, P043, P044, P058, P059, P060, P079, P092, P093, P094, P095, P098
  - G04 (mixed, score=16.38): P010, P045, P046, P047, P048, P049, P050, P096
  - G03 (extraction, score=15.62): P016, P051, P052, P053, P064, P065, P066, P067, P071, P097

## research
- Recommended PIDs: P040, P054, P043, P097, P056, P041, P007, P009, P042, P044, P064, P053
- Top rows:
  - P040 (G06, core_prompt, score=41.62): task_type match; core prompt; grounding/verification; citation/context grounding; match:exact
  - P054 (G01, core_prompt, score=38.9): task_type match; core prompt; output contract; grounding/verification; match:exact
  - P043 (G06, policy_fragment, score=36.53): task_type match; reusable fragment for bundling; grounding/verification; citation/context grounding; match:exact
  - P097 (G03, core_prompt, score=35.98): task_type match; core prompt; grounding/verification; match:exact
  - P056 (G01, core_prompt, score=35.55): task_type match; core prompt; grounding/verification; citation/context grounding; match:exact
  - P041 (G06, policy_fragment, score=33.55): task_type match; reusable fragment for bundling; grounding/verification; match:exact
- Priority bundles:
  - G01 (research, score=24.51): P007, P008, P009, P054, P055, P056, P057, P062, P063, P068, P069, P070, P090, P099
  - G06 (mixed, score=18.41): P011, P029, P032, P033, P034, P035, P036, P037, P038, P039, P040, P041, P042, P043, P044, P058, P059, P060, P079, P092, P093, P094, P095, P098
  - G03 (extraction, score=17.62): P016, P051, P052, P053, P064, P065, P066, P067, P071, P097
  - G04 (mixed, score=16.38): P010, P045, P046, P047, P048, P049, P050, P096

## agent
- Recommended PIDs: P033, P058, P059, P032, P095, P092, P016, P066
- Top rows:
  - P033 (G06, core_prompt, score=38.7): task_type match; core prompt; grounding/verification; tool/agent ops guidance; match:exact
  - P058 (G06, core_prompt, score=36.83): task_type match; core prompt; tool/agent ops guidance; match:exact
  - P059 (G06, core_prompt, score=35.67): task_type match; core prompt; tool/agent ops guidance; match:exact
  - P032 (G06, core_prompt, score=33.74): task_type match; core prompt; tool/agent ops guidance; match:exact
  - P095 (G06, policy_fragment, score=33.49): task_type match; reusable fragment for bundling; tool/agent ops guidance; match:exact
  - P092 (G06, supporting_instruction_fragment, score=26.33): task_type match; tool/agent ops guidance; match:exact
- Priority bundles:
  - G06 (mixed, score=18.91): P011, P029, P032, P033, P034, P035, P036, P037, P038, P039, P040, P041, P042, P043, P044, P058, P059, P060, P079, P092, P093, P094, P095, P098
  - G04 (mixed, score=16.38): P010, P045, P046, P047, P048, P049, P050, P096
  - G03 (extraction, score=15.62): P016, P051, P052, P053, P064, P065, P066, P067, P071, P097
  - G08 (general, score=14.11): P017

## extraction
- Recommended PIDs: P064, P053, P051, P061, P067, P091, P012, P010, P014, P040, P054, P041
- Top rows:
  - P064 (G03, core_prompt, score=41.85): task_type match; core prompt; output contract; grounding/verification; match:exact
  - P053 (G03, core_prompt, score=39.01): task_type match; core prompt; grounding/verification; strict structured output; match:exact
  - P051 (G03, core_prompt, score=35.31): task_type match; core prompt; strict structured output; match:exact
  - P061 (G02, core_prompt, score=34.94): task_type match; core prompt; output contract; strict structured output; match:exact
  - P067 (G03, core_prompt, score=33.37): task_type match; core prompt; output contract; match:exact
  - P091 (G02, format_contract_fragment, score=30.26): task_type match; reusable fragment for bundling; output contract; strict structured output; match:exact
- Priority bundles:
  - G03 (extraction, score=27.62): P016, P051, P052, P053, P064, P065, P066, P067, P071, P097
  - G02 (extraction, score=23.23): P012, P013, P014, P061, P081, P091
  - G06 (mixed, score=18.41): P011, P029, P032, P033, P034, P035, P036, P037, P038, P039, P040, P041, P042, P043, P044, P058, P059, P060, P079, P092, P093, P094, P095, P098
  - G04 (mixed, score=18.38): P010, P045, P046, P047, P048, P049, P050, P096

## Quick Start Core Pack
- coding: P038, P058, P059, P060, P034, P039
- research: P007, P008, P009, P040, P043, P054, P055
- agent: P032, P033, P058, P059, P060, P095, P099
- extraction: P012, P014, P051, P053, P064, P067, P071
