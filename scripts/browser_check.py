"""Clicks through the running app as each role and fails on any browser, page or server error.

Start the app first, then, in another terminal:

    pip install playwright && playwright install chromium
    python scripts/browser_check.py http://localhost:8000
"""

import os
import re
import sys
import time

from playwright.sync_api import Error, sync_playwright

PAGES = (
    "/ /blazewatch /map /predictions /models /engine /containment /strategies /lab /research /history /copilot "
    "/datasets /admin /team /settings"
).split()
SKIP = re.compile(r"sign out|delete|remove", re.I)
BROKEN = re.compile(r"\bundefined\b|\bNaN\b|\[object|something went wrong", re.I)
CONTROLS = "main button, main summary, main select"


def sign_in(page, base: str, role: str) -> None:
    page.goto(f"{base}/login")
    page.fill("input[type=email]", f"{role}-{time.time_ns()}@example.com")
    page.fill("input[type=password]", "anything")
    page.get_by_text(role, exact=True).click()
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.wait_for_url("**/welcome*")
    page.get_by_role("button", name="Skip").click()
    page.get_by_role("heading", name="Hello").wait_for()


def use(page, control) -> bool:
    label = (control.get_attribute("aria-label") or control.inner_text())[:60]
    if not control.is_visible() or not control.is_enabled() or SKIP.search(label):
        return False
    if control.evaluate("e => e.tagName") == "SELECT":
        for option in control.locator("option:not([disabled])").all()[:5]:
            control.select_option(option.get_attribute("value"), timeout=2000)
    else:
        control.click(timeout=2000)
    return True


def check(page, base: str, path: str, problems: list) -> int:
    page.goto(base + path)
    page.wait_for_timeout(1500)
    used = 0
    for i in range(min(page.locator(CONTROLS).count(), 40)):
        if page.url.split("?")[0] != base + path:
            page.goto(base + path)
            page.wait_for_timeout(900)
        if page.locator(CONTROLS).count() <= i:
            break
        try:
            used += use(page, page.locator(CONTROLS).nth(i))
        except Error:  # the page redrew and this control is gone; real faults are caught by the listeners
            continue
        page.wait_for_timeout(350)
        if page.locator("dialog[open]").count():
            page.keyboard.press("Escape")
        if page.get_by_text(BROKEN).count():
            problems.append((path, "broken text", page.get_by_text(BROKEN).first.inner_text()[:100]))
    return used


def main() -> None:
    base = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
    problems: list = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH"), args=["--no-sandbox"])
        for role in ("Administrator", "Researcher", "Student"):
            page = browser.new_context(viewport={"width": 1440, "height": 900}).new_page()
            sign_in(page, base, role)  # listeners start after this, because a signed-out visit answers 401 by design
            page.on("pageerror", lambda e: problems.append((page.url, "page error", str(e)[:200])))
            page.on(
                "response",
                lambda r: r.status >= 400 and "/api/" in r.url and problems.append((page.url, r.status, r.url)),
            )
            used = sum(check(page, base, path, problems) for path in PAGES)
            print(f"{role}: {len(PAGES)} pages, {used} controls used", flush=True)
        browser.close()
    for problem in dict.fromkeys(problems):
        print("PROBLEM", *problem)
    raise SystemExit(bool(problems))


if __name__ == "__main__":
    main()
