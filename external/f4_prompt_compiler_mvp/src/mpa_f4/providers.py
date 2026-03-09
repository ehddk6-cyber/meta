from __future__ import annotations

import os
import shlex
import subprocess
import time
import json
from pathlib import Path
from dataclasses import dataclass
from typing import Any

from .models import RunResult, new_id, utc_now_iso


class ProviderError(RuntimeError):
    pass


@dataclass
class ProviderConfig:
    provider: str = "mock"
    model: str = "mock-echo"
    api_key_env: str | None = None
    base_url: str | None = None
    temperature: float | None = None
    max_output_tokens: int | None = None
    auth_mode: str | None = None  # api_key | codex_oauth | device_code
    oauth_token_command: str | None = None
    oauth_access_token: str | None = None


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 3)


def _mock_response(prompt: str, model: str) -> str:
    head = prompt.strip().splitlines()[:12]
    return (
        f"[MOCK:{model}] Prompt received. This is a simulated target-model response.\n"
        f"Prompt preview:\n" + "\n".join(head)
    )


def run_target_prompt(
    task_id: str,
    build_id: str,
    candidate_id: str,
    prompt: str,
    config: ProviderConfig,
) -> RunResult:
    started = time.time()
    started_iso = utc_now_iso()
    provider = config.provider.lower()
    try:
        if provider == "mock":
            text = _mock_response(prompt, config.model)
            status = "success"
            raw: dict[str, Any] = {"provider": "mock"}
            cost = 0.0
        elif provider in {"openai", "openai_compatible", "openrouter", "ollama", "gemini"}:
            text, raw = _run_chat_completions(prompt, config)
            status = "success"
            cost = None
        else:
            raise ProviderError(
                f"Unsupported provider '{config.provider}'. "
                f"Use: mock / openai / gemini / openrouter / ollama / openai_compatible"
            )
        err_type = None
        err_msg = None
    except Exception as e:  # noqa: BLE001
        text = ""
        raw = {}
        status = "error"
        err_type = e.__class__.__name__
        err_msg = str(e)
        cost = None

    ended = time.time()
    ended_iso = utc_now_iso()
    return RunResult(
        run_id=new_id("run"),
        task_id=task_id,
        build_id=build_id,
        candidate_id=candidate_id,
        provider=config.provider,
        model=config.model,
        started_at=started_iso,
        ended_at=ended_iso,
        latency_ms=int((ended - started) * 1000),
        status=status,
        response_text=text,
        response_length_chars=len(text),
        response_length_tokens_est=_estimate_tokens(text) if text else 0,
        error_type=err_type,
        error_message=err_msg,
        cost_usd_est=cost,
        raw=raw,
    )


# ── Provider defaults (base URL + API key env var) ────────────────────────────

_PROVIDER_DEFAULTS: dict[str, dict[str, str]] = {
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "api_key_env": "OPENROUTER_API_KEY",
    },
    "ollama": {
        "base_url": "http://localhost:11434/v1",
        "api_key_env": "",  # no real key needed
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "api_key_env": "OPENAI_API_KEY",
    },
    "gemini": {
        # Google Gemini OpenAI-compatible endpoint.
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "api_key_env": "GEMINI_API_KEY",
    },
    "openai_compatible": {
        "base_url": "",
        "api_key_env": "OPENAI_API_KEY",
    },
}


