# Quick Testing Guide - Deeproots OT Implementation

## ✅ Implementation Status
All Deeproots methodology implemented successfully on January 6, 2025.

---

## 🚀 Quick Start Testing

### Test 1: Verify Shift Data (2 minutes)
```sql
-- Run in SQL Server Management Studio (eHR database)
SELECT 
    nShift_id,
    vShift,
    vFrm as start_time,
    vTo as end_time,
    nHrs as shift_hours,
    nOTAft as ot_threshold_mins,
    CAST(nOTAft AS FLOAT) / 60.0 as ot_threshold_hours
FROM Shift
WHERE nShiftType IS NOT NULL
ORDER BY nShift_id
```

**Expected**: Should see shifts with correct data
```
ID | Name           | Start | End   | Hours | OT Mins | OT Hours
2  | General Shift  | 08:00 | 16:30 | 8.30  | 480     | 8.00
3  | Night Shift    | 20:00 | 04:00 | 8.00  | 480     | 8.00
```

✅ **Pass if**: All shifts have nHrs and nOTAft values  
❌ **Fail if**: Columns missing or NULL values

---

### Test 2: Check Employee Shift Assignments (2 minutes)
```sql
-- Check some employees have shifts assigned
SELECT TOP 10
    vEmpNo as emp_id,
    vEName as emp_name,
    nSid as shift_id
FROM Eview
WHERE nSid IS NOT NULL
```

**Expected**: List of employees with shift IDs
```
3148 | John Doe    | 2
3149 | Jane Smith  | 2
3150 | Bob Wilson  | 3
```

✅ **Pass if**: Employees have nSid assigned  
❌ **Fail if**: All nSid are NULL → Need to assign shifts in Shift Allocation

---

### Test 3: Verify Punch Device Data (3 minutes)
```sql
-- Check if punch data exists (etimetracklite1 database)
SELECT TOP 20
    UserId as emp_id,
    LogDate as punch_time,
    CASE Direction WHEN 0 THEN 'IN' ELSE 'OUT' END as punch_type
FROM DeviceLogs_12_2025
WHERE CAST(LogDate as DATE) = '2025-12-15'  -- Change to recent date
ORDER BY UserId, LogDate
```

**Expected**: Punch records like:
```
3148 | 2025-12-15 08:05:00 | IN
3148 | 2025-12-15 17:30:00 | OUT
3149 | 2025-12-15 08:10:00 | IN
3149 | 2025-12-15 16:45:00 | OUT
```

✅ **Pass if**: Records exist with Direction 0 (IN) and 1 (OUT)  
❌ **Fail if**: Table doesn't exist → Check biometric device connection

---

### Test 4: Run Punch Sync Script (5 minutes)

#### Option A: Sync Single Day
```powershell
cd d:\HRApplicaiton\GLA_HR_Applications
python sync_punch_ot.py 2025-12-15
```

#### Option B: Sync Entire Month
```powershell
python sync_punch_ot.py 2025 12
```

**Expected Output**:
```
Syncing punch data for 2025-12-15...
Connected to etimetracklite1 database
Found table: DeviceLogs_12_2025
Fetched 87 punch records for 2025-12-15

Processing employee 3148...
  Punch IN:  2025-12-15 08:05:00
  Punch OUT: 2025-12-15 17:30:00
  Hours Worked: 9.42
  Shift: General Shift (8.0 hrs OT threshold)
  OT Hours: 1.42
  ✅ Saved to attendance

Processing employee 3149...
  Punch IN:  2025-12-15 08:10:00
  Punch OUT: 2025-12-15 16:45:00
  Hours Worked: 8.58
  Shift: General Shift (8.0 hrs OT threshold)
  OT Hours: 0.58
  ✅ Saved to attendance

==============================
✅ Sync completed successfully
==============================
Processed: 45 employees
OT Calculated: 12 employees
Errors: 0
```

✅ **Pass if**: Processed > 0, Errors = 0  
❌ **Fail if**: Errors > 0 → Check error messages

---

### Test 5: Verify Synced Data (2 minutes)
```sql
-- Check local attendance table (ves_hrms database)
SELECT 
    employee_id,
    date,
    clock_in,
    clock_out,
    hours_worked,
    ROUND(hours_worked - 8, 2) as ot_hours,
    status
FROM attendance
WHERE date = '2025-12-15'
  AND hours_worked > 8
ORDER BY hours_worked DESC
```

