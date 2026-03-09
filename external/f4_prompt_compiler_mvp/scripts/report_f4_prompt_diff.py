from __future__ import annotations

import argparse
import difflib
import re
from pathlib import Path


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _extract_section_headers(text: str) -> list[str]:
    headers: list[str] = []
    patterns = [
        re.compile(r"^\d+\)\s+.+$"),          # 0) DEFINITIONS & DEFAULTS
        re.compile(r"^\[[A-Z0-9_ ]+\]$"),     # [GPT OVERLAY]
        re.compile(r"^Rule \d+\).+$"),        # Rule 1) ...
        re.compile(r"^Step \d+ .+$"),         # Step 0 — ...
        re.compile(r"^[A-Z][A-Z0-9_ \-/()]+$"),  # UPPER-ish titles
    ]
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if any(p.match(s) for p in patterns):
            headers.append(s)
    # de-dup while preserving order
    seen: set[str] = set()
    out: list[str] = []
    for h in headers:
        if h not in seen:
            seen.add(h)
            out.append(h)
    return out


def _header_presence(canonical_headers: list[str], compiled_text: str) -> tuple[list[str], list[str]]:
    present: list[str] = []
    missing: list[str] = []
    for h in canonical_headers:
        if h in compiled_text:
            present.append(h)
        else:
            missing.append(h)
    return present, missing


def _make_diff(canonical: str, compiled: str) -> list[str]:
    return list(
        difflib.unified_diff(
            canonical.splitlines(),
            compiled.splitlines(),
            fromfile="canonical",
            tofile="compiled",
            lineterm="",
        )
    )


def build_report(canonical_path: Path, compiled_path: Path, out_md: Path, max_preview_lines: int = 250) -> None:
    canonical = _read(canonical_path)
    compiled = _read(compiled_path)

    canonical_lines = canonical.splitlines()
    compiled_lines = compiled.splitlines()

    canonical_headers = _extract_section_headers(canonical)
    present_headers, missing_headers = _header_presence(canonical_headers, compiled)
    diff_lines = _make_diff(canonical, compiled)

    out_md.parent.mkdir(parents=True, exist_ok=True)
    diff_path = out_md.with_suffix(".diff")
    diff_path.write_text("\n".join(diff_lines) + ("\n" if diff_lines else ""), encoding="utf-8")

    missing_ratio = (len(missing_headers) / len(canonical_headers) * 100.0) if canonical_headers else 0.0

    md: list[str] = []
    md.append("# F4 Canonical vs Compiled Diff Report")
    md.append("")
    md.append("## Inputs")
    md.append(f"- canonical: `{canonical_path}`")
    md.append(f"- compiled: `{compiled_path}`")
    md.append(f"- full diff: `{diff_path}`")
    md.append("")
    md.append("## Size Summary")
    md.append(f"- canonical chars: `{len(canonical)}`")
    md.append(f"- compiled chars: `{len(compiled)}`")
    md.append(f"- canonical lines: `{len(canonical_lines)}`")
    md.append(f"- compiled lines: `{len(compiled_lines)}`")
    md.append("")
    md.append("## Section Coverage")
    md.append(f"- canonical headers detected: `{len(canonical_headers)}`")
    md.append(f"- headers present in compiled: `{len(present_headers)}`")
    md.append(f"- headers missing in compiled: `{len(missing_headers)}` (`{missing_ratio:.1f}%`) ")
    md.append("")

    md.append("### Missing Header Samples (up to 40)")
    for h in missing_headers[:40]:
        md.append(f"- {h}")
    if len(missing_headers) > 40:
        md.append(f"- ... and {len(missing_headers) - 40} more")
    md.append("")

    md.append("## Diff Preview")
    md.append(f"(first {max_preview_lines} lines)")
    md.append("```diff")
    for line in diff_lines[:max_preview_lines]:
        md.append(line)
    md.append("```")
    md.append("")
    md.append("## Interpretation")
    md.append("- compiled prompt는 canonical 설계서를 실행 목적에 맞게 축약/정규화한 결과다.")
    md.append("- 누락 헤더가 많을수록 컴파일 과정의 compaction(간소화)이 강하게 적용된 것으로 해석할 수 있다.")
    md.append("- 운영에서는 canonical을 기준으로 두고, compiled를 실행 프롬프트로 사용한다.")

    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate canonical vs compiled diff report for F4 meta prompt")
    parser.add_argument(
        "--canonical",
        default="data/F4_META_PROMPT_ARCHITECT_vFUSION_2026_4_REV_F4_CANONICAL.txt",
        help="Canonical source prompt path",
    )
    parser.add_argument(
        "--compiled",
        default="data/f4_system_prompt_full_bundle/project_system_final_prompt.txt",
        help="Compiled final prompt path",
    )
    parser.add_argument(
        "--out",
        default="data/f4_system_prompt_full_bundle/canonical_vs_compiled_diff_report.md",
        help="Output markdown report path",
    )
    parser.add_argument("--max-preview-lines", type=int, default=250)
    args = parser.parse_args()

    canonical = Path(args.canonical).resolve()
    compiled = Path(args.compiled).resolve()
    out = Path(args.out).resolve()
    build_report(canonical, compiled, out, max_preview_lines=args.max_preview_lines)
    print(f"wrote report: {out}")
    print(f"wrote diff:   {out.with_suffix('.diff')}")


if __name__ == "__main__":
    main()
