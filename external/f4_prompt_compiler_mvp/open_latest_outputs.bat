@echo off
setlocal
set ROOT=%~dp0

if not exist "%ROOT%data\f4_meta_prompt_full_export.txt" (
  echo [WARN] meta prompt export file not found: %ROOT%data\f4_meta_prompt_full_export.txt
)

start "" "%ROOT%data\f4_meta_prompt_full_export.txt"
start "" "%ROOT%data\lean_apex_split_prompts\LEAN_APEX_WRITER_LITE_v2_1.txt"
start "" "%ROOT%data\benchmarks\lean_apex_split_prompt_bench\public_admin_office_one_shot_request.txt"
start "" "%ROOT%data\benchmarks\lean_apex_split_prompt_bench\public_admin_office_data_sample.txt"
start "" explorer "%ROOT%data\benchmarks\lean_apex_split_prompt_bench"

endlocal
