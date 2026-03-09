# Backend A/B 수동 실험 복붙 번들

이 폴더는 ChatGPT / Claude / Gemini에서 바로 복붙 가능한 백엔드 자소서 코치 A/B 실험용 번들입니다.

실행 순서:
1. `01_coach_A_COACH_LITE_v2_full.txt`를 새 채팅에 붙여넣고 실행 -> `[WRITER_HANDOFF_BEGIN] ... [WRITER_HANDOFF_END]` 블록만 복사 (HANDOFF_A)
2. `02_coach_B_MONOLITHIC_LEAN_APEX_full.txt`를 새 채팅에 붙여넣고 실행 -> handoff 블록만 복사 (HANDOFF_B)
3. `03_writer_A_WRITER_LITE_v2_template.txt`에 HANDOFF_A를 붙여 넣어 실행 -> OUTPUT_A 저장
4. `04_writer_B_WRITER_LITE_v2_template.txt`에 HANDOFF_B를 붙여 넣어 실행 -> OUTPUT_B 저장
5. `05_judge_AB_template.txt`에 OUTPUT_A / OUTPUT_B를 넣고 판정 모델에 붙여 넣기

팁:
- A/B는 꼭 별도 새 채팅에서 실행하세요(문맥 오염 방지).
- 생성 모델과 판정 모델은 가능하면 분리하세요.
