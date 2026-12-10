#!/usr/bin/env python3
"""sync_skills.py 新特性与 workspace_guard.py 的回归测试（仅依赖标准库，临时目录隔离）。"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

TOOLS_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = TOOLS_DIR.parent
sys.path.insert(0, str(TOOLS_DIR))
sys.path.insert(0, str(REPO_ROOT / "shared" / "scripts"))

import sync_skills as sync  # noqa: E402
import workspace_guard as wg  # noqa: E402

ISOLATED_GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


class SyncExtensionsTests(unittest.TestCase):
    def test_group_expansion_shared_sync_and_missing_target_skip(self):
        with tempfile.TemporaryDirectory(prefix="sync-ext-") as td:
            base = Path(td)
            shared = base / "shared"
            source = base / "skills"
            existing_target = base / "existing-host"
            missing_target = base / "missing-host"
            zips = base / "zips"
            (shared / "references").mkdir(parents=True)
            (shared / "references" / "common.md").write_text("# Common\nv1\n", encoding="utf-8")
            for sk in ("alpha", "beta", "gamma"):
                (source / sk).mkdir(parents=True)
                (source / sk / "SKILL.md").write_text(f"---\nname: {sk}\n---\n", encoding="utf-8")
            existing_target.mkdir()

            manifest = base / "manifest.json"
            manifest.write_text(json.dumps({
                "groups": [
                    {"name": "eng", "skills": ["alpha", "beta"]},
                    {"name": "misc", "skills": ["gamma"]},
                ],
                "shared": [
                    {"path": "references/common.md", "skills": ["alpha", "beta"]},
                ],
                "skills": [{"name": "alpha"}, {"name": "beta"}, {"name": "gamma"}],
            }), encoding="utf-8")

            cfg = base / "sync.local.json"
            cfg.write_text(json.dumps({
                "targets": [
                    {"dir": str(existing_target), "groups": ["eng"]},
                    {"dir": str(missing_target)},
                ],
                "zip_dir": str(zips),
            }), encoding="utf-8")

            with patch.object(sync, "MANIFEST", manifest), \
                 patch.object(sync, "LOCAL_CONFIG", cfg), \
                 patch.object(sync, "REPO_SKILLS", source), \
                 patch.object(sync, "SHARED_DIR", shared):
                # 1) 未同步 shared 前应检测到缺失
                issues = sync.check_shared()
                self.assertEqual(2, len(issues))

                # 2) 未传 --sync-shared 直接同步应拒绝
                with patch.object(sys, "argv", ["sync_skills.py", "--apply"]):
                    with self.assertRaises(SystemExit):
                        sync.main()

                # 3) --sync-shared 后检查通过
                with patch.object(sys, "argv", ["sync_skills.py", "--sync-shared"]), \
                     contextlib.redirect_stdout(io.StringIO()):
                    sync.main()
                self.assertEqual([], sync.check_shared())

                # 4) --group eng --apply 只同步 alpha/beta，且不创建 missing_target
                with patch.object(sys, "argv", ["sync_skills.py", "--group", "eng", "--apply"]), \
                     contextlib.redirect_stdout(io.StringIO()) as buf:
                    sync.main()
                self.assertIn("SKIP(宿主目录不存在)", buf.getvalue())
                self.assertFalse(missing_target.exists())
                self.assertTrue((existing_target / "alpha" / "references" / "common.md").is_file())
                self.assertTrue((existing_target / "beta" / "references" / "common.md").is_file())
                self.assertFalse((existing_target / "gamma").exists())
                self.assertTrue((zips / "alpha.zip").is_file())
                self.assertFalse((zips / "gamma.zip").exists())

                # 5) 故意篡改目标技能副本应报 DRIFT
                (source / "alpha" / "references" / "common.md").write_text("tampered\n", encoding="utf-8")
                drift = sync.check_shared()
                self.assertEqual(1, len(drift))
                self.assertIn("DRIFT", drift[0])

    def test_sync_agy_plugin_idempotent_preserves_existing_entries(self):
        with tempfile.TemporaryDirectory(prefix="sync-plugin-") as td:
            base = Path(td)
            plugins_dir = base / "plugins"
            plugins_dir.mkdir()
            cfg = base / "config" / "plugins.json"

            # 1) dry-run CREATE 不写文件
            st1, _, _ = sync.sync_agy_plugin(apply=False, config_path=cfg, plugins_dir=plugins_dir)
            self.assertEqual("CREATE", st1)
            self.assertFalse(cfg.exists())

            # 2) apply CREATE 写入配置
            st2, _, _ = sync.sync_agy_plugin(apply=True, config_path=cfg, plugins_dir=plugins_dir)
            self.assertEqual("CREATE", st2)
            self.assertTrue(cfg.is_file())

            # 3) 再次检查呈 SAME
            st3, _, _ = sync.sync_agy_plugin(apply=False, config_path=cfg, plugins_dir=plugins_dir)
            self.assertEqual("SAME", st3)

            # 4) 用户另有 inherits 与其他 entries 时，保留既有字段执行 UPDATE
            cfg.write_text(json.dumps({
                "inherits": [{"path": "/other/plugins.json"}],
                "entries": [{"path": "/other/dir", "exclude": ["x"]}],
            }), encoding="utf-8")
            st4, _, _ = sync.sync_agy_plugin(apply=True, config_path=cfg, plugins_dir=plugins_dir)
            self.assertEqual("UPDATE", st4)
            saved = json.loads(cfg.read_text(encoding="utf-8"))
            self.assertEqual([{"path": "/other/plugins.json"}], saved["inherits"])
            self.assertEqual(2, len(saved["entries"]))
            self.assertEqual(str(plugins_dir.resolve()), saved["entries"][1]["path"])
            self.assertEqual(["engineering-flow"], saved["entries"][1]["include_only"])

            # 5) 遗留无 include_only 条目自动补全；若 exclude 含 engineering-flow 自动移除
            cfg.write_text(json.dumps({"entries": [{"path": str(plugins_dir)}]}), encoding="utf-8")
            st5, _, _ = sync.sync_agy_plugin(apply=True, config_path=cfg, plugins_dir=plugins_dir)
            self.assertEqual("UPDATE", st5)
            self.assertEqual(["engineering-flow"], json.loads(cfg.read_text(encoding="utf-8"))["entries"][0]["include_only"])

            cfg.write_text(
                json.dumps({"entries": [{"path": str(plugins_dir), "exclude": ["engineering-flow", "other"]}]}),
                encoding="utf-8",
            )
            st6, _, _ = sync.sync_agy_plugin(apply=True, config_path=cfg, plugins_dir=plugins_dir)
            self.assertEqual("UPDATE", st6)
            ent6 = json.loads(cfg.read_text(encoding="utf-8"))["entries"][0]
            self.assertEqual(["engineering-flow"], ent6["include_only"])
            self.assertEqual(["other"], ent6["exclude"])

    def test_sync_dir_file_conflict_external_symlink_and_broken_managed_symlink(self):
        with tempfile.TemporaryDirectory(prefix="sync-edge-") as td:
            base = Path(td)
            src = base / "src" / "sk"
            dst = base / "dst" / "sk"
            peer = base / "peer" / "sk"
            ext_secret = base / "outside-secret.txt"
            zip_dir = base / "zips"
            src.mkdir(parents=True)
            peer.mkdir(parents=True)
            dst.parent.mkdir(parents=True)
            (src / "SKILL.md").write_text("---\nname: sk\n---\n", encoding="utf-8")
            (peer / "SKILL.md").write_text("---\nname: sk\n---\n", encoding="utf-8")
            ext_secret.write_text("TOP_SECRET", encoding="utf-8")
            (src / "leak.txt").symlink_to(ext_secret)

            # 1) 目标是普通文件时应平滑替换而非崩溃
            dst.write_text("blocking-file", encoding="utf-8")
            st_file, _ = sync.sync_dir(src, dst, apply=True)
            self.assertIn("替换非目录文件", st_file)
            self.assertTrue((dst / "SKILL.md").is_file())
            # 有效仓外软链必须被忽略，不复制也不进 zip，二次检测为 SAME
            self.assertFalse((dst / "leak.txt").exists())
            sync.build_zip(src, "sk", zip_dir)
            self.assertNotIn("leak.txt", sync.zip_files(zip_dir / "sk.zip", "sk"))
            st_same, dst_only = sync.sync_dir(src, dst, apply=False)
            self.assertEqual("SAME", st_same)
            self.assertEqual(set(), dst_only)

            # 2) 目标是指向受管路径的坏软链时应清理重建，而非返回 LINK
            shutil.rmtree(dst)
            missing_peer = base / "gone-peer"
            dst.symlink_to(missing_peer)
            st_broken, _ = sync.sync_dir(src, dst, apply=True, managed_peers={missing_peer.resolve()})
            self.assertIn("清理坏软链", st_broken)
            self.assertTrue(dst.is_dir() and not dst.is_symlink())

    def test_sync_same_dir_guard_and_standalone_sync_agy_plugin(self):
        with tempfile.TemporaryDirectory(prefix="sync-agy-only-") as td:
            base = Path(td)
            shared = base / "shared"
            source = base / "skills"
            plugins = base / "plugins"
            (shared / "references").mkdir(parents=True)
            (shared / "references" / "common.md").write_text("# C\n", encoding="utf-8")
            (source / "alpha").mkdir(parents=True)
            (source / "alpha" / "SKILL.md").write_text("---\nname: alpha\n---\n", encoding="utf-8")
            plugins.mkdir()

            manifest = base / "manifest.json"
            manifest.write_text(json.dumps({
                "groups": [],
                "shared": [{"path": "references/common.md", "skills": ["alpha"]}],
                "skills": [{"name": "alpha"}],
            }), encoding="utf-8")
            missing_local_cfg = base / "missing.sync.local.json"
            agy_cfg = base / "agy" / "plugins.json"

            # 1) 同目录 sync_dir 返回 SAME(同目录) 且不删源目录
            st_self, dst_only = sync.sync_dir(source / "alpha", source / "alpha", apply=True)
            self.assertEqual("SAME(同目录)", st_self)
            self.assertEqual(set(), dst_only)
            self.assertTrue((source / "alpha" / "SKILL.md").is_file())

            with patch.object(sync, "MANIFEST", manifest), \
                 patch.object(sync, "LOCAL_CONFIG", missing_local_cfg), \
                 patch.object(sync, "REPO_SKILLS", source), \
                 patch.object(sync, "SHARED_DIR", shared), \
                 patch.object(sync, "REPO_PLUGINS", plugins), \
                 patch.object(sync, "AGY_PLUGINS_CONFIG", agy_cfg):
                # 2) --sync-shared 与 --sync-agy-plugin --apply 连用时不短路，且无 sync.local.json 也能注册插件
                with patch.object(sys, "argv", ["sync_skills.py", "--sync-shared", "--sync-agy-plugin", "--apply"]), \
                     contextlib.redirect_stdout(io.StringIO()) as buf:
                    sync.main()
                self.assertIn("[AGY-PLUGIN] status=CREATE", buf.getvalue())
                self.assertTrue(agy_cfg.is_file())
                self.assertTrue((source / "alpha" / "references" / "common.md").is_file())


class WorkspaceGuardTests(unittest.TestCase):
    def setUp(self):
        env_patch = patch.dict(os.environ, ISOLATED_GIT_ENV)
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def _git(self, cwd: Path, *args: str) -> str:
        r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=True)
        return r.stdout.strip()

    def _init_git_repo(self, root: Path) -> None:
        self._git(root, "init")
        self._git(root, "config", "user.email", "local-test")
        self._git(root, "config", "user.name", "Test")
        (root / ".gitignore").write_text("*.log\n", encoding="utf-8")
        (root / "README.md").write_text("demo\n", encoding="utf-8")
        self._git(root, "add", ".gitignore", "README.md")
        self._git(root, "commit", "-m", "init")

    def test_non_git_ephemeral(self):
        with tempfile.TemporaryDirectory(prefix="wg-ephem-") as td:
            info = wg.detect_mode(Path(td), "auto")
            self.assertEqual("ephemeral", info["mode"])

    def test_local_mode_zero_pollution_and_hash_progress_archive(self):
        with tempfile.TemporaryDirectory(prefix="wg-local-") as td:
            root = Path(td)
            self._init_git_repo(root)

            info = wg.detect_mode(root, "auto")
            self.assertEqual("local", info["mode"])

            # init-local 初始化并写入 .git/info/exclude，不改 .gitignore
            rc = wg.main(["init-local", "--root", str(root)])
            self.assertEqual(0, rc)
            # 幂等再次执行
            rc = wg.main(["init-local", "--root", str(root)])
            self.assertEqual(0, rc)
            self.assertEqual("*.log\n", (root / ".gitignore").read_text(encoding="utf-8"))
            self.assertEqual("*\n", (root / ".agent-work" / "spec" / "archived" / ".ignore").read_text(encoding="utf-8"))
            exclude_txt = (root / ".git" / "info" / "exclude").read_text(encoding="utf-8")
            self.assertEqual(1, exclude_txt.splitlines().count(".agent-work/"))

            # 上游文件计算 hash 必须与 git hash-object 完全相等
            feat = root / ".agent-work" / "feature" / "auth.md"
            feat.write_text("# Auth\nStatus: decided\n", encoding="utf-8")
            git_hash = self._git(root, "hash-object", str(feat))
            self.assertEqual(git_hash, wg.git_blob_sha1(feat))

            # status 必须零污染
            self.assertEqual("", self._git(root, "status", "--short"))

            # 写入 spec 并验证 verify-hash 与 progress
            spec = root / ".agent-work" / "spec" / "auth.md"
            spec.write_text(
                f"# Auth Spec\n\nSource: `.agent-work/feature/auth.md` @ `{git_hash}`\n\n"
                "## Steps\n\n"
                "1. Add schema. After: none. Check: `true`\n"
                "2. Add handler. After: 1. Check: `true`\n"
                "3. Add cli. After: 1. Check: `true`\n",
                encoding="utf-8",
            )
            self.assertEqual(0, wg.main(["verify-hash", "--spec", str(spec), "--root", str(root)]))

            # 修改上游 1 字节必须拦截 exit 2
            feat.write_text("# Auth\nStatus: decided!\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(2, wg.main(["verify-hash", "--spec", str(spec), "--root", str(root)]))

            # 恢复上游并测试 record-step + progress
            feat.write_text("# Auth\nStatus: decided\n", encoding="utf-8")
            wg.main(["record-step", "--slug", "auth", "--step", "1", "--sha", "abc1234", "--root", str(root), "--mode", "local"])
            with contextlib.redirect_stdout(io.StringIO()) as pbuf:
                wg.main(["progress", "--spec", str(spec), "--root", str(root)])
            prog = json.loads(pbuf.getvalue())
            self.assertEqual([1], prog["landed"])
            self.assertEqual([2, 3], prog["ready"])

            # 归档 spec
            with contextlib.redirect_stdout(io.StringIO()):
                rc = wg.main(["archive", "--spec", str(spec), "--root", str(root), "--date", "2026-11-26"])
            self.assertEqual(0, rc)
            self.assertFalse(spec.exists())
            self.assertTrue((root / ".agent-work" / "spec" / "archived" / "2026-11-26-auth.md").is_file())
            self.assertEqual("", self._git(root, "status", "--short"))

    def test_repo_mode_git_trailer_and_archive(self):
        with tempfile.TemporaryDirectory(prefix="wg-repo-") as td:
            root = Path(td)
            self._init_git_repo(root)
            (root / "docs" / "feature").mkdir(parents=True)
            (root / "docs" / "spec").mkdir(parents=True)
            info = wg.detect_mode(root, "auto")
            self.assertEqual("repo", info["mode"])

            feat = root / "docs" / "feature" / "cache.md"
            feat.write_text("# Cache\n", encoding="utf-8")
            sha = wg.git_blob_sha1(feat)
            spec = root / "docs" / "spec" / "cache.md"
            spec.write_text(
                f"# Cache Spec\n\nSource: `docs/feature/cache.md` @ `{sha}`\n\n"
                "## Steps\n\n"
                "1. Build core. After: none. Check: `true`\n"
                "2. Wire caller. After: 1. Check: `true`\n",
                encoding="utf-8",
            )
            self._git(root, "add", "docs")
            self._git(root, "commit", "-m", "Add cache docs")

            (root / "core.txt").write_text("v1\n", encoding="utf-8")
            self._git(root, "add", "core.txt")
            self._git(root, "commit", "-m", "Add cache core\n\nSpec-Step: cache#1")

            with contextlib.redirect_stdout(io.StringIO()) as pbuf:
                wg.main(["progress", "--spec", str(spec), "--root", str(root)])
            prog = json.loads(pbuf.getvalue())
            self.assertEqual([1], prog["landed"])
            self.assertEqual([2], prog["ready"])

            with contextlib.redirect_stdout(io.StringIO()):
                rc = wg.main(["archive", "--spec", str(spec), "--root", str(root), "--date", "2026-11-26"])
            self.assertEqual(0, rc)
            self.assertTrue((root / "docs" / "spec" / "archived" / "2026-11-26-cache.md").is_file())
            self.assertEqual("*\n", (root / "docs" / "spec" / "archived" / ".ignore").read_text(encoding="utf-8"))

    def test_workspace_guard_hardening_slug_archive_trailers_fences_and_boundary(self):
        with tempfile.TemporaryDirectory(prefix="wg-hard-") as td:
            root = Path(td)
            self._init_git_repo(root)
            (root / "docs" / "spec").mkdir(parents=True)
            (root / "docs" / "feature").mkdir(parents=True)

            # 1) repo 模式下 record-step 默认 auto 写入 docs/spec/.state/
            feat = root / "docs" / "feature" / "demo.md"
            feat.write_text("# Demo\nStatus: decided\n", encoding="utf-8")
            sha = wg.git_blob_sha1(feat)
            spec = root / "docs" / "spec" / "demo.md"
            spec.write_text(
                f"# Demo Spec\nSource: `docs/feature/demo.md` @ `{sha}`\n\n"
                "## Steps\n"
                "1. Top step. After: none. Check: `true`\n"
                "  1. Indented sub-item should not overwrite step 1.\n"
                "```markdown\n"
                "1. Fenced code block item.\n"
                "```\n",
                encoding="utf-8",
            )
            steps = wg.parse_steps(spec)
            self.assertEqual(1, len(steps))
            self.assertIn("Top step", steps[0]["title"])

            with contextlib.redirect_stdout(io.StringIO()):
                rc_rec = wg.main(["record-step", "--slug", "demo", "--step", "1", "--sha", "abc123", "--root", str(root)])
            self.assertEqual(0, rc_rec)
            self.assertTrue((root / "docs" / "spec" / ".state" / "demo.json").is_file())

            # 2) 拒绝 slug/date 路径穿越；重复同日 archive 自动加后缀不覆盖
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertNotEqual(0, wg.main(["record-step", "--slug", "../evil", "--step", "1", "--sha", "x", "--root", str(root)]))
                self.assertNotEqual(0, wg.main(["archive", "--spec", str(spec), "--date", "2026/11/26", "--root", str(root)]))

            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(0, wg.main(["archive", "--spec", str(spec), "--root", str(root), "--date", "2026-11-26"]))
            spec2 = root / "docs" / "spec" / "demo.md"
            spec2.write_text("# Demo v2\nSource: none\n## Steps\n1. S2. After: none.\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(0, wg.main(["archive", "--spec", str(spec2), "--root", str(root), "--date", "2026-11-26"]))
            self.assertIn("# Demo Spec", (root / "docs" / "spec" / "archived" / "2026-11-26-demo.md").read_text(encoding="utf-8"))
            self.assertTrue((root / "docs" / "spec" / "archived" / "2026-11-26-demo-2.md").is_file())

            # 3) .agent-work 未入库 spec 不误吃历史 Git Spec-Step trailer
            (root / "hist.txt").write_text("h\n", encoding="utf-8")
            self._git(root, "add", "hist.txt")
            self._git(root, "commit", "-m", "old work\n\nSpec-Step: localx#1")
            wg.main(["init-local", "--root", str(root)])
            lspec = root / ".agent-work" / "spec" / "localx.md"
            lspec.write_text("# Local\nSource: none\n\n## Steps\n1. Do local. After: none.\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as pbuf:
                wg.main(["progress", "--spec", str(lspec), "--root", str(root)])
            self.assertEqual([], json.loads(pbuf.getvalue())["landed"])

            # 4) verify-hash 拒绝仓外路径
            ext_spec = root / ".agent-work" / "spec" / "ext.md"
            ext_spec.write_text("# Ext\nSource: /etc/hosts @ deadbeef\n## Steps\n1. S. After: none.\n", encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(2, wg.main(["verify-hash", "--spec", str(ext_spec), "--root", str(root)]))

    def test_scope_source_cross_repo_cwd_uncommitted_repo_spec_null_landed_and_ephemeral_archive(self):
        guard = REPO_ROOT / "shared" / "scripts" / "workspace_guard.py"
        with tempfile.TemporaryDirectory(prefix="wg-edge-") as td:
            base = Path(td)
            other_repo = base / "other-git-repo"
            other_repo.mkdir()
            self._init_git_repo(other_repo)

            repo = base / "target-repo"
            repo.mkdir()
            self._init_git_repo(repo)
            (repo / "docs" / "spec").mkdir(parents=True)
            (repo / "packages" / "@acme" / "auth").mkdir(parents=True)

            rfc = repo / "packages" / "@acme" / "auth" / "RFC.md"
            rfc.write_text("# Auth RFC\n", encoding="utf-8")
            rfc_sha = wg.git_blob_sha1(rfc)

            # 1) @scope 路径 + 反引号 none + 从另一 Git 仓目录不传 --root 也能命中 target-repo
            spec_scope = repo / "docs" / "spec" / "scope-auth.md"
            spec_scope.write_text(
                f"# Scope Auth\nSource: `packages/@acme/auth/RFC.md` @ `{rfc_sha}`\n\n"
                "## Steps\n1. Impl. After: none. Check: `true`\n2. Wire. After: 1. Check: `true`\n",
                encoding="utf-8",
            )
            spec_bt_none = repo / "docs" / "spec" / "bt-none.md"
            spec_bt_none.write_text(
                "# BT None\nSource: `none`\n\n## Steps\n1. Only. After: none. Check: `true`\n",
                encoding="utf-8",
            )
            env = {**os.environ, **ISOLATED_GIT_ENV}
            vr1 = subprocess.run(
                [sys.executable, str(guard), "verify-hash", "--spec", str(spec_scope)],
                cwd=str(other_repo), env=env, capture_output=True, text=True,
            )
            self.assertEqual(0, vr1.returncode, vr1.stdout + vr1.stderr)
            vr2 = subprocess.run(
                [sys.executable, str(guard), "verify-hash", "--spec", str(spec_bt_none)],
                cwd=str(other_repo), env=env, capture_output=True, text=True,
            )
            self.assertEqual(0, vr2.returncode, vr2.stdout + vr2.stderr)
            self.assertIn("skipped", vr2.stdout)

            # 2) repo 模式下尚未 commit spec 时提交 Spec-Step 也能被 progress 统计；归档前若含同 slug 旧归档不串味
            (repo / "step1.txt").write_text("s1\n", encoding="utf-8")
            self._git(repo, "add", "step1.txt")
            self._git(repo, "commit", "-m", "step1 before spec commit\n\nSpec-Step: scope-auth#1")

            pr_uncommitted = subprocess.run(
                [sys.executable, str(guard), "progress", "--spec", str(spec_scope)],
                cwd=str(other_repo), env=env, capture_output=True, text=True,
            )
            self.assertEqual(0, pr_uncommitted.returncode, pr_uncommitted.stderr)
            prog1 = json.loads(pr_uncommitted.stdout)
            self.assertEqual([1], prog1["landed"])
            self.assertEqual([2], prog1["ready"])

            # 3) base 提交本身带 Spec-Step 也不应丢失，且 repo 归档自动暂存 archived/.ignore
            self._git(repo, "add", "docs/spec/scope-auth.md")
            self._git(repo, "commit", "-m", "Add scope spec with step 2\n\nSpec-Step: scope-auth#2")
            with contextlib.redirect_stdout(io.StringIO()) as pbuf:
                wg.main(["progress", "--spec", str(spec_scope), "--root", str(repo)])
            self.assertEqual([1, 2], json.loads(pbuf.getvalue())["landed"])

            ar = subprocess.run(
                [sys.executable, str(guard), "archive", "--spec", str(spec_scope), "--date", "2026-11-27"],
                cwd=str(other_repo), env=env, capture_output=True, text=True,
            )
            self.assertEqual(0, ar.returncode, ar.stdout + ar.stderr)
            staged = self._git(repo, "diff", "--cached", "--name-only").splitlines()
            self.assertIn("docs/spec/archived/.ignore", staged)
            self.assertIn("docs/spec/archived/2026-11-27-scope-auth.md", staged)
            self._git(repo, "commit", "-m", "Archive cycle 1 scope-auth")

            # 第二轮同名 slug（未提交）不继承上一轮归档前 trailer
            spec_cycle2 = repo / "docs" / "spec" / "scope-auth.md"
            spec_cycle2.write_text("# Scope Cycle2\nSource: none\n\n## Steps\n1. C2. After: none.\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as pbuf2:
                wg.main(["progress", "--spec", str(spec_cycle2), "--root", str(repo)])
            self.assertEqual([], json.loads(pbuf2.getvalue())["landed"])

            # 4) landed: null 容错恢复，且传 --spec 时从 other_repo 也不越界写到 other_repo
            state_dir = repo / "docs" / "spec" / ".state"
            state_dir.mkdir(parents=True, exist_ok=True)
            (state_dir / "bt-none.json").write_text('{"slug": "bt-none", "landed": null}', encoding="utf-8")
            rec = subprocess.run(
                [
                    sys.executable, str(guard), "record-step",
                    "--slug", "bt-none", "--step", "1", "--sha", "abc123",
                    "--spec", str(spec_bt_none),
                ],
                cwd=str(other_repo), env=env, capture_output=True, text=True,
            )
            self.assertEqual(0, rec.returncode, rec.stderr)
            self.assertEqual({"1": "abc123"}, json.loads((state_dir / "bt-none.json").read_text(encoding="utf-8"))["landed"])
            self.assertFalse((other_repo / ".agent-work").exists())

            # 5) ephemeral 非 Git 目录禁止 archive 并返回非 0（即使 cwd 在 Git 仓内）
            ephem_dir = base / "non-git-dir"
            ephem_dir.mkdir()
            ephem_spec = ephem_dir / "quick.md"
            ephem_spec.write_text("# Quick\nSource: none\n", encoding="utf-8")
            bad_arc = subprocess.run(
                [sys.executable, str(guard), "archive", "--spec", str(ephem_spec)],
                cwd=str(other_repo), env=env, capture_output=True, text=True,
            )
            self.assertNotEqual(0, bad_arc.returncode)
            self.assertIn("ephemeral", bad_arc.stderr)

    def test_multi_repo_non_git_and_unborn_umbrella_lifecycle(self):
        guard = REPO_ROOT / "shared" / "scripts" / "workspace_guard.py"
        env = {**os.environ, **ISOLATED_GIT_ENV}
        with tempfile.TemporaryDirectory(prefix="wg-multi-") as td:
            base = Path(td)
            other_repo = base / "other-git-repo"
            other_repo.mkdir()
            self._init_git_repo(other_repo)

            # 1) 纯非 Git 伞目录下辖两个子 Git 仓
            ws = base / "anc_ws_demo"
            ws.mkdir()
            (ws / "docs").mkdir()
            design = ws / "docs" / "design.md"
            design.write_text("# Design v1\n", encoding="utf-8")
            repo_a = ws / "RepoA"
            repo_b = ws / "RepoB"
            repo_a.mkdir()
            repo_b.mkdir()
            self._init_git_repo(repo_a)
            self._init_git_repo(repo_b)

            det = wg.detect_mode(ws, "auto")
            self.assertEqual("multi-repo", det["mode"])
            self.assertEqual([str(repo_a.resolve()), str(repo_b.resolve())], det["repos"])
            self.assertEqual(str((ws / ".agent-work" / "spec").resolve()), det["spec_dir"])

            init_r = subprocess.run(
                [sys.executable, str(guard), "init-local", "--root", str(ws)],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(0, init_r.returncode, init_r.stderr)
            init_data = json.loads(init_r.stdout)
            self.assertEqual("multi-repo", init_data["mode"])
            self.assertIsNone(init_data["exclude_file"])
            self.assertFalse(init_data["exclude_updated"])
            self.assertEqual("", self._git(repo_a, "status", "--short"))
            self.assertEqual("", self._git(repo_b, "status", "--short"))

            design_sha = wg.git_blob_sha1(design)
            repo_a_readme = repo_a / "README.md"
            repo_a_sha = wg.git_blob_sha1(repo_a_readme)
            spec = ws / ".agent-work" / "spec" / "multi-push.md"
            spec.write_text(
                f"# Multi Push Spec\nSource: `docs/design.md` @ `{design_sha}`\n\n"
                "## Steps\n"
                "1. Setup podspec. After: none. Check: `true`\n"
                "2. Wire portal. After: 1. Check: `true`\n",
                encoding="utf-8",
            )
            child_spec = ws / ".agent-work" / "spec" / "child-src.md"
            child_spec.write_text(
                f"# Child Src Spec\nSource: `RepoA/README.md` @ `{repo_a_sha}`\n\n"
                "## Steps\n1. S1. After: none.\n",
                encoding="utf-8",
            )
            ext_spec = ws / ".agent-work" / "spec" / "ext-bad.md"
            ext_spec.write_text("# Ext\nSource: `/etc/hosts` @ `deadbeef`\n## Steps\n1. S1.\n", encoding="utf-8")

            # 跨目录（cwd 在无关 Git 仓）执行 verify-hash / record-step / progress / archive 均落回伞目录
            vr_ok = subprocess.run(
                [sys.executable, str(guard), "verify-hash", "--spec", str(spec)],
                cwd=str(other_repo), env=env, capture_output=True, text=True,
            )
            self.assertEqual(0, vr_ok.returncode, vr_ok.stdout + vr_ok.stderr)
            vr_child = subprocess.run(
                [sys.executable, str(guard), "verify-hash", "--spec", str(child_spec)],
                cwd=str(other_repo), env=env, capture_output=True, text=True,
            )
            self.assertEqual(0, vr_child.returncode, vr_child.stdout + vr_child.stderr)
            vr_ext = subprocess.run(
                [sys.executable, str(guard), "verify-hash", "--spec", str(ext_spec)],
                cwd=str(other_repo), env=env, capture_output=True, text=True,
            )
            self.assertEqual(2, vr_ext.returncode)

            design.write_text("# Design v2\n", encoding="utf-8")
            vr_drift = subprocess.run(
                [sys.executable, str(guard), "verify-hash", "--spec", str(spec)],
                cwd=str(other_repo), env=env, capture_output=True, text=True,
            )
            self.assertEqual(2, vr_drift.returncode)
            design.write_text("# Design v1\n", encoding="utf-8")

            rec = subprocess.run(
                [sys.executable, str(guard), "record-step", "--slug", "multi-push", "--step", "1", "--sha", "done-local", "--spec", str(spec)],
                cwd=str(other_repo), env=env, capture_output=True, text=True,
            )
            self.assertEqual(0, rec.returncode, rec.stderr)
            self.assertFalse((other_repo / ".agent-work").exists())
            self.assertTrue((ws / ".agent-work" / "state" / "multi-push.json").is_file())

            prog_r = subprocess.run(
                [sys.executable, str(guard), "progress", "--spec", str(spec)],
                cwd=str(other_repo), env=env, capture_output=True, text=True,
            )
            self.assertEqual(0, prog_r.returncode, prog_r.stderr)
            prog = json.loads(prog_r.stdout)
            self.assertEqual([1], prog["landed"])
            self.assertEqual([2], prog["ready"])

            arc_r = subprocess.run(
                [sys.executable, str(guard), "archive", "--spec", str(spec), "--date", "2026-12-09"],
                cwd=str(other_repo), env=env, capture_output=True, text=True,
            )
            self.assertEqual(0, arc_r.returncode, arc_r.stdout + arc_r.stderr)
            self.assertEqual("multi-repo", json.loads(arc_r.stdout)["mode"])
            self.assertTrue((ws / ".agent-work" / "spec" / "archived" / "2026-12-09-multi-push.md").is_file())
            self.assertEqual("*\n", (ws / ".agent-work" / "spec" / "archived" / ".ignore").read_text(encoding="utf-8"))
            self.assertEqual("", self._git(repo_a, "status", "--short"))
            self.assertEqual("", self._git(repo_b, "status", "--short"))

            # 2) 外层存在未提交空壳 .git 的多仓工作区同样识别为 multi-repo，并把 .agent-work/ 写入伞仓 info/exclude
            unborn_ws = base / "unborn_umbrella"
            unborn_ws.mkdir()
            self._git(unborn_ws, "init")
            sub_x = unborn_ws / "SubX"
            sub_y = unborn_ws / "SubY"
            sub_x.mkdir()
            sub_y.mkdir()
            self._init_git_repo(sub_x)
            self._init_git_repo(sub_y)

            self.assertEqual("multi-repo", wg.detect_mode(unborn_ws, "auto")["mode"])
            init_u = subprocess.run(
                [sys.executable, str(guard), "init-local", "--root", str(unborn_ws)],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(0, init_u.returncode, init_u.stderr)
            init_u_data = json.loads(init_u.stdout)
            self.assertEqual("multi-repo", init_u_data["mode"])
            self.assertTrue(init_u_data["exclude_updated"])
            self.assertNotIn(".agent-work", self._git(unborn_ws, "status", "--short", "--untracked-files=all"))
            self.assertEqual("", self._git(sub_x, "status", "--short"))
            self.assertEqual("", self._git(sub_y, "status", "--short"))

            # 3) 无子仓的未提交单仓保持 local（不误判为 multi-repo）
            unborn_single = base / "unborn_single"
            unborn_single.mkdir()
            self._git(unborn_single, "init")
            self.assertEqual("local", wg.detect_mode(unborn_single, "auto")["mode"])

            # 4) 家目录受保护，永远不扫描并返回 ephemeral
            self.assertEqual("ephemeral", wg.detect_mode(Path.home(), "auto")["mode"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
