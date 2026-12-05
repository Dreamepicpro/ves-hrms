# GLA HR DB Consolidation Migration — Runbook

This folder contains the scripts to consolidate the three-database setup
(`ves_hrms` + `eHR` + `etimetracklite1`) down to two (`gla_hr_master` +
`etimetracklite1`). The shared `eHR` is preserved untouched (the Deeproots
payroll app keeps reading it). Our app instead reads a private copy named
`gla_hr_master` that also absorbs the former `ves_hrms` tables and applies
the Excel-driven restructure (departments, shifts, categories, divisions,
designations, authoritative employee roster).

The plan this implements lives at
`C:\Users\new\.claude\plans\analyze-our-project-d-hrapplicaiton-gla-refactored-liskov.md`.

## Prerequisites

- SQL Server access as `sa` to `DESKTOP-459CUS5\SQLEXPRESS`
- `D:\Backups\` exists (or adjust paths in `00_phase0_backup.sql`)
- Python venv with `pyodbc` and `openpyxl` installed (already present in `venv/`)
- `New & Existing (2).xlsx` at the project root (already present)

## Files

| File | Purpose | How to run |
|------|---------|-----------|
| `00_phase0_backup.sql` | Backup eHR + ves_hrms; record baseline rowcounts | `sqlcmd -S DESKTOP-459CUS5\SQLEXPRESS -E -i 00_phase0_backup.sql` (or run in SSMS) |
| `01_phase1_restore.sql` | Restore eHR backup as `gla_hr_master` | sqlcmd / SSMS |
| `02_phase2_merge_ves_hrms.sql` | Copy every ves_hrms table into `gla_hr_master` | sqlcmd / SSMS |
| `03_phase3_delete_non_roster.py` | Delete employees not in Excel keep-list (preserves Admin/HR/MD) | `python migrations/03_phase3_delete_non_roster.py --dry-run` then without `--dry-run` |
| `04_phase4_apply_renames.sql` | Bulk-rename Shift/Department/Category/Division masters | sqlcmd / SSMS |
| `05_phase5_apply_excel_remap.py` | Per-employee remap of dept/cat/div/designation FKs in EmployeeCompany | `python migrations/05_phase5_apply_excel_remap.py --dry-run` then without |
| `_introspect_schemas.py` | Read-only schema dump (already produced JSON snapshots) | optional, regenerates `_schema_*.json` |

## Execution order

Run them strictly in this order. Each phase depends on the prior. If anything
fails partway through, see "Rollback" below.

```text
Phase 0 (backup)        ─→ 00_phase0_backup.sql
Phase 1 (restore copy)  ─→ 01_phase1_restore.sql
Phase 2 (merge tables)  ─→ 02_phase2_merge_ves_hrms.sql
Phase 3 (purge roster)  ─→ python 03_phase3_delete_non_roster.py --dry-run
                           python 03_phase3_delete_non_roster.py
Phase 4 (rename masters)─→ 04_phase4_apply_renames.sql
Phase 5 (remap FKs)     ─→ python 05_phase5_apply_excel_remap.py --dry-run
                           python 05_phase5_apply_excel_remap.py
