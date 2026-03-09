from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


TOP_LEVEL_ORDER = [
    "GLOBAL_RUNTIME_GOVERNANCE",
    "TERMINOLOGY",
    "MODULARIZATION_HINTS",
    "ABSOLUTE_LAWS",
    "ADAPTIVE_ROUTER",
    "MINING_ENGINE",
    "INTELLIGENCE_CENTER",
    "WRITING_ENGINE",
    "FEW_SHOT_EXAMPLES",
    "VERIFICATION_SYSTEM",
    "INTERVIEW_BRIDGE",
    "EMOTIONAL_CALIBRATION",
    "EXECUTION_FLOW",
    "ERROR_HANDLING",
    "OUTPUT_PROTOCOL",
    "INITIALIZATION",
]


CATEGORY_MAP = {
    "GLOBAL_RUNTIME_GOVERNANCE": "core_runtime",
    "TERMINOLOGY": "core_runtime",
    "MODULARIZATION_HINTS": "core_runtime",
    "ABSOLUTE_LAWS": "core_runtime",
    "ADAPTIVE_ROUTER": "core_runtime",
    "MINING_ENGINE": "core_runtime",
    "INTELLIGENCE_CENTER": "domain_library",
    "WRITING_ENGINE": "domain_library",
    "FEW_SHOT_EXAMPLES": "examples",
    "VERIFICATION_SYSTEM": "core_runtime",
    "INTERVIEW_BRIDGE": "core_runtime",
    "EMOTIONAL_CALIBRATION": "core_runtime",
    "EXECUTION_FLOW": "core_runtime",
    "ERROR_HANDLING": "core_runtime",
    "OUTPUT_PROTOCOL": "templates",
    "INITIALIZATION": "core_runtime",
}


def find_block(text: str, tag: str, start_pos: int) -> tuple[int, int]:
    pat = re.compile(rf"<{tag}\b[^>]*>.*?</{tag}>", re.DOTALL)
    m = pat.search(text, start_pos)
    if not m:
        raise ValueError(f"Top-level block not found: {tag}")
    return m.start(), m.end()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--assembled-out", required=True)
    args = ap.parse_args()

    input_path = Path(args.input)
    out_dir = Path(args.out_dir)
    assembled_out = Path(args.assembled_out)
    text = input_path.read_text(encoding="utf-8")

    spans: list[dict] = []
    cursor = 0
    for tag in TOP_LEVEL_ORDER:
        s, e = find_block(text, tag, cursor)
        spans.append({"tag": tag, "start": s, "end": e, "category": CATEGORY_MAP[tag]})
        cursor = e

    # Basic ordering sanity
    for i in range(1, len(spans)):
        if spans[i]["start"] < spans[i - 1]["end"]:
            raise ValueError(f"Overlapping spans detected: {spans[i-1]['tag']} -> {spans[i]['tag']}")

    preamble = text[: spans[0]["start"]]
    tail = text[spans[-1]["end"] :]

    out_dir.mkdir(parents=True, exist_ok=True)
    for cat in sorted(set(CATEGORY_MAP.values()) | {"root"}):
        (out_dir / cat).mkdir(parents=True, exist_ok=True)

    # Write root preamble/tail
    (out_dir / "root" / "00_preamble.txt").write_text(preamble, encoding="utf-8", newline="\r\n")
    (out_dir / "root" / "99_tail.txt").write_text(tail, encoding="utf-8", newline="\r\n")

    manifest: dict[str, object] = {
        "source_file": str(input_path),
        "categories": ["core_runtime", "domain_library", "templates", "examples"],
        "chunks": [],
    }

    # Preserve exact slices including separators by attaching inter-block separator to each chunk except the last; tail stores final trailing data.
    assembled_parts: list[str] = [preamble]
    for idx, sp in enumerate(spans, start=1):
        chunk_text = text[sp["start"] : sp["end"]]
        # include separator to next block in the chunk file to preserve exact reassembly
        next_start = spans[idx]["start"] if idx < len(spans) else None
        separator = text[sp["end"] : next_start] if next_start is not None else ""
        chunk_plus_sep = chunk_text + separator
        chunk_name = f"{idx:02d}_{sp['tag'].lower()}.txt"
        rel_path = f"{sp['category']}/{chunk_name}"
        (out_dir / rel_path).write_text(chunk_plus_sep, encoding="utf-8", newline="\r\n")
        manifest["chunks"].append(
            {
                "index": idx,
                "tag": sp["tag"],
                "category": sp["category"],
                "path": rel_path,
                "start": sp["start"],
                "end": sp["end"],
            }
        )
        assembled_parts.append(chunk_plus_sep)

    assembled_parts.append(tail)
    reassembled = "".join(assembled_parts)

    assembled_out.parent.mkdir(parents=True, exist_ok=True)
    assembled_out.write_text(reassembled, encoding="utf-8", newline="\r\n")

    exact_match = reassembled == text
    manifest["preamble_path"] = "root/00_preamble.txt"
    manifest["tail_path"] = "root/99_tail.txt"
    manifest["reassembled_output"] = str(assembled_out)
    manifest["exact_match"] = exact_match
    manifest["assembly_order"] = [m["path"] for m in manifest["chunks"]]  # type: ignore[index]

    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8", newline="\r\n")

    # Human-friendly note
    readme = (
        "# LEAN_APEX v2.3 modular split\n\n"
        "- Categories: `core_runtime`, `domain_library`, `templates`, `examples`\n"
        "- `manifest.json` contains exact assembly order\n"
        f"- Exact reassembly match: `{exact_match}`\n"
    )
    (out_dir / "README.md").write_text(readme, encoding="utf-8", newline="\r\n")

    print(f"Modularized into: {out_dir}")
    print(f"Assembled copy: {assembled_out}")
    print(f"Exact reassembly match: {exact_match}")
    print(f"Chunks: {len(spans)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

