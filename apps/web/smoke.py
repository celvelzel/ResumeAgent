"""Browser smoke check for the built single-file page.

Runs the synthetic `?demo` prototype in Chromium at five viewports and walks the
main journey: home, editor, review, preview, library, job, draft, search. Each
step asserts what the page is supposed to show and that nothing overflows
horizontally. Screenshots are written next to the build for a human to look at.

This is optional: it needs Playwright and a Chromium download, neither of which
the product requires. See requirements-dev.txt.

    npm run build:web
    python apps/web/smoke.py
"""

from __future__ import annotations

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
WIDTHS = (1440, 390, 768, 320, 650)


def run(page, width: int, out: Path) -> None:
    page.set_default_timeout(2500)

    def click(label: str) -> None:
        page.get_by_role("button", name=label, exact=True).first.click()

    def check(name: str) -> None:
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (name, width)
        if width in (390, 1440):
            page.screenshot(path=out / f"{name}{width}.png", full_page=True)

    check("home")
    click("继续编辑")
    page.locator(".sentence").nth(1).click()
    check("editor")
    click("采用建议")
    assert "V3" in page.locator(".switch").inner_text()
    if width <= 1000:
        click("正文")
    page.locator("[aria-label=上移经历]").nth(1).click()
    assert "12" in page.locator(".sentence").first.inner_text()
    click("查看审查")
    check("review")
    click("待审预览")
    check("preview")
    if width <= 1000:
        click("打开导航")
    click("工作台")
    click("新建任务")
    page.fill("[name=role]", "工程师")
    page.fill("[name=org]", "测试团队")
    click("创建任务")
    check("library")
    click("选择岗位经历")
    check("job")
    page.locator("input[type=checkbox]").first.uncheck()
    click("编辑草稿")
    assert page.locator(".sentence").count() == 2
    page.keyboard.press("Control+k")
    page.fill("dialog input", "星河")
    page.locator("dialog .item").click()
    assert "V4" in page.locator(".switch").inner_text()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=HERE / "dist")
    parser.add_argument("--output", type=Path, default=HERE / "dist" / "smoke")
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()

    index = (args.dist / "index.html").resolve()
    if not index.is_file():
        raise SystemExit(f"{index} is missing; run `npm run build:web` first")
    args.output.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed)
        try:
            for width in WIDTHS:
                page = browser.new_page(viewport={"width": width, "height": 960 if width > 900 else 844})
                page.on("pageerror", lambda error: print(f"page error: {error}"))
                page.goto(index.as_uri() + "?demo")
                run(page, width, args.output)
                page.close()
                print(f"{width} OK")
        finally:
            browser.close()
    print(f"screenshots: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
