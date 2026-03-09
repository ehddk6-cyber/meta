from __future__ import annotations

import os
from pathlib import Path


def _iter_env_files() -> list[Path]:
    home = Path.home()
    return [
        home / ".config" / "mpa_f4" / ".env",
        home / ".config" / "mpa_f4" / "env",
        Path.cwd() / ".env",
    ]


def _parse_env_line(line: str) -> tuple[str, str] | None:
    raw = line.strip()
    if not raw or raw.startswith("#"):
        return None
    if raw.startswith("export "):
        raw = raw[len("export ") :].strip()
    if "=" not in raw:
        return None
    k, v = raw.split("=", 1)
    key = k.strip()
    if not key:
        return None
    val = v.strip()
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        val = val[1:-1]
    return key, val


def load_persistent_env(*, overwrite: bool = False) -> dict[str, str]:
    loaded: dict[str, str] = {}
    for path in _iter_env_files():
        if not path.exists() or not path.is_file():
            continue
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                parsed = _parse_env_line(line)
                if parsed is None:
                    continue
                key, val = parsed
                if overwrite or key not in os.environ:
                    os.environ[key] = val
                    loaded[key] = val
        except Exception:
            continue
    return loaded

