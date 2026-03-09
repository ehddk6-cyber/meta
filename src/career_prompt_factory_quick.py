#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import os
import time

import dspy

from meta_prompt_factory import MetaPromptGenerator, build_metric
from career_prompt_factory import get_career_trainset


def parse_args():
    p = argparse.ArgumentParser(description='Quick DSPy compile for career prompts')
    p.add_argument('--model', default=os.getenv('PRIMARY_MODEL', 'gemini-3.1-flash-lite-preview'))
    p.add_argument(
        '--api-base',
        default=os.getenv('PRIMARY_API_BASE', os.getenv('GEMINI_API_BASE', 'https://generativelanguage.googleapis.com/v1beta/openai/')),
    )
    p.add_argument('--api-key', default=os.getenv('PRIMARY_API_KEY', os.getenv('GEMINI_API_KEY', '')))
    p.add_argument('--output', default='/root/meta_prompt_factory_hub/artifacts/career_dspy_prod_quick.json')
    return p.parse_args()


def main():
    args = parse_args()
    lm = dspy.LM(args.model, api_base=args.api_base, api_key=args.api_key, temperature=0.0, timeout=90, max_tokens=600)
    dspy.configure(lm=lm)

    trainset = get_career_trainset()
    metric = build_metric()
    student = dspy.ChainOfThought(MetaPromptGenerator)

    tele = dspy.BootstrapFewShot(
        metric=metric,
        teacher_settings={'lm': lm, 'temperature': 0.0},
        max_bootstrapped_demos=2,
        max_labeled_demos=3,
        max_rounds=1,
        max_errors=3,
    )

    started = time.time()
    compiled = tele.compile(student, trainset=trainset)
    mins = (time.time() - started) / 60
    compiled.save(args.output)
    print(f'saved={args.output}')
    print(f'elapsed_min={mins:.2f}')

    r = compiled(
        task_description='LEAN_APEX_COACH_LITE_V2_1와 LEAN_APEX_WRITER_LITE_V2_2를 개선하기 위한 평가 프롬프트와 개선안 프롬프트를 작성해줘.',
        domain='prompt_engineering',
    )
    print('sample_prompt_head=', (r.optimized_system_prompt or '')[:280].replace('\n',' '))


if __name__ == '__main__':
    main()
