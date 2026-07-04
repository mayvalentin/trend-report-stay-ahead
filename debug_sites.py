"""Debug: check what pages actually look like."""
import asyncio
from playwright.async_api import async_playwright

async def debug():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--disable-gpu", "--no-sandbox"])
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})

        urls = [
            ("UNESCO", "https://www.unesco.org/en/reports"),
            ("DNI", "https://www.dni.gov/index.php/gt2040-home/gt2040-media-and-downloads"),
            ("MIT Sloan", "https://mitsloanreview.com.br/estudos-e-pesquisas/"),
            ("ABES", "https://abes.org.br/dados-do-setor/"),
        ]

        for name, url in urls:
            print(f"\n{'='*60}")
            print(f"DEBUG: {name} — {url}")
            try:
                page = await context.new_page()
                await page.goto(url, wait_until="networkidle", timeout=30000)
                title = await page.title()
                print(f"  Title: {title}")
                print(f"  Status: {page.url}")

                # Get main structure
                body_text = await page.locator("body").text_content()
                print(f"  Body chars: {len(body_text or '')}")
                print(f"  Sample: {(body_text or '')[:200]}")

                # Find links
                links = await page.locator("a[href]").all()
                pdf_links = []
                for l in links[:50]:
                    href = await l.get_attribute("href") or ""
                    if href.endswith(".pdf"):
                        text = await l.text_content() or ""
                        pdf_links.append(f"    PDF: {href[:100]} — {text.strip()[:60]}")

                if pdf_links:
                    print(f"  PDF links found: {len(pdf_links)}")
                    for pl in pdf_links[:5]:
                        print(pl)
                else:
                    print(f"  Total links: {len(links)}")
                    print("  No PDF links found in first 50 links")

                await page.close()
            except Exception as e:
                print(f"  ERROR: {e}")

        await context.close()

asyncio.run(debug())