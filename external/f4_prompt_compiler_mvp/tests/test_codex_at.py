from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from mpa_f4 import codex_at  # noqa: E402


def run_codex_at(argv: list[str]) -> tuple[int, str]:
    with patch.object(sys, "argv", ["codex_at", *argv]):
        with redirect_stdout(io.StringIO()) as buf:
            rc = codex_at.main()
    return rc, buf.getvalue()


class CodexAtCliTests(unittest.TestCase):
    def test_roundtrip_init_plan_progress_finding_and_verify(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".team-os" / "artifacts").mkdir(parents=True)

            rc, out = run_codex_at(
                ["--root", str(root), "init", "--goal", "Create and verify Codex-AT artifacts"]
            )
            self.assertEqual(rc, 0)
            self.assertIn("Initialized Codex-AT", out)
            self.assertIn("team-os sync: yes", out)

            rc, _ = run_codex_at(
                [
                    "--root",
                    str(root),
                    "plan",
                    "--reset",
                    "--item",
                    "done:Inspect",
                    "--item",
                    "in_progress:Implement",
                ]
            )
            self.assertEqual(rc, 0)

            rc, _ = run_codex_at(
                [
                    "--root",
                    str(root),
                    "progress",
                    "--task",
                    "Implement",
                    "--progress",
                    "done",
                    "--note",
                    "Applied changes",
                    "--plan-index",
                    "2",
                    "--plan-status",
                    "done",
                    "--checkpoint",
                    "1",
                    "--checkpoint-done",
                    "--add-bulletin",
                    "Implementation completed.",
                ]
            )
            self.assertEqual(rc, 0)

            rc, _ = run_codex_at(
                [
                    "--root",
                    str(root),
                    "finding",
                    "--path",
                    "scripts/codex_at.py",
                    "--relevance",
                    "high",
                    "--source",
                    "test",
                    "--note",
                    "Artifacts render and sync to .team-os",
                    "--core",
                    "--insight",
                    "File-based orchestration works without Claude hooks.",
                ]
            )
            self.assertEqual(rc, 0)

            rc, status_out = run_codex_at(["--root", str(root), "status"])
            self.assertEqual(rc, 0)
            self.assertIn("findings: 1", status_out)
            self.assertIn("bulletin_entries: 1", status_out)

            rc, verify_out = run_codex_at(["--root", str(root), "verify"])
            self.assertEqual(rc, 0)
            self.assertIn("result: PASS", verify_out)

            state = json.loads((root / ".codex-os" / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["goal"], "Create and verify Codex-AT artifacts")
            self.assertEqual(len(state["plan"]), 2)
            self.assertEqual(len(state["findings"]), 1)

            team_progress = (root / ".team-os" / "artifacts" / "TEAM_PROGRESS.md").read_text(encoding="utf-8")
            self.assertIn("Applied changes", team_progress)
            team_bulletin = (root / ".team-os" / "artifacts" / "TEAM_BULLETIN.md").read_text(encoding="utf-8")
            self.assertIn("Implementation completed.", team_bulletin)
            team_plan = (root / ".codex-os" / "artifacts" / "TEAM_PLAN.md").read_text(encoding="utf-8")
            self.assertIn("Create and verify Codex-AT artifacts", team_plan)

    def test_plan_rejects_multiple_in_progress_items(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_codex_at(["--root", str(root), "init"])

            with self.assertRaises(SystemExit) as ctx:
                run_codex_at(
                    [
                        "--root",
                        str(root),
                        "plan",
                        "--reset",
                        "--item",
                        "in_progress:first",
                        "--item",
                        "in_progress:second",
                    ]
                )

            self.assertIn("only one item may be in_progress", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
