-- Sync the denormalized text columns on users to match the canonical
-- post-migration values from Eview. Without this, filters on
-- /api/hr/employees/search?department=... break for renamed departments
-- (e.g. NPD -> "NPD & Design") because users.department still holds the
-- old name.
--
-- Sets four columns from Eview:
--   users.department        <- Eview.vDepartment   (new dept names)
--   users.position          <- Eview.vDesignation  (used as designation filter)
--   users.division          <- Eview.vDivision     (was holding stale ID '13')
--   users.employee_category <- Eview.vCategory     (Staff / WorkMen / etc.)
--
-- Joins on vEmpNo (Eview) = users.employee_id. Only updates Employee-role
-- rows that have a matching Eview entry; admin/HR rows are left alone.

USE gla_hr_master;
GO

PRINT '--- Before sync: distinct values on users (Employee role) ---';
SELECT 'department'  AS col, vDepartment AS sample_value FROM Eview ev JOIN users u ON u.employee_id = ev.vEmpNo WHERE u.role='Employee' GROUP BY vDepartment HAVING COUNT(*)>0;

UPDATE u
SET u.department        = ev.vDepartment,
    u.position          = ev.vDesignation,
    u.division          = ev.vDivision,
    u.employee_category = ev.vCategory
FROM dbo.users u
JOIN dbo.Eview ev ON ev.vEmpNo = u.employee_id
WHERE u.role = 'Employee';
PRINT 'Updated users (Employee role) from Eview';

PRINT '--- After sync: users.department distinct values ---';
SELECT department, COUNT(*) AS n FROM users WHERE role='Employee' GROUP BY department ORDER BY department;

PRINT '--- After sync: users.employee_category distinct values ---';
SELECT employee_category, COUNT(*) AS n FROM users WHERE role='Employee' GROUP BY employee_category ORDER BY employee_category;

PRINT '--- After sync: users.division distinct values ---';
SELECT division, COUNT(*) AS n FROM users WHERE role='Employee' GROUP BY division ORDER BY division;

PRINT '--- After sync: users.position distinct values (top 20) ---';
SELECT TOP 20 position, COUNT(*) AS n FROM users WHERE role='Employee' GROUP BY position ORDER BY n DESC;
GO
