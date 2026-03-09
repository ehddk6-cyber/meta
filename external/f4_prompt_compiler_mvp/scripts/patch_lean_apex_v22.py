from __future__ import annotations

import argparse
import re
from pathlib import Path


def get_section(md: str, heading_prefix: str) -> str:
    pat = re.compile(rf"^## {re.escape(heading_prefix)}.*$", re.MULTILINE)
    m = pat.search(md)
    if not m:
        raise ValueError(f"Heading not found: {heading_prefix}")
    start = m.end()
    m2 = re.search(r"^## ", md[start:], re.MULTILINE)
    end = start + m2.start() if m2 else len(md)
    return md[start:end]


def xml_codeblocks(section: str) -> list[str]:
    return re.findall(r"```xml\r?\n(.*?)\r?\n```", section, flags=re.DOTALL)


def insert_after_once(text: str, needle: str, insert: str, label: str) -> str:
    if insert.strip() in text:
        return text
    idx = text.find(needle)
    if idx == -1:
        raise ValueError(f"{label}: anchor not found: {needle!r}")
    pos = idx + len(needle)
    return text[:pos] + "\n\n" + insert.strip("\n") + "\n" + text[pos:]


def insert_before_once(text: str, needle: str, insert: str, label: str) -> str:
    if insert.strip() in text:
        return text
    idx = text.find(needle)
    if idx == -1:
        raise ValueError(f"{label}: anchor not found: {needle!r}")
    return text[:idx] + insert.strip("\n") + "\n\n" + text[idx:]


def replace_tag_block(text: str, tag: str, replacement: str, label: str) -> str:
    # Handles <tag ...>...</tag>
    pattern = re.compile(
        rf"<{tag}\b[^>]*>.*?</{tag}>",
        flags=re.DOTALL,
    )
    if replacement.strip() in text:
        return text
    text2, n = pattern.subn(replacement.strip("\n"), text, count=1)
    if n != 1:
        raise ValueError(f"{label}: expected 1 replacement for <{tag}>, got {n}")
    return text2


def replace_first_principles_block(text: str, replacement: str) -> str:
    pattern = re.compile(
        r'<first_principles mode="정보 부족 시">.*?</first_principles>',
        flags=re.DOTALL,
    )
    if replacement.strip() in text:
        return text
    text2, n = pattern.subn(replacement.strip("\n"), text, count=1)
    if n != 1:
        # fallback: match any mode attr because some encoding/spacing variants may exist
        pattern2 = re.compile(r"<first_principles\b[^>]*>.*?</first_principles>", flags=re.DOTALL)
        text2, n = pattern2.subn(replacement.strip("\n"), text, count=1)
    if n != 1:
        raise ValueError(f"first_principles replacement failed; replaced {n}")
    return text2


