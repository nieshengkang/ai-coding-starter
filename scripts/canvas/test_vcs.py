"""Isolated Git integration tests. No network or user repositories required."""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vcs


class GitTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="canvas git ")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "本地项目"
        self.root.mkdir()
        self.env = patch.dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_COUNT="0",
                              GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid",
                              GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid")
        self.env.start()
        self.addCleanup(self.env.stop)
        self.git("init", "--template=", "-b", "main")

    def git(self, *args, path=None):
        return vcs.git(path or self.root, *args).strip()

    def commit(self, msg="seed", days=0, path=None):
        stamp = (datetime.now(vcs.ZONE) - timedelta(days=days)).isoformat(timespec="seconds")
        with patch.dict(os.environ, GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp):
            self.git("add", "-A", path=path)
            self.git("commit", "-qm", msg, "--allow-empty", path=path)
        return self.git("rev-parse", "HEAD", path=path)

    def test_branches(self):
        def scan():
            return {r["branch"]: r for r in vcs.branches(self.root, "refs/heads/develop")}

        self.assertTrue(scan()["main"]["current"])
        self.assertIsNone(scan()["main"]["ahead"])
        self.assertEqual(vcs.history(self.root, "HEAD")["days"][-1]["done"], None)
        sha = self.commit()
        self.git("branch", "develop")
        self.git("branch", "feat/Wave01-new")
        wt = self.base / "独立 worktree"
        self.git("worktree", "add", "-b", "feat/Wave02-ui", str(wt), "develop")
        first = scan()
        self.assertFalse(first["feat/Wave01-new"]["checked"])
        self.assertIsNone(first["feat/Wave01-new"]["dirty"])
        self.assertTrue(first["feat/Wave02-ui"]["checked"])
        self.assertEqual(first["feat/Wave02-ui"]["head"], sha)
        self.assertEqual(first["feat/Wave02-ui"]["dirty"], 0)
        self.assertTrue(first["main"]["merged"])
        page = wt / "screen.ts"
        page.write_text("first", encoding="utf8")
        for file in (".env.local", "tmp/ignore.py", "docs/diagram/研发全景.html"):
            path = wt / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        modified = scan()["feat/Wave02-ui"]
        self.assertEqual(modified["dirty"], 1)
        st = page.stat()
        page.write_text("again", encoding="utf8")
        os.utime(page, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
        self.assertNotEqual(modified["stamp"], scan()["feat/Wave02-ui"]["stamp"])
        self.commit("update", path=wt)
        self.assertEqual(scan()["feat/Wave02-ui"]["ahead"], 1)
        self.git("switch", "feat/Wave01-new")
        self.assertTrue(scan()["feat/Wave01-new"]["current"])

    def test_history(self):
        ledger = self.root / vcs.CATALOG
        ledger.parent.mkdir(parents=True)
        ledger.write_text("issue_id,title,status\n", encoding="utf8")
        self.commit("initial", days=40)
        ledger.write_text("bad\n", encoding="utf8")
        self.commit("broken", days=2)
        ledger.write_text("issue_id,title,status\nA,开发,DONE\n", encoding="utf-8-sig")
        self.commit("done", days=1)
        self.git("tag", "v1")
        code = self.root / "example.ts"
        code.write_text("a\nb\n", encoding="utf8")
        self.commit("first change")
        (self.root / "example.md").write_text("hello\n", encoding="utf8")
        (self.root / "binary.py").write_bytes(b"\0binary")
        code.write_text("a\nc\n", encoding="utf8")
        self.commit("token=hidden")
        hist = vcs.history(self.root, "HEAD")
        self.assertEqual(hist["tags"], ["v1"])
        self.assertEqual(len(hist["days"]), 30)
        self.assertNotIn("hidden", str(hist["recent"]))
        self.assertEqual([d["done"] for d in hist["days"][-4:]], [0, None, 1, 1])
        day = hist["days"][-1]
        self.assertEqual((day["commits"], day["files"], day["added"], day["deleted"]), (2, 3, 3, 1))

    def test_fetch_isolation(self):
        sha = self.commit()
        remote = self.base / "origin"
        self.git("clone", "--bare", str(self.root), str(remote))
        self.git("branch", "develop", path=remote)
        self.git("tag", "v1", path=remote)
        self.git("remote", "add", "origin", str(remote))
        before = self.git("show-ref")
        mirror = self.base / "mirror.git"
        heads = vcs.fetch(self.root, mirror, ["develop", "main"])
        self.assertEqual(heads, {"main": sha, "develop": sha})
        self.assertEqual(self.git("tag", path=mirror), "v1")
        self.assertFalse((mirror / "FETCH_HEAD").exists())
        self.assertEqual(self.git("remote", path=mirror), "")
        self.assertEqual(self.git("show-ref"), before)
        self.git("branch", "-D", "develop", path=remote)
        with self.assertRaises(RuntimeError):
            vcs.fetch(self.root, mirror, ["develop", "main"])
        self.assertEqual(self.git("rev-parse", "develop", path=mirror), sha)
        with self.assertRaises(ValueError):
            vcs.fetch(self.root, remote, ["main"])
        for url in ["https://user:pass@example.invalid/x/y", "ssh://git:pass@example.invalid/x/y"]:
            with patch.object(vcs, "git", return_value=url):
                with self.assertRaises(ValueError):
                    vcs.fetch(self.root, mirror, ["main"])

    def test_github_matches_sha_and_branch(self):
        good = dict(name="CI", id=1, event="push", head_branch="develop", head_sha="abc", conclusion="failure")
        runs = [good, dict(good, id=2, head_branch="other", conclusion="success"),
                dict(good, id=3, head_sha="old", conclusion="success")]
        with patch.object(vcs, "_origin", return_value="https://github.com/test/example.git"), \
                patch.object(vcs, "_api", side_effect=[None, {"workflow_runs": runs}, None]):
            result = vcs.github(self.root, {"develop": "abc"})
        self.assertEqual(result, dict(prs=None, ci={"develop": "failure"}, releases=None))
        with patch.object(vcs, "_origin", return_value="git@github.com:test/example.git"), \
                patch.object(vcs, "_api", side_effect=[[{}], ["error"], [None]]):
            result = vcs.github(self.root, {"develop": "abc"})
        self.assertEqual(result, dict(prs=None, ci={"develop": "unknown"}, releases=None))


if __name__ == "__main__":
    unittest.main()
