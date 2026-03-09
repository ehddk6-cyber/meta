# Public Admin A/B Copy-Paste Bundle

## 목적
공기업 사무직 시나리오에서 아래 두 체인을 직접 비교합니다.
- A: COACH_LITE_v2 -> WRITER_LITE_v2_1
- B: MONOLITHIC LEAN_APEX(코치 모드) -> WRITER_LITE_v2_1

## 실행 순서
1) 같은 provider(예: ChatGPT/Claude/Gemini)에서 A 코치 프롬프트(`03_trackA_coach2_prompt.txt`)를 실행하고 결과를 저장합니다.
2) A 코치 결과에서 `[WRITER_HANDOFF_BEGIN]...[WRITER_HANDOFF_END]` 블록만 복사합니다.
3) `05_writer2_2_template.txt`(권장) 또는 `05_writer2_1_template.txt`를 열고 `[PASTE_HANDOFF_HERE]` 위치에 붙여넣어 실행합니다. 결과를 `A_output`으로 저장합니다.
4) 같은 방식으로 B 코치 프롬프트(`04_trackB_monolithic_prompt.txt`)를 실행하고 handoff를 추출합니다.
5) 다시 `05_writer2_2_template.txt`(권장) 또는 `05_writer2_1_template.txt`에 B handoff를 넣고 실행합니다. 결과를 `B_output`으로 저장합니다.
6) `06_judge_prompt.txt`에 A/B 결과를 붙여넣어 최종 비교 평가를 받습니다.

## 주의
- A/B 모두 같은 모델, 같은 온도(가능하면 0~0.3), 같은 날짜에 비교하세요.
- 코치 결과 전체가 아니라 handoff 마커 블록만 writer에 넣어야 공정합니다.
