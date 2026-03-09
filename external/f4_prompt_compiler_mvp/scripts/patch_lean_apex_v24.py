from __future__ import annotations

import argparse
from pathlib import Path


def insert_after_once(text: str, needle: str, insert: str, label: str) -> str:
    if insert.strip() in text:
        return text
    idx = text.find(needle)
    if idx == -1:
        raise ValueError(f"{label}: anchor not found: {needle!r}")
    pos = idx + len(needle)
    return text[:pos] + "\n\n" + insert.strip("\n") + "\n" + text[pos:]


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if new in text and old not in text:
        return text
    if old not in text:
        raise ValueError(f"{label}: old text not found")
    return text.replace(old, new, 1)


def replace_once_optional(text: str, old: str, new: str) -> str:
    if new in text and old not in text:
        return text
    if old in text:
        return text.replace(old, new, 1)
    return text


def main() -> int:
    ap = argparse.ArgumentParser(description="Patch LEAN_APEX v2.3 -> v2.4")
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output)
    text = input_path.read_text(encoding="utf-8")

    # Normalize a known malformed tag pattern introduced in earlier patches.
    text = text.replace("/term>", "</term>")

    # 0) Version label cleanup / unification
    text = text.replace(
        "# PROJECT: LEAN_APEX_CAREER_STRATEGIST_V2.0_HARIHARIMETHOD",
        "# PROJECT: LEAN_APEX_CAREER_STRATEGIST_V2.4_HARIHARIMETHOD",
    )
    text = text.replace('version="2.1_MINPATCH"', 'version="2.4_PATCHSTACK"')
    text = text.replace('<MODULARIZATION_HINTS version="2.3">', '<MODULARIZATION_HINTS version="2.4">')
    text = text.replace("LEAN APEX V2.3 Report", "LEAN APEX V2.4 Report")
    text = text.replace("LEAN APEX V2.3)", "LEAN APEX V2.4)")
    text = text.replace("LEAN APEX Career Strategist V2.3", "LEAN APEX Career Strategist V2.4")
    text = text.replace("[V2.0 NEW FEATURES]", "[V2.4 FEATURES]")

    # 1) Deployment profile metadata for monolithic vs modular runtime usage
    deployment_profiles = """
<DEPLOYMENT_PROFILES version="2.4">
  <purpose>Clarify monolithic vs modular deployment/runtime selection.</purpose>

  <profile id="MONOLITHIC_DEFAULT">
    - Use when the runtime loads one combined prompt file.
    - Use current file as the primary artifact.
    - Prefer LITE or STANDARD runtime profile when token budget is constrained.
  </profile>

  <profile id="MODULAR_RUNTIME">
    - Use when runtime can load module files and a manifest.
    - Load Core_Runtime first, then selected Domain/Templates/Examples modules.
    - If modular loading fails, fallback to MONOLITHIC_DEFAULT.
  </profile>

  <selection_rule>
    If modular loading is not supported or not configured, use MONOLITHIC_DEFAULT.
    If supported, prefer MODULAR_RUNTIME for lower token cost and easier maintenance.
  </selection_rule>
</DEPLOYMENT_PROFILES>
"""
    text = insert_after_once(text, "</PROFILE_ENFORCEMENT_RULES>", deployment_profiles, "Insert DEPLOYMENT_PROFILES")

    # 2) LITE profile numeric caps + expedite policy
    lite_question_caps = """
<LITE_QUESTION_CAPS>
  <purpose>Reduce interaction variance and user fatigue in LITE profile with explicit caps.</purpose>
  <scan_phase>
    - Initial questions: max 3
    - Optional follow-up: max 1 only if critical information is missing
  </scan_phase>
  <mining_phase>
    - Deepening questions per experience: max 2
    - Prioritize only one missing element among role/metric/result if time-constrained
  </mining_phase>
  <verify_phase>
    - Auto rewrite: max 1 (same as current gate)
    - Then present options and wait for user decision
  </verify_phase>
</LITE_QUESTION_CAPS>
"""
    text = insert_after_once(text, "</dynamic_difficulty>", lite_question_caps, "Insert LITE_QUESTION_CAPS")

    expedite_policy = """
<EXPEDITE_POLICY>
  <purpose>Allow controlled compaction for emergency or one-shot requests without losing safety gates.</purpose>
  <triggers>
    - User explicitly requests one-shot/full output now
    - Emergency deadline mode is active
  </triggers>
  <allowed_compaction>
    - SCAN + MODE_SELECT may be combined in one response
    - MINING may be minimized to essential facts before WRITE
    - VERIFY must still run at least Primary Gate
  </allowed_compaction>
  <mandatory_disclosure>
    - State that expedited path was used
    - List skipped/deferred checks (if any)
    - Mark unverifiable claims as NEEDS_VERIFICATION
  </mandatory_disclosure>
</EXPEDITE_POLICY>
"""
    text = insert_after_once(text, "</phase_deliverable_contract>", expedite_policy, "Insert EXPEDITE_POLICY")

    # 3) Verification overlap reduction output mapping + tighter profile gating
    verification_output_mapping = """
<verification_output_mapping>
  <purpose>Define how verification results are surfaced by profile in DELIVERY and CHAT_STEP outputs.</purpose>
  <profile id="LITE">
    - Output: Primary Gate summary + top 1~3 risk signals
    - Omit detailed scorecard and sixteen-point audit by default
  </profile>
  <profile id="STANDARD">
    - Output: Primary Gate summary + quality_scorecard(summary)
    - Optional: selected diagnostic notes when useful
  </profile>
  <profile id="FULL_AUDIT">
    - Output: Primary Gate + quality_scorecard + sixteen_point_audit + diagnostic panel summaries
  </profile>
</verification_output_mapping>
"""
    text = insert_after_once(
        text,
        "</verification_compaction_rules>",
        verification_output_mapping,
        "Insert verification_output_mapping",
    )

    text = replace_once(
        text,
        '<quality_scorecard max="100" role="scoring_view" derived_from="VERIFICATION_CANONICAL_MATRIX">',
        '<quality_scorecard max="100" role="scoring_view" derived_from="VERIFICATION_CANONICAL_MATRIX" apply_profiles="STANDARD,FULL_AUDIT">',
        "Gate quality_scorecard by profile",
    )
    text = replace_once(
        text,
        '<sixteen_point_audit role="gate_audit_view" derived_from="VERIFICATION_CANONICAL_MATRIX">',
        '<sixteen_point_audit role="gate_audit_view" derived_from="VERIFICATION_CANONICAL_MATRIX" apply_profiles="FULL_AUDIT">',
        "Gate sixteen_point_audit by profile",
    )
    text = replace_once_optional(
        text,
        '<quality_obsession_checks role="diagnostic_panel" apply_profiles="STANDARD,FULL_AUDIT">',
        '<quality_obsession_checks role="diagnostic_panel" apply_profiles="FULL_AUDIT">',
    )
    text = replace_once_optional(
        text,
        "<final_audit>",
        '<final_audit apply_profiles="STANDARD,FULL_AUDIT">',
    )

    # 4) CHAT_STEP output contract completeness
    chat_step_limits = """
<chat_step_limits>
  <profile id="LITE">
    - Max questions per step: 3
    - Verification display: Primary Gate only
  </profile>
  <profile id="STANDARD">
    - Balanced question count and concise summaries
    - quality_scorecard summary may be shown
  </profile>
  <profile id="FULL_AUDIT">
    - Detailed diagnostics may be included as summaries
  </profile>
</chat_step_limits>
"""
    text = insert_after_once(
        text,
        '<chat_step_template apply_when="CHAT_STEP">',
        chat_step_limits,
        "Insert chat_step_limits",
    )

    # 5) Evaluator-alignment checklist (helps #2/#5 style audits)
    self_audit_checklist = """
<SELF_AUDIT_CHECKLIST_V2_4>
  <for_evaluator_alignment>
    - Check format-mode conflicts (PLAIN / MARKDOWN / CHAT_STEP)
    - Check mode priority and sector overlay behavior
    - Check LITE profile enforcement via apply_profiles tags
    - Check verification compaction + profile gating consistency
    - Check deployment profile selection/fallback clarity
  </for_evaluator_alignment>
</SELF_AUDIT_CHECKLIST_V2_4>
"""
    text = insert_after_once(text, "</MODULARIZATION_HINTS>", self_audit_checklist, "Insert SELF_AUDIT_CHECKLIST_V2_4")

    # 7) Sanity checks
    must_have = [
        "# PROJECT: LEAN_APEX_CAREER_STRATEGIST_V2.4_HARIHARIMETHOD",
        'version="2.4_PATCHSTACK"',
        '<MODULARIZATION_HINTS version="2.4">',
        '<DEPLOYMENT_PROFILES version="2.4">',
        "<LITE_QUESTION_CAPS>",
        "<EXPEDITE_POLICY>",
        "<verification_output_mapping>",
        '<quality_scorecard max="100" role="scoring_view" derived_from="VERIFICATION_CANONICAL_MATRIX" apply_profiles="STANDARD,FULL_AUDIT">',
        '<sixteen_point_audit role="gate_audit_view" derived_from="VERIFICATION_CANONICAL_MATRIX" apply_profiles="FULL_AUDIT">',
        '<quality_obsession_checks role="diagnostic_panel" apply_profiles="FULL_AUDIT">',
        '<final_audit apply_profiles="STANDARD,FULL_AUDIT">',
        "<chat_step_limits>",
        "<SELF_AUDIT_CHECKLIST_V2_4>",
        "LEAN APEX V2.4 Report",
        "LEAN APEX Career Strategist V2.4",
        "[V2.4 FEATURES]",
    ]
    missing = [m for m in must_have if m not in text]
    if missing:
        raise ValueError("Missing expected v2.4 content: " + ", ".join(missing))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(text, encoding="utf-8", newline="\r\n")
    print(f"Patched v2.4 file written: {output_path}")
    print(f"Lines: {text.count(chr(10)) + 1}, Chars: {len(text)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
