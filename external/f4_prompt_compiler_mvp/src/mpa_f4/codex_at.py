from __future__ import annotations

import argparse
import io
import json
import sys
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


SCHEMA_VERSION = "codex-at-mvp-v1"
ARTIFACT_FILE_NAMES = [
    "TEAM_PLAN.md",
    "TEAM_PROGRESS.md",
    "TEAM_FINDINGS.md",
    "TEAM_BULLETIN.md",
    "MEMORY.md",
]
DEFAULT_CHECKPOINTS = [
    {"name": "Goal and plan defined", "condition": "Goal + plan exist", "done": False},
    {"name": "Changes implemented", "condition": "Required code changes applied", "done": False},
    {"name": "Verification completed", "condition": "Tests/manual checks recorded", "done": False},
]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ts_iso() -> str:
    return utc_now().isoformat(timespec="seconds")


def ts_human() -> str:
    return utc_now().strftime("%Y-%m-%d %H:%M UTC")


def md_cell(value: Any) -> str:
    text = str(value if value is not None else "")
    return text.replace("\n", " ").replace("|", "\\|").strip()


def base_state(root: Path, goal: str | None = None, project_name: str | None = None) -> dict[str, Any]:
    now = ts_iso()
    return {
        "schema_version": SCHEMA_VERSION,
        "created_at": now,
        "updated_at": now,
        "project_name": project_name or root.name,
        "goal": goal or "",
        "plan": [],
        "progress_entries": [],
        "checkpoints": deepcopy(DEFAULT_CHECKPOINTS),
        "findings": [],
        "insights": [],
        "bulletin": [],
        "memory": [],
    }


def codex_os_dir(root: Path) -> Path:
    return root / ".codex-os"


def artifacts_dir(root: Path) -> Path:
    return codex_os_dir(root) / "artifacts"


def state_file(root: Path) -> Path:
    return codex_os_dir(root) / "state.json"


def team_artifacts_dir(root: Path) -> Path:
    return root / ".team-os" / "artifacts"


def ensure_state_shape(state: dict[str, Any], root: Path) -> dict[str, Any]:
    changed = False
    state.setdefault("schema_version", SCHEMA_VERSION)
    state.setdefault("created_at", ts_iso())
    state.setdefault("updated_at", ts_iso())
    if "project_name" not in state:
        state["project_name"] = root.name
        changed = True
    if "goal" not in state:
        state["goal"] = ""
        changed = True
    for key in ("plan", "progress_entries", "findings", "insights", "bulletin", "memory"):
        if not isinstance(state.get(key), list):
            state[key] = []
            changed = True
    checkpoints = state.get("checkpoints")
    if not isinstance(checkpoints, list):
        state["checkpoints"] = deepcopy(DEFAULT_CHECKPOINTS)
        changed = True
    else:
        for cp in checkpoints:
            if not isinstance(cp, dict):
                continue
            cp.setdefault("name", "Unnamed checkpoint")
            cp.setdefault("condition", "")
            cp.setdefault("done", False)
    if changed:
        state["updated_at"] = ts_iso()
    return state


def load_state(root: Path) -> dict[str, Any]:
    path = state_file(root)
    if not path.exists():
        raise SystemExit(f"State not initialized: {path}. Run `python scripts/codex_at.py init` first.")
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"Invalid JSON in {path}: {e.msg} (pos {e.pos})") from e
    if not isinstance(state, dict):
        raise SystemExit(f"Invalid state format in {path}: expected JSON object")
    return ensure_state_shape(state, root)


