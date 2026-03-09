# Meta Prompt Factory Hub

Gemini/OpenAI-compatible + DSPy를 우선 사용하고, 필요 시 Qwen/Ollama 로컬로 폴백하는 메타프롬프트 생성/실행 프로젝트입니다.

## 빠른 실행

```bash
# 1) 컴파일 (안정형, MIPRO)
python3 /root/meta_prompt_factory_hub/src/meta_prompt_factory.py \
  --optimizer mipro \
  --train-limit 40 \
  --dev-ratio 0.25 \
  --auto none \
  --num-candidates 1 \
  --num-trials 1 \
  --num-threads 1 \
  --max-bootstrapped-demos 1 \
  --max-labeled-demos 2 \
  --lm-timeout 180 \
  --lm-max-tokens 400 \
  --output /root/meta_prompt_factory_hub/artifacts/my_meta_generator_40examples.json

# 2) 실행 (기본 체인: Gemini -> Qwen3.5 -> Ollama local)
python3 /root/meta_prompt_factory_hub/src/inference_runner.py \
  --compiled-path /root/meta_prompt_factory_hub/artifacts/my_meta_generator_40examples.json \
  --task "B2B 랜딩페이지 카피 생성기" \
  --domain marketing

# (선택) 체인별 엔드포인트/키 오버라이드
# PRIMARY_API_BASE / PRIMARY_API_KEY
# FALLBACK_API_BASE / FALLBACK_API_KEY
# THIRD_API_BASE / THIRD_API_KEY
```

## 주요 파일

```text
/root/meta_prompt_factory_hub
├─ src/
│  ├─ golden_examples.py
│  ├─ meta_prompt_factory.py
│  ├─ inference_runner.py
│  └─ meta_prompt_engine.py
├─ tests/
└─ artifacts/
   ├─ *.json
   └─ registry.json
```

- `src/golden_examples.py`
  - Golden examples 로드
  - `get_train_dev_split(limit, dev_ratio, seed)` 제공
- `src/meta_prompt_factory.py`
  - 컴파일 엔트리포인트
  - optimizer 선택: `mipro | gepa | bt`
  - 하이브리드 metric 옵션: rule + LLM judge
  - 컴파일 결과를 `artifacts/registry.json`에 자동 기록
- `src/inference_runner.py`
  - 3단계 모델 체인 실행 (primary/fallback/third)
  - `QualityScorer`, portfolio variants, adversarial self-test
- `src/meta_prompt_engine.py`
  - Facade 패턴 (`compile`, `generate`) 제공

## Optimizer 선택 가이드

- `mipro`: 가장 안정적 baseline
- `gepa`: reflective optimization, 최신 고도화 실험용
- `bt`: BetterTogether (experimental 플래그 필요, DSPy 호환 제약 있음)

## 테스트

```bash
cd /root/meta_prompt_factory_hub
python3 -m unittest discover -s tests -v
```

## 참고

- 외부 연구/레퍼런스: `external/f4_prompt_compiler_mvp/`
- 컴파일 산출물 버전 관리는 `artifacts/registry.json` 기준으로 확인


## Shared Data Pipeline
- 통합 가이드: `docs/SHARED_PIPELINE.md`