def ensure_replaced(text: str, old: str, new: str, label: str) -> str:
    if new in text and old not in text:
        return text
    text2 = text.replace(old, new)
    if text2 == text:
        raise ValueError(f"{label}: text not found: {old!r}")
    return text2


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--v21-patch-doc", default="data/lean_apex_v2_1_minpatch_merge_kit.md")
    ap.add_argument("--v22-patch-doc", default="data/lean_apex_v2_2_patch_from_eval2_5.md")
    args = ap.parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output)
    v21_doc_path = Path(args.v21_patch_doc)
    v22_doc_path = Path(args.v22_patch_doc)

    src = input_path.read_text(encoding="utf-8")
    v21_md = v21_doc_path.read_text(encoding="utf-8")
    v22_md = v22_doc_path.read_text(encoding="utf-8")

    # Extract v2.1 code blocks
    v21_patch01 = xml_codeblocks(get_section(v21_md, "PATCH-01"))[0]
    v21_patch02 = xml_codeblocks(get_section(v21_md, "PATCH-02"))[0]
    v21_patch03 = xml_codeblocks(get_section(v21_md, "PATCH-03"))[0]
    v21_patch04_blocks = xml_codeblocks(get_section(v21_md, "PATCH-04"))
    v21_verif_exec_policy = v21_patch04_blocks[0]
    v21_iter_refinement = v21_patch04_blocks[1]
    v21_patch05 = xml_codeblocks(get_section(v21_md, "PATCH-05"))[0]
    v21_patch06_full = xml_codeblocks(get_section(v21_md, "PATCH-06"))[0]
    v21_patch07 = xml_codeblocks(get_section(v21_md, "PATCH-07"))[0]
    v21_patch08 = xml_codeblocks(get_section(v21_md, "PATCH-08"))[0]

    # Split PATCH-05 into two replacement blocks
    m = re.search(r"(<memory_management>.*?</memory_management>)\s*(<execution_rules\b[^>]*>.*?</execution_rules>)", v21_patch05, flags=re.DOTALL)
    if not m:
        raise ValueError("Could not split PATCH-05 memory_management / execution_rules blocks")
    v21_memory_mgmt = m.group(1)
    v21_execution_rules = m.group(2)

    # Split PATCH-06 into OUTPUT_MODE_ROUTER and PURE_TEXT_DNA blocks
    m2 = re.search(r"<OUTPUT_MODE_ROUTER>.*?</OUTPUT_MODE_ROUTER>", v21_patch06_full, flags=re.DOTALL)
    m3 = re.search(r"<PURE_TEXT_DNA\b[^>]*>.*?</PURE_TEXT_DNA>", v21_patch06_full, flags=re.DOTALL)
    if not (m2 and m3):
        raise ValueError("Could not extract OUTPUT_MODE_ROUTER/PURE_TEXT_DNA from PATCH-06")
    v21_output_mode_router = m2.group(0)
    v21_pure_text_dna = m3.group(0)

    # Extract v2.2 code blocks
    v22_patch_a = xml_codeblocks(get_section(v22_md, "PATCH-A"))[0]
    v22_patch_c = xml_codeblocks(get_section(v22_md, "PATCH-C"))[0]
    v22_patch_d = xml_codeblocks(get_section(v22_md, "PATCH-D"))[0]
    v22_patch_e = xml_codeblocks(get_section(v22_md, "PATCH-E"))[0]
    v22_patch_g = xml_codeblocks(get_section(v22_md, "PATCH-G"))[0] if xml_codeblocks(get_section(v22_md, "PATCH-G")) else None

    text = src

    # v2.1 patches
    text = insert_after_once(text, "<LEAN_APEX_CAREER_STRATEGIST_V2>", v21_patch01, "PATCH-01")
    text = insert_after_once(text, "</mode_decision>", v21_patch02, "PATCH-02")
    text = replace_first_principles_block(text, v21_patch03)
    text = insert_before_once(text, "<iterative_refinement>", v21_verif_exec_policy, "PATCH-04 insert verification_execution_policy")
    text = replace_tag_block(text, "iterative_refinement", v21_iter_refinement, "PATCH-04 replace iterative_refinement")
    text = replace_tag_block(text, "memory_management", v21_memory_mgmt, "PATCH-05 replace memory_management")
    text = replace_tag_block(text, "execution_rules", v21_execution_rules, "PATCH-05 replace execution_rules")
    text = insert_after_once(text, "<OUTPUT_PROTOCOL>", v21_output_mode_router, "PATCH-06 insert OUTPUT_MODE_ROUTER")
    text = replace_tag_block(text, "PURE_TEXT_DNA", v21_pure_text_dna, "PATCH-06 replace PURE_TEXT_DNA")
    text = ensure_replaced(text, "<apex_report_template>", '<apex_report_template apply_when="MARKDOWN_REPORT">', "PATCH-06 apex_report_template attr")
    text = ensure_replaced(text, "<variant_comparison_template>", '<variant_comparison_template apply_when="MARKDOWN_REPORT">', "PATCH-06 variant_comparison_template attr")
    text = ensure_replaced(text, "<question_fidelity_report>", '<question_fidelity_report apply_when="MARKDOWN_REPORT">', "PATCH-06 question_fidelity_report attr")
    text = text.replace("LEAN APEX V2.4 Ultimate", "LEAN APEX V2.1")
    text = insert_before_once(text, "</ERROR_HANDLING>", v21_patch07, "PATCH-07 insert error cases")
    text = insert_after_once(text, "</source_tagging>", v21_patch08, "PATCH-08 insert user_visible_source_policy")

    # v2.2 patches
    text = insert_after_once(text, "</SECURITY_BOUNDARY>", v22_patch_a, "PATCH-A insert DATA_HANDLING_POLICY")
    text = insert_after_once(text, "</state_machine>", v22_patch_c, "PATCH-C insert phase_deliverable_contract")
    text = insert_after_once(text, "</RUNTIME_PROFILES>", v22_patch_d, "PATCH-D insert PROFILE_ACTIVATION_MATRIX")
    text = insert_after_once(text, "<VERIFICATION_SYSTEM>", v22_patch_e, "PATCH-E insert POLICY_REFERENCE_MAP")

    # PATCH-B rename audit tag
    text = text.replace("<fifteen_point_audit>", "<sixteen_point_audit>")
    text = text.replace("</fifteen_point_audit>", "</sixteen_point_audit>")
    text = text.replace("fifteen_point_audit", "sixteen_point_audit")

    # PATCH-F version label unification (v2.2)
    text = text.replace("LEAN APEX V2.1", "LEAN APEX V2.2")
    text = text.replace("LEAN APEX V2.4 Ultimate", "LEAN APEX V2.2")

    # PATCH-G optional terminology (insert after GLOBAL_RUNTIME_GOVERNANCE open or before closing lean tag)
    if v22_patch_g and v22_patch_g.strip() not in text:
        text = insert_after_once(text, "</GLOBAL_RUNTIME_GOVERNANCE>", v22_patch_g, "PATCH-G insert TERMINOLOGY")

    # Basic sanity checks
    must_have = [
        "<GLOBAL_RUNTIME_GOVERNANCE version=\"2.1_MINPATCH\">",
        "<DATA_HANDLING_POLICY>",
        "<mode_resolution_policy>",
        "<verification_execution_policy>",
        "<PROFILE_ACTIVATION_MATRIX>",
        "<phase_deliverable_contract>",
        "<POLICY_REFERENCE_MAP>",
        "<OUTPUT_MODE_ROUTER>",
        '<case id="PROMPT_INJECTION_OR_OVERRIDE"',
        '<case id="CAPABILITY_UNAVAILABLE"',
        "<user_visible_source_policy>",
        "<sixteen_point_audit>",
    ]
    missing = [x for x in must_have if x not in text]
    if missing:
        raise ValueError("Missing expected inserted content: " + ", ".join(missing))

    forbidden = [
        "반드시 생성을 중단(STOP GENERATING)",
        "**[현재 단계:",
        "LEAN APEX V2.4 Ultimate",
        "<fifteen_point_audit>",
        "</fifteen_point_audit>",
    ]
    still_present = [x for x in forbidden if x in text]
    if still_present:
        raise ValueError("Forbidden legacy content still present: " + ", ".join(still_present))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(text, encoding="utf-8", newline="\r\n")

    print(f"Patched file written: {output_path}")
    print(f"Chars: {len(text)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
