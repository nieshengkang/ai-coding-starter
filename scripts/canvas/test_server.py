"""Offline integration checks. All servers, branches and snapshots are disposable."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote
from urllib.request import ProxyHandler, build_opener

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import data
import server
import vcs

HEADER = "issue_id,title,status,wave,notes,pr_or_evidence\n"
CAT = HEADER + "T1,查看订单,READY,Wave1,issues/T1.md,planning/progress/review.md\n"
ENTRY = "design-system/mobile/订单 预览.html"
POISON = "</script><img src=x>"


class CanvasTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="canvas runtime ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "样例项目"
        self.root.mkdir()
        env = patch.dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_COUNT="0",
                         GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid",
                         GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid")
        env.start()
        self.addCleanup(env.stop)
        self.git("init", "--template=", "-b", "main")
        self.config = dict(name="示例", mode="FULL", canvas=dict(enabled=True, localIntervalSeconds=2),
                           development=dict(integrationBranch="develop", releaseBranch="main"))
        self.configure()
        self.write(data.STATE, "- **CURRENT_PHASE**: W0_BOOTSTRAP_VALIDATION\n- **CURRENT_STATUS**: 等待评审\n")
        self.write(data.CATALOG, CAT)
        self.page = self.root / "docs/diagram" / (server.NAME + ".html")

    def git(self, *args):
        return vcs.git(self.root, *args).strip()

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf8")
        return path

    def configure(self):
        self.write(".ai/project-config.json", json.dumps(self.config))

    def bundle(self):
        page = self.page.read_text("utf8")
        self.assertNotIn(POISON, page)
        return json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S)[1])

    def test_isolated_snapshots_and_recovery(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "baseline")
        self.git("switch", "-c", "develop")
        self.write(data.CATALOG, CAT.replace("READY", "REVIEW"))
        self.git("commit", "-qam", "review")
        self.write(data.CATALOG, CAT.replace("READY", "DONE").replace("查看订单", POISON))
        for topic in ("x", "y"):
            self.write(f"planning/progress/{topic}/ISSUE_CATALOG.csv", CAT + "T2,设计,DONE,Wave1,,\n")
        self.write("planning/issues/T1.md", "# T1 查看订单")
        self.write("planning/progress/review.md", "Mock 通过，真机未执行")
        self.write(ENTRY, "<h1>订单</h1>")
        self.write("mobile/index.ts", "export {}")
        self.write(data.ROUTES, ",".join(data.UI) + "\n" +
                   f"R1,mobile,app-ui-flow,订单,T1,06,{ENTRY},mobile/index.ts,planning/progress/review.md\n")
        self.write(".env.local", "sensitive")
        self.write("tmp/local.md", "# private")
        engine = server.Engine(self.root)
        engine.probe(strict=True)
        b = self.bundle()
        views = b["views"]
        self.assertEqual([views[k]["tasks"][0]["status"] for k in ("local", "develop", "main")],
                         ["DONE", "REVIEW", "READY"])
        local = views["local"]
        self.assertEqual(local["phase"], "W0_BOOTSTRAP_VALIDATION")
        self.assertEqual(local["tasks"][0]["title"], POISON)
        self.assertEqual([(t["id"], t["status"]) for t in local["candidates"]], [("T2", "CANDIDATE")])
        self.assertEqual(local["days"][-1]["done"], 1)
        self.assertEqual(views["develop"]["days"][-1]["done"], 0)
        self.assertIn("未验证", local["evidence"][0]["kind"])
        self.assertNotIn(".env.local", local["files"])
        self.assertNotIn("tmp/local.md", local["files"])
        self.assertEqual(local["ui"][0]["entry"], ENTRY)
        self.assertIn([data.CATALOG, "planning/issues/T1.md"], local["links"])
        for path in (ENTRY, "mobile/index.ts", "planning/progress/review.md"):
            self.assertIn([data.ROUTES, path], local["links"])
        self.assertEqual(views["main"]["ui"], [])
        public = json.loads((engine.home / "public.json").read_text("utf8"))
        self.assertEqual(public["views"]["local"]["DONE"], 1)
        self.assertNotIn("T1", str(public))
        self.assertNotIn("订单", str(public))

        paths = (self.page, self.page.with_suffix(".md"))
        known_good = [p.read_bytes() for p in paths]
        self.write(data.CATALOG, "bad header\n")
        engine.probe()
        self.assertTrue(engine.status["error"])
        self.assertEqual([p.read_bytes() for p in paths], known_good)
        self.write(data.CATALOG, CAT)
        engine.probe(strict=True)
        self.assertFalse(engine.status["error"])
        self.assertNotEqual(self.bundle()["rev"], b["rev"])
        self.assertEqual(self.bundle()["views"]["local"]["tasks"][0]["status"], "READY")

    def test_data_contracts_and_lite(self):
        self.assertEqual(data.evaluate([], {}, "LITE")["tasks"], [])
        draft = {data.STATE: "- **CURRENT_PHASE**: W0_BOOTSTRAP_VALIDATION",
                 "AGENTS.md": "{{PROJECT_NAME}} and {{CHECK_CMD}}",
                 "docs/00-ssot/01-SSOT-DRAFT.md": "{{rule}}",
                 "planning/issues/template.md": "{{irrelevant}}"}
        notes = data.evaluate(list(draft), draft, "FULL")["issues"]
        self.assertTrue(any("AGENTS.md" in n and "2 处" in n for n in notes))
        self.assertTrue(any("SSOT-DRAFT" in n and "1 处" in n for n in notes))
        self.assertFalse(any("template.md" in n for n in notes))
        for bad in (CAT + CAT.splitlines()[1], "issue_id,title,status\nA,task\n", "issue_id,title,status\nA,task,\n"):
            with self.assertRaises(ValueError):
                list(data.tasks(bad))
        with self.assertRaises(ValueError):
            data.evaluate([data.ROUTES], {data.ROUTES: "bad\n"}, "FULL")
        for path in ("../escape.md", ".env", "docs/diagram/研发全景.html", "out/data.csv", "test.pem"):
            self.assertFalse(data.allowed(path))

    def test_opt_in_bare_origin_offline(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "baseline")
        self.git("branch", "develop")
        remote = self.base / "origin.git"
        self.git("clone", "--bare", str(self.root), str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.config["canvas"]["fetchRemote"] = True
        self.configure()
        engine = server.Engine(self.root)
        engine.remote()
        self.assertFalse(engine.status["remoteError"])
        engine.probe(strict=True)
        b = self.bundle()
        self.assertEqual(b["views"]["develop"]["origin"], "远端快照")
        vcs.git(remote, "branch", "-D", "develop")
        self.write(data.CATALOG, CAT.replace("READY", "REVIEW"))
        restart = server.Engine(self.root)
        restart.remote()
        self.assertTrue(restart.status["remoteError"])
        restart.probe(strict=True)
        update = self.bundle()
        self.assertEqual(update["views"]["develop"], b["views"]["develop"])
        self.assertEqual(update["views"]["local"]["tasks"][0]["status"], "REVIEW")
        self.assertEqual(self.git("branch", "--show-current"), "main")

    def test_watch_status_stop(self):
        scripts = self.root / "scripts"
        dest = scripts / "canvas"
        dest.mkdir(parents=True)
        for filename in ("server.py", "data.py", "vcs.py", "dashboard.html"):
            shutil.copyfile(HERE / filename, dest / filename)
        entry = scripts / "canvas_panel.py"
        shutil.copyfile(next(p / entry.name for p in (HERE, HERE.parent) if (p / entry.name).is_file()), entry)
        self.write(ENTRY, "design preview")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(entry)]

        def run(action):
            return subprocess.check_output(cmd + [action], cwd=self.root, timeout=60).decode("utf8")

        self.assertTrue(json.loads(run("build"))["rev"])
        opener = build_opener(ProxyHandler({}))
        with subprocess.Popen(cmd + ["watch", "--no-open"], cwd=self.root, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as proc:
            try:
                deadline = time.monotonic() + 60
                while time.monotonic() < deadline:
                    if proc.poll() is not None:
                        self.fail(proc.stderr.read().decode("utf8"))
                    state = server.read(self.root / ".git/starter-canvas/status.json")
                    if state.get("watching") and state.get("url"):
                        break
                    time.sleep(.2)
                else:
                    self.fail("watch 启动超时")
                status = json.loads(run("status"))
                self.assertTrue(status["active"])
                url = status["url"]
                self.assertTrue(url.startswith("http://127.0.0.1:"))
                with opener.open(url + "file/" + quote(ENTRY), timeout=10) as response:
                    self.assertEqual(response.read(), b"design preview")
                self.git("branch", "feat/Wave30-ui")
                deadline = time.monotonic() + 45
                while time.monotonic() < deadline:
                    with opener.open(url + "revision.json", timeout=10) as response:
                        current = json.load(response)
                    if current["rev"] != status["rev"]:
                        break
                    time.sleep(.25)
                b = self.bundle()
                branches = {row["branch"]: row for row in b["branches"]}
                self.assertFalse(branches["feat/Wave30-ui"]["checked"])
                self.assertEqual(branches["feat/Wave30-ui"]["head"], branches["main"]["head"])
                self.assertEqual(b["views"]["local"]["tasks"][0]["status"], "READY")
                run("stop")
                self.assertEqual(proc.wait(timeout=30), 0)
                self.assertFalse(json.loads(run("status"))["active"])
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=10)


if __name__ == "__main__":
    unittest.main()
