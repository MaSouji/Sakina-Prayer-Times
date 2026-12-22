"""Extract rendered official prayer tables; never publish incomplete data."""
import asyncio
import gzip
import json
import re
from pathlib import Path
from datetime import datetime, timezone
from playwright.async_api import async_playwright

URL = "https://habous.gov.ma/"
TIME = re.compile(r"(?<!\d)(?:[01]?\d|2[0-3]):[0-5]\d(?!\d)")

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        select = page.locator("select").filter(has=page.locator("option"))
        await select.first.wait_for(timeout=30000)
        if await select.count() != 1:
            raise RuntimeError("City selector ambiguous; inspect official page")
        cities = await select.first.locator("option").evaluate_all(
            "(opts) => opts.filter(o => o.value && !o.disabled).map(o => ({id:o.value,name:o.textContent.trim()}))")
        if len(cities) < 100 or len({c["id"] for c in cities}) != len(cities):
            raise RuntimeError("Unexpected city inventory")
        for city in cities:
            await select.first.select_option(city["id"])
            await page.wait_for_timeout(2000)
            tables = await page.locator("table").all_inner_texts()
            candidates = [t for t in tables if len(TIME.findall(t)) >= 168]
            if len(candidates) != 1:
                raise RuntimeError(f"Cannot identify monthly table for {city['name']}")
            # Preserve source date labels and headers verbatim; no inferred dates.
            city["source_table"] = candidates[0]
        await browser.close()
    if len({c["source_table"] for c in cities}) < len(cities) // 2:
        raise RuntimeError("Repeated tables suggest stale city selection")
    payload = {"schema": 0, "source": URL, "retrieved_at": datetime.now(timezone.utc).isoformat(), "cities": cities}
    Path("out").mkdir(exist_ok=True)
    with gzip.open("out/habous-raw.json.gz", "wt", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

if __name__ == "__main__":
    asyncio.run(main())
