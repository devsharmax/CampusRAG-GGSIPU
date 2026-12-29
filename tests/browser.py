"""Run from the project root after starting the local FastAPI app."""

from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=shutil.which("chromium"))
    for width, height, mode in [(1366, 830, "server"), (390, 844, "offline")]:
        page = browser.new_page(viewport={"width": width, "height": height})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        if mode == "server":
            page.goto("http://127.0.0.1:8317/")
        else:
            page.context.set_offline(True)
            page.set_content(Path("UniQuery-RAG.html").read_text(encoding="utf-8"))
        page.set_default_timeout(3500)
        expect(page.locator("h1")).to_contain_text("GGSIPU")
        expect(page.locator("footer")).to_contain_text("30 notices")
        page.evaluate("document.fonts.ready")
        page.screenshot(path=f"docs/{mode}.png")
        page.get_by_text("When are the revised USAR B.Tech exams?").click()
        expect(page.locator("article")).to_have_count(1)
        expect(page.locator("article")).to_contain_text("6 January 2027")
        assert page.locator("a.ref").last.get_attribute("href").endswith("pdf#page=2")
        page.get_by_label("Save notice", exact=True).click()
        page.get_by_text("Source details", exact=True).click()
        expect(page.locator("dialog")).to_contain_text("Issued 8 Dec 2026")
        page.get_by_label("Close", exact=True).click()
        page.get_by_label("Question", exact=True).fill(
            "What is the MBA counselling date?"
        )
        page.get_by_label("Question", exact=True).press("Enter")
        expect(page.get_by_text("No verified match")).to_be_visible()
        if width < 780:
            page.get_by_label("Toggle sidebar").click()
        page.get_by_text("Saved notices").first.click()
        expect(page.locator("article")).to_have_count(1)
        page.get_by_label("Remove bookmark").click()
        expect(page.locator("article")).to_have_count(0)
        page.get_by_text("See all notices").click()
        page.get_by_label("Search notices").fill("AP-223")
        expect(page.locator("article")).to_have_count(1)
        page.get_by_label("Change theme").click()
        expect(page.locator(".dark")).to_be_visible()
        page.get_by_label("Search notices").fill("")
        expect(page.locator("article")).to_have_count(30)
        page.get_by_label("Search notices").fill("PES 901")
        expect(page.locator("article")).to_have_count(1)
        if width < 780:
            page.get_by_label("Toggle sidebar").click()
        page.get_by_text("Ask UniQuery-RAG", exact=True).first.click()
        page.get_by_label("Question", exact=True).fill("When is PES 901?")
        page.get_by_label("Question", exact=True).press("Enter")
        expect(page.locator("article").last).to_contain_text("24 December 2026")
        page.get_by_label("Question", exact=True).fill("Show the last 30 notices")
        page.get_by_label("Question", exact=True).press("Enter")
        expect(page.locator(".talks>div").last.locator("article")).to_have_count(30)
        assert not errors, errors
        print(mode, "passed")
        page.close()
    browser.close()