Phase 6 (code update)   ─→ ALREADY DONE — see "Application code changes" below
Phase 7 (smoke test)    ─→ see "Verification" below
```

After each phase finishes, **read the output** — every script prints rowcount
checks. A mismatch means stop and investigate before continuing.

## Application code changes (already applied)

The runtime app paths have been repointed to `gla_hr_master`:

- `engine/Db_connection.py` lines 17 and 159: `DATABASE=gla_hr_master`
  - Both `get_db_connection()` and `get_ehr_db_connection()` now point at the same DB
  - `get_ehr_db_connection()` is kept as an alias so the ~220 existing call sites don't need rewriting
- `.env` line 11: `DATABASE = "gla_hr_master"`
- `CanteenApp/app.py` lines 18 + 29: `DATABASE=gla_hr_master`

Standalone dev/debug scripts in the project root (`check_*.py`, `_test_*.py`,
`_check_*.py`, `_explore_*.py`, `migration.py`, `seed_data.py`, `fix_masters.py`,
etc.) still reference the old DB names. They are not on the runtime path. Treat
them as legacy — update or delete in a follow-up cleanup PR.

## Verification (Phase 7)

After Phase 5 completes:

### Backend smoke (Python REPL)

```python
from engine.Db_connection import get_db_connection, get_ehr_db_connection
c1 = get_db_connection(); c2 = get_ehr_db_connection()
# Both should connect successfully to gla_hr_master
cur = c1.cursor()
cur.execute("SELECT COUNT(*) FROM Employee")     # expect 169
print(cur.fetchone())
cur.execute("SELECT COUNT(*) FROM users")        # expect <= 169 + 8 (Admin/HR)
print(cur.fetchone())
cur.execute("SELECT vShift, Live FROM Shift ORDER BY Live DESC, vShift")
for r in cur.fetchall(): print(r)                # new names; HOUSEKEEPING Live=0
cur.execute("SELECT vDivision, Live FROM Division ORDER BY Live DESC")
for r in cur.fetchall(): print(r)                # General/Division A/Division B Live=1; rest Live=0
cur.execute("SELECT vCategory, Live FROM Category ORDER BY Live DESC")
for r in cur.fetchall(): print(r)                # Staff/WorkMen/Trainee/Management/NAPS Trainee Live=1
```

### App smoke

```powershell
python app.py                  # in one terminal
cd frontend; npm start         # in another
```

Then in the browser:

1. **Login** as HR (existing HR account) and as an Employee (one of the 169 kept,
   e.g. emp1001 / MUTHUMANI.R).
2. **Employee dashboard** (`frontend/src/pages/EmployeeDashboard.js`): profile
   shows the new department/designation/category/division values from the Excel.
3. **HR dashboard** (`frontend/src/pages/HRDashboard.js`):
   - Employee list shows 169 rows.
   - Shift dropdown shows 8 new shift names; "Housekeeping" is gone.
   - Department dropdown shows the 12 active departments incl. Sales.
   - Category dropdown shows Staff / WorkMen / Trainee / Management / NAPS Trainee.
4. **Check-in / check-out**: shift lookup still works (was a cross-DB join, now
   single-DB).
5. **Leave application + approval**: round-trip end to end.
6. **Salary report** for one employee from each new Category.
7. **Master-data endpoints**: `/api/master/sections`, `/api/master/grades`,
   `/api/master/shifts`, `/api/hr/employees` — all return data.

### Row-count assertions

Compare these vs. the baseline you recorded at the end of Phase 0:

| Table | Expected after migration |
|-------|--------------------------|
| Employee | 169 |
| users (role=Employee) | <= 169 |
| users (role IN Admin/HR/MD) | unchanged from baseline (8) |
| Department (Live=1) | 12 |
| Category (Live=1) | 5 |
| Division (Live=1) | 3 |
| Shift (Live=1) | 8 + non-renamed leftovers |

## Rollback

If Phase 7 reveals unrecoverable breakage:

1. Revert the DB names in `engine/Db_connection.py`, `.env`, and
   `CanteenApp/app.py` back to `ves_hrms` and `eHR`.
2. Original `eHR` and `ves_hrms` are untouched (every phase only modified
   `gla_hr_master`) — the app comes back online instantly.
3. `DROP DATABASE gla_hr_master;` and re-run from Phase 1 once the issue
   is fixed.

## Idempotency notes

- Phase 1 drops any existing `gla_hr_master` before restoring — safe to re-run.
- Phase 2 drops each target table before re-copying — safe to re-run (but
  destructive: blows away any data already in `gla_hr_master`'s ves_hrms-side
  tables; never run after Phase 3 unless you also re-run Phase 3+).
- Phases 3 and 5 are NOT idempotent in destructive mode — running twice will
  attempt to delete already-deleted rows (safe, no-op) but the dry-run flag
  is your friend for verification before each real run.
- Phase 4 uses `IF NOT EXISTS` for inserts — safe to re-run, but renames
  applied a second time may not match (e.g. `WHERE vShift='FIRST'` returns no
  rows after Phase 4 already changed it to `Day Shift`).
