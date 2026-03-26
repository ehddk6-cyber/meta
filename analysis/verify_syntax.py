#!/usr/bin/env python3
"""Verify Python syntax for src and external in this repo."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # analysis/ -> repo root
TARGETS = [ROOT / "src", ROOT / "external"]


def check_file(p: Path) -> tuple[bool, str]:
    try:
        with p.open("r", encoding="utf-8") as f:
            src = f.read()
        ast.parse(src, str(p))
        return True, ""
    except SyntaxError as e:
        return False, f"SyntaxError in {p}: {e}"
    except Exception as e:
        return False, f"Error reading {p}: {e}"


def main():
    fail = []
    for root in TARGETS:
        if not root.exists():
            continue
        for py in root.rglob("*.py"):
            ok, msg = check_file(py)
            if not ok:
                fail.append(msg)
    if fail:
        print("Syntax check failed:")
        for f in fail:
            print("-", f)
        raise SystemExit(1)
    print("Syntax check passed for all Python files.")


if __name__ == "__main__":
    main()
