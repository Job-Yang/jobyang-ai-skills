#!/usr/bin/env python3
"""code-review 多仓扫描、词级对比、交互 HTTP 服务与决策日志回归测试（纯标准库，绝不触碰真实目录）。"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import review_git as rg  # noqa: E402
import review_html as rh  # noqa: E402
import review_workbench as rw  # noqa: E402

ISOLATED_GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


class CodeReviewTests(unittest.TestCase):
    def setUp(self):
        env_patch = patch.dict(os.environ, ISOLATED_GIT_ENV)
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def _git(self, cwd: Path, *args: str) -> str:
        r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=True)
        return r.stdout.strip()

    def _init_repo(self, repo: Path, files: dict[str, str] | None = None) -> None:
        repo.mkdir(parents=True, exist_ok=True)
        self._git(repo, "init")
        self._git(repo, "config", "user.email", "local-test")
        self._git(repo, "config", "user.name", "Test")
        initial = files or {"README.md": "# init\n", ".gitignore": "Pods/\n*.xcworkspace/\n"}
        for rel, body in initial.items():
            p = repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")
        self._git(repo, "add", ".")
        self._git(repo, "commit", "-m", "init")

    def _http(self, url: str, method: str = "GET", body: dict | None = None, headers: dict | None = None) -> tuple[int, str]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        if body is not None:
            req.add_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, exc.read().decode("utf-8")

    def test_multi_repo_discovery_ignores_and_noise_and_symbols(self):
        with tempfile.TemporaryDirectory(prefix="cr-multi-") as td:
            base = Path(td)
            ws = base / "pa_ws"
            ws.mkdir()
            (ws / "docs").mkdir()
            (ws / "docs" / "notes.md").write_text("non-git folder", encoding="utf-8")

            repo_a = ws / "Portal"
            repo_b = ws / "CoreBiz"
            self._init_repo(repo_a, {
                ".gitignore": "Pods/\n",
                "Info.plist": "<plist>v1</plist>\n",
                "Portal.xcodeproj/project.pbxproj": "old pbx\n",
            })
            self._init_repo(repo_b, {
                ".gitignore": "Pods/\n*.lock\n",
                "Config.m": "#import \"Config.h\"\n@implementation Config\n- (BOOL)enableFeature {\n  return NO;\n}\n@end\n",
            })

            # Ignore 文件绝不应出现
            (repo_a / "Pods" / "Dummy").mkdir(parents=True)
            (repo_a / "Pods" / "Dummy" / "Foo.m").write_text("ignored", encoding="utf-8")
            (repo_b / "Podfile.lock").write_text("ignored lock", encoding="utf-8")
            # .git/info/exclude 也应忽略
            exclude_file = repo_b / ".git" / "info" / "exclude"
            exclude_file.write_text("local_secret.txt\n", encoding="utf-8")
            (repo_b / "local_secret.txt").write_text("ignored exclude", encoding="utf-8")

            # 真实修改 + 未跟踪新目录
            (repo_a / "Info.plist").write_text("<plist>v2</plist>\n", encoding="utf-8")
            (repo_a / "Portal.xcodeproj/project.pbxproj").write_text("new pbx\n", encoding="utf-8")
            (repo_b / "Config.m").write_text(
                "#import \"Config.h\"\n@implementation Config\n- (BOOL)enableFeature {\n  return YES;\n}\n@end\n",
                encoding="utf-8",
            )
            (repo_b / "NewDir").mkdir()
            (repo_b / "NewDir" / "ScheduleService.h").write_text(
                "@interface ScheduleService : NSObject\n- (void)syncCalendarWithTitle:(NSString *)title;\n@end\n",
                encoding="utf-8",
            )
            (repo_b / "NewDir" / "helper.py").write_text(
                "def run_sync(flag=True):\n    return flag\n",
                encoding="utf-8",
            )

            scan = rg.collect_workspace_diff(ws)
            self.assertEqual("multi-repo", scan["mode"])
            self.assertEqual(2, len(scan["repos"]))
            ids = {f["id"]: f for f in scan["files"]}

            self.assertNotIn("Portal/Pods/Dummy/Foo.m", ids)
            self.assertNotIn("CoreBiz/Podfile.lock", ids)
            self.assertNotIn("CoreBiz/local_secret.txt", ids)

            self.assertIn("Portal/Portal.xcodeproj/project.pbxproj", ids)
            self.assertTrue(ids["Portal/Portal.xcodeproj/project.pbxproj"]["is_noise"])

            sched = ids["CoreBiz/NewDir/ScheduleService.h"]
            self.assertEqual("untracked", sched["status"])
            self.assertFalse(sched["is_noise"])
            self.assertIn("@interface ScheduleService", sched["symbols"])
            self.assertIn("- syncCalendarWithTitle:", sched["symbols"])

            pyf = ids["CoreBiz/NewDir/helper.py"]
            self.assertIn("def run_sync", pyf["symbols"])

            # 词级高亮验证（NO -> YES）
            cfg = ids["CoreBiz/Config.m"]
            del_lines = [ln for h in cfg["hunks"] for ln in h["lines"] if ln["type"] == "del"]
            add_lines = [ln for h in cfg["hunks"] for ln in h["lines"] if ln["type"] == "add"]
            self.assertTrue(any("spans" in ln for ln in del_lines))
            self.assertTrue(any("spans" in ln for ln in add_lines))

    def test_single_repo_hygiene_and_anti_pollution(self):
        with tempfile.TemporaryDirectory(prefix="cr-hygiene-") as td:
            base = Path(td)
            repo = base / "solo"
            self._init_repo(repo)
            (repo / ".agent-work").mkdir()
            (repo / ".agent-work" / "draft.md").write_text("leak", encoding="utf-8")
            (repo / "app.py").write_text(
                'api_key = "sk-1234567890abcdef1234567890"\n'
                'print("ok")\n'
                'pdb.set_trace()\n',
                encoding="utf-8",
            )
            (repo / "evil<img src=x onerror=alert(1)>.txt").write_text("</script>\n", encoding="utf-8")

            scan = rg.collect_workspace_diff(repo)
            self.assertEqual("single-repo", scan["mode"])
            joined = "\n".join(scan["hygiene_warnings"])
            self.assertIn(".agent-work", joined)
            self.assertIn("<已脱敏>", joined)
            self.assertIn("pdb.set_trace()", joined)
            self.assertNotIn("sk-1234567890abcdef", joined)

            # 日志落入仓内必须拒绝
            with self.assertRaises(RuntimeError):
                rw.build_or_update_session(repo, log_root=repo / "logs")

            # 正常仓外落盘 + XSS 与 </script> 转义检查
            logs = base / "logs"
            session, paths = rw.build_or_update_session(repo, log_root=logs, title="单仓 <test> 评审")
            html_txt = Path(paths["html"]).read_text(encoding="utf-8")
            self.assertNotIn("<script src=", html_txt)
            self.assertNotIn("https://", html_txt)
            self.assertIn("&lt;test&gt;", html_txt)
            # 确保 script JSON 内没有未转义的 </script> 闭合标签
            script_start = html_txt.index('<script id="cr-state"')
            script_end = html_txt.index("</script>", script_start)
            embedded = html_txt[script_start:script_end]
            self.assertNotIn("</script>", embedded)
            self.assertIn("<\\/script>", embedded)
            self.assertGreaterEqual(session["coverage"]["core_total"], 1)

    def test_brief_coverage_spots_round_persistence_and_search(self):
        with tempfile.TemporaryDirectory(prefix="cr-cov-") as td:
            base = Path(td)
            ws = base / "ws"
            logs = base / "logs"
            self._init_repo(ws, {"a.py": "x = 1\n", "b.py": "y = 1\n"})
            (ws / "a.py").write_text("x = 2\n", encoding="utf-8")
            (ws / "b.py").write_text("y = 2\n", encoding="utf-8")

            brief_p = base / "brief.json"
            brief_p.write_text(json.dumps({
                "title": "验证覆盖率与白板圈注",
                "goal": "只解释 a.py 漏掉 b.py",
                "verification": "尚未运行单测，待核对",
                "tradeoffs": [{"label": "范围", "detail": "先验证圈注模型"}],
                "groups": [{"id": "g1", "title": "核心逻辑", "files": ["a.py", "b.py"]}],
                "files": {
                    "a.py": {
                        "why": "把 x 改成 2",
                        "evidence": "遵循常量配置要求",
                        "spots": [{
                            "start_line": 1,
                            "end_line": 1,
                            "side": "new",
                            "title": "确认默认值 2",
                            "why": "由 1 调整为 2",
                            "evidence": "a.py L1",
                            "ask": "确认是否符合预期？",
                        }],
                    }
                },
            }, ensure_ascii=False), encoding="utf-8")

            s1, paths1 = rw.build_or_update_session(ws, brief_path=brief_p, log_root=logs)
            self.assertEqual(1, s1["round"])
            self.assertEqual("unverified", s1["brief"]["verification_status"])
            self.assertEqual(1, s1["coverage"]["explained"])
            self.assertEqual(2, s1["coverage"]["core_total"])
            self.assertEqual(["ws/b.py"], s1["coverage"]["missing_files"])
            self.assertEqual(["ws/a.py"], s1["focus_summary"]["file_ids"])
            self.assertEqual(1, s1["focus_summary"]["spot_count"])
            self.assertEqual(1, s1["groups"][0]["focus_file_count"])
            self.assertEqual(1, s1["groups"][0]["focus_spot_count"])

            html_txt = Path(paths1["html"]).read_text(encoding="utf-8")
            self.assertNotIn("结构速览", html_txt)
            self.assertNotIn('colspan="100"', html_txt)
            self.assertIn('colspan="4"', html_txt)
            self.assertIn("<colgroup>", html_txt)
            self.assertIn("spot-card", html_txt)
            self.assertIn("IntersectionObserver", html_txt)
            self.assertIn("is-active", html_txt)
            self.assertIn("l-add", html_txt)
            self.assertIn("确认默认值 2", html_txt)

            # 写入一条评论，二轮 build 复用 --session 必须保留评论并递增 round
            rw.add_comment(s1, {"file_id": "ws/a.py", "line": 1, "text": "为什么改成 2？", "severity": "question"})
            rw.save_session(logs, ws, s1)

            s2, _ = rw.build_or_update_session(ws, brief_path=brief_p, session_id=s1["session_id"], log_root=logs)
            self.assertEqual(2, s2["round"])
            self.assertEqual(1, len(s2["comments"]))
            self.assertEqual("为什么改成 2？", s2["comments"][0]["text"])

            # 检索决策日志（包含 spots 与 evidence 内容）
            hits = rw.search_history(logs, query="遵循常量配置要求")
            self.assertEqual(1, len(hits))
            self.assertEqual(s1["session_id"], hits[0]["session_id"])
            md_txt = Path(paths1["md"]).read_text(encoding="utf-8")
            self.assertIn("确认默认值 2", md_txt)
            self.assertNotIn("关键符号", md_txt)

    def test_http_workbench_end_to_end(self):
        with tempfile.TemporaryDirectory(prefix="cr-srv-") as td:
            base = Path(td)
            ws = base / "ws"
            logs = base / "logs"
            self._init_repo(ws, {"auth/token.py": "TOKEN_TTL = 10\n"})
            (ws / "auth" / "token.py").write_text("TOKEN_TTL = 30\n", encoding="utf-8")

            brief_p = base / "brief.json"
            brief_p.write_text(json.dumps({
                "title": "延长 Token 有效期",
                "goal": "减少频繁过期",
                "design": "调整 auth/token.py 常量",
                "files": {
                    "ws/auth/token.py": {"why": "把有效期从 10s 提高到 30s", "watch": "确认安全边界", "self_check": "ok"}
                },
            }, ensure_ascii=False), encoding="utf-8")

            session, _ = rw.build_or_update_session(ws, brief_path=brief_p, log_root=logs)
            sid = session["session_id"]
            httpd = rw.WorkbenchServer(("127.0.0.1", 0), rw.WorkbenchHandler, root=ws, log_root=logs, session_id=sid)
            port = httpd.server_port
            t = threading.Thread(target=httpd.serve_forever, daemon=True)
            t.start()
            try:
                base_url = f"http://127.0.0.1:{port}"
                st, body = self._http(f"{base_url}/api/health")
                self.assertEqual(200, st)
                self.assertEqual("ok", json.loads(body)["status"])

                st, html_page = self._http(f"{base_url}/")
                self.assertEqual(200, st)
                self.assertIn("延长 Token 有效期", html_page)

                # 跨 Origin CSRF 必须 403
                st, _ = self._http(
                    f"{base_url}/api/comments",
                    method="POST",
                    body={"file_id": "ws/auth/token.py", "line": 1, "text": "csrf"},
                    headers={"Origin": "https://evil.example"},
                )
                self.assertEqual(403, st)

                # 创建行级评论
                st, c_json = self._http(
                    f"{base_url}/api/comments",
                    method="POST",
                    body={"file_id": "ws/auth/token.py", "line": 1, "text": "建议改为 60", "severity": "must_fix"},
                )
                self.assertEqual(201, st)
                created = json.loads(c_json)
                self.assertEqual("c_001", created["id"])
                self.assertEqual("open", created["status"])

                # AI 修复代码并回复 fixed -> 用户确认 resolved
                (ws / "auth" / "token.py").write_text("TOKEN_TTL = 60\n", encoding="utf-8")
                st, r_json = self._http(f"{base_url}/api/refresh", method="POST", body={})
                self.assertEqual(200, st)
                self.assertEqual(2, json.loads(r_json)["round"])

                st, p1 = self._http(
                    f"{base_url}/api/comments/c_001",
                    method="PATCH",
                    body={"status": "fixed", "reply": {"author": "ai", "text": "已改为 60"}},
                )
                self.assertEqual(200, st)
                self.assertEqual("fixed", json.loads(p1)["status"])

                st, p2 = self._http(
                    f"{base_url}/api/comments/c_001",
                    method="PATCH",
                    body={"status": "resolved"},
                )
                self.assertEqual(200, st)
                self.assertEqual("resolved", json.loads(p2)["status"])

                # 标记已审（单文件 + 批量）& 历史 & PR 导出
                st, rev_resp = self._http(
                    f"{base_url}/api/reviewed",
                    method="PATCH",
                    body={"file_id": "ws/auth/token.py", "reviewed": True},
                )
                self.assertEqual(200, st)
                self.assertTrue(json.loads(rev_resp)["reviewed"])

                st, rev_batch_resp = self._http(
                    f"{base_url}/api/reviewed",
                    method="PATCH",
                    body={"file_ids": ["ws/auth/token.py"], "reviewed": False},
                )
                self.assertEqual(200, st)
                batch_data = json.loads(rev_batch_resp)
                self.assertEqual(["ws/auth/token.py"], batch_data["file_ids"])
                self.assertFalse(batch_data["reviewed"])

                st, _ = self._http(
                    f"{base_url}/api/reviewed",
                    method="PATCH",
                    body={"file_ids": ["ws/auth/token.py"], "reviewed": True},
                )
                self.assertEqual(200, st)

                st, hist_resp = self._http(f"{base_url}/api/history?q=Token&scope=workspace")
                self.assertEqual(200, st)
                self.assertEqual(1, len(json.loads(hist_resp)["items"]))

                st, hist_md = self._http(f"{base_url}/api/history/{sid}")
                self.assertEqual(200, st)
                self.assertIn("已改为 60", json.loads(hist_md)["markdown"])

                st, pr_resp = self._http(f"{base_url}/api/export/pr")
                self.assertEqual(200, st)
                pr_data = json.loads(pr_resp)
                self.assertIn("auth", pr_data["markdown"])

                # 删除评论
                st, _ = self._http(f"{base_url}/api/comments/c_001", method="DELETE")
                self.assertEqual(200, st)
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_risk_signals_components_blast_radius_and_sidebar_disambiguation(self):
        with tempfile.TemporaryDirectory(prefix="cr-comp-") as td:
            base = Path(td)
            ws = base / "ws"
            logs = base / "logs"
            self._init_repo(
                ws,
                {
                    "App/AppConfig.m": "BOOL enableOld(void) { return YES; }\n",
                    "Resources/en.lproj/InfoPlist.strings": '"AppName" = "Demo";\n',
                    "Resources/zh-Hans.lproj/InfoPlist.strings": '"AppName" = "演示";\n',
                },
            )
            # 修改存量文件（含开关信号 + 同名字符串文件）
            (ws / "App" / "AppConfig.m").write_text(
                "BOOL enableOld(void) { return YES; }\nBOOL enablePASystemSchedule(void) { return YES; }\n",
                encoding="utf-8",
            )
            (ws / "Resources" / "en.lproj" / "InfoPlist.strings").write_text(
                '"AppName" = "Demo";\n"NSCalendarsFullAccessUsageDescription" = "Calendar";\n',
                encoding="utf-8",
            )
            (ws / "Resources" / "zh-Hans.lproj" / "InfoPlist.strings").write_text(
                '"AppName" = "演示";\n"NSCalendarsFullAccessUsageDescription" = "日历";\n',
                encoding="utf-8",
            )
            # 新增配对类 + JSAPI 桥接 + 存储持久化
            (ws / "Modules").mkdir(parents=True, exist_ok=True)
            (ws / "Modules" / "ScheduleService.h").write_text(
                "@interface ScheduleService : NSObject\n- (void)run;\n@end\n",
                encoding="utf-8",
            )
            (ws / "Modules" / "ScheduleService.m").write_text(
                "@implementation ScheduleService\n"
                "- (void)run { dispatch_async(dispatch_get_main_queue(), ^{ [store saveEvent:ev commit:YES]; }); }\n"
                "@end\n",
                encoding="utf-8",
            )
            (ws / "Modules" / "JsApiBridge.m").write_text(
                "@implementation JsApiBridge\n"
                "- (void)callWithResponseCallback:(id)cb { NSLog(@\"%p\", cb); }\n"
                "@end\n",
                encoding="utf-8",
            )

            scan_data = rg.collect_workspace_diff(ws)
            compact = rg.compact_scan_summary(scan_data)
            self.assertEqual(3, scan_data["blast_radius"]["modified_core"])
            self.assertEqual(3, scan_data["blast_radius"]["added_core"])
            self.assertIn("blast_radius", compact)
            by_path = {f["path"]: f for f in scan_data["files"]}
            self.assertIn("flag", by_path["App/AppConfig.m"]["risk_signals"])
            self.assertIn("permission", by_path["Resources/en.lproj/InfoPlist.strings"]["risk_signals"])
            self.assertIn("concurrency", by_path["Modules/ScheduleService.m"]["risk_signals"])
            self.assertIn("persistence", by_path["Modules/ScheduleService.m"]["risk_signals"])
            self.assertIn("bridge", by_path["Modules/JsApiBridge.m"]["risk_signals"])

            brief_p = base / "brief.json"
            brief_p.write_text(
                json.dumps(
                    {
                        "title": "验证组件总览与风险雷达",
                        "goal": "确认新增类自动聚合与显式声明",
                        "components": [
                            {
                                "name": "ScheduleService",
                                "exposure": "isolated_new",
                                "role": "异步保存日程事件",
                                "failure_mode": "队列派发后提交事件失败需回传错误",
                                "files": ["ws/Modules/ScheduleService.h", "ws/Modules/ScheduleService.m"],
                            }
                        ],
                        "files": {
                            "ws/App/AppConfig.m": {"why": "新增开关", "evidence": "config"},
                            "ws/Resources/en.lproj/InfoPlist.strings": {"why": "英文权限", "evidence": "iOS"},
                            "ws/Resources/zh-Hans.lproj/InfoPlist.strings": {"why": "中文权限", "evidence": "iOS"},
                            "ws/Modules/ScheduleService.h": {"why": "头文件", "evidence": "规范"},
                            "ws/Modules/ScheduleService.m": {"why": "实现类", "evidence": "需求"},
                            "ws/Modules/JsApiBridge.m": {"why": "桥接转发", "evidence": "JSAPI"},
                        },
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            session, paths = rw.build_or_update_session(ws, brief_path=brief_p, log_root=logs)
            comps = session["components"]
            self.assertEqual(2, len(comps))
            svc = next(c for c in comps if c["name"] == "ScheduleService")
            bridge = next(c for c in comps if c["name"] == "JsApiBridge")
            self.assertFalse(svc["auto_generated"])
            self.assertEqual(2, svc["file_count"])
            self.assertEqual("ws/Modules/ScheduleService.m", svc["primary_file_id"])
            self.assertIn("concurrency", svc["risk_signals"])
            self.assertIn("persistence", svc["risk_signals"])
            self.assertTrue(bridge["auto_generated"])
            self.assertEqual("桥接转发", bridge["role"])
            self.assertIn("bridge", bridge["risk_signals"])

            html_txt = Path(paths["html"]).read_text(encoding="utf-8")
            self.assertIn("核心类总览", html_txt)
            self.assertIn("ScheduleService", html_txt)
            self.assertIn("nameCounts", html_txt)
            self.assertIn("data-signal", html_txt)
            self.assertIn("data-jump-component", html_txt)
            self.assertNotIn('id="hdrMode"', html_txt)
            # 验证同名 InfoPlist.strings 在配套配置中带语言目录消歧
            cfg_names = {c["name"] for c in session["call_graph"]["configs"]}
            self.assertIn("en/InfoPlist.strings", cfg_names)
            self.assertIn("zh-Hans/InfoPlist.strings", cfg_names)

    def test_discover_repos_rejects_home_and_root(self):
        with self.assertRaises(RuntimeError) as ctx_home:
            rg.discover_repos(Path.home())
        self.assertIn("盲扫", str(ctx_home.exception))
        with self.assertRaises(RuntimeError) as ctx_root:
            rg.discover_repos(Path("/"))
        self.assertIn("盲扫", str(ctx_root.exception))

    def test_offline_canvas_annotations_separation_and_import(self):
        with tempfile.TemporaryDirectory(prefix="cr-ann-") as td:
            base = Path(td)
            ws = base / "ws"
            logs = base / "logs"
            self._init_repo(ws, {"core.py": "def f():\n    return 1\n"})
            (ws / "core.py").write_text("def f():\n    return 2\n", encoding="utf-8")

            brief_p = base / "brief.json"
            brief_p.write_text(
                json.dumps(
                    {
                        "title": "离线画板与批注分离测试",
                        "goal": "验证独立 annotations 文件与离线评论全能力",
                        "files": {
                            "ws/core.py": {
                                "why": "返回值改 2",
                                "evidence": "测试边界",
                                "spots": [
                                    {
                                        "start_line": 2,
                                        "end_line": 2,
                                        "side": "new",
                                        "title": "核对返回值",
                                        "why": "从 1 改 2",
                                        "evidence": "core.py L2",
                                        "ask": "确认改成 2 没问题？",
                                    }
                                ],
                            }
                        },
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            session, paths = rw.build_or_update_session(ws, brief_path=brief_p, log_root=logs)
            ann_path = Path(paths["annotations"])
            self.assertTrue(ann_path.is_file())
            ann_data = json.loads(ann_path.read_text(encoding="utf-8"))
            self.assertEqual("code-review-annotations/v1", ann_data["schema"])
            self.assertEqual(session["session_id"], ann_data["session_id"])

            # 离线 HTML 必须完整开放行级评论、圈注回复、导出/导入批注、localStorage 持久化、断服降级与 execCommand 剪贴板兜底
            html_txt = Path(paths["html"]).read_text(encoding="utf-8")
            for marker in (
                "add-cmt-btn",
                "评论文件",
                "评论此段",
                "btnExportAnn",
                "btnImportAnn",
                "LOCAL_ANN_KEY",
                "degradeToOffline",
                "execCommand",
                "离线画板模式",
            ):
                self.assertIn(marker, html_txt)

            # 模拟用户在离线 HTML 中加评论并导出 annotations.json，再通过 CLI import-annotations 导入
            exported_p = base / "offline-export.annotations.json"
            exported_p.write_text(
                json.dumps(
                    {
                        "schema": "code-review-annotations/v1",
                        "session_id": session["session_id"],
                        "workspace_root": str(ws.resolve()),
                        "updated_at": "2026-12-09T14:30:00+08:00",
                        "reviewed_files": {"ws/core.py": True},
                        "comments": [
                            {
                                "id": "c_001",
                                "repo": "ws",
                                "file_id": "ws/core.py",
                                "side": "new",
                                "line": 2,
                                "end_line": 2,
                                "snippet": "    return 2",
                                "severity": "question",
                                "status": "open",
                                "author": "user",
                                "text": "离线查看时加的疑问：这里需要兼容 0 吗？",
                                "created_at": "2026-12-09T14:30:00+08:00",
                                "updated_at": "2026-12-09T14:30:00+08:00",
                                "replies": [],
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            rc = rw.main(
                [
                    "import-annotations",
                    "--root",
                    str(ws),
                    "--file",
                    str(exported_p),
                    "--log-dir",
                    str(logs),
                    "--json",
                ]
            )
            self.assertEqual(0, rc)
            reloaded = rw.load_session(logs, ws, session["session_id"])
            self.assertTrue(reloaded["reviewed_files"].get("ws/core.py"))
            self.assertEqual(1, len(reloaded["comments"]))
            self.assertEqual("c_001", reloaded["comments"][0]["id"])
            self.assertIn("兼容 0", reloaded["comments"][0]["text"])
            # 若同一 ID 对应不同文件，二次 merge 应自动重编为 c_002 避免覆盖
            stats = rw.merge_annotations_into_session(
                reloaded,
                {
                    "comments": [
                        {
                            "id": "c_001",
                            "file_id": "ws/other.py",
                            "line": 5,
                            "text": "另一处并行评论",
                        }
                    ]
                },
            )
            self.assertEqual(1, stats["added_comments"])
            self.assertEqual("c_002", reloaded["comments"][1]["id"])

    def test_batch1_declutter_highlight_and_round_delta_stale_reviewed(self):
        with tempfile.TemporaryDirectory(prefix="cr-b1-") as td:
            base = Path(td)
            ws = base / "ws"
            logs = base / "logs"
            self._init_repo(ws, {"a.py": "TIMEOUT = 5\n", "b.py": "FLAG = False\n"})
            (ws / "a.py").write_text("TIMEOUT = 15\n", encoding="utf-8")
            (ws / "b.py").write_text("FLAG = True\n", encoding="utf-8")

            brief_p = base / "brief.json"
            brief_p.write_text(
                json.dumps(
                    {
                        "title": "Batch 1 瘦身与增量追踪测试",
                        "goal": "为 `ScheduleService` 补齐超时与开关控制",
                        "components": [
                            {
                                "name": "ScheduleService",
                                "role": "调度队列核心入口",
                                "risk": "15 秒信号量超时可能阻塞串行队列",
                                "failure_mode": "入参非法直接回调错误码",
                                "files": ["ws/a.py"],
                            }
                        ],
                        "groups": [{"id": "g1", "title": "核心模块", "files": ["ws/a.py", "ws/b.py"]}],
                        "files": {
                            "ws/a.py": {"why": "将超时设为 15 秒", "evidence": "避免阻塞"},
                            "ws/b.py": {"why": "开启灰度开关", "evidence": "默认放量"},
                        },
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            s1, _ = rw.build_or_update_session(ws, brief_path=brief_p, log_root=logs)
            self.assertEqual([], s1["round_delta"]["changed_files"])
            self.assertEqual([], s1["round_delta"]["stale_reviewed"])
            self.assertEqual(2, len(s1["file_hashes"]))

            # 模拟两文件均已审；二轮仅修改 a.py，a.py 须自动标脏重审，b.py 保持已审
            s1["reviewed_files"] = {"ws/a.py": True, "ws/b.py": True}
            rw.save_session(logs, ws, s1)
            (ws / "a.py").write_text("TIMEOUT = 20\n", encoding="utf-8")

            s2, paths2 = rw.build_or_update_session(ws, brief_path=brief_p, session_id=s1["session_id"], log_root=logs)
            self.assertEqual(["ws/a.py"], s2["round_delta"]["changed_files"])
            self.assertEqual(["ws/a.py"], s2["round_delta"]["stale_reviewed"])
            self.assertFalse(s2["reviewed_files"]["ws/a.py"])
            self.assertTrue(s2["reviewed_files"]["ws/b.py"])

            html_txt = Path(paths2["html"]).read_text(encoding="utf-8")
            for removed_marker in ('class="brief-sub"', 'class="storage-bar', 'id="btnToggleFocusOnly"', "<script src=", "https://"):
                self.assertNotIn(removed_marker, html_txt)
            for added_marker in (
                'id="btnMoreMenu"',
                'id="btnToggleFlow"',
                'id="modeDot"',
                "data-group-rev",
                "risk-callout",
                "inline-anchor",
                "hl-risk",
                "shiftKey",
                "stale_reviewed",
            ):
                self.assertIn(added_marker, html_txt)
            md_txt = Path(paths2["md"]).read_text(encoding="utf-8")
            self.assertIn("重点风险", md_txt)

    def test_batch2_call_graph_ide_syntax_and_module_tabs(self):
        with tempfile.TemporaryDirectory(prefix="cr-b2-") as td:
            base = Path(td)
            ws = base / "ws"
            logs = base / "logs"
            self._init_repo(
                ws,
                {
                    "JSAPI/JsApiHandler.m": '#import "ActionCenter.h"\n@implementation JsApiHandler\n+ (void)dispatch { [[ActionCenter shared] handle]; }\n@end\n',
                    "JSAPI/ActionCenter.h": "@interface ActionCenter : NSObject\n+ (instancetype)shared;\n@end\n",
                    "Config/AppConfig.m": "@implementation AppConfig\n- (BOOL)enabled { return YES; }\n@end\n",
                    "Resources/Info.plist": "<plist><dict><key>App</key><string>Demo</string></dict></plist>\n",
                },
            )
            # 修改入口 + 配置；新增 Category + Service + Protocol + Store + 超 512KB 未跟踪文件
            (ws / "JSAPI" / "JsApiHandler.m").write_text(
                '#import "ActionCenter.h"\n'
                "@implementation JsApiHandler\n"
                '+ (void)dispatch { /* system schedule */ [[ActionCenter shared] manageSchedule]; }\n'
                "@end\n",
                encoding="utf-8",
            )
            (ws / "Config" / "AppConfig.m").write_text(
                "@implementation AppConfig\n- (BOOL)enabled { return NO; }\n@end\n",
                encoding="utf-8",
            )
            (ws / "Resources" / "Info.plist").write_text(
                "<plist><dict><key>App</key><string>NewDemo</string></dict></plist>\n",
                encoding="utf-8",
            )
            (ws / "JSAPI" / "ActionCenter+Schedule.m").write_text(
                '#import "ActionCenter.h"\n'
                '#import "ScheduleService.h"\n'
                "@implementation ActionCenter (Schedule)\n"
                "- (void)manageSchedule { [[ScheduleService shared] run]; }\n"
                "@end\n",
                encoding="utf-8",
            )
            (ws / "Core").mkdir(parents=True, exist_ok=True)
            (ws / "Core" / "StoreProviding.h").write_text(
                "#import <EventKit/EventKit.h>\n"
                "@protocol StoreProviding <NSObject>\n"
                "- (void)save;\n"
                "@end\n",
                encoding="utf-8",
            )
            (ws / "Core" / "ScheduleStore.h").write_text(
                '#import "StoreProviding.h"\n'
                "@interface ScheduleStore : NSObject <StoreProviding>\n"
                "+ (instancetype)shared;\n"
                "@end\n",
                encoding="utf-8",
            )
            (ws / "Core" / "ScheduleStore.m").write_text(
                '#import "ScheduleStore.h"\n'
                "@implementation ScheduleStore\n"
                "+ (instancetype)shared { return nil; }\n"
                "- (void)save { EKEventStore *es = [[EKEventStore alloc] init]; (void)es; }\n"
                "@end\n",
                encoding="utf-8",
            )
            (ws / "Core" / "ScheduleService.h").write_text(
                "@interface ScheduleService : NSObject\n+ (instancetype)shared;\n- (void)run;\n@end\n",
                encoding="utf-8",
            )
            (ws / "Core" / "ScheduleService.m").write_text(
                '#import "ScheduleService.h"\n'
                '#import "ScheduleStore.h"\n'
                '#import "AppConfig.h"\n'
                "@implementation ScheduleService\n"
                "+ (instancetype)shared { return nil; }\n"
                "- (void)run { if ([[AppConfig shared] enabled]) { [[ScheduleStore shared] save]; } }\n"
                "@end\n",
                encoding="utf-8",
            )
            # 超过 MAX_READ_TEXT_BYTES 但行数 <= 1200 的大文件应正确标为 truncated
            (ws / "Core" / "HugeBlob.py").write_text(("x = " + "1" * 1000 + "\n") * 600, encoding="utf-8")

            scan = rg.collect_workspace_diff(ws)
            by_path = {f["path"]: f for f in scan["files"]}
            self.assertTrue(by_path["Core/HugeBlob.py"]["truncated"])
            self.assertIn("ScheduleStore", by_path["Core/ScheduleService.m"]["imports"])
            self.assertIn("EKEventStore", by_path["Core/ScheduleStore.m"]["mentioned_types"])
            self.assertIn("imports", rg.compact_scan_summary(scan)["files"][0])

            brief_p = base / "brief.json"
            brief_p.write_text(
                json.dumps(
                    {
                        "title": "验证类图调用、模块 Tabs 与 IDE 高亮",
                        "goal": "打通入口到 Store 的分层调用链",
                        "components": [
                            {
                                "name": "ScheduleService",
                                "role": "调度校验与路由",
                                "risk": "开关未保护时可能误触发保存",
                                "files": ["ws/Core/ScheduleService.h", "ws/Core/ScheduleService.m"],
                            },
                            {
                                "name": "ScheduleStore",
                                "role": "封装 EKEventStore 读写",
                                "files": ["ws/Core/ScheduleStore.h", "ws/Core/ScheduleStore.m"],
                            },
                        ],
                        "files": {
                            "ws/JSAPI/JsApiHandler.m": {"why": "新增日程动作转发", "priority": "focus"},
                            "ws/JSAPI/ActionCenter+Schedule.m": {"why": "分类扩展转发"},
                            "ws/Config/AppConfig.m": {"why": "新增开关"},
                            "ws/Resources/Info.plist": {"why": "权限配置"},
                            "ws/Core/StoreProviding.h": {"why": "协议抽象"},
                            "ws/Core/ScheduleService.h": {"why": "接口声明"},
                            "ws/Core/ScheduleService.m": {"why": "调度实现"},
                            "ws/Core/ScheduleStore.h": {"why": "存储接口"},
                            "ws/Core/ScheduleStore.m": {"why": "存储实现"},
                            "ws/Core/HugeBlob.py": {"why": "大单行文件截断边界验证"},
                        },
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            session, paths = rw.build_or_update_session(ws, brief_path=brief_p, log_root=logs)
            cg = session["call_graph"]
            node_map = {n["id"]: n for n in cg["nodes"]}
            edges = {(e["from"], e["to"]): e for e in cg["edges"]}
            cfg_ids = {c["file_id"] for c in cg["configs"]}

            self.assertIn("JsApiHandler", cg["entry_ids"])
            entry_layer_order = [n["id"] for n in cg["nodes"] if n["layer"] == "entry"]
            self.assertLess(entry_layer_order.index("JsApiHandler"), entry_layer_order.index("ActionCenter+Schedule"))
            self.assertEqual("entry", node_map["JsApiHandler"]["layer"])
            self.assertEqual("category", node_map["ActionCenter+Schedule"]["kind"])
            self.assertEqual("protocol", node_map["StoreProviding"]["kind"])
            self.assertEqual("external", node_map["EKEventStore"]["layer"])
            self.assertIn("ws/Resources/Info.plist", cfg_ids)
            self.assertNotIn("Info", node_map)

            # 业务方法排在 + shared 前，副标题优先中文职责
            self.assertEqual("- run", node_map["ScheduleService"]["methods"][0])
            self.assertEqual("调度校验与路由", node_map["ScheduleService"]["subtitle"])

            # 验证关键调用边：JsApiHandler -> ActionCenter+Schedule -> ScheduleService -> ScheduleStore -> EKEventStore
            self.assertIn(("JsApiHandler", "ActionCenter+Schedule"), edges)
            self.assertIn(("ActionCenter+Schedule", "ScheduleService"), edges)
            self.assertIn(("ScheduleService", "ScheduleStore"), edges)
            self.assertIn(("ScheduleStore", "StoreProviding"), edges)
            self.assertEqual("protocol", edges[("ScheduleStore", "StoreProviding")]["kind"])
            self.assertIn(("ScheduleStore", "EKEventStore"), edges)

            # 验证反向绑定写回 components
            svc_comp = next(c for c in session["components"] if c["name"] == "ScheduleService")
            self.assertEqual("ScheduleService", svc_comp["node_id"])
            self.assertTrue(any(x["id"] == "ActionCenter+Schedule" for x in svc_comp["callers"]))
            self.assertTrue(any(x["id"] == "ScheduleStore" for x in svc_comp["callees"]))

            html_txt = Path(paths["html"]).read_text(encoding="utf-8")
            self.assertNotIn("<script src=", html_txt)
            self.assertNotIn("https://", html_txt)
            for absent in (
                'data-cg-mode="focal"',
                "三栏焦点图",
                "动存量",
                "全新增隔离",
                "接入存量链路",
                "影响存量",
                "★ ★",
            ):
                self.assertNotIn(absent, html_txt)
            for marker in (
                "workspace-tabs",
                'data-tab="${t.id}"',
                'id: "graph"',
                'id: "components"',
                'id: "focus", label: "重点"',
                'id: "diff"',
                "tab-kbd",
                'data-cg-mode="layered"',
                'data-cg-mode="tree"',
                "cg-lane",
                "cg-tree",
                "cg-tree-reuse",
                "cg-node",
                "cg-edge",
                "cg-inspector",
                "btnToggleSidebar",
                "data-toggle-focus-full",
                "sliceFocusHunks",
                "focusFileScore",
                "wrapClassName",
                "ver-strip",
                "renderVerificationStrip",
                "spot-ask-box",
                "spot-badge",
                "spot-end",
                "data-jump-graph-node",
                "stype",
                "snum",
                "sprep",
                "stag",
            ):
                self.assertIn(marker, html_txt)

    def test_discover_repos_unborn_empty_umbrella_vs_unborn_single_repo(self):
        with tempfile.TemporaryDirectory(prefix="cr-unborn-") as td:
            base = Path(td)
            umbrella = base / "umbrella"
            umbrella.mkdir()
            self._git(umbrella, "init")
            repo_a = umbrella / "RepoA"
            repo_b = umbrella / "RepoB"
            self._init_repo(repo_a)
            self._init_repo(repo_b)

            mode, repos = rg.discover_repos(umbrella)
            self.assertEqual("multi-repo", mode)
            self.assertEqual([repo_a.resolve(), repo_b.resolve()], repos)

            single = base / "unborn_single"
            single.mkdir()
            self._git(single, "init")
            mode_s, repos_s = rg.discover_repos(single)
            self.assertEqual("single-repo", mode_s)
            self.assertEqual([single.resolve()], repos_s)

    def test_call_graph_svg_scaling_and_edge_label_layout(self):
        session = {
            "schema": "code-review-session/v1",
            "session_id": "20261210-test-cg",
            "workspace_name": "DemoPush",
            "brief": {"title": "调用图缩放与标签布局回归"},
            "scan": {
                "repos": [{"name": "DemoPush"}],
                "files": [],
                "groups": [],
                "blast_radius": {},
            },
            "call_graph": {
                "nodes": [
                    {
                        "id": "NotificationService",
                        "label": "NotificationService",
                        "layer": "entry",
                        "kind": "class",
                        "exposure": "isolated_new",
                        "repo": "DemoPush",
                        "subtitle": "下载校验与三态合流交付",
                        "spot_count": 4,
                        "added": 478,
                        "deleted": 0,
                    },
                    {
                        "id": "APNs",
                        "label": "APNs (mutable-content: 1)",
                        "layer": "external",
                        "kind": "external",
                        "exposure": "external",
                        "subtitle": "系统 30s 唤醒扩展",
                    },
                ],
                "edges": [
                    {"from": "APNs", "to": "NotificationService", "label": "唤醒扩展(30s预算)", "kind": "call"}
                ],
            },
        }
        html_txt = rh.render_review_html(session, api_enabled=False, pr_markdown="")

        for marker in (
            "max-width:${totalW}px",
            "min-width:${minSvgW}px",
            "estimateTextPx",
            "clipTextByPx",
            "cg-edge-lbl.cg-hi",
            ".cg-edge, .cg-edge-lbl",
        ):
            self.assertIn(marker, html_txt)
        self.assertNotIn("min-width:700px", html_txt)

        scripts = re.findall(r"<script(?:\s+[^>]*)?>(.*?)</script>", html_txt, re.S)
        self.assertGreaterEqual(len(scripts), 2)
        main_js = scripts[-1]

        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin, "需要 node 以校验生成 JS 语法和 SVG 几何布局")

        with tempfile.TemporaryDirectory(prefix="cr-js-") as td:
            js_path = Path(td) / "workbench.js"
            js_path.write_text(main_js, encoding="utf-8")
            chk = subprocess.run([node_bin, "--check", str(js_path)], capture_output=True, text=True)
            self.assertEqual(0, chk.returncode, f"JS syntax error: {chk.stderr}")

            harness = Path(td) / "check_cg.js"
            harness.write_text(
                r"""
