"""Run explicitly against local Compose. Creates one short-lived guest."""
import os

from playwright.sync_api import expect, sync_playwright


def test_guest_can_reenter_then_expires():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=os.getenv("BROWSER_CHANNEL") or None)
        page = browser.new_page()
        page.set_default_timeout(10000)
        page.clock.install()
        page.goto("http://127.0.0.1:8080/#login")
        create = page.locator(".auth-guest-btn")
        create.click()
        modal = page.get_by_role("dialog", name="Temporary credentials")
        username = modal.get_by_label("Username").input_value()
        password = modal.get_by_label("Password").input_value()
        modal.get_by_role("button", name="Open shared workspace").click()
        profile = page.get_by_role("button", name="Open profile")
        profile.click()
        page.get_by_role("button", name="Sign out", exact=True).click()
        page.get_by_placeholder("you@company.com").fill(username)
        page.get_by_placeholder("Enter password").fill(password)
        page.locator(".auth-submit-btn").click()
        expect(profile).to_be_visible()
        page.clock.fast_forward(1_801_000)
        expect(create).to_be_visible()
        expect(profile).to_have_count(0)
        browser.close()
