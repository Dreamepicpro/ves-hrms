-- Module A: Date-range shift allocation.
--
-- Creates a new app-specific table dbo.shift_allocations. The existing
-- AllocatedShifts table (Deeproots/eHR, 0 rows) was inspected but has too
-- many batch-oriented NOT NULL columns (DOFF, OTCon, nHalfDay, RLive, etc.)
-- to cleanly overload for per-employee date-ranged scheduling.
--
-- Each row records: "employee X had shift Y from start_date to end_date".
-- end_date NULL = open-ended (employee is on this shift until further notice).
-- The most recent row whose [start_date, end_date|infinity] contains a given
-- date is the effective shift for that date.

USE gla_hr_master;
GO

IF OBJECT_ID('dbo.shift_allocations', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.shift_allocations (
        id            INT IDENTITY(1,1) PRIMARY KEY,
        employee_id   NVARCHAR(50) NOT NULL,
        shift_id      INT NOT NULL,
        shift_name    NVARCHAR(100) NOT NULL,
        start_date    DATE NOT NULL,
        end_date      DATE NULL,
        notes         NVARCHAR(500),
        created_by    NVARCHAR(50),
        created_at    DATETIME2 DEFAULT GETDATE(),
        updated_at    DATETIME2 DEFAULT GETDATE(),
        CONSTRAINT chk_date_range CHECK (end_date IS NULL OR end_date >= start_date)
    );
    CREATE INDEX ix_shift_alloc_emp ON dbo.shift_allocations(employee_id, start_date DESC);
    CREATE INDEX ix_shift_alloc_range ON dbo.shift_allocations(start_date, end_date);
    PRINT 'created dbo.shift_allocations';
END
ELSE
    PRINT 'dbo.shift_allocations already exists';
GO

PRINT '--- shift_allocations row count ---';
SELECT COUNT(*) AS n FROM dbo.shift_allocations;
GO
