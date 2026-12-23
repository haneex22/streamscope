from pathlib import Path

from playwright.sync_api import sync_playwright

out = Path("screens")
out.mkdir(exist_ok=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 1400, "height": 980})
    errors = []
    page.on("pageerror", lambda e: errors.append(e))
    page.set_default_timeout(7000)
    page.goto("http://127.0.0.1:8038/", wait_until="domcontentloaded")
    page.wait_for_selector("#list button")
    page.screenshot(path=out / "dashboard.png", full_page=True)
    page.click('[data-s="300"]')
    page.wait_for_selector("#status.on")
    page.click('#list button:has-text("payment")')
    page.wait_for_function("document.querySelectorAll('#list button').length===1")
    page.click("#pause")
    frozen = page.inner_text("#clock")
    page.wait_for_timeout(1200)
    assert frozen == page.inner_text("#clock")
    page.screenshot(path=out / "detail.png", full_page=True)
    with page.expect_download() as save:
        page.click("#csv")
    assert "payment" in save.value.path().read_text()
    page.click("#pause")
    page.select_option("#source", "api")
    page.click('[data-s="900"]')
    page.wait_for_selector("#status.on")
    page.screenshot(path=out / "external.png", full_page=True)
    page.select_option("#source", "demo")
    page.wait_for_selector("#status.on")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth<=390")
    page.screenshot(path=out / "mobile.png", full_page=True)
    assert not errors, errors
    browser.close()
    print("UI OK")
