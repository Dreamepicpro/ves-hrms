-- =====================================================================
-- Phase 2: Merge ves_hrms tables into gla_hr_master
-- =====================================================================
-- gla_hr_master already has all eHR tables (from Phase 1 restore).
-- Now copy each ves_hrms table into gla_hr_master with the SAME name,
-- same shape, same data, same PK/unique constraints.
--
-- Naming collision check (case-insensitive):
--   ves_hrms.holidays  <-->  gla_hr_master.Holidays  (only real collision)
--   All other ves_hrms tables (departments, designations, divisions,
--   master_*, users, attendance, ...) have distinct names from eHR's
--   PascalCase singulars (Department, designation, Division, ...) so
--   no rename needed.
--
-- Run AFTER Phase 1 (gla_hr_master exists). Idempotent: drops tables
-- in gla_hr_master before recopying so re-runs are safe.
-- =====================================================================

USE gla_hr_master;
GO

SET XACT_ABORT ON;
GO

-- ---------------------------------------------------------------------
-- Resolve the one true collision: drop eHR's Holidays (we don't use it)
-- ---------------------------------------------------------------------
IF OBJECT_ID('dbo.Holidays', 'U') IS NOT NULL
BEGIN
    PRINT '--- Dropping inherited eHR.Holidays (replaced by ves_hrms.holidays) ---';
    DROP TABLE dbo.Holidays;
END
GO

-- ---------------------------------------------------------------------
-- Helper: drop-and-recopy each ves_hrms table.
-- SELECT * INTO preserves IDENTITY but NOT the PK or unique constraints,
-- so we re-create those after the copy.
-- ---------------------------------------------------------------------

-- ============ Lookup duplicates (kept for back-compat with app endpoints) ============
-- app.py:5055,5078,5107,5112,5136 still query these by lowercase plural names.

IF OBJECT_ID('dbo.blood_groups', 'U') IS NOT NULL DROP TABLE dbo.blood_groups;
SELECT * INTO dbo.blood_groups FROM ves_hrms.dbo.blood_groups;
ALTER TABLE dbo.blood_groups ADD CONSTRAINT PK_blood_groups PRIMARY KEY (id);
PRINT 'blood_groups copied';

IF OBJECT_ID('dbo.departments', 'U') IS NOT NULL DROP TABLE dbo.departments;
SELECT * INTO dbo.departments FROM ves_hrms.dbo.departments;
ALTER TABLE dbo.departments ADD CONSTRAINT PK_departments PRIMARY KEY (id);
ALTER TABLE dbo.departments ADD CONSTRAINT UQ_departments_dept_id UNIQUE (dept_id);
PRINT 'departments copied';

IF OBJECT_ID('dbo.designations', 'U') IS NOT NULL DROP TABLE dbo.designations;
SELECT * INTO dbo.designations FROM ves_hrms.dbo.designations;
ALTER TABLE dbo.designations ADD CONSTRAINT PK_designations PRIMARY KEY (id);
ALTER TABLE dbo.designations ADD CONSTRAINT UQ_designations_id UNIQUE (designation_id);
PRINT 'designations copied';

IF OBJECT_ID('dbo.divisions', 'U') IS NOT NULL DROP TABLE dbo.divisions;
SELECT * INTO dbo.divisions FROM ves_hrms.dbo.divisions;
ALTER TABLE dbo.divisions ADD CONSTRAINT PK_divisions PRIMARY KEY (id);
ALTER TABLE dbo.divisions ADD CONSTRAINT UQ_divisions_id UNIQUE (division_id);
PRINT 'divisions copied';

IF OBJECT_ID('dbo.master_branches', 'U') IS NOT NULL DROP TABLE dbo.master_branches;
SELECT * INTO dbo.master_branches FROM ves_hrms.dbo.master_branches;
ALTER TABLE dbo.master_branches ADD CONSTRAINT PK_master_branches PRIMARY KEY (id);
PRINT 'master_branches copied';

