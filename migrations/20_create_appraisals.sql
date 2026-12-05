-- Module C: Appraisal Module.
--
-- HR-driven per-employee appraisal records. Auto-computed After Salary from
-- Before Salary * (1 + appraisal_pct), but HR can override.
--
-- Rating scale (5-level labeled, per user decision 2026-05-22):
--   5 = Outstanding
--   4 = Exceeds Expectations
--   3 = Meets Expectations
--   2 = Below Expectations
--   1 = Unsatisfactory
--
-- Status: 'Draft' (editable) | 'Final' (locked; only Admin/MD reopen).

USE gla_hr_master;
GO

IF OBJECT_ID('dbo.appraisal_records', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.appraisal_records (
        id               INT IDENTITY(1,1) PRIMARY KEY,
        employee_id      NVARCHAR(50) NOT NULL,
        review_date      DATE NOT NULL,
        reviewer_name    NVARCHAR(150) NOT NULL,
        rating           INT NOT NULL,                  -- 1..5
        rating_label     NVARCHAR(50),                  -- denormalised for grid display
        appraisal_pct    DECIMAL(7,5) NOT NULL,         -- e.g. 0.10 = 10%
        before_salary    DECIMAL(14,2) NOT NULL,
        after_salary     DECIMAL(14,2) NOT NULL,
        comments         NVARCHAR(MAX),
        status           NVARCHAR(20) NOT NULL DEFAULT 'Draft',
        created_by       NVARCHAR(50),
        created_at       DATETIME2 DEFAULT GETDATE(),
        updated_at       DATETIME2 DEFAULT GETDATE(),
        CONSTRAINT chk_appraisal_rating CHECK (rating BETWEEN 1 AND 5),
        CONSTRAINT chk_appraisal_status CHECK (status IN ('Draft', 'Final'))
    );
    CREATE INDEX ix_appraisal_records_emp ON dbo.appraisal_records(employee_id, review_date DESC);
    PRINT 'created dbo.appraisal_records';
END
ELSE
    PRINT 'dbo.appraisal_records already exists';
GO

PRINT '--- appraisal_records row count ---';
SELECT COUNT(*) AS n FROM dbo.appraisal_records;
GO
