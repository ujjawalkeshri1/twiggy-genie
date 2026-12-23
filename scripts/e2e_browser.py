"""Browser end-to-end journey for the React app (Python Playwright).

Needs the backend on API_URL (run it with SIMULATOR_STEP_SECONDS=6 so an order reaches
DELIVERED within the test) and the frontend on APP_URL.

    pip install playwright && playwright install chromium
    python scripts/e2e_browser.py
"""
import asyncio, os, re, time
from pathlib import Path
from playwright.async_api import async_playwright, expect

SHOTS = Path(__file__).resolve().parents[1] / "evidence" / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)
expect.set_options(timeout=20_000)
APP = os.environ.get("APP_URL", "http://localhost:8080").rstrip("/")
API = os.environ.get("API_URL", "http://localhost:8000").rstrip("/")
EMAIL = f"asha{int(time.time())}@example.com"
PASSWORD = "Tasty1234"

async def shot(page, name):
    await page.screenshot(path=str(SHOTS / f"{name}.png"))

async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1280, "height": 1800})
        page = await context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(f"PAGEERROR {e}"))
        page.on("console", lambda m: m.type == "error" and errors.append(f"CONSOLE {m.text}"))
        try:
            # 1 home
            await page.goto(APP + "/", wait_until="domcontentloaded")
            await expect(page.get_by_role("heading", level=1)).to_contain_text("Genie handles the rest")
            await expect(page.get_by_test_id("restaurant-card").first).to_be_visible()
            await expect(page.get_by_test_id("dish-card").first).to_be_visible()
            await expect(page.get_by_role("link", name="South Indian 18 restaurants")).to_be_visible()
            await shot(page, "01-home"); print("1 ok: home shows live restaurants, dishes and cuisines")

            # 2 signup validation + success
            await page.goto(APP + "/signup", wait_until="domcontentloaded")
            await page.wait_for_load_state("networkidle")
            await expect(page.get_by_role("button", name="Create account")).to_be_enabled()
            await page.get_by_role("button", name="Create account").click()
            await expect(page.get_by_text("Enter your name")).to_be_visible()
            await expect(page.get_by_text("Enter your email")).to_be_visible()
            await expect(page.get_by_text("Use at least 8 characters")).to_be_visible()
            await page.get_by_label("Your name").fill("Asha Rao")
            await page.get_by_label("Email").fill("not-an-email")
            await page.get_by_label("Password", exact=True).fill("short")
            await page.get_by_role("button", name="Create account").click()
            await expect(page.get_by_text("Enter a valid email address")).to_be_visible()
            await shot(page, "02-signup-invalid")
            await page.get_by_label("Email").fill(EMAIL)
            await page.get_by_label("Password", exact=True).fill(PASSWORD)
            await page.get_by_role("button", name="Show password").click()
            await expect(page.get_by_label("Password", exact=True)).to_have_attribute("type", "text")
            await page.get_by_label("Usual budget per order (₹)").fill("900")
            await page.get_by_role("radio", name="Vegetarian", exact=True).click()
            await page.get_by_label("Peanut").check()
            await page.get_by_role("button", name="Create account").click()
            await expect(page.get_by_role("button", name="Account menu")).to_be_visible()
            await expect(page).to_have_url(APP + "/")
            print("2 ok: signup validation and account creation passed")

            # 3 profile update
            await page.goto(APP + "/account", wait_until="domcontentloaded")
            await expect(page.get_by_role("heading", name="Hello, Asha Rao")).to_be_visible()
            await expect(page.get_by_label("Budget per order (₹)")).to_have_value("900")
            await page.get_by_label("Budget per order (₹)").fill("1500")
            await page.get_by_label("Dairy").check()
            await page.get_by_role("button", name="Save changes").click()
            await expect(page.get_by_text("Profile saved")).to_be_visible()
            await page.reload(wait_until="domcontentloaded")
            await expect(page.get_by_label("Budget per order (₹)")).to_have_value("1500")
            await expect(page.get_by_label("Dairy")).to_be_checked()
            await expect(page.get_by_label("Peanut")).to_be_checked()
            await shot(page, "03-account"); print("3 ok: profile update persisted on the server")

            # 4 discover + filter
            await page.goto(APP + "/restaurants", wait_until="domcontentloaded")
            await expect(page.get_by_test_id("restaurant-card").first).to_be_visible()
            await expect(page.get_by_text(re.compile(r"\d+ restaurants in Bengaluru"))).to_be_visible()
            await page.get_by_role("combobox", name="Cuisine").click()
            await page.get_by_role("option", name="South Indian").click()
            await expect(page).to_have_url(re.compile("cuisine=South"))
            await expect(page.get_by_test_id("restaurant-card").filter(has_text="Chaat Hub 1")).to_be_visible()
            await page.get_by_label("Search restaurants").fill("zzzz-nothing")
            await expect(page.get_by_role("heading", name="No restaurants match")).to_be_visible()
            await shot(page, "04b-restaurants-empty")
            await page.get_by_role("button", name="Clear filters").first.click()
            await page.get_by_role("combobox", name="Cuisine").click()
            await page.get_by_role("option", name="South Indian").click()
            await shot(page, "04-restaurants"); print("4 ok: discovery, cuisine filter, search and empty state")

            # 5 restaurant menu, add, quantity
            await page.get_by_test_id("restaurant-card").filter(has_text="Chaat Hub 1").click()
            await expect(page.get_by_role("heading", name="Chaat Hub 1")).to_be_visible()
            await expect(page.get_by_test_id("dish-row").first).to_be_visible()
            await expect(page.get_by_text(re.compile("unavailable for your diet or allergens"))).to_be_visible()
            row = page.locator('[data-dish-id="D0001"]')
            await expect(row.get_by_text("Mysore Masala Dosa")).to_be_visible()
            await row.get_by_role("button", name="Add Mysore Masala Dosa to cart").click()
            await expect(row.get_by_label("Quantity of Mysore Masala Dosa", exact=True)).to_have_text("1")
            await row.get_by_role("button", name="Increase quantity of Mysore Masala Dosa").click()
            await expect(row.get_by_label("Quantity of Mysore Masala Dosa", exact=True)).to_have_text("2")
            await expect(page.get_by_text("2 items")).to_be_visible()
            await shot(page, "05-menu"); print("5 ok: menu with blocked dishes, add to cart, quantity 2")

            # 6 cart
            await page.get_by_role("link", name="View cart").click()
            await expect(page.get_by_test_id("cart-item")).to_have_count(1)
            await expect(page.get_by_test_id("cart-total")).to_have_text("₹686")
            await page.get_by_role("button", name="Decrease quantity of Mysore Masala Dosa").click()
            await expect(page.get_by_test_id("cart-total")).to_have_text("₹343")
            await expect(page.get_by_text("₹343 of ₹1500")).to_be_visible()
            await shot(page, "06-cart"); print("6 ok: cart totals follow quantity; budget shown")

            # 7 preview + checkout + place
            await page.get_by_role("button", name="Preview order").click()
            await expect(page.get_by_role("heading", name="Confirm your order")).to_be_visible()
            await expect(page.get_by_test_id("confirmation-id")).to_have_text(re.compile(r"^[0-9a-f-]{36}$"))
            await expect(page.get_by_text(re.compile(r"Valid for \d+:\d\d more"))).to_be_visible()
            await shot(page, "07-checkout")
            await page.get_by_role("button", name=re.compile("Confirm and place order")).click()
            await expect(page).to_have_url(re.compile(r"/orders/[0-9a-f-]{36}$"))
            await expect(page.get_by_role("heading", name="Chaat Hub 1")).to_be_visible()
            await expect(page.get_by_text("Simulated tracking")).to_be_visible()
            order1 = await page.get_by_test_id("order-id").inner_text()
            await shot(page, "08-order-placed"); print("7 ok: preview -> confirmation id -> order placed", order1[:8])

            # 8 cancel eligible order
            await page.get_by_role("button", name="Cancel order").click()
            await page.get_by_role("button", name="Yes, cancel it").click()
            await expect(page.get_by_test_id("order-status")).to_have_text("Cancelled")
            await expect(page.get_by_role("button", name="Cancel order")).to_have_count(0)
            await shot(page, "09-order-cancelled"); print("8 ok: order cancelled")

            # 9 Genie: converse, add, confirm, track to delivered
            await page.goto(APP + "/genie", wait_until="domcontentloaded")
            await expect(page.get_by_test_id("genie-mode")).to_contain_text("Built-in planner")
            box = page.get_by_label("Message Genie")
            await box.fill("show me the menu of Chaat Hub 1")
            await page.get_by_role("button", name="Send message").click()
            await expect(page.get_by_test_id("genie-suggestion").first).to_be_visible()
            await expect(page.get_by_test_id("tool-trace").first).to_contain_text("Genie took 2 steps")
            first_name = await page.get_by_test_id("genie-suggestion").first.locator("p").first.inner_text()
            await box.fill("add two of the first one")
            await page.get_by_role("button", name="Send message").click()
            await expect(page.get_by_role("button", name="Yes, place the order")).to_be_visible()
            await expect(page.get_by_test_id("genie-cart-items")).to_contain_text(first_name.strip())
            await expect(page.get_by_test_id("genie-cart-items")).to_contain_text("2 ×")
            await page.get_by_test_id("tool-trace").last.get_by_role("button").click()
            await expect(page.get_by_test_id("tool-trace").last).to_contain_text("add_to_cart")
            await expect(page.get_by_test_id("tool-trace").last).to_contain_text("preview_order")
            await shot(page, "10-genie-preview"); print("9 ok: Genie searched, added 2, previewed, live cart updated, asks to confirm")
            await page.get_by_role("button", name="Yes, place the order").click()
            await expect(page.get_by_role("link", name="Open order tracking")).to_be_visible()
            await expect(page.get_by_test_id("genie-reply").last).to_contain_text("Your order is placed")
            await shot(page, "11-genie-ordered")
            await page.get_by_role("link", name="Open order tracking").click()
            await expect(page.get_by_test_id("order-status")).to_have_text("Delivered", timeout=60_000)
            await expect(page.get_by_role("button", name="Cancel order")).to_have_count(0)
            await shot(page, "12-order-delivered"); print("10 ok: Genie order placed after confirmation and tracked to Delivered")

            # 10 order history
            await page.goto(APP + "/orders", wait_until="domcontentloaded")
            await expect(page.get_by_test_id("order-card")).to_have_count(2)
            await expect(page.get_by_role("heading", name=re.compile(r"Previous orders \(2\)"))).to_be_visible()
            await shot(page, "13-orders"); print("11 ok: order history lists both orders")

            # 11 high-value confirmation
            await page.goto(APP + "/account", wait_until="domcontentloaded")
            await page.get_by_label("Budget per order (₹)").fill("5000")
            await page.get_by_role("button", name="Save changes").click()
            await expect(page.get_by_text("Profile saved")).to_be_visible()
            await page.goto(APP + "/restaurants/R001", wait_until="domcontentloaded")
            high_value_row = page.locator('[data-dish-id="D0001"]')
            await high_value_row.get_by_role("button", name="Add Mysore Masala Dosa to cart").click()
            for _ in range(5):
                await high_value_row.get_by_role(
                    "button", name="Increase quantity of Mysore Masala Dosa"
                ).click()
            await page.goto(APP + "/cart", wait_until="domcontentloaded")
            await expect(page.get_by_test_id("cart-total")).to_have_text("₹2058")
            await expect(
                page.get_by_text("Orders above ₹2000 need one extra confirmation before review.")
            ).to_be_visible()
            await page.get_by_role("button", name="Preview order").click()
            await expect(page.get_by_role("heading", name="This is a large order")).to_be_visible()
            await page.get_by_role("button", name=re.compile("Yes, continue with ₹2058")).click()
            await expect(page).to_have_url(re.compile(r"/checkout$"))
            await expect(
                page.get_by_text("You confirmed this large order once already. This is the final confirmation.")
            ).to_be_visible()
            print("12 ok: order above ₹2,000 required an extra confirmation before final checkout")

            # 12 logout, protected pages, wrong password, login
            await page.get_by_role("button", name="Account menu").click()
            await page.get_by_role("menuitem", name="Sign out").click()
            await expect(page.get_by_role("link", name="Sign in", exact=True).first).to_be_visible()
            await page.goto(APP + "/orders", wait_until="domcontentloaded")
            await expect(page.get_by_role("heading", name="Sign in to see your orders")).to_be_visible()
            await page.goto(APP + "/cart", wait_until="domcontentloaded")
            await expect(page.get_by_role("heading", name="Sign in to see your cart")).to_be_visible()
            await page.goto(APP + "/login", wait_until="domcontentloaded")
            await page.wait_for_load_state("networkidle")
            await expect(page.get_by_role("button", name="Sign in", exact=True)).to_be_enabled()
            await page.get_by_label("Email").fill(EMAIL)
            await page.get_by_label("Password", exact=True).fill("Wrong12345")
            await page.get_by_role("button", name="Sign in", exact=True).click()
            await expect(page.get_by_text("That email and password don't match")).to_be_visible()
            await shot(page, "14-login-error")
            await page.get_by_label("Password", exact=True).fill(PASSWORD)
            await page.get_by_role("button", name="Sign in", exact=True).click()
            await expect(page.get_by_role("button", name="Account menu")).to_be_visible()
            print("13 ok: logout, protected pages gated, wrong password rejected, login works")

            # 13 authentication expiry / invalid token
            await page.evaluate("localStorage.setItem('twiggy.token', 'eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4IiwiZXhwIjo5OTk5OTk5OTk5fQ.invalid')")
            await page.goto(APP + "/orders", wait_until="domcontentloaded")
            await expect(page.get_by_text("Your session has expired")).to_be_visible()
            await expect(page.get_by_role("heading", name="Sign in to see your orders")).to_be_visible()
            await shot(page, "15-session-expired"); print("14 ok: a rejected token signs the user out with a notice")

            # 14 network failure
            await page.route(API + "/**", lambda route: route.abort())
            await page.goto(APP + "/restaurants", wait_until="domcontentloaded")
            await expect(page.get_by_role("heading", name="We can't reach the kitchen")).to_be_visible()
            await expect(page.get_by_text("The Twiggy server is not reachable.")).to_be_visible()
            await expect(page.get_by_test_id("restaurant-card")).to_have_count(0)
            await shot(page, "16-server-down"); print("15 ok: server down shows an honest error, no fake data")
            await page.unroute(API + "/**")

            # 14 responsive
            for label, size in (("mobile", {"width": 390, "height": 844}), ("tablet", {"width": 820, "height": 1180})):
                await page.set_viewport_size(size)
                await page.goto(APP + "/", wait_until="domcontentloaded")
                await expect(page.get_by_test_id("restaurant-card").first).to_be_visible()
                overflow = await page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                assert overflow <= 1, f"{label} home overflows horizontally by {overflow}px"
                await shot(page, f"17-{label}-home")
                await page.goto(APP + "/restaurants/R001", wait_until="domcontentloaded")
                await expect(page.get_by_test_id("dish-row").first).to_be_visible()
                overflow = await page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                assert overflow <= 1, f"{label} menu overflows horizontally by {overflow}px"
                await shot(page, f"18-{label}-menu")
                print(f"{16 if label == 'mobile' else 18} ok: {label} layout renders without horizontal overflow")
                if label == "mobile":
                    await page.get_by_role("button", name="Open menu").click()
                    await expect(page.get_by_role("link", name="Ask Genie")).to_be_visible()
                    await shot(page, "19-mobile-nav")
                    print("17 ok: mobile navigation opens")
        except Exception:
            print("FAILED at", page.url)
            print((await page.locator("body").aria_snapshot())[:6000])
            await page.screenshot(path=str(SHOTS / "failure.png"))
            raise
        finally:
            real = [e for e in errors if "net::ERR_FAILED" not in e and "Failed to load resource" not in e and "401" not in e]
            print("console/page errors:", len(real)); [print("  ", e[:300]) for e in real[:10]]
        await browser.close()

asyncio.run(main())
