"""
Capture evidence screenshots of the running app with a headless browser (run on the app server).

    pip install playwright && python -m playwright install chromium
    python deploy/capture_screenshots.py --url http://localhost:8501 --out docs/screenshots

Saves full-width PNGs of the market dashboard, the housing page and two chatbot questions
(one per answer, with the cited sources expanded) plus a text file with each chatbot answer.
"""
import argparse
import asyncio
import re
from pathlib import Path

from playwright.async_api import async_playwright

QUESTIONS = [
    # (file stem, borough, room type, question)
    ("chatbot_noise_brooklyn", "Brooklyn", None, "What are frequent complaints about noise?"),
    ("chatbot_subway_queens_private_room", "Queens", "Private room", "Is it easy to get to Manhattan by subway?"),
]


async def settle(page, seconds: float = 2.0) -> None:
    """Wait until Streamlit stops running (no 'Running...' status), then a little longer."""
    for _ in range(120):
        if await page.locator('[data-testid="stStatusWidget"]').count() == 0:
            break
        await page.wait_for_timeout(500)
    await page.wait_for_timeout(int(seconds * 1000))


async def pick(page, label: str, value: str) -> None:
    await page.locator(f'[data-testid="stSelectbox"]:has-text("{label}")').first.click()
    await page.get_by_role("option", name=value, exact=True).click()
    await settle(page, 1.5)


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8501")
    ap.add_argument("--out", default="docs/screenshots")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    base = args.url.rstrip("/")

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for path, name, height in [("", "dashboard", 2700), ("housing", "housing_map", 2000)]:
            page = await browser.new_page(viewport={"width": 1440, "height": height})
            await page.goto(f"{base}/{path}")
            await settle(page, 6)
            if name == "housing_map":  # Plotly draws the map after Streamlit finishes
                await page.wait_for_selector(".js-plotly-plot .geolayer", timeout=60000)
                await page.wait_for_timeout(3000)
            await page.screenshot(path=str(out / f"{name}.png"))
            print("saved", name)
            if name == "housing_map":
                await page.get_by_role("tab", name="City comparison").click()
                await settle(page, 4)
                await page.wait_for_timeout(3000)
                await page.screenshot(path=str(out / "housing_city_comparison.png"))
                print("saved housing_city_comparison")
            await page.close()

        log = []
        for stem, borough, room, question in QUESTIONS:
            page = await browser.new_page(viewport={"width": 1440, "height": 3200})
            await page.goto(f"{base}/reviews")
            await settle(page, 5)
            await pick(page, "Borough", borough)
            if room:
                await pick(page, "Room type", room)
            await page.get_by_placeholder(re.compile("Ask about")).fill(question)
            await page.keyboard.press("Enter")
            await page.wait_for_timeout(1500)
            await settle(page, 3)
            details = page.locator('[data-testid="stExpander"] details').last
            if await details.count() and await details.get_attribute("open") is None:
                await details.locator("summary").click()  # show the cited reviews
                await page.wait_for_timeout(800)
            await page.screenshot(path=str(out / f"{stem}.png"))
            answer = await page.locator('[data-testid="stChatMessage"]').last.inner_text()
            answer = re.sub(r"^(smart_toy|keyboard_arrow_\w+)\s*$", "", answer, flags=re.M).strip()
            mode = await page.locator('[data-testid="stCaptionContainer"]').filter(
                has_text="Answer mode").first.inner_text()
            log.append(f"## {question}\nFilters: borough={borough}, room type={room or 'All'}\n{mode}\n\n{answer}\n")
            print("saved", stem)
            await page.close()
        (out / "chatbot_answers.txt").write_text("\n\n".join(log))
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
