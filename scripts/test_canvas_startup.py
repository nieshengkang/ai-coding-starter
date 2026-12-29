"""Windows integration tests. Redirect the fixture's login folder before launching anything."""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = "Manage-CanvasSync.ps1"
BUTTON = "启动研发全景控制台.bat"
ENV = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
ENV.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="")


@unittest.skipUnless(os.name == "nt", "Windows PowerShell required")
class CanvasStartupTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="全景 启动 ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.startup = self.base / "fake-login"
        self.startup.mkdir()

    def project(self, name, layout="cockpit"):
        root = self.base / name / "同名项目"
        scripts = root / "scripts"
        scripts.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "--template=", "-b", "main"], cwd=root,
                       env=ENV, check=True, timeout=10)
        shutil.copytree(HERE / "canvas", scripts / "canvas", ignore=shutil.ignore_patterns("__pycache__"))
        for item in ("canvas_panel.py", BUTTON):
            shutil.copyfile(HERE / item, scripts / item)
        script = (HERE / SCRIPT).read_text("utf-8-sig")
        location = "[Environment]::GetFolderPath('Startup', 'DoNotVerify')"
        self.assertEqual(script.count(location), 1)
        (scripts / SCRIPT).write_text(script.replace(location, "'" + str(self.startup).replace("'", "''") + "'"),
                                      "utf-8-sig")
        cfg = dict(name=name, mode="LITE", development=dict(integrationBranch="develop", releaseBranch="main"),
                   canvas=dict(enabled=True, template=layout, localIntervalSeconds=2))
        (root / ".ai").mkdir()
        (root / ".ai/project-config.json").write_text(json.dumps(cfg), "utf-8")
        (root / "WORK_STATE.md").write_text("- **CURRENT_STATUS**: 测试中\n", "utf-8")
        self.addCleanup(self.ensure_stopped, root)
        return root

    def ensure_stopped(self, root):
        home = root / ".git/starter-canvas"
        if home.is_dir():
            (home / "stop").touch()
            for _ in range(100):
                try:
                    (home / "lock").unlink(missing_ok=True)
                    return
                except PermissionError:
                    time.sleep(0.1)
            self.fail("dashboard still running")

    def manage(self, root, action, *, batch=False):
        if batch:
            command = ["cmd.exe", "/d", "/c", "scripts\\" + BUTTON, "-NoOpen"]
        else:
            command = ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
                       "Bypass", "-File", str(root / "scripts" / SCRIPT), "-Action", action, "-NoOpen"]
        proc = subprocess.run(command, cwd=root, env=ENV, capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", errors="replace"))
        return json.loads(proc.stdout)

    def test_local_reuse_and_scoped_login(self):
        first, second = self.project("项目甲"), self.project("项目乙", layout="classic")
        self.assertFalse(self.manage(first, "status")["active"])
        a = self.manage(first, "start", batch=True)
        self.assertTrue(a["active"])
        self.assertFalse(a["error"])
        self.assertIn("研发驾驶舱", (first / "docs/diagram/研发全景.html").read_text("utf8"))
        self.assertRegex(a["url"], r"^http://127\.0\.0\.1:\d+/$")
        self.assertEqual(self.manage(first, "start")["pid"], a["pid"])
        self.assertFalse(a["loginEnabled"])
        self.assertFalse(list(self.startup.iterdir()))
        self.assertTrue(self.manage(first, "install")["loginEnabled"])
        b = self.manage(second, "install")
        self.assertNotEqual(a["url"], b["url"])
        self.assertEqual(len(list(self.startup.glob("*.lnk"))), 2)
        self.assertTrue(self.manage(first, "install")["loginEnabled"])
        self.assertFalse(self.manage(first, "uninstall")["loginEnabled"])
        self.assertTrue(self.manage(first, "status")["active"])
        self.assertFalse(self.manage(first, "stop")["active"])
        self.assertEqual(self.manage(second, "status")["pid"], b["pid"])
        self.assertTrue(self.manage(second, "stop")["loginEnabled"])
        self.manage(second, "uninstall")
        self.manage(second, "uninstall")
        self.assertFalse(list(self.startup.iterdir()))


if __name__ == "__main__":
    unittest.main()