def save_state(root: Path, state: dict[str, Any]) -> None:
    path = state_file(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = ts_iso()
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _render_plan_md(state: dict[str, Any]) -> str:
    lines = ["# Team Plan", ""]
    lines.append(f"Project: {state.get('project_name', '')}")
    lines.append("")
    goal = str(state.get("goal") or "").strip()
    lines.append("## Goal")
    lines.append(goal if goal else "(not set)")
    lines.append("")
    lines.append("## Plan")
    lines.append("")
    lines.append("| # | Status | Task | Updated |")
    lines.append("|---|--------|------|---------|")
    plan = state.get("plan") or []
    if plan:
        for idx, item in enumerate(plan, start=1):
            lines.append(
                f"| {idx} | {md_cell(item.get('status', 'pending'))} | "
                f"{md_cell(item.get('text', ''))} | {md_cell(item.get('updated_at', ''))} |"
            )
    else:
        lines.append("| - | - | (no plan items) | - |")
    return "\n".join(lines) + "\n"


def _render_progress_md(state: dict[str, Any]) -> str:
    lines = ["# Team Progress", "", "## Status Board", ""]
    lines.append("| Agent | Task | Progress | Updated | Note |")
    lines.append("|-------|------|----------|---------|------|")
    entries = state.get("progress_entries") or []
    if entries:
        for entry in reversed(entries[-20:]):
            lines.append(
                f"| {md_cell(entry.get('agent', 'Codex'))} | {md_cell(entry.get('task', ''))} | "
                f"{md_cell(entry.get('progress', ''))} | {md_cell(entry.get('timestamp', ''))} | "
                f"{md_cell(entry.get('note', ''))} |"
            )
    else:
        lines.append("| - | - | (no progress entries) | - | - |")

    lines.append("")
    lines.append("## Checkpoints")
    lines.append("")
    lines.append("| # | Name | Condition | Done |")
    lines.append("|---|------|-----------|------|")
    checkpoints = state.get("checkpoints") or []
    if checkpoints:
        for idx, cp in enumerate(checkpoints, start=1):
            done_mark = "[x]" if cp.get("done") else "[ ]"
            lines.append(
                f"| {idx} | {md_cell(cp.get('name', ''))} | {md_cell(cp.get('condition', ''))} | {done_mark} |"
            )
    else:
        lines.append("| - | - | - | - |")
    return "\n".join(lines) + "\n"


def _render_findings_md(state: dict[str, Any]) -> str:
    findings = state.get("findings") or []
    by_source: dict[str, dict[str, int]] = {}
    for item in findings:
        source = str(item.get("source") or "unknown")
        row = by_source.setdefault(source, {"found": 0, "core": 0, "isolated": 0})
        row["found"] += 1
        if item.get("core"):
            row["core"] += 1
        if item.get("isolated"):
            row["isolated"] += 1

    lines = ["# Team Findings", "> Codex-AT generated summary.", "", "### Cross-Validation Summary", ""]
    lines.append("| Source | Found | Core | Isolated |")
    lines.append("|--------|-------|------|----------|")
    if by_source:
        for source, row in sorted(by_source.items()):
            lines.append(f"| {md_cell(source)} | {row['found']} | {row['core']} | {row['isolated']} |")
    else:
        lines.append("| - | 0 | 0 | 0 |")

    lines.append("")
    lines.append("### Core Notes")
    lines.append("")
    lines.append("| # | Path | Relevance | Source |")
    lines.append("|---|------|-----------|--------|")
    core_items = [f for f in findings if f.get("core")]
    if core_items:
        for idx, item in enumerate(core_items[-20:], start=1):
            lines.append(
                f"| {idx} | {md_cell(item.get('path', ''))} | {md_cell(item.get('relevance', ''))} | "
                f"{md_cell(item.get('source', ''))} |"
            )
    else:
        lines.append("| - | - | - | - |")

    lines.append("")
    lines.append("### Key Insights")
    insights = state.get("insights") or []
    if insights:
        for idx, insight in enumerate(insights[-20:], start=1):
            lines.append(f"{idx}. {str(insight).strip()}")
    else:
        lines.append("1. (no insights recorded)")

    if findings:
        lines.append("")
        lines.append("### Latest Finding Notes")
        for item in findings[-5:]:
            path = item.get("path") or "(no path)"
            note = item.get("note") or ""
            lines.append(f"- [{item.get('timestamp', '')}] {path}: {note}")
    return "\n".join(lines) + "\n"


def _render_bulletin_md(state: dict[str, Any]) -> str:
    lines = [
        "# Team Bulletin",
        "> Append-only. Do not modify existing entries.",
        "> Format: ## [YYYY-MM-DD HH:MM UTC] - Agent Name",
        "",
    ]
    for item in state.get("bulletin") or []:
        lines.append(f"## [{item.get('timestamp', '')}] - {item.get('agent', 'Codex')}")
        lines.append(str(item.get("message") or "").strip() or "(empty)")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _render_memory_md(state: dict[str, Any]) -> str:
    lines = ["# Shared Memory", "", "> Persistent memory across Codex-AT sessions.", ""]
    memory = state.get("memory") or []
    if not memory:
        lines.append("- (empty)")
        return "\n".join(lines) + "\n"
    for item in memory[-100:]:
        if isinstance(item, dict):
            lines.append(f"- [{item.get('timestamp', '')}] {item.get('text', '')}")
        else:
            lines.append(f"- {item}")
    return "\n".join(lines) + "\n"


def render_artifacts(state: dict[str, Any]) -> dict[str, str]:
    return {
        "TEAM_PLAN.md": _render_plan_md(state),
        "TEAM_PROGRESS.md": _render_progress_md(state),
        "TEAM_FINDINGS.md": _render_findings_md(state),
        "TEAM_BULLETIN.md": _render_bulletin_md(state),
        "MEMORY.md": _render_memory_md(state),
    }


def write_artifacts(root: Path, state: dict[str, Any]) -> dict[str, Any]:
    out_dir = artifacts_dir(root)
    out_dir.mkdir(parents=True, exist_ok=True)
    rendered = render_artifacts(state)
    for name, content in rendered.items():
        (out_dir / name).write_text(content, encoding="utf-8")

    synced = False
    synced_count = 0
    team_dir = team_artifacts_dir(root)
    if team_dir.exists():
        team_dir.mkdir(parents=True, exist_ok=True)
        for name, content in rendered.items():
            (team_dir / name).write_text(content, encoding="utf-8")
            synced_count += 1
        synced = True
    return {"artifact_dir": str(out_dir), "synced_team_os": synced, "synced_count": synced_count}


def save_and_render(root: Path, state: dict[str, Any]) -> dict[str, Any]:
    save_state(root, state)
    return write_artifacts(root, state)


def normalize_plan_status(value: str) -> str:
    raw = value.strip().lower()
    aliases = {
        "todo": "pending",
        "pending": "pending",
        "inprogress": "in_progress",
        "in-progress": "in_progress",
        "in_progress": "in_progress",
        "doing": "in_progress",
        "active": "in_progress",
        "done": "done",
        "completed": "done",
        "complete": "done",
    }
    if raw not in aliases:
        raise SystemExit(f"Unsupported plan status: {value}")
    return aliases[raw]


def parse_plan_item(raw_item: str) -> dict[str, str]:
    if ":" in raw_item:
        maybe_status, text = raw_item.split(":", 1)
        maybe_status_norm = maybe_status.strip().lower().replace("-", "_")
        if maybe_status_norm in {"pending", "todo", "in_progress", "inprogress", "in-progress", "doing", "active", "done", "completed", "complete"}:
            status = normalize_plan_status(maybe_status)
            return {"status": status, "text": text.strip()}
    return {"status": "pending", "text": raw_item.strip()}


def enforce_plan_rules(plan: list[dict[str, Any]]) -> None:
    in_progress_count = sum(1 for item in plan if item.get("status") == "in_progress")
    if in_progress_count > 1:
        raise SystemExit("Plan invalid: only one item may be in_progress")


def cmd_init(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    sf = state_file(root)
    if sf.exists() and not args.force:
        state = load_state(root)
        changed = False
        if args.goal is not None and args.goal != state.get("goal"):
            state["goal"] = args.goal
            changed = True
        if args.project_name and args.project_name != state.get("project_name"):
            state["project_name"] = args.project_name
            changed = True
        result = save_and_render(root, state) if changed or args.render else write_artifacts(root, state)
        print(f"Codex-AT already initialized: {sf}")
        print(f"artifacts: {result['artifact_dir']}")
        print(f"team-os sync: {'yes' if result['synced_team_os'] else 'no'}")
        return 0

    state = base_state(root=root, goal=args.goal, project_name=args.project_name)
    result = save_and_render(root, state)
    print(f"Initialized Codex-AT: {sf}")
    print(f"artifacts: {result['artifact_dir']}")
    print(f"team-os sync: {'yes' if result['synced_team_os'] else 'no'}")
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    state = load_state(root)

    if args.goal is not None:
        state["goal"] = args.goal

    if args.reset:
        state["plan"] = []

    for raw_item in args.item or []:
        parsed = parse_plan_item(raw_item)
        if not parsed["text"]:
            raise SystemExit("Plan item text cannot be empty")
        state["plan"].append(
            {
                "status": parsed["status"],
                "text": parsed["text"],
                "created_at": ts_iso(),
                "updated_at": ts_iso(),
            }
        )

    if args.set_status:
        idx, status = args.set_status
        if idx < 1 or idx > len(state["plan"]):
            raise SystemExit(f"Plan index out of range: {idx}")
        state["plan"][idx - 1]["status"] = normalize_plan_status(status)
        state["plan"][idx - 1]["updated_at"] = ts_iso()

    enforce_plan_rules(state["plan"])
    result = save_and_render(root, state)
    print(f"Plan updated. items={len(state['plan'])} team-os sync={'yes' if result['synced_team_os'] else 'no'}")
    return 0


def cmd_progress(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    state = load_state(root)

    entry = {
        "timestamp": ts_human(),
        "agent": args.agent,
        "task": args.task,
        "progress": args.progress,
        "note": args.note or "",
    }
    state["progress_entries"].append(entry)

    if args.plan_index is not None:
        idx = args.plan_index
        if idx < 1 or idx > len(state["plan"]):
            raise SystemExit(f"Plan index out of range: {idx}")
        if args.plan_status:
            state["plan"][idx - 1]["status"] = normalize_plan_status(args.plan_status)
            state["plan"][idx - 1]["updated_at"] = ts_iso()
            enforce_plan_rules(state["plan"])

    if args.checkpoint is not None:
        cp_idx = args.checkpoint
        checkpoints = state.get("checkpoints") or []
        if cp_idx < 1 or cp_idx > len(checkpoints):
            raise SystemExit(f"Checkpoint index out of range: {cp_idx}")
        checkpoints[cp_idx - 1]["done"] = bool(args.checkpoint_done)

    if args.add_bulletin:
        state["bulletin"].append(
            {
                "timestamp": ts_human(),
                "agent": args.agent,
                "message": args.add_bulletin,
            }
        )

    result = save_and_render(root, state)
    print(
        f"Progress logged. total_entries={len(state['progress_entries'])} "
        f"team-os sync={'yes' if result['synced_team_os'] else 'no'}"
    )
    return 0


def cmd_finding(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    state = load_state(root)
    finding = {
        "timestamp": ts_human(),
        "path": args.path or "",
        "relevance": args.relevance,
        "source": args.source,
        "note": args.note,
        "core": bool(args.core),
        "isolated": bool(args.isolated),
    }
    state["findings"].append(finding)
    if args.insight:
        state["insights"].append(args.insight)
    result = save_and_render(root, state)
    print(
        f"Finding recorded. total_findings={len(state['findings'])} "
        f"team-os sync={'yes' if result['synced_team_os'] else 'no'}"
    )
    return 0


def cmd_bulletin(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    state = load_state(root)
    state["bulletin"].append(
        {
            "timestamp": ts_human(),
            "agent": args.agent,
            "message": args.message,
        }
    )
    result = save_and_render(root, state)
    print(
        f"Bulletin appended. total_entries={len(state['bulletin'])} "
        f"team-os sync={'yes' if result['synced_team_os'] else 'no'}"
    )
    return 0


def cmd_memory(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    state = load_state(root)
    state["memory"].append({"timestamp": ts_human(), "text": args.text})
    result = save_and_render(root, state)
    print(
        f"Memory appended. total_entries={len(state['memory'])} "
        f"team-os sync={'yes' if result['synced_team_os'] else 'no'}"
    )
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    state = load_state(root)
    plan = state.get("plan") or []
    progress_entries = state.get("progress_entries") or []
    findings = state.get("findings") or []
    bulletins = state.get("bulletin") or []
    checkpoints = state.get("checkpoints") or []
    done_checkpoints = sum(1 for cp in checkpoints if cp.get("done"))
    in_progress = [item for item in plan if item.get("status") == "in_progress"]

    print("=== CODEX-AT STATUS ===")
    print(f"root: {root}")
    print(f"state: {state_file(root)}")
    print(f"schema: {state.get('schema_version')}")
    print(f"updated_at: {state.get('updated_at')}")
    print(f"project: {state.get('project_name')}")
    print(f"goal: {state.get('goal') or '(not set)'}")
    print(f"plan_items: {len(plan)} (in_progress={len(in_progress)})")
    print(f"progress_entries: {len(progress_entries)}")
    print(f"findings: {len(findings)}")
    print(f"bulletin_entries: {len(bulletins)}")
    print(f"checkpoints: {done_checkpoints}/{len(checkpoints)} done")
    print(f"artifacts: {artifacts_dir(root)}")
    print(f"team_os_artifacts: {team_artifacts_dir(root)} (exists={team_artifacts_dir(root).exists()})")
    if plan:
        print("")
        print("Plan:")
        for idx, item in enumerate(plan, start=1):
            print(f"  {idx}. [{item.get('status')}] {item.get('text')}")
    if progress_entries:
        latest = progress_entries[-1]
        print("")
        print(
            "Latest progress: "
            f"[{latest.get('timestamp')}] {latest.get('agent')}: {latest.get('task')} -> "
            f"{latest.get('progress')} ({latest.get('note')})"
        )
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    errors: list[str] = []
    warnings: list[str] = []
    try:
        state = load_state(root)
    except SystemExit as e:
        print(str(e))
        return 1

    if not isinstance(state.get("goal"), str):
        errors.append("goal must be a string")
    if not isinstance(state.get("plan"), list):
        errors.append("plan must be a list")
    else:
        try:
            enforce_plan_rules(state["plan"])
        except SystemExit as e:
            errors.append(str(e))

    sf = state_file(root)
    if not sf.exists():
        errors.append(f"missing state file: {sf}")
    else:
        try:
            json.loads(sf.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            errors.append(f"invalid state JSON: {e.msg} (pos {e.pos})")

    art_dir = artifacts_dir(root)
    if not art_dir.exists():
        errors.append(f"missing artifacts dir: {art_dir}")
    else:
        for name in ARTIFACT_FILE_NAMES:
            path = art_dir / name
            if not path.exists():
                errors.append(f"missing artifact: {path}")
            elif path.stat().st_size == 0:
                warnings.append(f"empty artifact: {path}")

    team_dir = team_artifacts_dir(root)
    if team_dir.exists():
        for name in ARTIFACT_FILE_NAMES:
            if not (team_dir / name).exists():
                warnings.append(f".team-os artifacts missing synced file: {team_dir / name}")
    else:
        warnings.append(".team-os/artifacts not present (sync skipped)")

    print("=== CODEX-AT VERIFY ===")
    if errors:
        print(f"errors: {len(errors)}")
        for msg in errors:
            print(f"- {msg}")
    else:
        print("errors: 0")
    if warnings:
        print(f"warnings: {len(warnings)}")
        for msg in warnings:
            print(f"- {msg}")
    else:
        print("warnings: 0")
    print(f"result: {'PASS' if not errors else 'FAIL'}")
    return 0 if not errors else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="codex_at",
        description="Codex-AT MVP: file-based orchestration state + markdown artifacts for Codex workflows.",
    )
    p.add_argument("--root", default=".", help="Project root (default: current directory)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp_init = sub.add_parser("init", help="Initialize .codex-os state and artifacts")
    sp_init.add_argument("--goal", help="Initial goal text")
    sp_init.add_argument("--project-name", help="Display project name (defaults to directory name)")
    sp_init.add_argument("--force", action="store_true", help="Reinitialize and overwrite existing state")
    sp_init.add_argument("--render", action="store_true", help="Force artifact re-render when already initialized")
    sp_init.set_defaults(func=cmd_init)

    sp_plan = sub.add_parser("plan", help="Update goal and plan items")
    sp_plan.add_argument("--goal", help="Update goal text")
    sp_plan.add_argument("--reset", action="store_true", help="Clear current plan before adding new items")
    sp_plan.add_argument(
        "--item",
        action="append",
        help="Plan item. Format: 'status:text' or 'text'. status in pending/in_progress/done",
    )
    sp_plan.add_argument(
        "--set-status",
        nargs=2,
        metavar=("INDEX", "STATUS"),
        help="Update existing plan item status (1-based index)",
    )
    sp_plan.set_defaults(func=cmd_plan)

    sp_progress = sub.add_parser("progress", help="Append progress entry")
    sp_progress.add_argument("--agent", default="Codex")
    sp_progress.add_argument("--task", required=True, help="Task label")
    sp_progress.add_argument("--progress", required=True, help="Progress text (e.g. started, blocked, done)")
    sp_progress.add_argument("--note", help="Optional note")
    sp_progress.add_argument("--plan-index", type=int, help="Optional 1-based plan item index to update")
    sp_progress.add_argument("--plan-status", help="Optional status to set on --plan-index")
    sp_progress.add_argument("--checkpoint", type=int, help="Optional checkpoint index to mark")
    sp_progress.add_argument(
        "--checkpoint-done",
        action="store_true",
        help="With --checkpoint, mark the checkpoint as done (default false)",
    )
    sp_progress.add_argument("--add-bulletin", help="Also append a bulletin entry with this message")
    sp_progress.set_defaults(func=cmd_progress)

    sp_finding = sub.add_parser("finding", help="Record finding + optional insight")
    sp_finding.add_argument("--path", help="Related file/path")
    sp_finding.add_argument("--relevance", default="medium", choices=["low", "medium", "high"])
    sp_finding.add_argument("--source", default="observed", help="observed/test/log/inferred/user/etc.")
    sp_finding.add_argument("--note", required=True, help="Finding note")
    sp_finding.add_argument("--core", action="store_true", help="Mark as core finding")
    sp_finding.add_argument("--isolated", action="store_true", help="Mark as isolated finding")
    sp_finding.add_argument("--insight", help="Optional key insight line to add")
    sp_finding.set_defaults(func=cmd_finding)

    sp_bulletin = sub.add_parser("bulletin", help="Append bulletin entry")
    sp_bulletin.add_argument("--agent", default="Codex")
    sp_bulletin.add_argument("--message", required=True)
    sp_bulletin.set_defaults(func=cmd_bulletin)

    sp_memory = sub.add_parser("memory", help="Append shared memory entry")
    sp_memory.add_argument("--text", required=True)
    sp_memory.set_defaults(func=cmd_memory)

    sp_status = sub.add_parser("status", help="Show current state summary")
    sp_status.set_defaults(func=cmd_status)

    sp_verify = sub.add_parser("verify", help="Validate state and generated artifacts")
    sp_verify.set_defaults(func=cmd_verify)

    return p


def _coerce_plan_args(args: argparse.Namespace) -> None:
    if getattr(args, "set_status", None):
        idx_str, status = args.set_status
        try:
            idx = int(idx_str)
        except ValueError as e:
            raise SystemExit(f"Invalid plan index: {idx_str}") from e
        args.set_status = (idx, status)


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    _coerce_plan_args(args)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
