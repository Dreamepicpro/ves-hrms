-- Req 3 — store Gross + CTC on users so the Employee Master form round-trips
-- (HR enters Gross; the rest is derived). salary/net_pay/pf_contribution/
-- esi_contribution/salary_per_hour already exist and hold the derived values.

USE gla_hr_master;
GO

IF COL_LENGTH('dbo.users', 'gross_salary') IS NULL
BEGIN
    ALTER TABLE dbo.users ADD gross_salary DECIMAL(14,2) NULL;
    PRINT 'added users.gross_salary';
END
GO

IF COL_LENGTH('dbo.users', 'ctc') IS NULL
BEGIN
    ALTER TABLE dbo.users ADD ctc DECIMAL(14,2) NULL;
    PRINT 'added users.ctc';
END
GO

PRINT 'done';
GO