def _run_chat_completions(prompt: str, config: ProviderConfig) -> tuple[str, dict[str, Any]]:
    """Run prompt via standard chat.completions endpoint.

    Supports: OpenAI, OpenRouter, Ollama, LM Studio, any OpenAI-compatible server.
    """
    try:
        from openai import OpenAI
    except Exception as e:  # noqa: BLE001
        raise ProviderError("openai package is required") from e

    provider_key = config.provider.lower()
    defaults = _PROVIDER_DEFAULTS.get(provider_key, {})

    # Resolve base URL
    base_url = config.base_url or defaults.get("base_url") or None

    auth_mode = str(config.auth_mode or "api_key").strip().lower()
    if auth_mode in {"codex_oauth", "device_code"}:
        api_key = _resolve_oauth_token(config, provider_key=provider_key)
    else:
        # Resolve API key
        key_env = config.api_key_env or defaults.get("api_key_env") or "OPENAI_API_KEY"
        if key_env:
            api_key = os.getenv(key_env)
            if not api_key:
                if provider_key == "ollama":
                    api_key = "ollama"
                else:
                    provider_hint = ""
                    if provider_key == "openrouter":
                        provider_hint = "\n  OpenRouter 키 발급: https://openrouter.ai/keys"
                    elif provider_key == "openai":
                        provider_hint = "\n  OpenAI 키 발급: https://platform.openai.com/api-keys"
                    elif provider_key == "gemini":
                        provider_hint = "\n  Gemini 키 발급: https://aistudio.google.com/app/apikey"
                    raise ProviderError(
                        f"API 키가 없습니다. 환경 변수를 설정하세요:\n"
                        f"  PowerShell: $env:{key_env}=\"your-key-here\"\n"
                        f"{provider_hint}"
                    )
        else:
            api_key = "no-key"

    client_kwargs: dict[str, Any] = {"api_key": api_key}
    if base_url:
        client_kwargs["base_url"] = base_url

    client = OpenAI(**client_kwargs)

    req: dict[str, Any] = {
        "model": config.model,
        "messages": [{"role": "user", "content": prompt}],
    }
    if config.temperature is not None:
        req["temperature"] = config.temperature
    if config.max_output_tokens is not None:
        req["max_tokens"] = config.max_output_tokens

    # OpenRouter: pass app info via extra headers (optional but recommended)
    extra_headers = {}
    if provider_key == "openrouter":
        extra_headers["HTTP-Referer"] = "https://github.com/f5-prompt-compiler"
        extra_headers["X-Title"] = "F5 Prompt Compiler MVP"

    # Transient provider failures (500/429/timeouts) are common in shared endpoints.
    # Retry a small number of times with short exponential backoff.
    max_attempts = 3
    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            resp = client.chat.completions.create(**req, extra_headers=extra_headers if extra_headers else None)
            text = resp.choices[0].message.content or ""
            raw: dict[str, Any] = {
                "id": getattr(resp, "id", None),
                "model": getattr(resp, "model", None),
                "attempt": attempt,
                "max_attempts": max_attempts,
            }
            if getattr(resp, "usage", None):
                raw["usage"] = {
                    "prompt_tokens": resp.usage.prompt_tokens,
                    "completion_tokens": resp.usage.completion_tokens,
                }
            return text, raw
        except Exception as e:  # noqa: BLE001
            last_error = e
            status_code = getattr(e, "status_code", None)
            should_retry = status_code in {429, 500, 502, 503, 504} or status_code is None
            if attempt < max_attempts and should_retry:
                time.sleep(0.6 * (2 ** (attempt - 1)))
                continue
            break

    err = _format_provider_exception(last_error, auth_mode=auth_mode, provider=provider_key, model=config.model)
    raise ProviderError(err) from last_error


def _format_provider_exception(err: Exception | None, *, auth_mode: str, provider: str, model: str) -> str:
    if err is None:
        return "Unknown provider error"
    status_code = getattr(err, "status_code", None)
    request_id = getattr(err, "request_id", None)
    body = getattr(err, "body", None)
    parts = [
        f"Provider call failed: provider={provider}, model={model}, auth_mode={auth_mode}",
        f"error_type={err.__class__.__name__}",
    ]
    if status_code is not None:
        parts.append(f"status_code={status_code}")
    if request_id:
        parts.append(f"request_id={request_id}")
    if body is not None:
        parts.append(f"body={body}")
    else:
        parts.append(f"message={err}")
    if auth_mode in {"codex_oauth", "device_code"}:
        parts.append(
            "hint=OAuth token from Codex login may be unavailable/expired for direct provider API; "
            "run `codex login status`, then retry or switch to API key mode."
        )
    return "\n".join(parts)


def _resolve_oauth_token(config: ProviderConfig, *, provider_key: str) -> str:
    """Resolve bearer token for OAuth/device-code flows.

    Notes:
    - This adapter does not perform OAuth handshake itself.
    - It reads either:
      1) explicit token (--oauth-access-token),
      2) env CODEX_OAUTH_ACCESS_TOKEN,
      3) command output (default: `codex auth token`).
    """
    if provider_key == "ollama":
        return "ollama"

    explicit = str(config.oauth_access_token or os.getenv("CODEX_OAUTH_ACCESS_TOKEN") or "").strip()
    if explicit:
        return explicit

    cmd = str(config.oauth_token_command or os.getenv("CODEX_OAUTH_TOKEN_COMMAND") or "codex auth token").strip()
    if not cmd:
        raise ProviderError("OAuth token command is empty. Set --oauth-token-command.")

    cmd_error = ""
    try:
        completed = subprocess.run(
            shlex.split(cmd),
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
    except Exception as e:  # noqa: BLE001
        cmd_error = f"failed to start: {e}"
        completed = None

    if completed is not None:
        if completed.returncode == 0:
            token = (completed.stdout or "").strip().splitlines()
            token = token[0].strip() if token else ""
            if token:
                return token
            cmd_error = "empty output"
        else:
            stderr = (completed.stderr or "").strip()
            cmd_error = f"exit_code={completed.returncode}, stderr={stderr[:240]}"

    file_token = _read_codex_auth_access_token()
    if file_token:
        return file_token

    raise ProviderError(
        "OAuth token resolution failed.\n"
        f"command: {cmd}\n"
        f"command_error: {cmd_error or 'unknown'}\n"
        "No token found in ~/.codex/auth.json.\n"
        "Try: `codex login --device-auth` then retry, or pass --oauth-access-token."
    )


def _read_codex_auth_access_token() -> str | None:
    path = Path.home() / ".codex" / "auth.json"
    if not path.exists():
        return None
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(obj, dict):
        return None
    tokens = obj.get("tokens")
    if not isinstance(tokens, dict):
        return None
    token = tokens.get("access_token")
    if token is None:
        return None
    out = str(token).strip()
    return out or None