const fs = require("fs");
const assert = require("assert");
const code = fs.readFileSync(process.argv[2], "utf8");

function extractFn(src, name) {
  const idx = src.indexOf("function " + name + "(");
  assert.notStrictEqual(idx, -1, "missing function " + name);
  const braceStart = src.indexOf("{", idx);
  let depth = 0;
  let i = braceStart;
  let quote = "";
  while (i < src.length) {
    const ch = src[i];
    if (quote) {
      if (ch === "\\") { i += 2; continue; }
      if (ch === quote) quote = "";
      i++;
      continue;
    }
    if (ch === '"' || ch === "'" || ch === "`") { quote = ch; i++; continue; }
    if (ch === "{") depth++;
    else if (ch === "}") {
      depth--;
      if (depth === 0) return src.slice(idx, i + 1);
    }
    i++;
  }
  throw new Error("unterminated function " + name);
}

const fnNames = ["esc", "nodeTone", "clipDisplayUnits", "estimateTextPx", "clipTextByPx", "wrapClassName", "renderLayeredSvg"];
const bundle = fnNames.map(n => extractFn(code, n)).join("\n\n") + "\nreturn { renderLayeredSvg };";
const { renderLayeredSvg } = new Function(bundle)();

function parseSvgMetrics(svgHtml) {
  const vb = svgHtml.match(/viewBox="0 0 (\d+(?:\.\d+)?) (\d+(?:\.\d+)?)"/);
  assert(vb, "missing viewBox");
  const totalW = Number(vb[1]);
  const totalH = Number(vb[2]);
  const maxW = svgHtml.match(/max-width:(\d+(?:\.\d+)?)px/);
  const minW = svgHtml.match(/min-width:(\d+(?:\.\d+)?)px/);
  assert(maxW && minW, "missing max-width/min-width style");
  assert.strictEqual(Number(maxW[1]), totalW, "max-width must equal viewBox width");
  assert(Number(minW[1]) <= totalW, "min-width must not exceed totalW");

  const lastNodeIdx = svgHtml.lastIndexOf('class="cg-node');
  assert.notStrictEqual(lastNodeIdx, -1, "missing cg-node");
  const lblRe = /<g class="cg-edge-lbl[^"]*"[^>]*data-from="([^"]*)"[^>]*data-to="([^"]*)"[^>]*><rect x="([^"]+)" y="([^"]+)" width="([^"]+)" height="([^"]+)"[^>]*\/><text[^>]*x="([^"]+)"[^>]*>([^<]*)<\/text><\/g>/g;
  const labels = [];
  let m;
  while ((m = lblRe.exec(svgHtml)) !== null) {
    assert(m.index > lastNodeIdx, `edge label ${m[8]} rendered before last node`);
    labels.push({
      from: m[1],
      to: m[2],
      x: Number(m[3]),
      y: Number(m[4]),
      w: Number(m[5]),
      h: Number(m[6]),
      cx: Number(m[7]),
      text: m[8],
    });
  }
  for (let i = 0; i < labels.length; i++) {
    for (let j = i + 1; j < labels.length; j++) {
      const a = labels[i], b = labels[j];
      const overlapX = a.x < b.x + b.w && b.x < a.x + a.w;
      const overlapY = a.y < b.y + b.h && b.y < a.y + a.h;
      assert(!(overlapX && overlapY), `overlapping labels: ${a.text} and ${b.text}`);
    }
  }
  return { totalW, totalH, labels };
}

// 1) 1 列场景
const s1 = parseSvgMetrics(renderLayeredSvg(
  [
    { id: "A", label: "EntryA", layer: "entry", kind: "class", exposure: "isolated_new" },
    { id: "B", label: "EntryB", layer: "entry", kind: "class", exposure: "isolated_new" },
  ],
  [{ from: "A", to: "B", label: "直接调用", kind: "call" }],
  "A"
));
assert.strictEqual(s1.labels.length, 1);

// 2) 2 列场景（复现 PushExtensionSample：1 entry + 5 external + 5 边）
const twoColNodes = [
  { id: "NotificationService", label: "NotificationService", layer: "entry", kind: "class", exposure: "isolated_new", spot_count: 4 },
  { id: "APNs", label: "APNs (mutable-content: 1)", layer: "external", kind: "external", exposure: "external" },
  { id: "NSURLSession", label: "NSURLSession (ephemeral)", layer: "external", kind: "external", exposure: "external" },
  { id: "ImageIO", label: "ImageIO / CGImageSource", layer: "external", kind: "external", exposure: "external" },
  { id: "Intents", label: "Intents (INSendMessageIntent)", layer: "external", kind: "external", exposure: "external" },
  { id: "UserNotifications", label: "UserNotifications", layer: "external", kind: "external", exposure: "external" },
];
const twoColEdges = [
  { from: "APNs", to: "NotificationService", label: "唤醒扩展(30s预算)", kind: "call" },
  { from: "NotificationService", to: "NSURLSession", label: "并发拉取大图/头像", kind: "call" },
  { from: "NSURLSession", to: "ImageIO", label: "尺寸校验与缩略转码", kind: "call" },
  { from: "NotificationService", to: "Intents", label: "后注入头像并交付", kind: "call" },
  { from: "NotificationService", to: "UserNotifications", label: "先写大图attachments", kind: "call" },
];
const s2 = parseSvgMetrics(renderLayeredSvg(twoColNodes, twoColEdges, "NotificationService"));
assert.strictEqual(s2.totalW, 748);
assert.strictEqual(s2.totalH, 606);
assert.strictEqual(s2.labels.length, 5);
const crossLabels = ["唤醒扩展(30s预算)", "并发拉取大图/头像", "后注入头像并交付", "先写大图attachments"];
for (const expectedText of crossLabels) {
  const lbl = s2.labels.find(l => l.text === expectedText);
  assert(lbl, "missing unclipped cross label: " + expectedText);
  assert(lbl.x > 300 && lbl.x + lbl.w < 440, `label ${expectedText} escaped channel (300, 440): [${lbl.x}, ${lbl.x + lbl.w}]`);
}

// 3) 3 列与跨多列场景
const threeColNodes = [
  { id: "E", label: "Entry", layer: "entry", kind: "class", exposure: "isolated_new" },
  { id: "S", label: "Service", layer: "service", kind: "class", exposure: "isolated_new" },
  { id: "X", label: "SystemX", layer: "external", kind: "external", exposure: "external" },
];
const threeColEdges = [
  { from: "E", to: "S", label: "调度", kind: "call" },
  { from: "E", to: "X", label: "直连系统调用", kind: "call" },
];
const s3 = parseSvgMetrics(renderLayeredSvg(threeColNodes, threeColEdges, "E"));
const skipLbl = s3.labels.find(l => l.from === "E" && l.to === "X");
assert(skipLbl, "missing skip-column label");
// 第 2 与第 3 列间通道区间应落在 (704, 824)
assert(skipLbl.cx > 704 && skipLbl.cx < 824, `skip label cx ${skipLbl.cx} not in target gap (704, 824)`);

// 4) 4 列场景
const fourColNodes = [
  { id: "E", label: "Entry", layer: "entry", kind: "class", exposure: "isolated_new" },
  { id: "S", label: "Service", layer: "service", kind: "class", exposure: "isolated_new" },
  { id: "A", label: "Adapter", layer: "adapter", kind: "class", exposure: "touches_existing" },
  { id: "X", label: "SystemAPI", layer: "external", kind: "external", exposure: "external" },
];
const fourColEdges = [
  { from: "E", to: "S", label: "入队", kind: "call" },
  { from: "S", to: "A", label: "落盘", kind: "call" },
  { from: "A", to: "X", label: "系统写入", kind: "call" },
];
const s4 = parseSvgMetrics(renderLayeredSvg(fourColNodes, fourColEdges, "S"));
assert.strictEqual(s4.labels.length, 3);
console.log("OK");
""".lstrip(),
                encoding="utf-8",
            )
            run = subprocess.run([node_bin, str(harness), str(js_path)], capture_output=True, text=True)
            self.assertEqual(0, run.returncode, f"SVG layout check failed: {run.stdout}\n{run.stderr}")
            self.assertIn("OK", run.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
