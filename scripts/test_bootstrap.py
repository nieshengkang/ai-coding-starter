"""Offline integration tests. In the standalone skill, run from a Starter root."""
import csv
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().with_name("bootstrap.py")
SPEC = importlib.util.spec_from_file_location("starter_bootstrap", SCRIPT)
bootstrap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bootstrap)
ROOT = SCRIPT.parents[1] if (SCRIPT.parents[1] / "WORK_STATE.md").exists() else Path.cwd()


class BootstrapTest(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory(prefix="starter test ")
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name)
        self.target = self.root / "新项目 demo"
        self.template = self.root / "starter"
        for name in bootstrap.BASE | bootstrap.SUPPORT | bootstrap.CANVAS:
            if (ROOT / name).is_file():
                dest = self.template / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes((ROOT / name).read_bytes())

    def run_cli(self, *options, fail=False):
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", str(SCRIPT),
             "--template", self.template, "--target", self.target,
             "--name", "演示", "--mode", "full", "--platform", *options],
            cwd=self.root, capture_output=True, text=True, encoding="utf-8", timeout=90,
        )
        self.assertEqual(result.returncode != 0, fail, result.stdout + result.stderr)
        return result

    def read(self, path):
        return (self.target / path).read_text(encoding="utf-8")

    def test_multi_platform_drafts_and_ownership(self):
        self.run_cli("mobile", "admin-web", "backend", "--brand-ip", "--motion",
                     "--backend", "Python", "--frontend", "React", "--storage", "SQLite",
                     "--goal", "核对库存", "--owner", "test-owner", "--no-canvas")
        conf = json.loads(self.read(".ai/project-config.json"))
        self.assertEqual(conf["mode"], "FULL")
        self.assertEqual(conf["design"]["mobile"]["steps"], [f"{i:02}" for i in range(1, 8)])
        self.assertEqual(conf["design"]["admin-web"]["skill"], "b2b-desktop-ui-flow")
        self.assertNotIn("backend", conf["design"])
        self.assertFalse(any(conf["canvas"][k] for k in ("fetchRemote", "githubMetadata", "lanSharing")))
        self.assertIn("核对库存", self.read("docs/00-ssot/01-SSOT-DRAFT.md"))
        self.assertIn("SQLite", self.read("docs/02-architecture/01-TECH-BASELINE-DRAFT.md"))
        self.assertIn("Python", self.read("AGENTS.md"))
        self.assertIn("W0_BOOTSTRAP_VALIDATION", self.read("WORK_STATE.md"))
        self.assertIn("@test-owner", self.read(".github/CODEOWNERS"))
        self.assertIn("@test-owner", self.read(".ai/OWNERSHIP.md"))
        rows = list(csv.DictReader(self.read("planning/UI_ROUTES.csv").splitlines()))
        self.assertEqual([r["platform"] for r in rows], ["mobile", "admin-web"])
        self.assertTrue(all(r["stage"] == "待规划" and not r["task"] for r in rows))
        self.assertEqual(len(self.read("planning/ISSUE_CATALOG.csv").splitlines()), 1)
        self.assertEqual(bootstrap.git(self.target, "symbolic-ref", "--short", "HEAD").strip(), b"main")
        self.assertFalse(bootstrap.git(self.target, "for-each-ref").strip())
        self.assertFalse(bootstrap.git(self.target, "ls-files").strip())
        self.assertFalse(bootstrap.git(self.target, "remote").strip())

    def test_only_approved_files_from_git_head(self):
        git = bootstrap.git
        git(self.template, "init", "--quiet", "--template=", "-b", "main")
        (self.template / "planning/progress/old.md").write_text("fixture")
        git(self.template, "-c", "core.autocrlf=false", "add", ".")
        git(self.template, "-c", "user.name=test", "-c", "user.email=test@example.invalid",
            "-c", "commit.gpgSign=false", "-c", "core.hooksPath=.git/no-hooks", "commit", "-qm", "fixture")
        (self.template / "WORK_STATE.md").write_text("dirty")
        (self.template / ".env").write_text("fixture")
        status = git(self.template, "status", "--porcelain")
        self.run_cli("backend", "--mode", "lite", "--no-canvas")
        self.assertEqual(git(self.template, "status", "--porcelain"), status)
        self.assertIn("LITE", self.read("WORK_STATE.md"))
        self.assertNotIn("dirty", self.read("WORK_STATE.md"))
        self.assertNotIn("@", self.read(".github/CODEOWNERS"))
        self.assertFalse((self.target / "planning/progress/old.md").exists())
        self.assertFalse((self.target / ".env").exists())
        self.assertFalse((self.target / "design-system").exists())
        self.assertEqual(len(self.read("planning/UI_ROUTES.csv").splitlines()), 1)

    def test_protect_existing_target_and_nested_project(self):
        self.target.mkdir()
        (self.target / "keep").write_text("keep")
        self.run_cli("desktop", "--no-canvas", fail=True)
        self.assertEqual(list(self.target.iterdir()), [self.target / "keep"])
        self.target = self.template / "inside"
        self.run_cli("desktop", "--no-canvas", fail=True)
        self.assertFalse(self.target.exists())
        self.target = self.root / "other" / "inside"
        (self.target.parent / ".git").mkdir(parents=True)
        self.run_cli("backend", "--no-canvas", fail=True)
        self.assertFalse(self.target.exists())

    def test_reject_reuse_and_bad_ui_choice(self):
        self.run_cli("backend", "--motion", "--no-canvas", fail=True)
        self.run_cli("mobile", "--no-canvas")
        self.assertEqual(json.loads(self.read(".ai/project-config.json"))["design"]["mobile"]["steps"],
                         ["01", "03", "05", "06"])
        self.template = self.target
        self.target = self.root / "reuse"
        self.run_cli("mobile", "--no-canvas", fail=True)
        self.assertFalse(self.target.exists())

    def test_reject_carryover(self):
        with (self.template / "planning/OPEN_DECISIONS.md").open("a", encoding="utf-8") as stream:
            stream.write("\n| OD-001 | old project |\n")
        self.run_cli("mobile", "--no-canvas", fail=True)
        self.assertFalse(self.target.exists())

    def test_missing_and_failing_canvas_publish_nothing(self):
        entry = self.template / "scripts/canvas_panel.py"
        entry.unlink(missing_ok=True)
        self.run_cli("web", fail=True)
        self.assertFalse(self.target.exists())
        for name in bootstrap.CANVAS:
            dest = self.template / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text("")
        entry.write_text("raise SystemExit(7)")
        self.run_cli("web", fail=True)
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.root.iterdir()), [self.template])

    def test_canvas_build_from_trusted_archive(self):
        if not (self.template / "scripts/canvas_panel.py").exists():
            self.skipTest("Legacy Starter without portable canvas")
        self.run_cli("desktop")
        pages = list((self.target / "docs/diagram").glob("*.html"))
        self.assertEqual(len(pages), 1)
        page = pages[0].read_text(encoding="utf-8")
        self.assertIn("演示", page)
        self.assertNotIn(".bootstrap-", page)
        self.assertTrue((self.target / "design-system/desktop").is_dir())


if __name__ == "__main__":
    unittest.main()
