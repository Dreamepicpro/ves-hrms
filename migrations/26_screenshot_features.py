"""Drive a real Chromium via Playwright: log in as HR (admin1) and screenshot
every new/changed feature. Outputs PNGs to ./screenshots/.

Backend must be serving the built UI at http://localhost:5000 (single-port).
"""
import os
import time
from playwright.sync_api import sync_playwright

BASE = os.environ.get("SHOT_BASE", "http://localhost:5000")
USER = "hr2"
PWD = "Shot@12345"
OUT = r"D:\HRApplicaiton\GLA_HR_Applications\screenshots"
os.makedirs(OUT, exist_ok=True)

shots = []


def shot(page, name, full=True):
    path = os.path.join(OUT, name)
    page.screenshot(path=path, full_page=full)
    shots.append(name)
    print(f"  [shot] {name}")


def click_tab(page, label):
    """Click an HR dashboard tab button by visible text (force past animations)."""
    page.locator(f"button:has-text('{label}')").first.click(force=True)
    page.wait_for_timeout(1800)


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1500, "height": 1000})
        page = ctx.new_page()

        print("1. Login page")
        page.goto(BASE, wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        shot(page, "01_login.png")

        print("2. HR login")
        page.locator("button:has-text('HR Portal')").first.click(force=True)
        page.wait_for_timeout(1000)
        page.fill('input[name="username"]', USER)
        page.fill('input[name="password"]', PWD)
        page.wait_for_timeout(300)
        page.locator("button:has-text('Sign in as HR')").first.click(force=True)
        page.wait_for_timeout(5000)
        shot(page, "02_dashboard_overview.png")

        # ---- Req 8: Salary Reports (9 category reports) ----
        try:
            print("3. Salary Reports (9 category reports)")
            click_tab(page, "Salary Reports")
            page.wait_for_timeout(1500)
            shot(page, "03_salary_reports_9.png")
        except Exception as e:
            print("   salary reports err:", e)

        # ---- Req 5: Company Attendance -> Shift-wise ----
        try:
            print("4. Company Attendance -> Shift-wise")
            click_tab(page, "Company Attendance")
            page.wait_for_timeout(1200)
            page.locator("button:has-text('Shift-wise')").first.click()
            page.wait_for_timeout(2500)
            shot(page, "04_company_attendance_shiftwise.png")
        except Exception as e:
            print("   shift-wise err:", e)

        # ---- Req 7: Attendance Regularisation roster ----
        try:
            print("5. Attendance Regularisation (roster)")
            click_tab(page, "Attendance Regularisation")
            page.wait_for_timeout(2500)
            shot(page, "05_regularisation_roster.png")
        except Exception as e:
            print("   regularisation err:", e)

        # ---- New module tabs ----
        for label, fname in [
            ("Bonus Module", "06_bonus_module.png"),
            ("Appraisal Module", "07_appraisal_module.png"),
            ("F&F Settlement", "08_ff_settlement.png"),
            ("Shift Allocation", "09_shift_allocation.png"),
        ]:
            try:
                print(f"6. {label}")
                click_tab(page, label)
                page.wait_for_timeout(2500)
                shot(page, fname)
            except Exception as e:
                print(f"   {label} err:", e)

        # ---- Shift Allocation: open assign modal (date range) ----
        try:
            print("7. Shift Allocation -> Assign modal (date range)")
            page.locator("button:has-text('Assign Shift')").first.click()
            page.wait_for_timeout(1500)
            shot(page, "10_shift_assign_daterange.png")
            page.keyboard.press("Escape")
            page.wait_for_timeout(500)
        except Exception as e:
            print("   shift assign err:", e)

        # ---- Req 2+3: Employee Master -> Add modal -> Salary auto-calc ----
        try:
            print("8. Employee Master -> Add Employee -> Salary auto-calc")
            click_tab(page, "Employee Master")
            page.wait_for_timeout(2000)
            # open Add Employee
            page.locator("button:has-text('Add Employee')").first.click()
            page.wait_for_timeout(1500)
            shot(page, "11_employee_modal_company_details.png")
            # go to Salary section
            page.locator("button:has-text('Salary')").first.click()
            page.wait_for_timeout(800)
            # enter gross to trigger auto-calc
            gross = page.locator('input[type="number"]').first
            gross.fill("10000")
            page.wait_for_timeout(1200)
            shot(page, "12_employee_salary_autocalc.png")
        except Exception as e:
            print("   employee master err:", e)

        print(f"\nDone. {len(shots)} screenshots in {OUT}")
        for s in shots:
            print(f"  - {s}")
        browser.close()


if __name__ == "__main__":
    main()
