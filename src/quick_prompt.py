#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Instant prompt loader (<1 min)."""

import argparse
from pathlib import Path

try:
    from lm_utils import HUB_ROOT
except ImportError:
    HUB_ROOT = Path(__file__).resolve().parent.parent

ARTIFACTS_DIR = HUB_ROOT / "artifacts"
MAP = {
    'coach': ARTIFACTS_DIR / 'lean_apex_coach_lite_v2_2_production.txt',
    'writer': ARTIFACTS_DIR / 'lean_apex_writer_lite_v2_3_production.txt',
    'evaluator': ARTIFACTS_DIR / 'lean_apex_evaluator_v1.txt',
}


def main():
    p = argparse.ArgumentParser(description='Instant prompt loader (<1 min)')
    p.add_argument('--type', choices=['coach', 'writer', 'evaluator'], required=True)
    p.add_argument('--save', default='', help='Optional output file path')
    args = p.parse_args()

    src = MAP[args.type]
    if not src.exists():
        raise FileNotFoundError(f'missing prompt file: {src}')

    text = src.read_text(encoding='utf-8')
    if args.save:
        Path(args.save).write_text(text, encoding='utf-8')
        print(f'saved={args.save}')
    else:
        print(text)


if __name__ == '__main__':
    main()
