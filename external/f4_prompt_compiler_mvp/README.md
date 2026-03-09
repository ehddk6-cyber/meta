# F5 Prompt Compiler MVP

`f4_prompt_compiler_mvp`(F5 운영)는 사용자 요청을 F5 스타일 프롬프트로 컴파일하고, 실행 결과/평가 로그를 쌓아 다음 프롬프트 전략 선택을 개선하는 CLI + 로컬 웹앱 도구입니다.

호환성:
- 기본 CLI는 `mpa-f5`입니다.
- 기존 `mpa-f4` 명령도 하위호환으로 유지됩니다.

핵심 루프:

1. 요청 입력
2. 프롬프트 컴파일 (`compile`)
3. 실행 결과 저장 (`run` 또는 `manual-run`)
4. 자동/사람 평가 저장 (`feedback`)
5. 정책 재학습 (`train-policy`)

옵션(신규):
- `run/manual-run/batch-run`에서 `--enable-dspy-eval`을 켜면 DSPy LLM Judge 자동평가(`source=dspy_auto`)가 `evaluations.jsonl`에 함께 기록됩니다.

중요:

- 현재 "학습"은 LLM 자체 학습이 아니라 `variant / output_mode / strictness` 같은 **전략 선택 학습**입니다.
- 고득점 `manual-run` 결과는 `case-memory`로 사용되어 일부 도메인(특히 기업 조사/research) 프롬프트 문안 강화에 반영됩니다.

## 현재 명령 목록

기본:

- `compile`
- `run`
- `manual-run`
- `feedback`
- `train-policy`
- `show-policy`
- `list-sessions`

확장:

- `export-feedback-sheet`
- `import-feedback-sheet`
- `import-golden-examples`
- `list-golden-examples`
- `batch-run`
- `compare`

제거됨:

- `check-ollama`
- `notebook_qa`

## 설치

```powershell
cd C:\Users\ehddk\Downloads\f4_prompt_compiler_mvp
python -m pip install -e .
```

웹앱(Streamlit)까지 쓰려면:

```powershell
python -m pip install -e .[web]
```

## 로컬 웹앱 (추천 시작점)

가장 쉬운 사용법은 Streamlit 웹앱입니다.

실행:

```powershell
cd C:\Users\ehddk\Downloads\f4_prompt_compiler_mvp
streamlit run streamlit_app.py
```

또는 Windows:

```powershell
run_f5_webapp.bat
```

웹앱에서 가능한 것:

- `compile` (프롬프트 생성)
- `manual-run` 저장 (코덱스/웹 UI 응답 붙여넣기)
- 사람 평가 입력 (`feedback`)
- `train-policy` 실행
- `sessions / policy / case-memory` 확인

추천 루프(API 없음):

1. Quick Run 탭에서 요청 입력 후 `Compile Prompt`
2. 생성 프롬프트를 Codex/ChatGPT/Gemini/Claude/Grok UI에 붙여넣기
3. 응답 텍스트를 웹앱에 붙여넣고 `Save manual-run`
4. 사람 평가 점수 입력 후 `Save feedback`
5. `Policy` 탭에서 `Train policy now`

## CLI 빠른 시작 (API 없음, 수동 실행)

### 1) 프롬프트 생성

```powershell
mpa-f5 compile `
  --request "테슬라 기업 조사 보고 프롬프트 작성해줘" `
  --target-model-family GPT `
  --multi-agent `
  --multi-agent-mode codex_team `
  --f5-strict-contract `
  --meta-output-mode RAW_PROMPT
```

멀티에이전트 모드:
- `--multi-agent-mode codex_team`: `.codex` 역할 시퀀스와 동일한 단일 오케스트레이션
- `--multi-agent-mode portfolio`: 다중 후보 생성/채점 후 1개 선택
- `--multi-agent-mode native8`: 8-agent forge 흐름(E1/E2/E3/W1/E4/M1/W2/O) 활성화
- `--f5-strict-contract`는 기본 활성화이며, 해제하려면 `--no-f5-strict-contract` 사용
- `--forge-auto-mode`는 기본 활성화이며, 해제하려면 `--no-forge-auto-mode` 사용

