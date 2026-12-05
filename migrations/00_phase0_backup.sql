-- =====================================================================
-- Phase 0: Backup eHR and ves_hrms (NON-DESTRUCTIVE)
-- =====================================================================
-- Run as sa from SSMS or sqlcmd. Creates two .bak files.
-- These backups are the rollback safety net for everything that follows.
--
-- Adjust paths for your machine if D:\Backups doesn't exist
-- (the script creates it if you run the xp_cmdshell line; otherwise
-- mkdir manually first).
-- =====================================================================

USE master;
GO

-- D:\Backups is expected to exist already (created out-of-band).

PRINT '--- Backing up eHR ---';
BACKUP DATABASE eHR
  TO DISK = 'D:\Backups\eHR_pre_migration_2026-04-30.bak'
  WITH CHECKSUM, INIT,
       NAME = 'eHR full pre-migration', STATS = 10;
GO

PRINT '--- Backing up ves_hrms ---';
BACKUP DATABASE ves_hrms
  TO DISK = 'D:\Backups\ves_hrms_pre_migration_2026-04-30.bak'
  WITH CHECKSUM, INIT,
       NAME = 'ves_hrms full pre-migration', STATS = 10;
GO

-- Verify both backups are readable
PRINT '--- Verifying backup integrity ---';
RESTORE VERIFYONLY FROM DISK = 'D:\Backups\eHR_pre_migration_2026-04-30.bak';
RESTORE VERIFYONLY FROM DISK = 'D:\Backups\ves_hrms_pre_migration_2026-04-30.bak';
GO

-- Snapshot baseline row counts for post-migration assertions
PRINT '--- Baseline rowcounts (record these) ---';
SELECT 'eHR.Employee'         AS tbl, COUNT(*) AS rows_now FROM eHR.dbo.Employee
UNION ALL SELECT 'eHR.Eview',           COUNT(*) FROM eHR.dbo.Eview
UNION ALL SELECT 'eHR.EmployeeCompany', COUNT(*) FROM eHR.dbo.EmployeeCompany
UNION ALL SELECT 'eHR.Department',      COUNT(*) FROM eHR.dbo.Department
UNION ALL SELECT 'eHR.designation',     COUNT(*) FROM eHR.dbo.designation
UNION ALL SELECT 'eHR.Shift',           COUNT(*) FROM eHR.dbo.Shift
UNION ALL SELECT 'eHR.Category',        COUNT(*) FROM eHR.dbo.Category
UNION ALL SELECT 'eHR.Division',        COUNT(*) FROM eHR.dbo.Division
UNION ALL SELECT 'ves_hrms.users',      COUNT(*) FROM ves_hrms.dbo.users
UNION ALL SELECT 'ves_hrms.attendance', COUNT(*) FROM ves_hrms.dbo.attendance
UNION ALL SELECT 'ves_hrms.leave_applications', COUNT(*) FROM ves_hrms.dbo.leave_applications
UNION ALL SELECT 'ves_hrms.leave_balances',     COUNT(*) FROM ves_hrms.dbo.leave_balances
UNION ALL SELECT 'ves_hrms.leave_history',      COUNT(*) FROM ves_hrms.dbo.leave_history
UNION ALL SELECT 'ves_hrms.payroll',    COUNT(*) FROM ves_hrms.dbo.payroll
UNION ALL SELECT 'ves_hrms.audit_logs', COUNT(*) FROM ves_hrms.dbo.audit_logs
UNION ALL SELECT 'ves_hrms.holidays',   COUNT(*) FROM ves_hrms.dbo.holidays
UNION ALL SELECT 'ves_hrms.departments',  COUNT(*) FROM ves_hrms.dbo.departments
UNION ALL SELECT 'ves_hrms.designations', COUNT(*) FROM ves_hrms.dbo.designations
UNION ALL SELECT 'ves_hrms.divisions',    COUNT(*) FROM ves_hrms.dbo.divisions
UNION ALL SELECT 'ves_hrms.blood_groups', COUNT(*) FROM ves_hrms.dbo.blood_groups;
GO

PRINT '--- Phase 0 complete. Save the rowcounts above as baseline. ---';
