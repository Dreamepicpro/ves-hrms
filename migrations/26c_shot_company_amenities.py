"""Capture the Company section (Levels field removed) and Amenities section
(Hostel dropdown = the 2 Excel hostels) of the Add Employee modal."""
import os
from playwright.sync_api import sync_playwright

BASE = os.environ.get("SHOT_BASE", "http://localhost:5000")
USER, PWD = "hr2", "Shot@12345"
OUT = r"D:\HRApplicaiton\GLA_HR_Applications\screenshots"


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        page = b.new_context(viewport={"width": 1500, "height": 1050}).new_page()
        page.goto(BASE, wait_until="domcontentloaded"); page.wait_for_timeout(2500)
        page.locator("button:has-text('HR Portal')").first.click(force=True); page.wait_for_timeout(800)
        page.fill('input[name="username"]', USER); page.fill('input[name="password"]', PWD)
        page.locator("button:has-text('Sign in as HR')").first.click(force=True)
        page.wait_for_timeout(5000)

        page.locator("button:has-text('Employee Master')").first.click(force=True); page.wait_for_timeout(2500)
        page.locator("button:has-text('Add Employee')").first.click(force=True); page.wait_for_timeout(2000)

        # Company section — exact text to avoid matching 'Company Attendance'
        page.get_by_text("Company", exact=True).first.click(force=True)
        page.wait_for_timeout(1200)
        page.screenshot(path=os.path.join(OUT, "13_company_section_no_levels.png"), full_page=True)
        print("[shot] 13_company_section_no_levels.png")

        # Amenities section — hostel dropdown
        page.get_by_text("Amenities", exact=True).first.click(force=True)
        page.wait_for_timeout(1000)
        # expand the hostel <select> options into view by focusing it
        page.screenshot(path=os.path.join(OUT, "14_amenities_hostel.png"), full_page=True)
        print("[shot] 14_amenities_hostel.png")

        # Also dump the hostel <select> option texts so we can assert in console
        opts = page.locator("select").all()
        for i, sel in enumerate(opts):
            txt = sel.inner_text()
            if "Hostel" in txt or "Boys" in txt:
                print(f"  hostel select #{i} options: {txt!r}")

        b.close(); print("done")


if __name__ == "__main__":
    main()
