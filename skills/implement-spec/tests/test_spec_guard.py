#!/usr/bin/env python3
"""implement-spec 模板与工作区守卫联动测试。"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SKILL_ROOT = Path(__file__).resolve().parent.parent
ISOLATED_GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


class ImplementSpecContractTests(unittest.TestCase):
    def setUp(self):
        env_patch = patch.dict(os.environ, ISOLATED_GIT_ENV)
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def test_references_and_shared_scripts_present(self):
        skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        for rel in (
            "references/engineering-workspace.md",
            "references/big-repo-safety.md",
            "references/spec-template.md",
            "references/deep-module-design.md",
            "scripts/workspace_guard.py",
        ):
            self.assertIn(rel, skill_md)
            self.assertTrue((SKILL_ROOT / rel).is_file(), f"missing {rel}")
        tpl = (SKILL_ROOT / "references" / "spec-template.md").read_text(encoding="utf-8")
        self.assertIn("## Repo map", tpl)
        self.assertIn("## External blockers", tpl)

    def test_workspace_guard_cli_detect_and_verify(self):
        guard = SKILL_ROOT / "scripts" / "workspace_guard.py"
        with tempfile.TemporaryDirectory(prefix="impl-spec-") as td:
            root = Path(td)
            subprocess.run(["git", "init"], cwd=str(root), capture_output=True, check=True)
            r = subprocess.run([sys.executable, str(guard), "init-local", "--root", str(root)],
                               capture_output=True, text=True)
            self.assertEqual(0, r.returncode, r.stderr)
            feat = root / ".agent-work" / "feature" / "demo.md"
            feat.write_text("# Demo\nStatus: decided\n", encoding="utf-8")
            sha = subprocess.check_output([sys.executable, str(guard), "hash", str(feat)], text=True).strip()
            spec = root / ".agent-work" / "spec" / "demo.md"
            spec.write_text(
                f"# Demo Spec\n\nSource: `.agent-work/feature/demo.md` @ `{sha}`\n\n"
                "## Steps\n\n1. Step one. After: none. Check: `true`\n",
                encoding="utf-8",
            )
            vr = subprocess.run([sys.executable, str(guard), "verify-hash", "--spec", str(spec), "--root", str(root)],
                                capture_output=True, text=True)
            self.assertEqual(0, vr.returncode, vr.stdout + vr.stderr)

    def test_multi_repo_infra_spec_lifecycle(self):
        guard = SKILL_ROOT / "scripts" / "workspace_guard.py"
        with tempfile.TemporaryDirectory(prefix="impl-multi-") as td:
            ws = Path(td)
            (ws / "docs").mkdir()
            design = ws / "docs" / "design.md"
            design.write_text("# Multi Repo Design\n", encoding="utf-8")
            for name in ("SubA", "SubB"):
                sub = ws / name
                sub.mkdir()
                subprocess.run(["git", "init"], cwd=str(sub), capture_output=True, check=True)
                subprocess.run(["git", "config", "user.email", "t@local"], cwd=str(sub), capture_output=True, check=True)
                subprocess.run(["git", "config", "user.name", "T"], cwd=str(sub), capture_output=True, check=True)
                (sub / "README.md").write_text(name + "\n", encoding="utf-8")
                subprocess.run(["git", "add", "README.md"], cwd=str(sub), capture_output=True, check=True)
                subprocess.run(["git", "commit", "-m", "init"], cwd=str(sub), capture_output=True, check=True)

            det = subprocess.run([sys.executable, str(guard), "detect", "--root", str(ws)], capture_output=True, text=True)
            self.assertEqual(0, det.returncode, det.stderr)
            self.assertEqual("multi-repo", json.loads(det.stdout)["mode"])

            init_r = subprocess.run([sys.executable, str(guard), "init-local", "--root", str(ws)], capture_output=True, text=True)
            self.assertEqual(0, init_r.returncode, init_r.stderr)
            sha = subprocess.check_output([sys.executable, str(guard), "hash", str(design)], text=True).strip()
            spec = ws / ".agent-work" / "spec" / "infra.md"
            spec.write_text(
                f"# Infra Spec\nSource: `docs/design.md` @ `{sha}`\n\n"
                "## Repo map\n| SubA | feat | config | no biz |\n\n"
                "## External blockers\n- UDID approval\n\n"
                "## Steps\n"
                "1. `[SubA]` Update podspec. After: none. Check: `true`\n"
                "2. `[SubB]` Wire pod. After: 1. Check: `true`\n",
                encoding="utf-8",
            )
            vr = subprocess.run([sys.executable, str(guard), "verify-hash", "--spec", str(spec), "--root", str(ws)], capture_output=True, text=True)
            self.assertEqual(0, vr.returncode, vr.stdout + vr.stderr)

            rec = subprocess.run([sys.executable, str(guard), "record-step", "--slug", "infra", "--step", "1", "--sha", "SubA:abc123", "--spec", str(spec), "--root", str(ws)], capture_output=True, text=True)
            self.assertEqual(0, rec.returncode, rec.stderr)
            prog = subprocess.run([sys.executable, str(guard), "progress", "--spec", str(spec), "--root", str(ws)], capture_output=True, text=True)
            self.assertEqual(0, prog.returncode, prog.stderr)
            prog_data = json.loads(prog.stdout)
            self.assertEqual([1], prog_data["landed"])
            self.assertEqual([2], prog_data["ready"])

            arc = subprocess.run([sys.executable, str(guard), "archive", "--spec", str(spec), "--root", str(ws), "--date", "2026-12-10"], capture_output=True, text=True)
            self.assertEqual(0, arc.returncode, arc.stdout + arc.stderr)
            self.assertEqual("multi-repo", json.loads(arc.stdout)["mode"])
            self.assertTrue((ws / ".agent-work" / "spec" / "archived" / "2026-12-10-infra.md").is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