IF OBJECT_ID('dbo.master_departments', 'U') IS NOT NULL DROP TABLE dbo.master_departments;
SELECT * INTO dbo.master_departments FROM ves_hrms.dbo.master_departments;
ALTER TABLE dbo.master_departments ADD CONSTRAINT PK_master_departments PRIMARY KEY (id);
PRINT 'master_departments copied';

IF OBJECT_ID('dbo.master_designations', 'U') IS NOT NULL DROP TABLE dbo.master_designations;
SELECT * INTO dbo.master_designations FROM ves_hrms.dbo.master_designations;
ALTER TABLE dbo.master_designations ADD CONSTRAINT PK_master_designations PRIMARY KEY (id);
PRINT 'master_designations copied';

IF OBJECT_ID('dbo.master_divisions', 'U') IS NOT NULL DROP TABLE dbo.master_divisions;
SELECT * INTO dbo.master_divisions FROM ves_hrms.dbo.master_divisions;
ALTER TABLE dbo.master_divisions ADD CONSTRAINT PK_master_divisions PRIMARY KEY (id);
PRINT 'master_divisions copied';

-- ============ Reference tables ============

IF OBJECT_ID('dbo.holidays', 'U') IS NOT NULL DROP TABLE dbo.holidays;
SELECT * INTO dbo.holidays FROM ves_hrms.dbo.holidays;
ALTER TABLE dbo.holidays ADD CONSTRAINT PK_holidays PRIMARY KEY (id);
ALTER TABLE dbo.holidays ADD CONSTRAINT UQ_holidays_date UNIQUE (holiday_date);
PRINT 'holidays copied';

-- ============ Core: users ============

IF OBJECT_ID('dbo.users', 'U') IS NOT NULL DROP TABLE dbo.users;
SELECT * INTO dbo.users FROM ves_hrms.dbo.users;
ALTER TABLE dbo.users ADD CONSTRAINT PK_users PRIMARY KEY (id);
ALTER TABLE dbo.users ADD CONSTRAINT UQ_users_username    UNIQUE (username);
ALTER TABLE dbo.users ADD CONSTRAINT UQ_users_employee_id UNIQUE (employee_id);
PRINT 'users copied';

-- ============ Transactional ============

IF OBJECT_ID('dbo.attendance', 'U') IS NOT NULL DROP TABLE dbo.attendance;
SELECT * INTO dbo.attendance FROM ves_hrms.dbo.attendance;
ALTER TABLE dbo.attendance ADD CONSTRAINT PK_attendance PRIMARY KEY (id);
PRINT 'attendance copied';

IF OBJECT_ID('dbo.attendance_regularisation', 'U') IS NOT NULL DROP TABLE dbo.attendance_regularisation;
SELECT * INTO dbo.attendance_regularisation FROM ves_hrms.dbo.attendance_regularisation;
ALTER TABLE dbo.attendance_regularisation ADD CONSTRAINT PK_attendance_regularisation PRIMARY KEY (id);
PRINT 'attendance_regularisation copied';

IF OBJECT_ID('dbo.leave_applications', 'U') IS NOT NULL DROP TABLE dbo.leave_applications;
SELECT * INTO dbo.leave_applications FROM ves_hrms.dbo.leave_applications;
ALTER TABLE dbo.leave_applications ADD CONSTRAINT PK_leave_applications PRIMARY KEY (id);
PRINT 'leave_applications copied';

IF OBJECT_ID('dbo.leave_balances', 'U') IS NOT NULL DROP TABLE dbo.leave_balances;
SELECT * INTO dbo.leave_balances FROM ves_hrms.dbo.leave_balances;
ALTER TABLE dbo.leave_balances ADD CONSTRAINT PK_leave_balances PRIMARY KEY (id);
PRINT 'leave_balances copied';

