#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
collect_traces_for_ft.py
DSPy 컴파일이나 기존 highscore 데이터셋에서
LLM 파인튜닝용 Instruction JSONL 데이터를 추출/생성하는 스크립트.
목표: 로컬 Qwen 9B 파인튜닝 데이터셋 제조
"""

import json
import os
from pathlib import Path

def main():
    hub_root = Path(os.path.dirname(os.path.abspath(__file__))).parent
    source_data = hub_root / "shared" / "golden_examples" / "f4_highscore_export.jsonl"
    out_dir = hub_root / "shared" / "finetune_data"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "qwen_9b_finetune_dataset.jsonl"

    if not source_data.exists():
        print(f"[WARN] 소스 데이터가 없습니다: {source_data}")
        return

    extracted_count = 0
    with open(source_data, "r", encoding="utf-8") as f_in, \
         open(out_file, "w", encoding="utf-8") as f_out:
        
        for line in f_in:
            line = line.strip()
            if not line:
                continue
            
            try:
                record = json.loads(line)
            except Exception:
                continue
                
            request_text = record.get("request", "")
            domain = record.get("domain", "general")
            response = record.get("response_text", "")
            
            if not request_text or not response:
                continue
                
            # Qwen 파인튜닝 포맷 (Alpaca/Instruction format)
            # system, instruction, output 구조 거나 단순히 user/assistant 대화 구조.
            ft_record = {
                "messages": [
                    {
                        "role": "system",
                        "content": "You are a Meta Prompt Engineer. Your task is to generate an optimized, highly structured system prompt for the given task and domain."
                    },
                    {
                        "role": "user",
                        "content": f"Task: {request_text}\nDomain: {domain}\n\nPlease generate a comprehensive system prompt."
                    },
                    {
                        "role": "assistant",
                        "content": response
                    }
                ]
            }
            
            f_out.write(json.dumps(ft_record, ensure_ascii=False) + "\n")
            extracted_count += 1

    print(f"[SUCCESS] Qwen 9B 파인튜닝용 데이터 {extracted_count}건 생성 완료: {out_file}")

if __name__ == "__main__":
    main()
