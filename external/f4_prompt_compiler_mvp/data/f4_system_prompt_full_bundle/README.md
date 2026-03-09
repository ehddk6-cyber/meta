# F4 System Prompt Bundle

이 폴더는 `f4_prompt_compiler_mvp`의 시스템 프롬프트 생성 결과와 기준 소스를 함께 보관합니다.

## 파일 구성
- `project_system_request.txt`: 컴파일 입력 요청
- `project_system_compile.json`: 컴파일 전체 산출물(JSON)
- `project_system_final_prompt.txt`: 컴파일된 최종 실행 프롬프트
- `project_system_compile_summary.json`: decision/policy 요약
- `compiler.py.full.txt`: 프롬프트 렌더링/후보 선택 로직 원본
- `policy.py.full.txt`: 정책 선택/학습 통계/라우팅 로직 원본
- `canonical_vs_compiled_diff_report.md`: Canonical vs Compiled 비교 리포트
- `canonical_vs_compiled_diff_report.diff`: 전체 unified diff

## Canonical Source of Truth
F4 원형 메타 프롬프트 기준 파일:
- `data/F4_META_PROMPT_ARCHITECT_vFUSION_2026_4_REV_F4_CANONICAL.txt`

운영 원칙:
- Canonical은 설계 기준(원본 규격)
- Compiled는 실제 실행 프롬프트(요청별 축약/정규화 결과)

## 리포트 재생성
```bash
cd /root/work/f4_prompt_compiler_mvp
python3 scripts/report_f4_prompt_diff.py \
  --canonical data/F4_META_PROMPT_ARCHITECT_vFUSION_2026_4_REV_F4_CANONICAL.txt \
  --compiled data/f4_system_prompt_full_bundle/project_system_final_prompt.txt \
  --out data/f4_system_prompt_full_bundle/canonical_vs_compiled_diff_report.md
```