IF OBJECT_ID('dbo.leave_history', 'U') IS NOT NULL DROP TABLE dbo.leave_history;
SELECT * INTO dbo.leave_history FROM ves_hrms.dbo.leave_history;
ALTER TABLE dbo.leave_history ADD CONSTRAINT PK_leave_history PRIMARY KEY (id);
PRINT 'leave_history copied';

IF OBJECT_ID('dbo.meal_tokens', 'U') IS NOT NULL DROP TABLE dbo.meal_tokens;
SELECT * INTO dbo.meal_tokens FROM ves_hrms.dbo.meal_tokens;
ALTER TABLE dbo.meal_tokens ADD CONSTRAINT PK_meal_tokens PRIMARY KEY (id);
PRINT 'meal_tokens copied';

IF OBJECT_ID('dbo.ot_entries', 'U') IS NOT NULL DROP TABLE dbo.ot_entries;
SELECT * INTO dbo.ot_entries FROM ves_hrms.dbo.ot_entries;
ALTER TABLE dbo.ot_entries ADD CONSTRAINT PK_ot_entries PRIMARY KEY (id);
PRINT 'ot_entries copied';

IF OBJECT_ID('dbo.payroll', 'U') IS NOT NULL DROP TABLE dbo.payroll;
SELECT * INTO dbo.payroll FROM ves_hrms.dbo.payroll;
ALTER TABLE dbo.payroll ADD CONSTRAINT PK_payroll PRIMARY KEY (id);
-- ves_hrms had a composite-ish unique: payroll(employee_id, month).
-- Recreate explicitly in case the SELECT INTO target ends up empty.
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'UQ_payroll_emp_month' AND object_id = OBJECT_ID('dbo.payroll'))
    CREATE UNIQUE INDEX UQ_payroll_emp_month ON dbo.payroll (employee_id, month);
PRINT 'payroll copied';

IF OBJECT_ID('dbo.audit_logs', 'U') IS NOT NULL DROP TABLE dbo.audit_logs;
SELECT * INTO dbo.audit_logs FROM ves_hrms.dbo.audit_logs;
ALTER TABLE dbo.audit_logs ADD CONSTRAINT PK_audit_logs PRIMARY KEY (id);
PRINT 'audit_logs copied';

IF OBJECT_ID('dbo.canteen_logs', 'U') IS NOT NULL DROP TABLE dbo.canteen_logs;
SELECT * INTO dbo.canteen_logs FROM ves_hrms.dbo.canteen_logs;
ALTER TABLE dbo.canteen_logs ADD CONSTRAINT PK_canteen_logs PRIMARY KEY (id);
PRINT 'canteen_logs copied';

IF OBJECT_ID('dbo.employee_documents', 'U') IS NOT NULL DROP TABLE dbo.employee_documents;
SELECT * INTO dbo.employee_documents FROM ves_hrms.dbo.employee_documents;
ALTER TABLE dbo.employee_documents ADD CONSTRAINT PK_employee_documents PRIMARY KEY (id);
PRINT 'employee_documents copied';

IF OBJECT_ID('dbo.Punch_Tym', 'U') IS NOT NULL DROP TABLE dbo.Punch_Tym;
SELECT * INTO dbo.Punch_Tym FROM ves_hrms.dbo.Punch_Tym;
ALTER TABLE dbo.Punch_Tym ADD CONSTRAINT PK_Punch_Tym PRIMARY KEY (id);
PRINT 'Punch_Tym copied';

GO

