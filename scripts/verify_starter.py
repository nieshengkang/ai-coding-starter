"""Exercise a committed Starter with PowerShell, temporary Git and a real loopback browser."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def verify(tmp, captures):
    project = tmp / "库存协作 demo"
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
               GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid",
               GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid",
               STARTER_FIXTURE=str(project))
    script = """$ErrorActionPreference='Stop'
    ./scripts/New-AIProject.ps1 -Name '仓储盘点 · 验证样例' -Target $env:STARTER_FIXTURE -Mode Full -Platform mobile,admin-web,backend -Goal '门店盘点由主管复核' -Backend 'Python' -BrandIP
    """
    subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command", script],
                   cwd=ROOT, env=env, timeout=120, check=True)

    def git(*args, root=project):
        return subprocess.check_output(["git", "--no-optional-locks", *args], cwd=root, env=env,
                                       timeout=30).decode("utf8").strip()

    cfg = json.loads((project / ".ai/project-config.json").read_text("utf8"))
    assert cfg["templateRevision"] == git("rev-parse", "HEAD", root=ROOT)
    assert set(cfg["design"]) == {"mobile", "admin-web"} and cfg["mode"] == "FULL"
    assert "04" in cfg["design"]["mobile"]["steps"] and "07" not in cfg["design"]["mobile"]["steps"]
    assert cfg["architecture"]["backend"] == "Python"
    assert not git("remote") and not git("ls-files") and not git("for-each-ref")
    assert "门店盘点由主管复核" in (project / "docs/01-prd/01-PRD-DRAFT.md").read_text("utf8")
    assert "W0_BOOTSTRAP_VALIDATION" in (project / "WORK_STATE.md").read_text("utf8")
    assert "docs/diagram" not in git("status", "--porcelain", "-uall")
    page = (project / "docs/diagram/研发全景.html").read_text("utf8")
    assert "AGENTS.md 有 " in page and "占位符待核对" in page
    # All synthetic work and commits below are confined to this temporary repository.
    git("add", "-A")
    git("commit", "-qm", "建立验证样例")
    git("switch", "-qc", "develop")
    catalog = project / "planning/ISSUE_CATALOG.csv"
    with catalog.open("a", encoding="utf8") as stream:
        stream.write("\nM-01,移动盘点,design,1,P1,REVIEW,,docs/01-prd/01-PRD-DRAFT.md,,\n")
    git("commit", "-qam", "登记移动盘点样例")
    git("switch", "-qc", "feat/Wave1-count")
    entry = "design-system/mobile/count.html"
    (project / entry).write_text("<!doctype html><meta charset=utf-8><h1>盘点原型 · 模拟</h1>", "utf8")
    (project / "planning/UI_ROUTES.csv").write_text(
        "id,platform,flow,feature,task,stage,entry,code,evidence\n"
        f"UI-01,mobile,app-ui-flow,门店盘点,M-01,评审中,{entry},,\n"
        "UI-02,admin-web,b2b-desktop-ui-flow,主管复核,,待规划,,,\n", "utf8")
    cmd = [sys.executable, "-I", "-B", "-X", "utf8", "scripts/canvas_panel.py"]
    with subprocess.Popen(cmd + ["watch", "--no-open"], cwd=project, env=env,
                          stdout=subprocess.PIPE, text=True, encoding="utf8") as proc:
        try:
            status = project / ".git/starter-canvas/status.json"
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError("本机监听启动失败")
                info = json.loads(status.read_text("utf8"))
                if info.get("watching") and info.get("url"):
                    break
                time.sleep(.2)
            else:
                raise TimeoutError("本机监听启动超时")
            url = info["url"]
            assert url.startswith("http://127.0.0.1:")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="msedge" if os.name == "nt" else None, args=["--no-proxy-server"])
                page = browser.new_page(viewport={"width": 1440, "height": 950})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(url)
                page.wait_for_selector("nav button")
                page.locator("#live", has_text="已连接").wait_for()
                assert page.locator("nav button").count() == 11
                nav = page.locator("nav button")
                nav.nth(10).click()
                assert "主管复核" in page.locator("#page").inner_text()
                if captures:
                    page.screenshot(path=str(captures / "ui.png"), full_page=True)
                with page.expect_popup() as opened:
                    page.get_by_role("link", name=entry).click()
                preview = opened.value
                assert "盘点原型" in preview.locator("h1").inner_text()
                preview.close()
                nav.nth(2).click()
                git("branch", "feat/Wave2-review", "develop")
                page.locator("#page", has_text="feat/Wave2-review").wait_for(timeout=45000)
                assert "未检出" in page.locator("#page").inner_text()
                if captures:
                    page.screenshot(path=str(captures / "branches.png"), full_page=True)
                assert not errors, errors
                browser.close()
        finally:
            if proc.poll() is None:
                subprocess.run(cmd + ["stop"], cwd=project, env=env, timeout=30, check=True)
                proc.wait(timeout=45)
    assert proc.returncode == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--captures", type=Path)
    args = parser.parse_args()
    if args.captures:
        args.captures.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="starter smoke ") as tmp:
        verify(Path(tmp), args.captures)
    print("PASS · committed template, W0, dual UI routes, local preview and live branch discovery")
