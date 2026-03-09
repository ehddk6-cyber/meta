# Group Bundle Reconstruction Templates (compare-oriented)

각 `group_id`를 대표 프롬프트 + 보조 조각들로 재구성하는 템플릿입니다.

## G01 (research, text)
- PIDs: P007, P008, P009, P054, P055, P056, P057, P062, P063, P068, P069, P070, P090, P099
- Compare ready: True
- Strategy: assemble_core_plus_policy_plus_contract
- Template slots:
  - core_prompt: P007, P054, P056, P068, P070
  - policy_fragments: P055, P099
  - output_contract_fragments: P090
  - example_input_or_user_template: P063
  - supporting_misc: P008, P009, P057, P062, P069

## G02 (extraction, text)
- PIDs: P012, P013, P014, P061, P081, P091
- Compare ready: True
- Strategy: bundle_assembly_required
- Template slots:
  - core_prompt: P012, P061
  - output_contract_fragments: P091
  - example_input_or_user_template: P013, P081
  - example_output: P014

## G03 (extraction, text)
- PIDs: P016, P051, P052, P053, P064, P065, P066, P067, P071, P097
- Compare ready: True
- Strategy: assemble_system_plus_input_example
- Template slots:
  - core_prompt: P016, P051, P053, P064, P067, P071, P097
  - example_input_or_user_template: P052
  - supporting_misc: P065, P066

## G04 (mixed, text)
- PIDs: P010, P045, P046, P047, P048, P049, P050, P096
- Compare ready: False
- Strategy: bundle_assembly_required
- Blocking gaps: task_type_outside_f4_compare_focus
- Template slots:
  - core_prompt: P010, P045, P048
  - output_contract_fragments: P046
  - example_input_or_user_template: P047, P050
  - supporting_misc: P049, P096

## G05 (general, text)
- PIDs: P001, P002, P072, P073, P074, P075, P076
- Compare ready: False
- Strategy: bundle_assembly_required
- Blocking gaps: task_type_outside_f4_compare_focus
- Template slots:
  - core_prompt: P001, P075
  - example_input_or_user_template: P002, P073, P074
  - supporting_misc: P072, P076

## G06 (mixed, text)
- PIDs: P011, P029, P032, P033, P034, P035, P036, P037, P038, P039, P040, P041, P042, P043, P044, P058, P059, P060, P079, P092, P093, P094, P095, P098
- Compare ready: False
- Strategy: bundle_assembly_required
- Blocking gaps: task_type_outside_f4_compare_focus
- Template slots:
  - core_prompt: P011, P029, P032, P033, P034, P038, P040, P058, P059
  - policy_fragments: P041, P042, P043, P095
  - example_input_or_user_template: P093
  - supporting_misc: P035, P036, P037, P039, P044, P060, P079, P092, P094, P098

## G07 (coding, text)
- PIDs: P005, P006, P015, P018, P019, P020, P021, P022, P023, P024, P025, P026, P027, P028, P030, P031, P077, P078, P080, P082, P083, P084, P100
- Compare ready: True
- Strategy: bundle_assembly_required
- Template slots:
  - core_prompt: P005, P015, P020, P022, P023, P024, P026, P027, P030
  - example_input_or_user_template: P006, P019, P021, P025, P028, P031, P077, P078, P080, P082, P084
  - supporting_misc: P018, P083, P100

## G08 (general, text)
- PIDs: P017
- Compare ready: False
- Strategy: direct_standalone
- Blocking gaps: task_type_outside_f4_compare_focus
- Template slots:
  - core_prompt: P017

## G09 (general, text)
- PIDs: P003, P004
- Compare ready: False
- Strategy: bundle_assembly_required
- Blocking gaps: task_type_outside_f4_compare_focus
- Template slots:
  - core_prompt: P003
  - example_input_or_user_template: P004

## G10 (image, image)
- PIDs: P085, P086, P087, P088, P089
- Compare ready: False
- Strategy: bundle_assembly_required
- Blocking gaps: non_text_modality_bundle, task_type_outside_f4_compare_focus
- Template slots:
  - core_prompt: P085, P088
  - supporting_misc: P086, P087, P089
