from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"
SCREENSHOTS = EVIDENCE / "screenshots"
SCREENSHOTS.mkdir(parents=True, exist_ok=True)


def run():
    console_errors = []
    failed_requests = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        eval_status = []
        page.on(
            "response",
            lambda response: eval_status.append(
                {"url": response.url, "status": response.status}
            )
            if "/api/eval/token" in response.url
            else None,
        )
        page.on(
            "console",
            lambda message: console_errors.append(message.text)
            if message.type == "error"
            else None,
        )
        page.on(
            "response",
            lambda response: failed_requests.append(
                {"url": response.url, "status": response.status}
            )
            if response.status >= 400
            else None,
        )

        page.goto("http://127.0.0.1:8501", wait_until="networkidle")
        page.get_by_text("Twiggy Genie", exact=True).wait_for()
        page.screenshot(path=str(SCREENSHOTS / "01-home-desktop.png"), full_page=True)

        sidebar_buttons = page.get_by_text("keyboard_double_arrow_right")
        if sidebar_buttons.count():
            sidebar_buttons.first.click()

        page.get_by_text("Eval token", exact=True).first.click()
        page.wait_for_timeout(1500)
        page.get_by_role("button", name="Connect").click()
        page.wait_for_timeout(3000)
        if page.get_by_text("Log out", exact=True).count() == 0:
            page.screenshot(path=str(SCREENSHOTS / "02-connect-debug.png"), full_page=True)
            raise RuntimeError(
                f"Eval-token connection did not expose Log out; eval_status={eval_status}; "
                f"body={page.locator('body').inner_text()[-1000:]}"
            )
        page.screenshot(path=str(SCREENSHOTS / "02-eval-token-connected.png"), full_page=True)

        chat = page.get_by_placeholder("Ask Genie for a meal...")
        chat.fill("find something spicy in Bengaluru")
        chat.press("Enter")
        page.get_by_text("I found", exact=False).wait_for(timeout=15000)
        page.screenshot(path=str(SCREENSHOTS / "03-chat-result.png"), full_page=True)

        page.get_by_role("tab", name="Restaurants").click()
        restaurants_panel = page.get_by_role("tabpanel", name="Restaurants")
        restaurants_panel.get_by_text("Chaat Hub 1", exact=True).wait_for(timeout=15000)
        page.screenshot(path=str(SCREENSHOTS / "04-restaurants-bengaluru.png"), full_page=True)

        page.get_by_role("button", name="View menu").first.click()
        page.get_by_text("Mysore Masala Dosa", exact=True).first.wait_for(timeout=15000)
        page.screenshot(path=str(SCREENSHOTS / "05-restaurant-menu.png"), full_page=True)

        page.get_by_role("button", name="Add").first.click()
        page.get_by_role("tab", name="Cart").click()
        cart_panel = page.get_by_role("tabpanel", name="Cart")
        cart_panel.get_by_text("Mysore Masala Dosa", exact=True).wait_for(timeout=15000)
        page.screenshot(path=str(SCREENSHOTS / "06-cart.png"), full_page=True)

        page.get_by_role("button", name="Preview order").click()
        page.get_by_text("Confirm your order", exact=True).wait_for(timeout=15000)
        page.screenshot(path=str(SCREENSHOTS / "07-order-preview.png"), full_page=True)

        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_role("tab", name="Cart").click()
        page.screenshot(path=str(SCREENSHOTS / "08-cart-mobile.png"), full_page=True)

        browser.close()

    report = {
        "console_errors": console_errors,
        "failed_requests": failed_requests,
        "screenshots": sorted(
            str(path.relative_to(ROOT)) for path in SCREENSHOTS.glob("*.png")
        ),
    }
    (EVIDENCE / "playwright-report.txt").write_text(
        "\n".join(
            [
                f"console_errors={len(console_errors)}",
                f"failed_requests={len(failed_requests)}",
                *[
                    f"console: {item}"
                    for item in console_errors
                ],
                *[
                    f"failed: {item['status']} {item['url']}"
                    for item in failed_requests
                ],
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    print(report)


if __name__ == "__main__":
    run()
