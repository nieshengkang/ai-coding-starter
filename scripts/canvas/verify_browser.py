"""Optional offline UI check. Requires Python Playwright with Edge on Windows or Chromium elsewhere."""
import json
import os
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright


def fixture():
    day = dict(date="2026-03-02", commits=2, files=3, added=16, deleted=1, done=0)
    task = dict(id="S-16", title="订单核对", owner="前端", status="IN_PROGRESS", wave="Wave 1",
                deps="", source="docs/需求.md", evidence="", feature="订单",
                card="planning/issues/S-16.md")
    path = "design-system/desktop/订单 预览.html"
    ui = dict(id="D-01", platform="desktop", flow="b2b-desktop-ui-flow", task=task["id"],
              stage="草稿", feature=task["feature"], entry=path, code="", evidence="")
    local = dict(branch="feat/wave1-orders", head="123456789", origin="工作区",
                 phase="W2", status="进行中", next="核对状态", ci=None,
                 days=[day, dict(day, date="2026-03-03", commits=6, done=1)],
                 recent=[dict(date=day["date"], head="123456789", title="<img src=x>")],
                 tags=[], tasks=[task, dict(task, id="S-17", title="查询", status="DONE", card="")],
                 candidates=[], issues=[], decisions=[], blocks=[], files=[path, task["source"]],
                 links=[[task["source"], path]], evidence=[], ui=[ui])
    return dict(name="订单工作台", mode="FULL", rev="a", time="2026-03-03 18:00", base="develop",
                release="main", prs=None, releases=None,
                branches=[dict(branch=local["branch"], head=local["head"], checked=True, current=True,
                               dirty=4, ahead=1, merged=False)],
                views={"local": local, "develop": dict(local, branch="develop", origin="本地分支",
                                                       tasks=[dict(task, status="BLOCKED")]), "main": None})


def render(data):
    template = Path(__file__).with_name("dashboard.html").read_text("utf-8")
    assert template.count("@@DATA@@") == 1
    return template.replace("@@DATA@@", json.dumps(data, ensure_ascii=False).replace("<", r"\u003c"))


def verify(page, folder):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(5000)
    path = folder / "dashboard.html"
    data = fixture()
    path.write_text(render(data), "utf-8")
    page.goto(path.as_uri())
    assert page.locator("img").count() == 0
    assert "1 / 2" in page.locator(".metrics").inner_text()
    nav = page.locator("nav button")
    assert nav.count() == 11
    for width in (1440, 360):
        page.set_viewport_size({"width": width, "height": 900})
        for i in range(11):
            nav.nth(i).click()
            assert page.locator("#page").inner_text().strip()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (i, width)
    assert page.locator("#result a").count() == 1
    assert "%20" in page.locator("#result a").get_attribute("href")
    page.locator('[data-view="develop"]').click()
    assert page.locator("#result a").count() == 0
    page.locator('[data-view="main"]').click()
    assert "快照" in page.locator("#page").inner_text()
    page.locator('[data-view="local"]').click()
    nav.nth(3).click()
    page.locator("input[type=search]").fill("S-16")
    assert page.locator("[data-task]").count() == 1
    page.locator("[data-task]").click()
    assert "S-16" in page.locator("dialog").inner_text()
    page.keyboard.press("Escape")
    page.reload()
    assert page.locator("input[type=search]").input_value() == "S-16"
    nav.nth(7).click()
    page.locator("[data-impact]").first.click()
    assert "需求.md" in page.locator("dialog").inner_text()
    page.keyboard.press("Escape")
    nav.nth(8).click()
    page.locator('[data-filter="week"]').select_option("week")
    with page.expect_download() as result:
        page.locator("[data-download]").click()
    report = Path(result.value.path()).read_text("utf-8")
    assert "2026-03-02 至 2026-03-03" in report
    assert not errors, errors

    initial = fixture()
    initial["mode"] = "LITE"
    initial["views"]["develop"] = None
    local = initial["views"]["local"]
    local.update(head="", phase="W0", tasks=[], recent=[], ui=[], files=[], links=[])
    initial["branches"][0].update(head="", ahead=None, merged=None, dirty=0)
    initial_path = folder / "empty.html"
    initial_path.write_text(render(initial), "utf-8")
    page.goto(initial_path.as_uri())
    assert "首次提交" in page.locator("#page").inner_text()
    for i in range(11):
        nav.nth(i).click()
        assert page.locator("#page").inner_text().strip()
    assert not errors, errors

    # Intercept the test origin. No real service or remote connection is required.
    def mock(route):
        if route.request.url.endswith("/revision.json"):
            route.fulfill(json={"rev": data["rev"]})
        else:
            route.fulfill(content_type="text/html; charset=utf-8", body=render(data))

    page.route("http://canvas.invalid/**", mock)
    page.goto("http://canvas.invalid/")
    nav.nth(3).click()
    page.locator("input[type=search]").fill("S-16")
    data["rev"] = "b"
    data["time"] = "2026-03-03 18:05"
    page.wait_for_function("!checking")
    page.evaluate("check()")
    assert "18:00" in page.locator("#time").inner_text()
    page.locator("#heading").focus()
    page.locator("#time", has_text="18:05").wait_for(timeout=10000)
    assert page.locator("input[type=search]").input_value() == "S-16"
    assert not errors, errors


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pl:
        browser = pl.chromium.launch(channel="msedge" if os.name == "nt" else None)
        try:
            verify(browser.new_page(), Path(tmp))
        finally:
            browser.close()
    print("PASS · 11 views, narrow layout, links, filters, report and deferred refresh")
