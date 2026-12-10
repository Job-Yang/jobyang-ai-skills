#!/usr/bin/env python3
"""code-audit 表面分析脚本与契约回归测试（零外部依赖）。"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
import diff_surface as ds  # noqa: E402

ISOLATED_GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


class DiffSurfaceTests(unittest.TestCase):
    def setUp(self):
        env_patch = patch.dict(os.environ, ISOLATED_GIT_ENV)
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def _git(self, cwd: Path, *args: str) -> str:
        r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=True)
        return r.stdout.strip()

    def _init_repo(self, root: Path) -> None:
        self._git(root, "init")
        self._git(root, "config", "user.email", "local-test")
        self._git(root, "config", "user.name", "Test")
        (root / "app.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
        self._git(root, "add", "app.py")
        self._git(root, "commit", "-m", "init")

    def test_empty_quick_standard_and_high_risk_deep(self):
        with tempfile.TemporaryDirectory(prefix="diff-surf-") as td:
            root = Path(td)
            self._init_repo(root)

            # Empty
            res = ds.analyze_surface(root)
            self.assertEqual("Empty", res["depth"])
            self.assertEqual(0, res["file_count"])

            # Quick (with untracked file)
            (root / "notes.py").write_text("x = 1\ny = 2\n", encoding="utf-8")
            res = ds.analyze_surface(root)
            self.assertEqual("Quick", res["depth"])
            self.assertEqual(1, res["untracked_count"])

            # Standard (>=100 lines)
            (root / "notes.py").write_text("\n".join(f"x_{i} = {i}" for i in range(120)) + "\n", encoding="utf-8")
            res = ds.analyze_surface(root)
            self.assertEqual("Standard", res["depth"])

            # High risk path triggers Deep + human_review_needed even if tiny
            (root / "notes.py").unlink()
            (root / "auth").mkdir()
            (root / "auth" / "jwt.py").write_text("def verify():\n    return True\n", encoding="utf-8")
            res = ds.analyze_surface(root)
            self.assertEqual("Deep", res["depth"])
            self.assertTrue(res["human_review_needed"])
            self.assertIn("auth", res["human_review_tags"])

    def test_branch_range_analysis(self):
        with tempfile.TemporaryDirectory(prefix="diff-range-") as td:
            root = Path(td)
            self._init_repo(root)
            base_branch = self._git(root, "rev-parse", "--abbrev-ref", "HEAD")
            self._git(root, "checkout", "-b", "feat/demo")
            (root / "app.py").write_text("def ok():\n    return 2\n", encoding="utf-8")
            self._git(root, "add", "app.py")
            self._git(root, "commit", "-m", "update ok")

            res = ds.analyze_surface(root, f"{base_branch}...HEAD")
            self.assertEqual("Quick", res["depth"])
            self.assertEqual(1, res["file_count"])
            self.assertEqual(0, res["untracked_count"])

    def test_range_option_injection_rejected(self):
        with tempfile.TemporaryDirectory(prefix="diff-inj-") as td:
            root = Path(td)
            self._init_repo(root)
            victim = root / "pwned.txt"
            with self.assertRaises(RuntimeError):
                ds.analyze_surface(root, f"--output={victim}")
            self.assertFalse(victim.exists())
            with self.assertRaises(RuntimeError):
                ds.analyze_surface(root, f"--ext-diff..HEAD")

    def test_rename_detection_tests_exclusion_and_extended_delete_suffixes(self):
        with tempfile.TemporaryDirectory(prefix="diff-ren-") as td:
            root = Path(td)
            self._init_repo(root)
            (root / "schema.sql").write_text("CREATE TABLE t(id INT);\n", encoding="utf-8")
            (root / "src").mkdir()
            (root / "src" / "helper.py").write_text("def x():\n    return 1\n", encoding="utf-8")
            (root / "tests").mkdir()
            (root / "tests" / "auth").mkdir()
            (root / "tests" / "auth" / "test_login.py").write_text("def test_a():\n    pass\n", encoding="utf-8")
            self._git(root, "add", "schema.sql", "src/helper.py", "tests/auth/test_login.py")
            self._git(root, "commit", "-m", "add files")

            base_branch = self._git(root, "rev-parse", "--abbrev-ref", "HEAD")
            self._git(root, "checkout", "-b", "feat/refactor")
            # 1) 测试目录高危关键词不触发生产风险
            (root / "tests" / "auth" / "test_login.py").write_text("def test_a():\n    assert True\n", encoding="utf-8")
            res_test_only = ds.analyze_surface(root)
            self.assertEqual({}, res_test_only["risk_tags"])
            self.assertFalse(res_test_only["human_review_needed"])

            # 2) 重命名迁入 auth/ 与删除 .sql 均需准确识别
            (root / "auth").mkdir()
            self._git(root, "mv", "src/helper.py", "auth/helper.py")
            self._git(root, "rm", "schema.sql")
            self._git(root, "add", "tests/auth/test_login.py")
            self._git(root, "commit", "-m", "move to auth and drop sql")

            res = ds.analyze_surface(root, f"{base_branch}...HEAD")
            self.assertEqual("Deep", res["depth"])
            self.assertIn("auth", res["risk_tags"])
            self.assertIn("auth/helper.py", res["risk_tags"]["auth"])
            self.assertIn("delete", res["risk_tags"])
            self.assertIn("schema.sql", res["risk_tags"]["delete"])

    def test_cjk_quotepath_delete_stays_quick_with_badge_and_single_ref_working_tree(self):
        with tempfile.TemporaryDirectory(prefix="diff-cjk-") as td:
            root = Path(td)
            self._git(root, "init", "-b", "main")
            self._git(root, "config", "user.email", "local-test")
            self._git(root, "config", "user.name", "Test")
            self._git(root, "config", "core.quotePath", "true")
            (root / "中文模块").mkdir()
            old_py = root / "中文模块" / "待删脚本.py"
            old_py.write_text("def dead():\n    return 1\n", encoding="utf-8")
            self._git(root, "add", "中文模块/待删脚本.py")
            self._git(root, "commit", "-m", "init cjk")

            # 1) 中文未跟踪文件在 core.quotePath=true 下仍能正确读出行数与路径
            new_py = root / "中文模块" / "新脚本.py"
            new_py.write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
            res_untracked = ds.analyze_surface(root)
            self.assertEqual(1, res_untracked["untracked_count"])
            self.assertEqual(3, res_untracked["added"])
            self.assertEqual("中文模块/新脚本.py", res_untracked["files"][0]["path"])

            # 2) 单 ref (--range main) 视为对比工作区，必须计入未跟踪新文件
            res_single_ref = ds.analyze_surface(root, "main")
            self.assertEqual(1, res_single_ref["untracked_count"])
            self.assertEqual(3, res_single_ref["added"])
            new_py.unlink()

            # 3) 小规模 .py 删除触发 delete 人工必审红标，但保持 Quick 档不强升 Deep
            self._git(root, "checkout", "-b", "feat/drop-dead")
            self._git(root, "rm", "中文模块/待删脚本.py")
            self._git(root, "commit", "-m", "drop dead cn py")

            res_del = ds.analyze_surface(root, "main...HEAD")
            self.assertEqual("Quick", res_del["depth"])
            self.assertTrue(res_del["human_review_needed"])
            self.assertIn("delete", res_del["human_review_tags"])
            self.assertIn("中文模块/待删脚本.py", res_del["risk_tags"]["delete"])

    def test_multi_repo_non_git_and_unborn_umbrella_aggregation(self):
        with tempfile.TemporaryDirectory(prefix="diff-multi-") as td:
            base = Path(td)

            # 1) 纯非 Git 伞目录下辖多子仓：聚合改动、深度与跨仓高危路径前缀
            ws = base / "ws"
            ws.mkdir()
            (ws / "docs").mkdir()
            (ws / "docs" / "note.md").write_text("design", encoding="utf-8")

            repo_a = ws / "RepoA"
            repo_b = ws / "RepoB"
            repo_a.mkdir()
            repo_b.mkdir()
            self._git(repo_a, "init", "-b", "main")
            self._git(repo_a, "config", "user.email", "local-test")
            self._git(repo_a, "config", "user.name", "Test")
            (repo_a / "app.py").write_text("def a():\n    return 1\n", encoding="utf-8")
            self._git(repo_a, "add", "app.py")
            self._git(repo_a, "commit", "-m", "init a")

            self._git(repo_b, "init", "-b", "master")
            self._git(repo_b, "config", "user.email", "local-test")
            self._git(repo_b, "config", "user.name", "Test")
            (repo_b / "core.py").write_text("def b():\n    return 1\n", encoding="utf-8")
            self._git(repo_b, "add", "core.py")
            self._git(repo_b, "commit", "-m", "init b")

            (repo_a / "extra.py").write_text("x = 1\n", encoding="utf-8")
            (repo_b / "auth").mkdir()
            (repo_b / "auth" / "token.py").write_text("def check():\n    return True\n", encoding="utf-8")

            res = ds.analyze_surface(ws)
            self.assertEqual("multi-repo", res["mode"])
            self.assertEqual("Deep", res["depth"])
            self.assertTrue(res["human_review_needed"])
            self.assertIn("auth", res["human_review_tags"])
            self.assertIn("RepoB/auth/token.py", res["risk_tags"]["auth"])
            self.assertEqual(2, res["active_repo_count"])
            self.assertEqual(2, len(res["repos"]))
            self.assertEqual([], res["skipped_repos"])
            self.assertIn("RepoA/extra.py", {f["path"] for f in res["files"]})

            # 2) 多仓 --range main...HEAD 时缺分支的子仓计入 skipped_repos，非法参数仍直接抛错
            self._git(repo_a, "checkout", "-b", "feat/x")
            (repo_a / "app.py").write_text("def a():\n    return 2\n", encoding="utf-8")
            self._git(repo_a, "add", "app.py")
            self._git(repo_a, "commit", "-m", "feat x")
            res_range = ds.analyze_surface(ws, "main...HEAD")
            self.assertEqual("multi-repo", res_range["mode"])
            self.assertEqual(1, len(res_range["repos"]))
            self.assertEqual(["RepoB"], [s["repo"] for s in res_range["skipped_repos"]])
            self.assertEqual("RepoA/app.py", res_range["files"][0]["path"])

            with self.assertRaises(RuntimeError):
                ds.analyze_surface(ws, "--output=/tmp/evil")
            with self.assertRaises(RuntimeError):
                ds.analyze_surface(ws, "nonexistent...HEAD")

            # 3) 外层未提交空壳 .git 伞目录同样走 multi-repo
            unborn_ws = base / "unborn_ws"
            unborn_ws.mkdir()
            self._git(unborn_ws, "init")
            sub = unborn_ws / "Sub"
            sub.mkdir()
            self._init_repo(sub)
            (sub / "app.py").write_text("def ok():\n    return 2\n", encoding="utf-8")
            res_unborn = ds.analyze_surface(unborn_ws)
            self.assertEqual("multi-repo", res_unborn["mode"])
            self.assertEqual("Sub/app.py", res_unborn["files"][0]["path"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
