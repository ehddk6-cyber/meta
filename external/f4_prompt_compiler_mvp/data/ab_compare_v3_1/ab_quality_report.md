# A/B 품질 비교 보고서 (원본 vs v3.1)

- A: 원본 (`data/커리어 프롬프트.txt`)
- B: v3.1 (`data/CAREER_WRITER_V3_1_OPT.txt`)
- 샘플: 3개 (`sample1~3`) 동일 DATA
- 실행 엔진: `codex exec` (model: `gpt-5.3-codex`)
- 평가 방식: 동일 루브릭(문항충실도30/사실성25/차별성20/면접방어성15/가독성10)

## 샘플별 총점

| Sample | A_total | B_total | Δ(B-A) | Winner |
|---|---:|---:|---:|---|
| sample1 | 92.0 | 88.5 | -3.5 | A |
| sample2 | 85 | 81.5 | -3.5 | A |
| sample3 | 91.5 | 86.0 | -5.5 | A |

## 평균 점수

| Metric | A_avg | B_avg | Δ(B-A) |
|---|---:|---:|---:|
| question_fidelity | 28.67 | 28.17 | -0.5 |
| fact_integrity | 21.5 | 19.83 | -1.67 |
| differentiation | 17.67 | 17.67 | +0.0 |
| defensibility | 13.0 | 12.0 | -1.0 |
| clarity | 8.67 | 7.67 | -1.0 |
| total | 89.5 | 85.33 | -4.17 |

- Wins: A=3, B=0, Tie=0

## 해석 요약

- 이번 실행에서는 A(원본)가 3/3 샘플에서 우세했습니다.
- B(v3.1)는 차별성은 비슷했지만, 사실성/면접 방어성/가독성에서 감점되었습니다.
- 주 감점 패턴: DATA에 없는 세부 결과·맥락을 확장 서술(임의 디테일), 장문 복문 증가.

## 원본 출력 파일
- data/ab_compare_v3_1/outputs/orig_sample1_output.txt
- data/ab_compare_v3_1/outputs/orig_sample2_output.txt
- data/ab_compare_v3_1/outputs/orig_sample3_output.txt

## v3.1 출력 파일
- data/ab_compare_v3_1/outputs/v31_sample1_output.txt
- data/ab_compare_v3_1/outputs/v31_sample2_output.txt
- data/ab_compare_v3_1/outputs/v31_sample3_output.txt

## 심사 JSON
- data/ab_compare_v3_1/outputs/judge_sample1.json
- data/ab_compare_v3_1/outputs/judge_sample2.json
- data/ab_compare_v3_1/outputs/judge_sample3.json