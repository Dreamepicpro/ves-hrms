-- =====================================================================
-- Phase 4: Apply Excel-driven master renames (Sheet 1 + Sheet 2)
-- =====================================================================
-- Run AFTER Phase 3 (non-roster employees already removed). Operates
-- on gla_hr_master only.
--
-- Pattern:
--   * In-place UPDATE for true renames (NPD -> NPD & Design)
--   * INSERT for genuinely new masters (Sales, NAPS Trainee, General,
--     Division A, Division B)
--   * Soft-delete (Live=0) for obsolete masters where employees existed
--     historically but no kept-roster employee uses them anymore
--     (TRANSPORT, DATA ENTRY, DRIVER, HOUSEKEEPING shift, etc.)
--
-- We follow eHR convention: Live=0 instead of hard DELETE for masters
-- so legacy audit/payroll references remain readable.
--
-- Eview is a VIEW (885 rows from Phase 0); never UPDATE it - it
-- recomputes from the underlying tables we DO update here.
-- =====================================================================

USE gla_hr_master;
GO

SET XACT_ABORT ON;
BEGIN TRANSACTION Phase4;
GO

-- =====================================================================
-- 4a. Shift renames (Sheet 2)
-- =====================================================================
PRINT '--- 4a. Shift renames ---';

UPDATE Shift SET vShift = 'Day Shift'                  WHERE vShift = 'FIRST';
UPDATE Shift SET vShift = 'Half Night'                 WHERE vShift = 'SECOND';
UPDATE Shift SET vShift = 'Full Night'                 WHERE vShift = 'THIRD';
UPDATE Shift SET vShift = 'General Shift (2-3)'        WHERE vShift = 'GN_2_3';
UPDATE Shift SET vShift = 'General Shift (3.5 - 4.5)'  WHERE vShift = 'GN_3.5_4.5';
UPDATE Shift SET vShift = 'General Shift 1'            WHERE vShift = 'GN_8_4.30';
UPDATE Shift SET vShift = 'General Shift 2'            WHERE vShift = 'GN_9_5.30';
UPDATE Shift SET vShift = 'General Shift 3'            WHERE vShift = 'GN_FEMALE';

-- "Delete This" per Sheet 2 row 9 - soft-delete keeps any historical refs queryable
UPDATE Shift SET Live = 0 WHERE vShift = 'HOUSEKEEPING';

PRINT 'Shift table after 4a:';
SELECT nShift_id, vShift, Live FROM Shift ORDER BY nShift_id;

-- =====================================================================
-- 4b. Department renames + new + soft-deletes (Sheet 1)
-- =====================================================================
PRINT '--- 4b. Department renames ---';

-- True renames
UPDATE Department SET vDepartment = 'NPD & Design'                WHERE vDepartment = 'NPD';
UPDATE Department SET vDepartment = 'Stores & Dispatch'           WHERE vDepartment = 'STORES';
UPDATE Department SET vDepartment = 'Production Planning Control' WHERE vDepartment = 'PLANNING AND STORES';
UPDATE Department SET vDepartment = 'Admin'                       WHERE vDepartment = 'ADMIN';

-- Excel keeps these names in uppercase exactly (no rename): ACCOUNTS, HRD, MAINTENANCE, PRODUCTION, PURCHASE, QAD, HO

-- New department in the new structure
IF NOT EXISTS (SELECT 1 FROM Department WHERE vDepartment = 'Sales')
    INSERT INTO Department (vDepartment, Live) VALUES ('Sales', 1);

-- Soft-delete obsolete (no kept-roster employee uses them)
UPDATE Department SET Live = 0
WHERE vDepartment IN ('TRANSPORT', 'DATA ENTRY', 'PRODUCTION / ADMIN');

PRINT 'Department table after 4b:';
SELECT nDept_id, vDepartment, Live FROM Department ORDER BY Live DESC, vDepartment;

-- =====================================================================
-- 4c. Category renames + new + soft-deletes (Sheet 1)
-- =====================================================================
PRINT '--- 4c. Category renames ---';

UPDATE Category SET vCategory = 'Staff'        WHERE vCategory = 'STAFF';
UPDATE Category SET vCategory = 'WorkMen'      WHERE vCategory = 'WORKER';
UPDATE Category SET vCategory = 'Management'   WHERE vCategory = 'PARTNERSHIP';
UPDATE Category SET vCategory = 'Trainee'      WHERE vCategory = 'HOUSE KEEPING';
UPDATE Category SET vCategory = 'NAPS Trainee' WHERE vCategory = 'NAPS';

-- Soft-delete: DRIVER not in new structure (no kept-roster driver employees)
UPDATE Category SET Live = 0 WHERE vCategory = 'DRIVER';

PRINT 'Category table after 4c:';
SELECT nCat_id, vCategory, Live FROM Category ORDER BY Live DESC, vCategory;

-- =====================================================================
-- 4d. Division: collapse 13 -> 3 canonical rows (General / Division A / Division B)
-- =====================================================================
-- The eHR Division table has 13 variant rows (Roll A, Off Roll A, NAPS A,
-- BABURAM A, NIVASH A, etc.). The Excel collapses these to 3 names.
--
-- Strategy:
--   1. Insert the three canonical rows if not already present.
--   2. (Phase 5 will repoint each employee to one of these three IDs.)
--   3. Soft-delete every other Division row.
-- We do NOT in-place rename the existing rows because that would create
-- duplicates by name (multiple "General" rows) and break dedupe.
PRINT '--- 4d. Division setup ---';

IF NOT EXISTS (SELECT 1 FROM Division WHERE vDivision = 'General')
    INSERT INTO Division (vDivision, Live) VALUES ('General', 1);
IF NOT EXISTS (SELECT 1 FROM Division WHERE vDivision = 'Division A')
    INSERT INTO Division (vDivision, Live) VALUES ('Division A', 1);
IF NOT EXISTS (SELECT 1 FROM Division WHERE vDivision = 'Division B')
    INSERT INTO Division (vDivision, Live) VALUES ('Division B', 1);

PRINT 'Division table after 4d (three new canonical rows + legacy ones still Live=1; Phase 5 will soft-delete legacy):';
SELECT nDivision_id, vDivision, Live FROM Division ORDER BY vDivision;

-- =====================================================================
-- Commit Phase 4
-- =====================================================================
COMMIT TRANSACTION Phase4;
GO

PRINT '--- Phase 4 complete. Master renames applied. Phase 5 (per-employee remap) is next. ---';