-- ---------------------------------------------------------------------
-- Verification: rowcounts must match ves_hrms exactly
-- ---------------------------------------------------------------------
PRINT '--- Phase 2 rowcount verification ---';
SELECT 'attendance' AS tbl, (SELECT COUNT(*) FROM ves_hrms.dbo.attendance) AS src, (SELECT COUNT(*) FROM dbo.attendance) AS dst
UNION ALL SELECT 'attendance_regularisation', (SELECT COUNT(*) FROM ves_hrms.dbo.attendance_regularisation), (SELECT COUNT(*) FROM dbo.attendance_regularisation)
UNION ALL SELECT 'audit_logs',         (SELECT COUNT(*) FROM ves_hrms.dbo.audit_logs),         (SELECT COUNT(*) FROM dbo.audit_logs)
UNION ALL SELECT 'blood_groups',       (SELECT COUNT(*) FROM ves_hrms.dbo.blood_groups),       (SELECT COUNT(*) FROM dbo.blood_groups)
UNION ALL SELECT 'canteen_logs',       (SELECT COUNT(*) FROM ves_hrms.dbo.canteen_logs),       (SELECT COUNT(*) FROM dbo.canteen_logs)
UNION ALL SELECT 'departments',        (SELECT COUNT(*) FROM ves_hrms.dbo.departments),        (SELECT COUNT(*) FROM dbo.departments)
UNION ALL SELECT 'designations',       (SELECT COUNT(*) FROM ves_hrms.dbo.designations),       (SELECT COUNT(*) FROM dbo.designations)
UNION ALL SELECT 'divisions',          (SELECT COUNT(*) FROM ves_hrms.dbo.divisions),          (SELECT COUNT(*) FROM dbo.divisions)
UNION ALL SELECT 'employee_documents', (SELECT COUNT(*) FROM ves_hrms.dbo.employee_documents), (SELECT COUNT(*) FROM dbo.employee_documents)
UNION ALL SELECT 'holidays',           (SELECT COUNT(*) FROM ves_hrms.dbo.holidays),           (SELECT COUNT(*) FROM dbo.holidays)
UNION ALL SELECT 'leave_applications', (SELECT COUNT(*) FROM ves_hrms.dbo.leave_applications), (SELECT COUNT(*) FROM dbo.leave_applications)
UNION ALL SELECT 'leave_balances',     (SELECT COUNT(*) FROM ves_hrms.dbo.leave_balances),     (SELECT COUNT(*) FROM dbo.leave_balances)
UNION ALL SELECT 'leave_history',      (SELECT COUNT(*) FROM ves_hrms.dbo.leave_history),      (SELECT COUNT(*) FROM dbo.leave_history)
UNION ALL SELECT 'master_branches',     (SELECT COUNT(*) FROM ves_hrms.dbo.master_branches),     (SELECT COUNT(*) FROM dbo.master_branches)
UNION ALL SELECT 'master_departments',  (SELECT COUNT(*) FROM ves_hrms.dbo.master_departments),  (SELECT COUNT(*) FROM dbo.master_departments)
UNION ALL SELECT 'master_designations', (SELECT COUNT(*) FROM ves_hrms.dbo.master_designations), (SELECT COUNT(*) FROM dbo.master_designations)
UNION ALL SELECT 'master_divisions',    (SELECT COUNT(*) FROM ves_hrms.dbo.master_divisions),    (SELECT COUNT(*) FROM dbo.master_divisions)
UNION ALL SELECT 'meal_tokens',        (SELECT COUNT(*) FROM ves_hrms.dbo.meal_tokens),        (SELECT COUNT(*) FROM dbo.meal_tokens)
UNION ALL SELECT 'ot_entries',         (SELECT COUNT(*) FROM ves_hrms.dbo.ot_entries),         (SELECT COUNT(*) FROM dbo.ot_entries)
UNION ALL SELECT 'payroll',            (SELECT COUNT(*) FROM ves_hrms.dbo.payroll),            (SELECT COUNT(*) FROM dbo.payroll)
UNION ALL SELECT 'Punch_Tym',          (SELECT COUNT(*) FROM ves_hrms.dbo.Punch_Tym),          (SELECT COUNT(*) FROM dbo.Punch_Tym)
UNION ALL SELECT 'users',              (SELECT COUNT(*) FROM ves_hrms.dbo.users),              (SELECT COUNT(*) FROM dbo.users);
GO

PRINT '--- Phase 2 complete. Every (src, dst) must match. ---';
