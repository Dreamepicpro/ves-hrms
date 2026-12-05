"""Focused capture: Employee Master -> Add Employee modal ->
Company Details (Levels removed) + Salary section (auto-calc from Gross).
Fresh login session to avoid leftover modal overlays."""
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
        page.fill('input[name="username"]', USER)
        page.fill('input[name="password"]', PWD)
        page.locator("button:has-text('Sign in as HR')").first.click(force=True)
        page.wait_for_timeout(5000)

        # Employee Master tab
        page.locator("button:has-text('Employee Master')").first.click(force=True)
        page.wait_for_timeout(2500)

        # Open Add Employee
        page.locator("button:has-text('Add Employee')").first.click(force=True)
        page.wait_for_timeout(2000)

        # Go to Company Details section (the section nav uses labels; try common ones)
        for lbl in ["Company", "Company Details", "Assignment"]:
            loc = page.locator(f"button:has-text('{lbl}')")
            if loc.count() > 0:
                loc.first.click(force=True)
                break
        page.wait_for_timeout(1200)
        page.screenshot(path=os.path.join(OUT, "11_employee_company_details_no_levels.png"), full_page=True)
        print("[shot] 11_employee_company_details_no_levels.png")

        # Go to Salary section
        for lbl in ["Salary & CTC", "Salary"]:
            loc = page.locator(f"button:has-text('{lbl}')")
            if loc.count() > 0:
                loc.first.click(force=True)
                break
        page.wait_for_timeout(1000)

        # Fill Gross (the first number input in the salary section) to trigger auto-calc
        gross = page.locator('input[type="number"]').first
        gross.fill("10000")
        page.wait_for_timeout(1500)
        page.screenshot(path=os.path.join(OUT, "12_employee_salary_autocalc.png"), full_page=True)
        print("[shot] 12_employee_salary_autocalc.png")

        b.close()
        print("done")


if __name__ == "__main__":
    main()