**Expected**:
```
Emp ID | Date       | Clock In   | Clock Out  | Hours | OT   | Status
3148   | 2025-12-15 | 08:05:00   | 17:30:00   | 9.42  | 1.42 | present
3149   | 2025-12-15 | 08:10:00   | 16:45:00   | 8.58  | 0.58 | present
```

✅ **Pass if**: hours_worked = (clock_out - clock_in) matches actual time  
❌ **Fail if**: Data missing or hours incorrect

---

### Test 6: UI Testing - Payroll Tab (5 minutes)

1. **Start the application**:
   ```powershell
   cd d:\HRApplicaiton\GLA_HR_Applications
   python app.py
   ```

2. **Login to HR Dashboard**:
   - URL: http://localhost:5000
   - Login as HR user
   - Navigate to: **Payroll Management** tab

3. **Select Month**:
   - Month dropdown: "December 2025"
   - Click "Load Data" or wait for auto-load

4. **Click "Sync Punch & OT" Button**:
   - Purple button in header next to title
   - Confirm dialog should appear

5. **Verify Results**:
   ```
   ✅ Punch Sync Completed!
   
   📊 Records Processed: 45
   ⚡ OT Calculated: 12
   📅 Days Synced: 31
   ❌ Errors: 0
   ```

6. **Check Payroll Table**:
   - Should show employees with OT hours
   - OT Pay column should have values
   - Data auto-refreshes after sync

✅ **Pass if**: Sync completes, data shows in table  
❌ **Fail if**: Error message or no data updates

---

## 🔍 Detailed OT Verification

### Manual OT Calculation Check
Let's verify OT is calculated correctly for employee 3148:

**1. Get Employee's Shift Data**:
```sql
SELECT 
    e.vEmpNo,
    e.vEName,
    s.vShift,
    s.nHrs as shift_hours,
    s.nOTAft as ot_threshold_mins,
    CAST(s.nOTAft AS FLOAT) / 60.0 as ot_threshold_hours
FROM Eview e
JOIN Shift s ON e.nSid = s.nShift_id
WHERE e.vEmpNo = '3148'
```

Result:
```
Emp: 3148 | John Doe | General Shift | 8.3 hrs | 480 mins | 8.0 hrs
```

**2. Get Punch Records**:
```sql
SELECT 
    employee_id,
    clock_in,
    clock_out,
    hours_worked
FROM attendance
WHERE employee_id = '3148'
  AND date = '2025-12-15'
```

Result:
```
Clock In:  08:05:00
Clock Out: 17:30:00
Hours Worked: 9.42 hours
```

**3. Manual Calculation**:
```
Clock Out - Clock In = 17:30 - 08:05 = 9 hours 25 minutes = 9.42 hours ✅
OT Threshold = 8.0 hours (from shift nOTAft)
OT Hours = 9.42 - 8.0 = 1.42 hours ✅
```

**4. Verify in Database**:
```sql
SELECT 
    a.employee_id,
    a.hours_worked,
    CAST(s.nOTAft AS FLOAT) / 60.0 as ot_threshold,
    a.hours_worked - (CAST(s.nOTAft AS FLOAT) / 60.0) as calculated_ot
FROM attendance a
JOIN Eview e ON a.employee_id = e.vEmpNo
JOIN Shift s ON e.nSid = s.nShift_id
WHERE a.employee_id = '3148'
  AND a.date = '2025-12-15'
```

✅ **Pass if**: calculated_ot matches manual calculation  
❌ **Fail if**: OT is using wrong threshold (like 8.3 shift hours instead of 8.0 threshold)

---

## 🐛 Common Issues & Quick Fixes

### Issue 1: "Column 'nhrs' not found"
**Cause**: Old code using wrong column name  
**Fix**: Already fixed in app.py (use `nHrs` not `nhrs`)  
**Verify**: Frontend rebuild completed ✅

---

### Issue 2: OT always showing 0
**Check**:
```sql
-- Are employees assigned to shifts?
SELECT COUNT(*) as no_shift_count
FROM Eview
WHERE nSid IS NULL
```

**Fix**: Assign shifts in Shift Allocation tab

