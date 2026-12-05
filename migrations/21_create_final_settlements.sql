-- Module D: Full and Final Settlement.
--
-- Stores a frozen snapshot of an employee's F&F when HR computes it.
-- Re-opening (recomputing) creates a new draft; finalized rows are read-only.
--
-- Components per HR clarifications (2026-05-22):
--   Pending Salary    = (Monthly Gross / 26) * days_worked_in_resignation_month
--   Pending Bonus     = sum over bonus_breakdown_json:
--                         - Full FY rows: completed FYs since hire (8.33% bonus + ex_gratia%)
--                         - Pro-rated FY: current incomplete FY (months_worked * monthly bonus)
--   EL Encashment     = unused_EL_days * (Monthly Gross / 26)
--   Net Payable       = Salary + Bonus + EL - debits + refund
--
-- Status: 'Draft' | 'Approved' | 'Paid' (terminal).

USE gla_hr_master;
GO

IF OBJECT_ID('dbo.final_settlements', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.final_settlements (
        id                       INT IDENTITY(1,1) PRIMARY KEY,
        employee_id              NVARCHAR(50) NOT NULL,
        resignation_date         DATE NOT NULL,
        last_working_date        DATE NOT NULL,

        -- Pending Salary inputs + result
        monthly_gross            DECIMAL(14,2) NOT NULL,
        days_worked              DECIMAL(5,2)  NOT NULL,
        pending_salary           DECIMAL(14,2) NOT NULL,

        -- Pending Bonus (breakdown stored as JSON)
        bonus_breakdown_json     NVARCHAR(MAX),
        pending_bonus_total      DECIMAL(14,2) NOT NULL,

        -- EL Encashment
        unused_el_days           DECIMAL(7,2)  NOT NULL,
        el_encashment            DECIMAL(14,2) NOT NULL,

        -- Deductions / Refunds
        id_card_debit            DECIMAL(14,2) NOT NULL DEFAULT 0,
        uniform_debit            DECIMAL(14,2) NOT NULL DEFAULT 0,
        other_debit              DECIMAL(14,2) NOT NULL DEFAULT 0,
        refund_amount            DECIMAL(14,2) NOT NULL DEFAULT 0,

        net_payable              DECIMAL(14,2) NOT NULL,

        status                   NVARCHAR(20)  NOT NULL DEFAULT 'Draft',
        notes                    NVARCHAR(MAX),
        created_by               NVARCHAR(50),
        created_at               DATETIME2 DEFAULT GETDATE(),
        updated_at               DATETIME2 DEFAULT GETDATE(),

        CONSTRAINT chk_ff_status CHECK (status IN ('Draft', 'Approved', 'Paid'))
    );
    CREATE INDEX ix_ff_emp ON dbo.final_settlements(employee_id, resignation_date DESC);
    PRINT 'created dbo.final_settlements';
END
ELSE
    PRINT 'dbo.final_settlements already exists';
GO

PRINT '--- final_settlements row count ---';
SELECT COUNT(*) AS n FROM dbo.final_settlements;
GO
