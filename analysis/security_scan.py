#!/usr/bin/env python3
"""Lightweight security scan for sensitive patterns across repo.

This script scans Python and related files for common secret patterns
and reports potential exposures without printing actual keys.
"""

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # analysis/ -> repo root
TARGETS = [ROOT / "src", ROOT / "external", ROOT / "tests"]

PATTERNS = [
    r"PRIMARY_API_KEY",
    r"GEMINI_API_KEY",
    r"OPENAI_API_KEY",
    r"API_KEY",
    r"SECRET",
    r"PASSWORD",
    r"ACCESS_TOKEN",
    r"TOKEN",
    r"PRIVATE_KEY",
    r"CLIENT_SECRET",
]


def scan_file(p: Path, terms: list) -> list:
    hits = []
    try:
        with p.open("r", encoding="utf-8", errors="ignore") as f:
            for i, line in enumerate(f, start=1):
                for t in terms:
                    if re.search(t, line, re.IGNORECASE):
                        hits.append((i, line.strip(), t))
                        break
    except Exception:
        pass
    return hits


def main():
    findings = []
    for root in TARGETS:
        if not root.exists():
            continue
        for file_path in root.rglob("*"):
            if file_path.is_file():
                # only text-ish files
                if file_path.suffix in {".py", ".yaml", ".yml", ".json", ".md", ".txt"}:
                    hits = scan_file(file_path, PATTERNS)
                    for ln, content, term in hits:
                        findings.append(
                            {
                                "path": str(file_path),
                                "line": ln,
                                "snippet": content,
                                "match": term,
                            }
                        )

    # Output report
    report_path = ROOT / "analysis" / "security_scan_report.md"
    with report_path.open("w", encoding="utf-8") as f:
        f.write("# Security Scan Report\n\n")
        f.write(f"Total findings: {len(findings)}\n\n")
        for item in findings:
            f.write(
                f"- {item['path']}:[Line {item['line']}] {item['snippet']} (match: {item['match']})\n"
            )

    print(f"Findings: {len(findings)}. Report written to {report_path}")

    # Also print a compact summary to stdout
    if findings:
        print("\nTop examples:")
        for item in findings[:5]:
            print(f"- {item['path']} (line {item['line']}) => match: {item['match']}")


if __name__ == "__main__":
    main()
