-- Pre-existing gap in ves_hrms: system_settings table referenced by the
-- /api/admin/settings endpoint and engine/Email_config.py was never created.
-- Create + seed it now in gla_hr_master so the HR Settings tab works.

USE gla_hr_master;
GO

IF OBJECT_ID('dbo.system_settings', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.system_settings (
        id            INT IDENTITY(1,1) PRIMARY KEY,
        setting_key   NVARCHAR(100) UNIQUE NOT NULL,
        setting_value NVARCHAR(MAX),
        description   NVARCHAR(500),
        updated_at    DATETIME2 DEFAULT GETDATE()
    );
    PRINT 'created dbo.system_settings';
END
ELSE
    PRINT 'dbo.system_settings already exists';
GO

-- Seed defaults from SCHEMA_SQLSERVER.sql, only if not already present
DECLARE @seed TABLE (k NVARCHAR(100), v NVARCHAR(MAX), d NVARCHAR(500));
INSERT INTO @seed VALUES
    ('company_name',            'GLA HR Applications', 'Company name'),
    ('smtp_host',               '',                    'SMTP server host'),
    ('smtp_port',               '587',                 'SMTP server port'),
    ('smtp_email',              '',                    'SMTP email address'),
    ('smtp_password',           '',                    'SMTP password (encrypted)'),
    ('working_days_per_month',  '26',                  'Standard working days per month'),
    ('grace_period_minutes',    '15',                  'Late grace period in minutes'),
    ('office_start_time',       '09:00',               'Office start time'),
    ('office_end_time',         '18:00',               'Office end time');

INSERT INTO dbo.system_settings (setting_key, setting_value, description)
SELECT s.k, s.v, s.d
FROM @seed s
WHERE NOT EXISTS (
    SELECT 1 FROM dbo.system_settings ss WHERE ss.setting_key = s.k
);
GO

SELECT setting_key, setting_value, description FROM dbo.system_settings ORDER BY setting_key;
GO
