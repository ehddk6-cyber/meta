# Quickstart (Hub)

## Compile (40 examples)
```bash
python3 /root/meta_prompt_factory_hub/src/meta_prompt_factory.py \
  --train-limit 40 \
  --output /root/meta_prompt_factory_hub/artifacts/my_meta_generator_40examples.json
```

## Inference (기본 우선순위: Gemini 3.1 Flash Lite Preview -> Qwen3.5 -> Ollama local)
```bash
python3 /root/meta_prompt_factory_hub/src/inference_runner.py \
  --compiled-path /root/meta_prompt_factory_hub/artifacts/my_meta_generator_40examples.json \
  --task "B2B 랜딩페이지 카피 생성기. 헤드라인/서브/CTA" \
  --domain marketing
```

## F4-style 옵션 (Portfolio + Self-Test + IR Dump)
```bash
python3 /root/meta_prompt_factory_hub/src/inference_runner.py \
  --compiled-path /root/meta_prompt_factory_hub/artifacts/my_meta_generator_40examples.json \
  --task "Node.js API 장애 트러블슈팅 런북 생성기" \
  --domain coding \
  --min-prompt-len 100 \
  --min-reasoning-len 150 \
  --dump-ir-path /tmp/f5_ir.json \
  --output-mode STRUCTURED_4BLOCK
```

## Tests
```bash
python3 -m unittest -v /root/meta_prompt_factory_hub/tests/test_inference_runner.py
```
