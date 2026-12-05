-- Req 4 — Hostel master should show only the 2 hostels from the Excel.
-- The Hostel table (Deeproots) has no Live column; add one so we can retire
-- the 4 existing hostels without breaking any FK that references them, then
-- insert the 2 Excel hostels as the only Live=1 rows.

USE gla_hr_master;
GO

IF COL_LENGTH('dbo.Hostel', 'Live') IS NULL
BEGIN
    ALTER TABLE dbo.Hostel ADD Live INT NOT NULL DEFAULT 1;
    PRINT 'added Live column to Hostel';
END
GO

-- Retire all existing hostels (kept in table for FK safety, hidden from dropdown)
UPDATE dbo.Hostel SET Live = 0;
GO

-- Insert the 2 Excel hostels if not already present (idempotent on vHostel)
IF NOT EXISTS (SELECT 1 FROM dbo.Hostel WHERE LTRIM(RTRIM(vHostel)) = 'Boys Hostel - Kaduvettipalayam')
    INSERT INTO dbo.Hostel (vHostel, Live) VALUES ('Boys Hostel - Kaduvettipalayam', 1);
ELSE
    UPDATE dbo.Hostel SET Live = 1 WHERE LTRIM(RTRIM(vHostel)) = 'Boys Hostel - Kaduvettipalayam';

IF NOT EXISTS (SELECT 1 FROM dbo.Hostel WHERE LTRIM(RTRIM(vHostel)) = 'Boys Hostel - VES')
    INSERT INTO dbo.Hostel (vHostel, Live) VALUES ('Boys Hostel - VES', 1);
ELSE
    UPDATE dbo.Hostel SET Live = 1 WHERE LTRIM(RTRIM(vHostel)) = 'Boys Hostel - VES';
GO

PRINT '--- Hostel rows after fix ---';
SELECT nHostel_id, vHostel, Live FROM dbo.Hostel ORDER BY Live DESC, vHostel;
GO
