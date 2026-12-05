-- Module B: Bonus Module storage.
--
-- One row per (employee, financial_year). Records the inputs HR entered
-- (Ex Gratia %, Eligibility %) AND the computed amounts derived from
-- ESalary.nEarned summed over April–March of the FY.
--
-- Bonus % is fixed at 8.33% per HR clarifications (not editable).
-- Ex Gratia % is HR-entered per employee.
-- Eligibility % is HR-entered per employee (e.g. 1.0 = 100%, 0.75 = 75%).
--
-- Status: 'Draft' (editable) | 'Paid' (locked) | 'Cancelled'.

USE gla_hr_master;
GO

IF OBJECT_ID('dbo.bonus_payments', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.bonus_payments (
        id              INT IDENTITY(1,1) PRIMARY KEY,
        employee_id     NVARCHAR(50) NOT NULL,
        fy_start_year   INT NOT NULL,                 -- e.g. 2025 means FY 2025-26 (Apr 2025 – Mar 2026)
        earned_gross    DECIMAL(14,2) NOT NULL,       -- SUM(ESalary.nEarned) Apr-Mar of FY
        bonus_pct       DECIMAL(7,5) NOT NULL DEFAULT 0.0833,  -- fixed 8.33%
        ex_gratia_pct   DECIMAL(7,5) NOT NULL DEFAULT 0,       -- HR-entered
        bonus_amount    DECIMAL(14,2) NOT NULL,
        ex_gratia_amt   DECIMAL(14,2) NOT NULL,
        total_amount    DECIMAL(14,2) NOT NULL,       -- bonus_amount + ex_gratia_amt
        eligibility_pct DECIMAL(7,5) NOT NULL DEFAULT 1.0,
        net_amount      DECIMAL(14,2) NOT NULL,       -- total_amount * eligibility_pct
        status          NVARCHAR(20) NOT NULL DEFAULT 'Draft',
        notes           NVARCHAR(500),
        created_by      NVARCHAR(50),
        created_at      DATETIME2 DEFAULT GETDATE(),
        updated_at      DATETIME2 DEFAULT GETDATE(),
        CONSTRAINT uq_bonus_emp_fy UNIQUE (employee_id, fy_start_year),
        CONSTRAINT chk_bonus_status CHECK (status IN ('Draft', 'Paid', 'Cancelled'))
    );
    CREATE INDEX ix_bonus_fy ON dbo.bonus_payments(fy_start_year, status);
    PRINT 'created dbo.bonus_payments';
END
ELSE
    PRINT 'dbo.bonus_payments already exists';
GO

PRINT '--- bonus_payments row count ---';
SELECT COUNT(*) AS n FROM dbo.bonus_payments;
GO
