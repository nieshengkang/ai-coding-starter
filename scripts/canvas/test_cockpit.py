"""Offline tests for optional desktop rendering. Never inspect the developer's Git repository."""
import hashlib
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import ProxyHandler, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cockpit
import data
import server
import vcs

HEADER = "issue_id,title,status,owner_role,wave,dependencies,feature_id\n"
CAT = HEADER + "T1,查看,READY,产品,1,,F1\nT10,订单,done,前端,2,T1,F2\n"
ROUTES = ",".join(data.UI) + "\nR1,desktop,b2b-desktop-ui-flow,F2,T10,D01,ui.png,,\n"
DRAFT = "planning/progress/a/ISSUE_CATALOG.csv"
PROOF = "planning/progress/review.md"


class AuditTest(unittest.TestCase):
    def test_independent_columns_and_content(self):
        texts = {data.CATALOG: CAT, data.ROUTES: ROUTES, PROOF: "验收\r\n通过",
                 DRAFT: CAT + "T2,候选,DONE,开发,3,T1,F3\n",
                 DRAFT.replace("/a/", "/b/"): CAT + "T2,副本,REVIEW,开发,3,T1,F3\n"}
        files = list(texts) + ["planning/progress/too-large.md"]
        view = data.evaluate(files, texts, "FULL")
        result = cockpit.audit(files, texts, view)
        self.assertTrue(result["ok"])
        self.assertEqual(result["checks"]["candidates"]["source"], 1)
        self.assertEqual(result["checks"]["deps"]["source"], 1)
        self.assertEqual(view["evidence"][0]["sha256"], hashlib.sha256("验收\n通过".encode()).hexdigest())
        self.assertEqual(view["evidence"][1]["sha256"], "")

        # Equal row counts and status totals can still mask wrong assignments.
        view["tasks"][0].update(status="DONE", owner="其他", deps="T10")
        view["tasks"][1].update(status="READY", deps="")
        view["candidates"][0]["title"] = "副本"
        view["ui"][0]["stage"] = "D06"
        view["evidence"][0]["path"] = "missing.md"
        checks = cockpit.audit(files, texts, view)["checks"]
        for key in ("status", "owner", "deps", "tasks", "candidates", "ui", "proofs", "fingerprint"):
            self.assertFalse(checks[key]["ok"], key)
        self.assertTrue(checks["wave"]["ok"])

    def test_deleted_file_and_failed_status_have_no_timestamp(self):
        rows = [
            dict(branch="feat/T1-2", dirty=1, head="", _paths=["deleted.md"], _commit=""),
            dict(branch="unavailable", dirty=None, head="", _paths=["T1.md"], _mtime=60, _commit=""),
        ]
        with patch.object(vcs, "branches", return_value=rows):
            branches, hints = cockpit.branches(None, "develop")
        self.assertEqual([b["changedAt"] for b in branches], ["", ""])
        self.assertEqual([b["conflicts"] for b in branches], [0, None])
        view = dict(tasks=[{"id": "T1"}, {"id": "T1-2"}], candidates=[])
        bundle = dict(branches=branches, views=dict(local=view))
        cockpit._task_hints(bundle, hints)
        self.assertEqual([b["tasks"] for b in branches], [["T1-2"], []])

    def test_missing_is_not_zero(self):
        empty = cockpit.audit([], {}, data.evaluate([], {}, "LITE"))
        self.assertIsNone(empty["ok"])
        self.assertEqual(empty["checks"], {})
        texts = {data.CATALOG: HEADER}
        result = cockpit.audit(list(texts), texts, data.evaluate(list(texts), texts, "FULL"))
        self.assertTrue(result["ok"])
        self.assertEqual(result["checks"]["tasks"]["source"], 0)
        self.assertNotIn("ui", result["checks"])


class EngineTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="starter cockpit ")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "项目"
        self.root.mkdir()
        for ctx in (patch.object(server, "HERE", self.base),
                    patch.dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                               GIT_CONFIG_COUNT="0", GIT_AUTHOR_NAME="Test", GIT_COMMITTER_NAME="Test",
                               GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_EMAIL="test@example.invalid")):
            ctx.start()
            self.addCleanup(ctx.stop)
        for layout in ("dashboard", "cockpit"):
            (self.base / (layout + ".html")).write_text(layout + "\n@@DATA@@", encoding="utf8")
        self.git("init", "--template=", "-b", "main")
        self.canvas = dict(enabled=True, template="cockpit", localIntervalSeconds=3, githubMetadata=True)
        self.configure()
        self.write(data.CATALOG, CAT)
        self.page = self.root / "docs/diagram" / (server.NAME + ".html")

    def git(self, *args):
        return vcs.git(self.root, *args).strip()

    def write(self, path, text):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf8")

    def configure(self):
        cfg = dict(name="项目", mode="FULL", canvas=self.canvas, platforms=["desktop", "backend"],
                   design={"desktop": dict(skill="b2b-desktop-ui-flow", steps=["D01"], private="hidden")},
                   development=dict(integrationBranch="develop", releaseBranch="main"))
        self.write(".ai/project-config.json", json.dumps(cfg))

    def bundle(self, layout="cockpit"):
        marker, name, payload = self.page.read_text("utf8").split("\n", 2)
        self.assertEqual(marker, "<!-- generated:starter-canvas -->")
        self.assertEqual(name, layout)
        return json.loads(payload)

    def test_layout_allowlist_and_classic_fallback(self):
        for value in ("../cockpit", "", "Cockpit", None, True, []):
            self.canvas["template"] = value
            self.configure()
            with self.assertRaisesRegex(ValueError, "canvas.template"):
                server.Engine(self.root)
        self.canvas.pop("template")
        self.configure()
        server.Engine(self.root).probe(strict=True)
        classic = self.bundle("dashboard")
        self.assertNotIn("audit", classic)
        self.assertNotIn("changedAt", classic["branches"][0])
        self.canvas["template"] = "cockpit"
        self.configure()
        engine = server.Engine(self.root)
        engine.probe(strict=True)
        bundle = self.bundle()
        self.assertIsNone(bundle["audit"]["views"]["main"])
        self.assertEqual(bundle["branches"][0]["commitTime"], "")
        self.assertEqual(bundle["platforms"], ["desktop", "backend"])
        self.assertEqual(bundle["design"], {"desktop": {"skill": "b2b-desktop-ui-flow", "steps": ["D01"]}})
        self.assertEqual(bundle["localIntervalSeconds"], 3)
        self.assertEqual(bundle["remoteIntervalSeconds"], 120)
        self.assertFalse(bundle["fetchRemote"] or bundle["githubMetadata"])
        saved = self.page.read_bytes()
        (self.base / "cockpit.html").write_text("bad", encoding="utf8")
        engine.probe()
        self.assertTrue(engine.status["error"])
        self.assertEqual(self.page.read_bytes(), saved)
        self.canvas["template"] = "classic"
        self.configure()
        server.Engine(self.root).probe(strict=True)
        self.assertEqual(self.bundle("dashboard")["views"], classic["views"])

    def test_worktrees_snapshots_and_cache(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "baseline")
        self.git("switch", "-c", "develop")
        self.write(data.CATALOG, CAT.replace("READY", "REVIEW"))
        self.git("commit", "-qam", "review")
        self.git("branch", "feat/T10-pending")
        other = self.base / "other"
        self.git("worktree", "add", "-b", "feat/parallel", str(other))
        self.write(data.CATALOG, CAT.replace("READY", "DONE"))
        self.write("src/Same.py", "a")
        (other / "src").mkdir()
        (other / "src/Same.py").write_text("b", encoding="utf8")
        (other / "T1-other-task.md").write_text("unpublished", encoding="utf8")
        self.write(".env.local", "ignored")
        (other / ".env.local").touch()
        engine = server.Engine(self.root)
        with patch.object(vcs, "_changes", wraps=vcs._changes) as scan:
            engine.probe(strict=True)
            self.assertEqual(scan.call_count, 2)
        bundle = self.bundle()
        audit = bundle["audit"]
        self.assertTrue(audit["ok"])
        self.assertEqual(audit["passed"], sum(v["total"] for v in audit["views"].values()))
        self.assertEqual(len({v["fingerprint"] for v in audit["views"].values()}), 3)
        branches = {r["branch"]: r for r in bundle["branches"]}
        for name in ("develop", "feat/parallel"):
            self.assertEqual(branches[name]["conflicts"], 1)
            self.assertTrue(branches[name]["changedAt"])
            self.assertTrue(branches[name]["commitTime"])
        pending = branches["feat/T10-pending"]
        self.assertIsNone(pending["conflicts"])
        self.assertEqual(pending["changedAt"], "")
        self.assertTrue(pending["commitTime"])
        self.assertEqual(pending["tasks"], ["T10"])
        self.assertEqual(branches["feat/parallel"]["tasks"], ["T1"])
        self.assertNotIn("T1-other-task.md", str(bundle))
        self.assertNotIn("_paths", str(bundle))
        public = json.loads((engine.home / "public.json").read_text("utf8"))
        self.assertEqual(set(public), {"views", "time"})
        self.assertEqual(public["views"]["local"]["DONE"], 2)
        self.assertNotIn("T10", str(public))
        with patch.object(data, "snapshot", side_effect=AssertionError("uncached branch")):
            self.write(data.ROUTES, ROUTES)
            engine.probe(strict=True)
        new = self.bundle()
        self.assertNotEqual(bundle["rev"], new["rev"])
        self.assertEqual(new["audit"]["views"]["main"], audit["views"]["main"])
        self.assertIn("ui", new["audit"]["views"]["local"]["checks"])

    def test_local_csp_only(self):
        for template, expected in (("cockpit", "img-src 'self' data:"), ("classic", "img-src data:")):
            self.canvas["template"] = template
            self.configure()
            engine = server.Engine(self.root)
            engine.probe(strict=True)
            with server.listener(engine, 0) as http:
                thread = threading.Thread(target=http.handle_request, daemon=True)
                thread.start()
                url = f"http://127.0.0.1:{http.server_port}/"
                with build_opener(ProxyHandler({})).open(url, timeout=5) as response:
                    self.assertIn(expected, response.headers["Content-Security-Policy"])
                thread.join(5)


if __name__ == "__main__":
    unittest.main()