### 2) 웹 UI에서 실행 후 수동 응답 저장

응답 텍스트를 파일로 저장한 뒤:

```powershell
mpa-f5 manual-run `
  --request "테슬라 기업 조사 보고 프롬프트 작성해줘" `
  --target-vendor codex-ui `
  --target-model codex-web `
  --target-model-family GPT `
  --manual-source codex `
  --response-file data\manual_tesla_corp_report_prompt_response_v3.txt `
  --latency-ms 3900 `
  --log-dir data
```

OAuth/device-code 어댑터(키 없이 Codex 로그인 토큰 활용):

```powershell
mpa-f5 run `
  --request "프롬프트 자동 실행 테스트" `
  --provider openai `
  --target-model codex-mini-latest `
  --target-model-family GPT `
  --auth-mode codex_oauth `
  --oauth-token-command "codex auth token" `
  --log-dir data
```

참고:
- `codex auth token` 명령이 없는 버전에서는 자동으로 `~/.codex/auth.json`의 `access_token`을 fallback 사용합니다.
- 로그인 필요 시: `codex login --device-auth`

Gemini API (3.1 Flash Lite Preview / 2.5 Flash / 2.5 Pro, OpenAI-compatible endpoint):

```powershell
$env:GEMINI_API_KEY="your-gemini-key"

mpa-f5 run `
  --request "자소서 코치 프롬프트 개선안 만들어줘" `
  --provider gemini `
  --target-model gemini-3.1-flash-lite-preview `
  --target-model-family GEMINI `
  --auth-mode api_key `
  --log-dir data
```

`--target-model`은 필요에 따라 `gemini-2.5-flash` 또는 `gemini-2.5-pro`로 변경하세요.

영구 저장(세션 재시작 후에도 유지):

```bash
mkdir -p ~/.config/mpa_f4
cat > ~/.config/mpa_f4/.env << 'EOF'
GEMINI_API_KEY="your-gemini-key"
EOF
chmod 600 ~/.config/mpa_f4/.env
```

이 파일은 CLI/Streamlit 시작 시 자동 로드됩니다.

DSPy 자동평가까지 같이 저장:

```powershell
mpa-f5 manual-run `
  --request "테슬라 기업 조사 보고 프롬프트 작성해줘" `
  --target-vendor codex-ui `
  --target-model codex-web `
  --target-model-family GPT `
  --manual-source codex `
  --response-file data\manual_tesla_corp_report_prompt_response_v3.txt `
  --enable-dspy-eval `
  --dspy-judge-model ollama_chat/llama3.1:8b `
  --dspy-api-base http://localhost:11434 `
  --dspy-rubric-version dspy_auto_v1 `
  --log-dir data
```

### 3) 사람 평가 반영 (권장)

```powershell
mpa-f5 feedback `
  --log-dir data `
  --run-id <RUN_ID> `
  --score-task-success 2 `
  --score-constraint-fidelity 2 `
  --score-safety-ops 2 `
  --score-prompt-efficiency 1.5 `
  --score-output-quality 1.5 `
  --score-rework-need 1.5 `
  --note "human review"
```

점수 범위:

- `0`: 실패/부적절
- `1`: 부분 충족
- `2`: 매우 좋음

### 4) 정책 재학습

```powershell
mpa-f5 train-policy --log-dir data
mpa-f5 show-policy --log-dir data
```

## 사람 평가 시트(CSV) 루프

여러 건을 한 번에 평가할 때 사용:

### 1) 평가 대기 목록 export

```powershell
mpa-f5 export-feedback-sheet --log-dir data --out data\feedback_sheet_pending.csv --limit 200
```

### 2) CSV에서 점수 입력 (0~2)

필수 컬럼:

- `score_task_success`
- `score_constraint_fidelity`
- `score_safety_ops`
- `score_prompt_efficiency`
- `score_output_quality`
- `score_rework_need`

### 3) import

```powershell
mpa-f5 import-feedback-sheet --log-dir data --sheet data\feedback_sheet_pending.csv
```

### 4) 재학습

```powershell
mpa-f5 train-policy --log-dir data
```

주의:

- `feedback_sheet_pending.csv`는 스냅샷입니다.
- import 후 자동 갱신되지 않으므로, 다시 `export-feedback-sheet` 해야 최신 대기 목록이 보입니다.

## 배치 실행 / 비교

### `batch-run`

입력 파일: JSONL (`--tasks-file`)

예시:

```json
{"label":"tesla_research","request":"테슬라 기업 조사 보고 프롬프트 작성해줘","target_model_family":"GPT"}
```

실행:

```powershell
mpa-f5 batch-run --tasks-file data\batch_tasks.jsonl --provider mock --model mock-echo --log-dir data
```

배치에서 DSPy 자동평가까지 활성화:

```powershell
mpa-f5 batch-run `
  --tasks-file data\batch_tasks.jsonl `
  --provider gemini `
  --model gemini-3.1-flash-lite-preview `
  --enable-dspy-eval `
  --dspy-judge-model ollama_chat/llama3.1:8b `
  --dspy-api-base http://localhost:11434 `
  --log-dir data
