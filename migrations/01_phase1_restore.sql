-- =====================================================================
-- Phase 1: Restore eHR backup as gla_hr_master (NEW DB, originals untouched)
-- =====================================================================
-- Run after Phase 0 backups complete. eHR's data files use names like
-- 'eHR' and 'eHR_log' internally (the LOGICAL FILE NAMES) - we keep
-- those logical names and only change the PHYSICAL paths so the new DB
-- gets its own .mdf / .ldf files.
--
-- IMPORTANT: adjust the MOVE paths to match where SQL Server stores
-- data files on your machine. Default for SQLEXPRESS is usually:
--   C:\Program Files\Microsoft SQL Server\MSSQL15.SQLEXPRESS\MSSQL\DATA\
-- =====================================================================

USE master;
GO

-- Discover eHR's actual logical file names (uncomment to check first)
-- RESTORE FILELISTONLY FROM DISK = 'D:\Backups\eHR_pre_migration_2026-04-30.bak';
-- GO

-- Drop any partial/abandoned previous attempt
IF EXISTS (SELECT 1 FROM sys.databases WHERE name = 'gla_hr_master')
BEGIN
    PRINT '--- Dropping existing gla_hr_master ---';
    ALTER DATABASE gla_hr_master SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
    DROP DATABASE gla_hr_master;
END
GO

PRINT '--- Restoring eHR backup as gla_hr_master to D:\SQLData ---';
-- eHR's log file is ~130GB allocated, won't fit on C:. Force D:\SQLData.
RESTORE DATABASE gla_hr_master
  FROM DISK = N'D:\Backups\eHR_pre_migration_2026-04-30.bak'
  WITH MOVE N'eHR'     TO N'D:\SQLData\gla_hr_master.mdf',
       MOVE N'eHR_log' TO N'D:\SQLData\gla_hr_master_log.ldf',
       RECOVERY, REPLACE, STATS = 10;
GO

-- Shrink the over-allocated log (eHR's was 130GB allocated for ~128GB used).
-- We don't need that much. Switch to SIMPLE recovery first so the log
-- can actually shrink, then SHRINKFILE to 256MB.
PRINT '--- Switching gla_hr_master to SIMPLE recovery and shrinking log ---';
ALTER DATABASE gla_hr_master SET RECOVERY SIMPLE;
USE gla_hr_master;
DBCC SHRINKFILE (N'eHR_log', 256);
GO

-- Verify restore succeeded and matches original eHR rowcounts
PRINT '--- Verifying gla_hr_master vs eHR baselines ---';
SELECT 'Employee'         AS tbl, (SELECT COUNT(*) FROM eHR.dbo.Employee)         AS ehr_count, (SELECT COUNT(*) FROM gla_hr_master.dbo.Employee)         AS new_count
UNION ALL SELECT 'Eview',           (SELECT COUNT(*) FROM eHR.dbo.Eview),           (SELECT COUNT(*) FROM gla_hr_master.dbo.Eview)
UNION ALL SELECT 'EmployeeCompany', (SELECT COUNT(*) FROM eHR.dbo.EmployeeCompany), (SELECT COUNT(*) FROM gla_hr_master.dbo.EmployeeCompany)
UNION ALL SELECT 'Department',      (SELECT COUNT(*) FROM eHR.dbo.Department),      (SELECT COUNT(*) FROM gla_hr_master.dbo.Department)
UNION ALL SELECT 'designation',     (SELECT COUNT(*) FROM eHR.dbo.designation),     (SELECT COUNT(*) FROM gla_hr_master.dbo.designation)
UNION ALL SELECT 'Shift',           (SELECT COUNT(*) FROM eHR.dbo.Shift),           (SELECT COUNT(*) FROM gla_hr_master.dbo.Shift)
UNION ALL SELECT 'Category',        (SELECT COUNT(*) FROM eHR.dbo.Category),        (SELECT COUNT(*) FROM gla_hr_master.dbo.Category)
UNION ALL SELECT 'Division',        (SELECT COUNT(*) FROM eHR.dbo.Division),        (SELECT COUNT(*) FROM gla_hr_master.dbo.Division);
GO

PRINT '--- Phase 1 complete. Every (ehr_count, new_count) pair must match. ---';
