"""Exercise the actual HTTP service in Chrome and capture the illustrated scenarios."""

import csv
import json
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

out = Path("screens")
out.mkdir(exist_ok=True)
base = "http://127.0.0.1:8038"
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 1400, "height": 980})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(7000)
    page.goto(base, wait_until="domcontentloaded")
    expect(page.locator("#list button")).to_have_count(4)
    expect(page.locator(".cards article")).to_have_count(4)
    tick = page.inner_text("#clock")
    expect(page.locator("#clock")).not_to_have_text(tick)
    page.wait_for_selector("#alerts div")
    assert page.locator("canvas").count() == 2
    page.screenshot(path=out / "dashboard.png", full_page=True)
    page.click('[data-s="300"]')
    page.wait_for_selector("#status.on")
    page.click('#list button:has-text("payment")')
    expect(page.locator("#list button")).to_have_text(["payment"])
    page.click("#pause")
    expect(page.locator("#status")).to_have_text("Пауза")
    frozen = page.inner_text("#clock")
    page.wait_for_timeout(1200)
    assert frozen == page.inner_text("#clock")
    page.screenshot(path=out / "detail.png", full_page=True)
    with page.expect_download() as save:
        page.click("#csv")
    rows = list(csv.DictReader(save.value.path().read_text().splitlines()))
    assert 0 < len(rows) <= 300 and {r["service"] for r in rows} == {"payment"}
    shown = page.locator(".cards b").first.inner_text()
    assert sum(int(r["events"]) for r in rows) == int(
        "".join(c for c in shown if c.isdigit())
    )
    page.click("#pause")
    page.wait_for_selector("#status.on")
    page.select_option("#source", "api")
    page.click('[data-s="900"]')
    page.wait_for_selector("#status.on")
    page.click("#packet summary")
    name = "orders_" + uuid4().hex[:5]
    events = [
        {"service": name, "ms": 80, "error": False},
        {"service": name, "ms": 320, "error": True},
    ]
    page.fill("#payload", json.dumps(events, indent=None).replace("}, ", "},\n "))
    page.click("#submit")
    expect(page.locator("#feedback")).to_contain_text("HTTP 200")
    page.wait_for_selector(f'#list button:has-text("{name}")')
    page.select_option("#service", name)
    page.wait_for_selector("#status.on")
    expect(page.locator("#list button")).to_have_text([name])
    expect(page.locator("#list")).to_contain_text("200 мс")
    expect(page.locator("#list")).to_contain_text("50%")
    page.screenshot(path=out / "external.png", full_page=True)
    events[-1]["ms"] = -1
    page.fill("#payload", json.dumps(events).replace("}, ", "},\n "))
    page.click("#submit")
    expect(page.locator("#feedback")).to_contain_text("HTTP 422")
    expect(page.locator("#feedback")).to_contain_text("№2")
    response = page.request.get(base + "/api/snapshot?source=api&service=" + name)
    assert response.json()["summary"]["n"] == 2
    page.screenshot(path=out / "reject.png", full_page=True)
    page.select_option("#source", "demo")
    page.wait_for_selector("#status.on")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth<=390")
    page.screenshot(path=out / "mobile.png", full_page=True)
    assert not errors, errors
    browser.close()
    print("UI OK")
