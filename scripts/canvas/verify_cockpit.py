"""Optional offline regression for both Starter templates. Requires Python Playwright and Edge on Windows."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import expect, sync_playwright

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import bootstrap

PYTHON = [sys.executable, "-I", "-B", "-X", "utf8"]
PANEL = PYTHON + ["scripts/canvas_panel.py"]
CONFIG = ".ai/project-config.json"
SNAPSHOT = "docs/diagram/研发全景.html"
BRANCH = "feat/Wave1-count"
TITLES = {"main": "库位登记", "develop": "库位归档", "local": "库位追踪"}


def initialize(folder, template, name, *options):
    root = folder / name
    subprocess.run([*PYTHON, SCRIPTS / "bootstrap.py", "--template", template, "--target", root,
                    "--name", name, "--mode", "full", "--platform", "desktop", "backend", *options],
                   cwd=folder, env=bootstrap.ENV, check=True, timeout=120)
    config = json.loads((root / CONFIG).read_text("utf8"))
    assert config["mode"] == "FULL" and "W0_BOOTSTRAP_VALIDATION" in (root / "WORK_STATE.md").read_text("utf8")
    assert not any(config["canvas"][key] for key in ("fetchRemote", "githubMetadata", "lanSharing"))
    assert not bootstrap.git(root, "remote") and not bootstrap.git(root, "for-each-ref")
    assert not (root / "scripts/canvas/verify_cockpit.py").exists()
    return root, config


def ui_route(root, feature):
    routes = root / "planning/UI_ROUTES.csv"
    temp = routes.with_suffix(".tmp")
    temp.write_text("id,platform,flow,feature,task,stage,entry,code,evidence\n"
                    f"D-01,desktop,b2b-desktop-ui-flow,{feature},S-03,D06,"
                    "design-system/desktop/count.svg,frontend/count.ts,\n", encoding="utf8")
    temp.replace(routes)


def seed(root):
    catalog = root / "planning/ISSUE_CATALOG.csv"
    header = catalog.read_text("utf-8-sig").strip()
    tasks = ["S-02,扫码录入,前端,Wave 1,P0,DONE,S-01,,,",
             "S-03,盘点复核,前端,Wave 1,P1,IN_PROGRESS,S-02,,,"]
    for i, (key, title) in enumerate(TITLES.items()):
        branch = BRANCH if key == "local" else key
        if i:
            bootstrap.git(root, "switch", "-q", "-c", branch)
        first = f"S-01,{title},后端,Wave 1,P0,DONE,,,,"
        catalog.write_text("\n".join([header, first, *tasks[:i]]) + "\n", encoding="utf8")
        if branch == BRANCH:
            (root / "design-system/desktop/count.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
            (root / "frontend").mkdir()
            (root / "frontend/count.ts").write_text("export const count = 1\n")
            ui_route(root, "初版盘点原型")
        bootstrap.git(root, "-c", "core.autocrlf=false", "add", ".")
        bootstrap.git(root, "-c", "user.name=Demo", "-c", "user.email=demo@example.invalid",
                      "-c", "core.hooksPath=.git/no-hooks", "commit", "-qm", f"盘点示例 {i + 1}")


@contextmanager
def watch(root):
    home = root / ".git/starter-canvas"
    proc = subprocess.Popen([*PANEL, "watch", "--no-open"], cwd=root, env=bootstrap.ENV)
    try:
        deadline = time.monotonic() + 60
        while proc.poll() is None and time.monotonic() < deadline:
            status = json.loads((home / "status.json").read_text("utf8"))
            if status["watching"] and status["pid"] == proc.pid:
                assert re.fullmatch(r"http://127\.0\.0\.1:\d+/", status["url"]), status
                assert not status["error"] and status["tasks"] == 3, status
                yield status
                return
            time.sleep(.2)
        raise RuntimeError("本机全景监听未就绪")
    finally:
        if proc.poll() is None:
            (home / "stop").touch()
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
                raise
        assert proc.returncode == 0, proc.returncode


def classic(page, root):
    page.goto((root / SNAPSHOT).as_uri())
    expect(page.locator("nav button")).to_have_count(11)
    expect(page.locator("#sources [data-view=local]")).to_be_visible()


def cockpit(page, url):
    page.goto(url + "#home")
    expect(page.locator("h1")).to_contain_text("研发驾驶舱")
    page.goto(url + "#board")
    expect(page.locator("#view h2").first).to_contain_text("Wave 看板")
    for key in ("local", "develop", "main"):
        expect(page.locator(f"button[data-source={key}]")).to_be_visible()


def live(page, root, status):
    url = status["url"]
    cockpit(page, url)
    # S-01 has a unique title on each branch, so a stale view cannot satisfy this check.
    for key, title in TITLES.items():
        page.locator(f"button[data-source={key}]").click()
        page.locator(".find").click()
        page.locator("#query").fill(title)
        hit = page.locator("#results button[data-task]", has_text=title).first
        hit.click()
        expect(page.locator("#close")).to_be_visible()
        page.locator("#close").click()
    page.locator("button[data-source=local]").click()
    for path in ("studio", "progress", "flow", "deps", "map", "links", "ci", "files",
                 "spec", "timeline", "studio/sync", "studio/health", "studio/diff", "studio/features",
                 "studio/quality", "studio/versions", "studio/impact", "studio/report", "studio/decisions"):
        page.goto(url + "#" + path)
        expect(page.locator("main")).to_have_attribute("data-page", path.split("/")[-1])
        expect(page.locator("#view h2").first).to_be_visible()
        assert page.evaluate("document.body.scrollWidth <= innerWidth"), path

    for route, text in (("branches", BRANCH), ("audit", "W0"), ("design", "初版盘点原型")):
        page.goto(url + "#studio/" + route)
        expect(page.locator("body")).to_contain_text(text, use_inner_text=True)

    page.locator("article img").first.evaluate("img => img.decode()")
    page.locator("#textFilter").fill("盘点")
    page.locator("#groupFilter").select_option("desktop")
    page.locator("nav a").first.focus()
    # No navigation or explicit refresh after this point. Both watcher and client must update.
    ui_route(root, "更新后盘点原型")
    page.wait_for_function("""async prev => {
        const state = await (await fetch('/revision.json', {cache: 'no-store'})).json()
        return state.watching && !state.error && state.rev && state.rev !== prev
    }""", arg=status["rev"], polling=500, timeout=45000)
    expect(page.locator("body")).to_contain_text("更新后盘点原型", use_inner_text=True, timeout=30000)
    expect(page.locator("body")).not_to_contain_text("初版盘点原型", use_inner_text=True)
    expect(page.locator("#textFilter")).to_have_value("盘点")
    expect(page.locator("#groupFilter")).to_have_value("desktop")
    page.locator("button[data-source=develop]").click()
    expect(page.locator("a[href^='/file/']")).to_have_count(0)


def verify(context, folder):
    # Exercise the checked-out files even when the current worktree is ahead of its Git snapshot.
    template = folder / "archive"
    for name in bootstrap.BASE | bootstrap.SUPPORT | bootstrap.CANVAS | bootstrap.COCKPIT:
        (template / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SCRIPTS.parent / name, template / name)
    original, default = initialize(folder, template, "经典示例")
    assert default["canvas"]["template"] == "classic"
    assert not any((original / name).exists() for name in bootstrap.COCKPIT)
    root, config = initialize(folder, template, "盘点示例", "--canvas-template", "cockpit")
    assert config["canvas"]["template"] == "cockpit"
    assert json.loads((root / ".git/starter-canvas/status.json").read_text("utf8"))["tasks"] == 0

    errors, origins = [], [(original / SNAPSHOT).as_uri(), (root / SNAPSHOT).as_uri()]

    def offline(route):
        if any(route.request.url.startswith(origin) for origin in origins):
            route.continue_()
        else:
            errors.append("Unexpected request " + route.request.url)
            route.abort()

    context.route("**/*", offline)
    page = context.new_page()
    page.set_default_timeout(10000)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    classic(page, original)
    cockpit(page, (root / SNAPSHOT).as_uri())
    for key in ("develop", "main"):
        expect(page.locator(f"button[data-source={key}]")).to_be_disabled()
    seed(root)
    with watch(root) as status:
        origins.append(status["url"])
        try:
            live(page, root, status)
        finally:
            page.goto("about:blank")

    for choice in ("classic", "cockpit"):
        # A hash-only navigation reuses the previous file even after build replaces it.
        page.goto("about:blank")
        config["canvas"]["template"] = choice
        (root / CONFIG).write_text(json.dumps(config, ensure_ascii=False), encoding="utf8")
        subprocess.run([*PANEL, "build"], cwd=root, env=bootstrap.ENV, check=True, timeout=90)
        if choice == "classic":
            classic(page, root)
        else:
            cockpit(page, (root / SNAPSHOT).as_uri())
    assert not errors, errors


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="starter cockpit ") as tmp, sync_playwright() as pl:
        browser = pl.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True,
                                     args=["--disable-background-networking", "--no-proxy-server"])
        try:
            verify(browser.new_context(viewport={"width": 1440, "height": 960}, service_workers="block"), Path(tmp))
        finally:
            browser.close()
    print("PASS · classic, W0, local/develop/main, search, design, live refresh and rollback")
