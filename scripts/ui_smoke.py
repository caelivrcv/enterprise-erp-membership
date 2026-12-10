"""Optional browser smoke check against a running, seeded DEVELOPMENT server.

Does not modify business records. Uses Playwright's isolated browser context.
python scripts/ui_smoke.py --base-url http://127.0.0.1:8000 --channel chrome
"""

import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=os.environ.get("ERP_BASE_URL", "http://127.0.0.1:8000"))
    browser_choice = parser.add_mutually_exclusive_group()
    browser_choice.add_argument(
        "--channel", default="chrome", help="Installed browser channel; defaults to Chrome"
    )
    browser_choice.add_argument("--executable-path", type=Path, help="Path to an existing Chrome executable")
    parser.add_argument("--output", default="test-results/ui")
    parser.add_argument(
        "--fail-on-external-request",
        action="store_true",
        help="Fail if the browser attempts any non-local request, including host-injected scripts",
    )
    args = parser.parse_args()
    password = os.environ.get("ERP_DEMO_PASSWORD")
    if not password:
        parser.error("Set ERP_DEMO_PASSWORD to the locally assigned demo password before browser checks.")
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        launch = {"headless": True}
        if args.executable_path:
            launch["executable_path"] = str(args.executable_path.resolve(strict=True))
        else:
            launch["channel"] = args.channel
        browser = playwright.chromium.launch(**launch)
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, base_url=args.base_url)
        external_requests = []
        origin = urlsplit(args.base_url)

        def local_only(route):
            target = urlsplit(route.request.url)
            if (target.scheme, target.netloc) != (origin.scheme, origin.netloc):
                external_requests.append(route.request.url)
                route.abort()
            else:
                route.continue_()

        context.route("**/*", local_only)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        response = page.goto("/ready")
        assert response.status == 200
        page.goto("/login")
        page.screenshot(path=str(output / "login-desktop.png"), full_page=True)
        page.get_by_label("Email address").fill("platform@demo.example")
        page.get_by_label("Password", exact=True).fill(password)
        page.get_by_role("button", name="Sign in", exact=True).click()
        page.wait_for_url("**/organizations")
        # The platform demo identity has explicit membership in both organizations.
        page.locator("article").filter(has=page.get_by_role("heading", name="Sierra Community")).get_by_role(
            "button", name="Open workspace"
        ).click()
        page.wait_for_url("**/app")
        assert "Sierra Community" in page.locator(".page-heading").inner_text()
        page.get_by_role("link", name="Switch organization", exact=False).click()
        page.wait_for_url("**/organizations")
        page.locator("article").filter(
            has=page.get_by_role("heading", name="Harbor Cooperative")
        ).get_by_role("button", name="Open workspace").click()
        page.wait_for_url("**/app")
        page.get_by_role("heading", name="Operations overview", exact=True).wait_for()
        page.screenshot(path=str(output / "dashboard-desktop.png"), full_page=True)
        for route in [
            "employees",
            "attendance",
            "members",
            "products",
            "stock",
            "orders",
            "journals",
            "ledger",
            "audit",
        ]:
            response = page.goto("/app/" + route)
            assert response.status == 200, route
        page.goto("/app/orders/new")
        page.get_by_role("button", name="Add order line", exact=True).click()
        assert page.locator(".line-row").count() == 2
        page.locator(".remove-line").last.click()
        assert page.locator(".line-row").count() == 1
        page.screenshot(path=str(output / "order-form-desktop.png"), full_page=True)
        page.goto("/app/members?status=active")
        page.get_by_role("link", name="Open", exact=False).filter(has_text="Open").last.click()
        page.get_by_role("link", name="View digital card").click()
        page.locator(".qr-code").wait_for()
        assert page.locator(".qr-code").evaluate("img => img.complete && img.naturalWidth > 0")
        page.screenshot(path=str(output / "membership-card.png"), full_page=True)
        card_path = page.locator(".qr-code").get_attribute("src").removesuffix(".svg")
        card = context.request.get(card_path).json()
        response = page.goto(card["verification_url"])
        assert response.status == 200
        page.get_by_role("heading", name="Valid membership", exact=True).wait_for()
        page.goto("/docs")
        page.get_by_text("Enterprise ERP & Membership Ecosystem", exact=False).first.wait_for()
        assert page.locator(".opblock").count() >= 30
        page.screenshot(path=str(output / "api-docs.png"), full_page=True)
        page.set_viewport_size({"width": 390, "height": 844})
        for route in ["/app", "/app/orders", "/app/orders/new", "/self"]:
            page.goto(route)
            page.screenshot(
                path=str(output / (route.replace("/", "-").strip("-") + "-mobile.png")), full_page=True
            )
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (
                route,
                page.evaluate(
                    "[...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>innerWidth && getComputedStyle(e).position!=='fixed').map(e=>({tag:e.tagName,cls:e.className,right:e.getBoundingClientRect().right})).slice(0,25)"
                ),
            )
        page.goto("/app")
        page.get_by_role("button", name="Toggle navigation").click()
        assert page.get_by_role("button", name="Toggle navigation").get_attribute("aria-expanded") == "true"
        page.get_by_role("button", name="Toggle navigation").click()
        page.screenshot(path=str(output / "dashboard-mobile.png"), full_page=True)
        page.get_by_role("button", name="Sign out", exact=True).click()
        page.wait_for_url("**/login")
        assert not errors, errors
        origins = sorted({f"{urlsplit(url).scheme}://{urlsplit(url).netloc}" for url in external_requests})
        (output / "network-audit.json").write_text(
            json.dumps(
                {
                    "external_requests_blocked": True,
                    "external_request_count": len(external_requests),
                    "external_origins": origins,
                    "javascript_page_errors": len(errors),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        if origins:
            print(f"Blocked {len(external_requests)} external request attempts from: {', '.join(origins)}")
        if args.fail_on_external_request:
            assert not external_requests, origins
        print(
            "Browser smoke checks passed with external requests blocked: installed Chrome, organization switching, logout, desktop/mobile, live QR verification, line editor and local OpenAPI docs."
        )
        context.close()
        browser.close()


if __name__ == "__main__":
    main()