---

### Issue 3: No punch data found
**Check**:
```sql
-- Does DeviceLogs table exist for the month?
SELECT TABLE_NAME
FROM etimetracklite1.INFORMATION_SCHEMA.TABLES
WHERE TABLE_NAME LIKE 'DeviceLogs_12_%'
```

**Fix**: 
- Verify biometric device is uploading data
- Check device connection to etimetracklite1 database
- Ensure table naming: DeviceLogs_MM_YYYY

---

### Issue 4: Sync button disabled
**Cause**: No month selected  
**Fix**: Select month from dropdown first

---

### Issue 5: Wrong OT threshold
**Debug**:
```python
# In sync_punch_ot.py, add print statements:
print(f"Shift nOTAft: {ot_threshold_mins} minutes")
print(f"OT Threshold: {ot_threshold_hours} hours")
print(f"Hours worked: {hours_worked}")
print(f"OT calculated: {ot_hours}")
```

**Expected**: nOTAft should be 480 mins = 8.0 hours (not shift hours 8.3)

---

## 📊 Test Data Examples

### Example 1: Regular OT
```
Employee: 3148
Shift: General (8.3 hrs, OT after 8.0 hrs)
Punch: 08:00 - 18:00 (10 hours)
OT: 10 - 8 = 2 hours ✅
```

### Example 2: No OT
```
Employee: 3149
Shift: General (8.3 hrs, OT after 8.0 hrs)
Punch: 08:00 - 16:00 (8 hours)
OT: 8 - 8 = 0 hours ✅
```

### Example 3: Minimal OT
```
Employee: 3150
Shift: General (8.3 hrs, OT after 8.0 hrs)
Punch: 08:00 - 16:30 (8.5 hours)
OT: 8.5 - 8 = 0.5 hours ✅
```

### Example 4: Night Shift
```
Employee: 3151
Shift: Night (8.0 hrs, OT after 8.0 hrs)
Punch: 20:00 - 05:00 (9 hours)
OT: 9 - 8 = 1 hour ✅
```

---

## 📝 Test Report Template

Copy this to document your testing:

```
===========================================
DEEPROOTS OT IMPLEMENTATION TEST REPORT
===========================================
Date: [Fill in]
Tester: [Fill in]

Test 1: Shift Data Verification
[ ] Pass  [ ] Fail
Notes: _________________________________

Test 2: Employee Shift Assignments  
[ ] Pass  [ ] Fail
Notes: _________________________________

Test 3: Punch Device Data
[ ] Pass  [ ] Fail
Notes: _________________________________

Test 4: Punch Sync Script
[ ] Pass  [ ] Fail
Records Processed: _____
OT Calculated: _____
Errors: _____
Notes: _________________________________

Test 5: Synced Data Verification
[ ] Pass  [ ] Fail
Notes: _________________________________

Test 6: UI Testing
[ ] Pass  [ ] Fail
Notes: _________________________________

OT Verification (Manual Calc vs System):
Employee ID: ______
Manual OT: _____ hours
System OT: _____ hours
[ ] Match  [ ] Mismatch

Overall Result:
[ ] All tests passed - Ready for production
[ ] Some tests failed - See notes
[ ] Critical issues found - Do not deploy

Recommendations:
_______________________________________
_______________________________________
_______________________________________

Signature: ________________  Date: ______
===========================================
```

---

## 🎯 Success Criteria

✅ **All tests pass if**:
1. Shift data has correct nHrs and nOTAft values
2. Employees have shifts assigned (nSid not NULL)
3. Punch device has data in DeviceLogs tables
4. Sync script processes records without errors
5. Attendance table updated with correct hours_worked
6. OT calculation matches manual calculation
7. UI shows "Sync Punch & OT" button and works
8. Payroll displays correct OT hours and pay

🚀 **Ready for production if**: All 8 criteria met

---

## 📞 Support

If tests fail, check:
1. [DEEPROOTS_OT_IMPLEMENTATION.md](DEEPROOTS_OT_IMPLEMENTATION.md) - Full documentation
2. Error logs in console/terminal
3. Database connection strings in app.py
4. Shift master data completeness

---

*Test Guide Created: January 6, 2025*  
*Implementation Version: 1.0 - Deeproots Methodology*