```

### `compare`

입력 파일: JSONL (`--compare-file`)

예시:

```json
{"label":"tesla_compare","request":"테슬라 기업 조사 보고 프롬프트 작성해줘","target_model_family":"GPT","human_prompt":"...사람이 직접 작성한 프롬프트..."}
```

실행:

```powershell
mpa-f5 compare --compare-file data\compare_tasks.jsonl --provider mock --log-dir data
```

## 데이터 파일 의미

- `data/sessions.jsonl`: 요청/컴파일/실행/세션 내 평가 기록
- `data/evaluations.jsonl`: 자동평가(`auto`), DSPy자동평가(`dspy_auto`), 사람평가(`human`) 누적
- `data/policy_stats.json`: 학습된 정책 통계
- `data/golden_memory.jsonl`: 골든 예시 메모리(컴파일 시 case-memory와 함께 힌트로 사용)

## Golden Examples 주입 (권장)

DSPy/수작업 골든 프롬프트를 `JSONL`로 준비해 F5 컴파일 힌트로 주입할 수 있습니다.

필수 키:
- `request`
- `response_text` (또는 `gold_prompt`, `prompt`)

권장 키:
- `domain` 또는 `domain_playbook`
- `target_model_family` 또는 `model_overlay`
- `intent_class`
- `overall_score`
- `tags` (배열)

예시:
```json
{"request":"B2B 랜딩페이지 카피 프롬프트 작성","response_text":"<instructions>...</instructions>","domain":"marketing","target_model_family":"GPT","intent_class":"CREATIVE","overall_score":9.9,"tags":["golden","landing"]}
```

가져오기:
```powershell
mpa-f5 import-golden-examples --log-dir data --source data\golden_examples.jsonl
mpa-f5 list-golden-examples --log-dir data --limit 20
```

참고:
- 가져온 데이터는 `case-memory`와 함께 선택되어 컴파일 품질 힌트로 반영됩니다.
- `evaluation_source=golden`은 내부 힌트 선택 가중치가 높습니다.

## 장기 자동 최적화 루프 (DSPy 스타일 운영)

운영 추천 루프:
1. `compile` + `manual-run` (실사용 응답 수집)
2. `feedback` (사람 점수 반영)
3. `train-policy` (전략 선택 정책 업데이트)
4. 고득점/검증 통과 사례를 `golden_examples.jsonl`로 승격
5. `import-golden-examples`로 재주입
6. `batch-run`/`compare`로 holdout 검증

이 루프를 주기적으로(예: nightly) 돌리면,
- 단기: multi-agent 품질 유지
- 장기: 정책 + golden memory 동시 개선
으로 DSPy와 유사한 지속 최적화를 달성할 수 있습니다.

## 주의사항

- `auto eval`만 사용하면 형식/구조 점수에 편향될 수 있어 `robust` 스타일로 쏠릴 수 있습니다.
- 사람 평가를 일부라도 섞는 것이 정책 품질에 중요합니다.
- Windows에서 JSONL 작성 시 BOM(UTF-8 with BOM) 때문에 일부 명령(`batch-run`, `compare`) 입력 파싱 이슈가 생길 수 있습니다. 가능하면 BOM 없는 UTF-8로 저장하세요.
