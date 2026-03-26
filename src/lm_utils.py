#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LM creation and health-check utilities."""

import os
import urllib.request
from pathlib import Path

import dspy

# Project root resolved relative to this file
HUB_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ARTIFACTS_DIR = str(HUB_ROOT / "artifacts")


def make_lm(model: str, api_base: str, api_key: str, temperature: float, timeout: int, max_tokens: int) -> dspy.LM:
    return dspy.LM(
        model,
        api_base=api_base,
        api_key=api_key,
        temperature=temperature,
        timeout=timeout,
        max_tokens=max_tokens,
    )


def ollama_ready(api_base: str, timeout_sec: int = 5) -> bool:
    url = f"{api_base.rstrip('/')}/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=timeout_sec) as resp:
            return resp.status == 200
    except Exception:
        return False


def uses_local_ollama(model: str, api_base: str) -> bool:
    m = (model or "").lower()
    base = (api_base or "").lower()
    return m.startswith("ollama_chat/") or "localhost:11434" in base or "127.0.0.1:11434" in base


def default_api_base() -> str:
    return os.getenv("PRIMARY_API_BASE", os.getenv("GEMINI_API_BASE", "https://generativelanguage.googleapis.com/v1beta/openai/"))


def default_api_key() -> str:
    return os.getenv("PRIMARY_API_KEY", os.getenv("GEMINI_API_KEY", ""))


def default_model() -> str:
    return os.getenv("PRIMARY_MODEL", "gemini-3.1-flash-lite-preview")
