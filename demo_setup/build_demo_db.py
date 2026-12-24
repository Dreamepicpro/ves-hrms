"""
Build a complete DEMO database for the GLA / VES HRMS app.

Creates (dropping first if they exist) on the local SQL Server instance:
  * gla_hr_master    - HR app tables (users, leaves, bonus ...) + eHR payroll
                       master tables (Employee, EmployeeCompany, ESalary ...)
  * etimetracklite1  - biometric punch logs (DeviceLogs_M_YYYY, Punch_Tym)

Table structures are rebuilt from the schema snapshots that were taken from the
original production databases (migrations/_schema_ehr.json and
migrations/_schema_ves_hrms.json) plus the app's own migration DDL, so the
application code runs unchanged.

All data is FAKE and generated relative to today's date, so re-running this
script before a demo refreshes attendance / payroll to the current month.

Usage:
    python demo_setup/build_demo_db.py            (server defaults to .\\SQLEXPRESS)
    python demo_setup/build_demo_db.py --server ".\\SQLEXPRESS"
"""
import argparse
import calendar
import json
import math
import os
import random
import sys
from datetime import date, datetime, timedelta, time

import bcrypt
import pyodbc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA_EHR = os.path.join(ROOT, "migrations", "_schema_ehr.json")
SCHEMA_VES = os.path.join(ROOT, "migrations", "_schema_ves_hrms.json")

SA_PASSWORD = "Ehr@123"
rnd = random.Random(20261127)
TODAY = date.today()
NOW = datetime.now()


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def connect(server, database="master"):
    cs = (f"DRIVER={{SQL Server}};SERVER={server};DATABASE={database};"
          "Trusted_Connection=yes;")
    return pyodbc.connect(cs, autocommit=True)


def col_type(c, decimal_default="DECIMAL(18,4)"):
    t = c["type"].lower()
    ml = c.get("max_len")
    if t in ("varchar", "nvarchar", "char", "nchar", "varbinary", "binary"):
        if ml is None or ml == -1 or ml > 8000 or (t.startswith("n") and ml > 4000):
            return f"{t.upper()}(MAX)" if t not in ("char", "nchar", "binary") else f"{t.upper()}(4000)"
        return f"{t.upper()}({ml})"
    if t in ("decimal", "numeric"):
        return decimal_default
    if t == "timestamp":
        return "VARBINARY(8)"
    if t in ("time", "datetime2"):
        # whole seconds: the legacy ODBC driver returns these as text, so avoid '.0000000' suffixes
        return f"{t.upper()}(0)"
    if t in ("text", "ntext", "image", "int", "bigint", "smallint", "tinyint", "bit",
             "real", "float", "money", "smallmoney", "smalldatetime", "datetime",
             "datetime2", "date", "time", "uniqueidentifier", "xml", "sql_variant",
             "datetimeoffset", "hierarchyid", "geography", "geometry"):
        return t.upper()
    return "NVARCHAR(MAX)"


def build_create(table, cols, identity_col=None, decimal_default="DECIMAL(18,4)", extra_cols=None):
    cols = sorted(cols, key=lambda c: c["pos"])
    parts = []
    seen = set()
    for c in cols:
        name = c["column"]
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        ty = col_type(c, decimal_default)
        if identity_col and name == identity_col:
            parts.append(f"[{name}] {ty} IDENTITY(1,1) NOT NULL PRIMARY KEY")
            continue
        d = f" DEFAULT {c['default']}" if c.get("default") else ""
        parts.append(f"[{name}] {ty} NULL{d}")
    for name, ddl in (extra_cols or []):
        if name.lower() not in seen:
            parts.append(f"[{name}] {ddl}")
            seen.add(name.lower())
    return f"CREATE TABLE [dbo].[{table}] (\n  " + ",\n  ".join(parts) + "\n)"


def ehr_identity(cols):
    first = sorted(cols, key=lambda c: c["pos"])[0]
    if first["type"].lower() in ("int", "bigint") and first["nullable"] == "NO" \
            and first["column"].lower().endswith("_id"):
        return first["column"]
    return None


def _p(v):
    # the legacy "{SQL Server}" ODBC driver can't bind some temporal types; send ISO text instead
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%dT%H:%M:%S")
    if isinstance(v, date):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, time):
        return v.strftime("%H:%M:%S")
    return v


def insert_rows(cur, table, rows, identity=False):
    if not rows:
        return
    cols = list(rows[0].keys())
    head = f"INSERT INTO [{table}] ({', '.join('[' + c + ']' for c in cols)}) VALUES "
    one = "(" + ", ".join("?" * len(cols)) + ")"
    per = max(1, min(1000, 2000 // len(cols)))  # SQL Server: max 2100 params / 1000 rows
    pre = f"SET IDENTITY_INSERT [{table}] ON; " if identity else ""
    post = f"; SET IDENTITY_INSERT [{table}] OFF" if identity else ""
    for i in range(0, len(rows), per):
        chunk = rows[i:i + per]
        params = [_p(r.get(c)) for r in chunk for c in cols]
        cur.execute(pre + head + ", ".join([one] * len(chunk)) + post, params)


def month_iter(start, end):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        m += 1
        if m == 13:
            y, m = y + 1, 1


def add_months(d, n):
    m = d.month - 1 + n
    y = d.year + m // 12
    m = m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


# --------------------------------------------------------------------------
# master data
# --------------------------------------------------------------------------
BRANCH = {"nBranch_id": 1, "vBranch": "VES - Coimbatore Plant", "vShrtname": "CBE",
          "vBranchshrt": "CBE", "vAdress1": "SF No. 112, Avinashi Road", "vAdress2": "Coimbatore - 641014",
          "vZipcode": "641014", "Live": 1, "vFactoryPFCode": "TNCBE0012345000",
          "vFactoryESICode": "56000123450001001", "vEmployeer": "Virrudheeswara Engineering Services"}

# Department & Designation list from the client (Department & Designation.xlsx, 12-12-2026),
# plus "Others" in both.
PF_WAGE_CEILING = 25000   # client's PF model: PF salary = earned BA&DA, max 25000
EPS_WAGE_CEILING = 15000  # statutory EPS (pension) wage ceiling


def xround(n):
    """Excel ROUND(x, 0) - .5 rounds up (Python's round() would round to even)."""
    return int(math.floor(n + 0.5 + 1e-9))

DEPARTMENTS = [  # id, name, short
    (1, "Accounts", "ACC"), (2, "Admin", "ADM"), (3, "HO", "HO"), (4, "HRD", "HRD"),
    (5, "Maintenance", "MAINT"), (6, "NPD & Design", "NPD"), (7, "Production", "PROD"),
    (8, "Production Planning Control", "PPC"), (9, "Purchase", "PUR"), (10, "QAD", "QAD"),
    (11, "Sales", "SAL"), (12, "Stores & Dispatch", "STR"), (13, "Others", "OTH"),
]
DESIGNATIONS = [  # id, name, department id (None = any department)
    (1, "Accounts Executive", 1),
    (2, "Housekeeping", 2), (3, "Sanitation Worker", 2),
    (4, "Managing Director", 3), (5, "Managing Partner", 3),
    (6, "Senior HR Executive", 4), (7, "Junior HR Executive", 4),
    (8, "Senior Maintenance Engineer", 5), (9, "Maintenance Engineer", 5), (10, "Junior Maintenance Engineer", 5),
    (11, "NPD Engineer", 6), (12, "Senior NPD Engineer", 6), (13, "Junior Design & Development Engineer", 6),
    (14, "Production Manager", 7), (15, "Senior Production Engineer", 7), (16, "Production Engineer", 7),
    (17, "Production Supervisor", 7), (18, "Senior Setter", 7), (19, "Junior Setter", 7),
    (20, "Production Data Entry Operator", 7), (21, "CNC Engineer", 7), (22, "Junior CNC Engineer", 7),
    (23, "Trainee CNC Engineer", 7),
    (24, "Senior Production Planning Control Engineer", 8),
    (25, "Purchase Executive", 9),
    (26, "QAD Manager", 10), (27, "Senior Quality Engineer", 10), (28, "Junior Quality Inspector", 10),
    (29, "Quality Supervisor", 10), (30, "Quality Technician", 10), (31, "Helper", 10),
    (32, "Junior Sales Executive", 11),
    (33, "Stores & Dispatch Manager", 12), (34, "Junior Dispatch Executive", 12), (35, "Forklift Driver", 12),
    (36, "Junior Stores Executive", 12), (37, "Driver", 12), (38, "Helper", 12),
    (39, "Others", None),
]
CATEGORIES = [  # id, name, short, live, grp
    (1, "Staff", "S", 1), (2, "WorkMen", "W", 1), (3, "Management", "M", 1),
    (4, "Trainee", "T", 1), (5, "NAPS Trainee", "N", 1), (6, "DRIVER", "D", 0),
]
DIVISIONS = [(1, "General"), (2, "Division A"), (3, "Division B")]
SHIFTS = [  # id, name, short, from, to, hrs, live
    (2, "Day Shift", "DAY", "08:00", "16:30", 8.0, 1),
    (3, "Half Night", "HN", "16:30", "01:00", 8.0, 1),
    (4, "Full Night", "FN", "01:00", "08:00", 7.0, 1),
    (5, "General Shift 1", "GS1", "08:00", "16:30", 8.0, 1),
    (6, "General Shift 2", "GS2", "09:00", "17:30", 8.0, 1),
    (7, "HOUSEKEEPING", "HK", "07:30", "16:00", 8.0, 0),
    (8, "NILL", "NILL", "08:00", "18:30", 10.0, 1),
    (11, "General Shift 3", "GS3", "08:00", "16:30", 8.0, 1),
    (12, "General Shift (3.5 - 4.5)", "GS35", "08:00", "16:30", 8.0, 1),
    (13, "General Shift (2-3)", "GS23", "08:00", "16:30", 8.0, 1),
]
LEVELS = [(1, "L1"), (2, "L2"), (3, "L3"), (4, "L4"), (5, "L5"), (6, "L6"), (7, "L7")]
BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
HOSTELS = [(1, "Boys Hostel - Kaduvettipalayam", 60, 1), (2, "Boys Hostel - VES", 40, 1),
           (3, "Girls Hostel - Old", 30, 0), (4, "Staff Quarters - Old", 20, 0)]
LANGUAGES = ["Tamil", "English", "Hindi", "Malayalam", "Telugu", "Kannada", "Marathi",
             "Bengali", "Odia", "Urdu", "Gujarati"]
RELATIONS = ["Father", "Mother", "Spouse", "Son", "Daughter", "Brother", "Sister",
             "Grand Father", "Grand Mother", "Uncle", "Aunt", "Guardian", "Friend"]
QUALIFICATIONS = ["SSLC", "HSC", "ITI", "Diploma", "B.E", "B.Tech", "B.Sc", "B.Com", "BBA", "BCA",
                  "M.E", "M.Tech", "MBA", "MCA", "M.Sc", "M.Com", "B.A", "M.A", "Ph.D", "DME"]
QUAL_BRANCHES = ["Mechanical", "Electrical", "Electronics", "Computer Science", "Civil",
                 "Automobile", "Production", "Commerce", "Fitter", "Machinist"]
COLLEGES = ["PSG College of Technology", "Coimbatore Institute of Technology", "Kumaraguru College",
            "Sri Krishna College of Engg", "Govt ITI Coimbatore", "PSG Polytechnic",
            "Nachimuthu Polytechnic", "Kongu Engineering College", "Bannari Amman Institute",
            "Govt Hr Sec School", "St. Joseph's Hr Sec School", "Karpagam College"]
UNIVERSITIES = ["Anna University", "Bharathiar University", "State Board of Tamil Nadu",
                "DOTE Tamil Nadu", "NCVT", "Madras University"]

MALE_FIRST = ["Arun", "Karthik", "Vignesh", "Suresh", "Ramesh", "Prakash", "Senthil", "Murugan",
              "Balaji", "Dinesh", "Gopal", "Harish", "Manoj", "Naveen", "Praveen", "Rajesh",
              "Sathish", "Siva", "Saravanan", "Thirumalai", "Vijay", "Ajith", "Bharath", "Deepak",
              "Ganesh", "Kumar", "Lokesh", "Mohan", "Nandha", "Pandi", "Raghu", "Sakthi", "Selvam",
              "Tamil", "Udhaya", "Venkatesh", "Yuvaraj", "Ashok", "Elango", "Kathir", "Madhan",
              "Muthu", "Prabhu", "Raja", "Sanjay", "Surya", "Vasanth", "Gokul", "Hari", "Jeeva"]
FEMALE_FIRST = ["Priya", "Divya", "Kavitha", "Lakshmi", "Meena", "Nithya", "Revathi", "Sangeetha",
                "Saranya", "Swathi", "Anitha", "Deepa", "Gayathri", "Janani", "Keerthana", "Malathi",
                "Pavithra", "Ramya", "Sowmya", "Vidhya", "Bhuvana", "Indhu", "Mahalakshmi", "Nandhini"]
LAST_NAMES = ["Kumar", "Raj", "Murugesan", "Subramaniam", "Krishnan", "Natarajan", "Palanisamy",
              "Rajendran", "Selvaraj", "Sundaram", "Velusamy", "Arumugam", "Chinnasamy", "Duraisamy",
              "Ganesan", "Karuppusamy", "Mani", "Periyasamy", "Ramasamy", "Shanmugam", "Thangaraj",
              "Venkatachalam", "Balasubramaniam", "Kandasamy", "Marimuthu", "Nagarajan", "Pandian"]
AREAS = [("Peelamedu", 641004), ("Gandhipuram", 641012), ("Saravanampatti", 641035),
         ("Singanallur", 641005), ("Ganapathy", 641006), ("Vadavalli", 641041),
         ("Kuniyamuthur", 641008), ("Ondipudur", 641016), ("Sulur", 641402), ("Annur", 641653),
         ("Kaduvettipalayam", 641659), ("Thudiyalur", 641034), ("Kovaipudur", 641042),
         ("Podanur", 641023), ("Karamadai", 641104)]
STREETS = ["Gandhi Street", "Nehru Nagar", "Kamaraj Road", "Bharathi Street", "VOC Nagar",
           "Anna Nagar", "MGR Street", "Periyar Nagar", "Thiru Vi Ka Street", "Avvai Nagar"]


def tn_holidays(year):
    items = [((1, 1), "New Year's Day"), ((1, 14), "Pongal"), ((1, 15), "Thiruvalluvar Day"),
             ((1, 16), "Uzhavar Thirunal"), ((1, 26), "Republic Day"), ((4, 14), "Tamil New Year"),
             ((5, 1), "May Day"), ((8, 15), "Independence Day"), ((9, 14), "Vinayagar Chathurthi"),
             ((10, 2), "Gandhi Jayanthi"), ((10, 19), "Ayudha Pooja"), ((10, 20), "Vijaya Dasami"),
             ((11, 8), "Deepavali"), ((12, 25), "Christmas")]
    return [(date(year, m, d), n) for (m, d), n in items]


# --------------------------------------------------------------------------
# main build
# --------------------------------------------------------------------------
def create_databases(server):
    conn = connect(server)
    cur = conn.cursor()
    for db in ("gla_hr_master", "etimetracklite1"):
        cur.execute(f"IF DB_ID('{db}') IS NOT NULL BEGIN "
                    f"ALTER DATABASE [{db}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE [{db}]; END")
        cur.execute(f"CREATE DATABASE [{db}]")
        print(f"created database {db}")
    # SQL login used by parts of the app (UID=sa;PWD=Ehr@123)
    try:
        cur.execute(f"ALTER LOGIN sa WITH PASSWORD = '{SA_PASSWORD}', CHECK_POLICY = OFF")
        cur.execute("ALTER LOGIN sa ENABLE")
    except Exception as e:
        print("  (warning) could not configure sa login:", e)
    # The app also connects with SQL authentication: enable "SQL Server and Windows" mode
    try:
        cur.execute("""DECLARE @m INT;
                       EXEC xp_instance_regread N'HKEY_LOCAL_MACHINE',
                            N'Software\\Microsoft\\MSSQLServer\\MSSQLServer', N'LoginMode', @m OUTPUT;
                       SELECT @m""")
        mode = cur.fetchone()[0]
        if mode != 2:
            cur.execute("""EXEC xp_instance_regwrite N'HKEY_LOCAL_MACHINE',
                           N'Software\\Microsoft\\MSSQLServer\\MSSQLServer', N'LoginMode', REG_DWORD, 2""")
            print("  enabled SQL Server authentication - the SQL Server service must be restarted once")
            global NEEDS_RESTART
            NEEDS_RESTART = True
    except Exception as e:
        print("  (warning) could not enable SQL authentication:", e)
    conn.close()


NEEDS_RESTART = False


VIEW_TABLES = {"eview", "vhostel", "vaddress2"}

# columns the application code references that were added in production after
# the schema snapshot was taken
EXTRA_COLUMNS = {
    "EAddress": [("nState_id", "INT NULL"), ("LandMark", "NVARCHAR(500) NULL"), ("IsHostel", "INT NULL"),
                 ("vDistrict", "NVARCHAR(100) NULL")],
    "EProofNos": [("D", "DATETIME NULL DEFAULT GETDATE()"), ("U", "INT NULL")],
    "EContact": [("D", "DATETIME NULL DEFAULT GETDATE()"), ("U", "INT NULL")],
    "Hostel": [("Live", "INT NOT NULL DEFAULT 1")],
    "users": [("gross_salary", "DECIMAL(14,2) NULL"), ("ctc", "DECIMAL(14,2) NULL"),
              ("district", "NVARCHAR(100) NULL"), ("el_entitlement", "DECIMAL(6,1) NULL")],
    "canteen_logs": [("quantity", "INT NULL"), ("remarks", "NVARCHAR(500) NULL"),
                     ("entry_source", "NVARCHAR(20) NULL"), ("entered_by", "NVARCHAR(100) NULL")],
}

# Client review (24-11-2026) tables — same DDL as app.ensure_client_review_schema()
CLIENT_REVIEW_DDL = [
    """CREATE TABLE dbo.deduction_types (
        id INT IDENTITY(1,1) PRIMARY KEY, code NVARCHAR(30) NOT NULL UNIQUE,
        name NVARCHAR(100) NOT NULL, calc_type NVARCHAR(20) NOT NULL DEFAULT 'fixed',
        description NVARCHAR(300) NULL, default_amount DECIMAL(12,2) NOT NULL DEFAULT 0,
        is_active BIT NOT NULL DEFAULT 1, sort_order INT NOT NULL DEFAULT 99,
        created_at DATETIME2(0) DEFAULT GETDATE())""",
    """CREATE TABLE dbo.employee_deductions (
        id INT IDENTITY(1,1) PRIMARY KEY, employee_id NVARCHAR(50) NOT NULL,
        deduction_code NVARCHAR(30) NOT NULL, is_enabled BIT NOT NULL DEFAULT 0,
        amount DECIMAL(12,2) NOT NULL DEFAULT 0, updated_by NVARCHAR(100) NULL,
        updated_at DATETIME2(0) DEFAULT GETDATE(),
        CONSTRAINT uq_emp_deduction UNIQUE (employee_id, deduction_code))""",
    """CREATE TABLE dbo.employee_exits (
        id INT IDENTITY(1,1) PRIMARY KEY, employee_id NVARCHAR(50) NOT NULL,
        exit_type NVARCHAR(50) NOT NULL, exit_reason NVARCHAR(100) NOT NULL,
        reason_details NVARCHAR(MAX) NULL, resignation_date DATE NULL,
        last_working_date DATE NULL, notice_period_days INT NULL, notice_served_days INT NULL,
        exit_interview_done BIT NOT NULL DEFAULT 0, exit_interview_notes NVARCHAR(MAX) NULL,
        assets_returned BIT NOT NULL DEFAULT 0, ff_status NVARCHAR(20) NOT NULL DEFAULT 'Pending',
        rehire_eligible BIT NOT NULL DEFAULT 1, remarks NVARCHAR(MAX) NULL,
        created_by NVARCHAR(100) NULL, created_at DATETIME2(0) DEFAULT GETDATE(),
        updated_at DATETIME2(0) DEFAULT GETDATE())""",
]
DEDUCTION_TYPES = [
    ('PF', 'Provident Fund (PF)', 'auto', '12% of PF salary (Basic & DA + OA, capped at 15,000) when PF is applicable', 1),
    ('ESI', 'ESI', 'auto', '0.75% of ESI salary when gross is up to 21,000 and ESI is applicable', 2),
    ('PT', 'Professional Tax', 'fixed', 'Monthly professional tax', 3),
    ('TDS', 'Income Tax (TDS)', 'fixed', 'Monthly income tax deducted at source', 4),
    ('FOOD', 'Food / Canteen', 'fixed', 'Monthly food / canteen deduction', 5),
    ('ROOM', 'Room Rent', 'fixed', 'Hostel / room rent', 6),
    ('ADVANCE', 'Salary Advance Recovery', 'fixed', 'Monthly recovery of salary advance', 7),
    ('UNIFORM', 'Uniform', 'fixed', 'Uniform cost recovery', 8),
    ('OTHER', 'Other Deductions', 'fixed', 'Any other deduction', 9),
]
DISTRICT_BY_AREA = {"Sulur": "Coimbatore", "Annur": "Coimbatore", "Karamadai": "Coimbatore",
                    "Kaduvettipalayam": "Coimbatore"}
NATIVE_DISTRICTS = ["Coimbatore", "Tiruppur", "Erode", "Salem", "Namakkal", "Dindigul", "Madurai",
                    "Theni", "Karur", "Nilgiris", "Tirunelveli", "Virudhunagar"]


def create_schema(server):
    ehr = json.load(open(SCHEMA_EHR, encoding="utf-8"))
    ves = json.load(open(SCHEMA_VES, encoding="utf-8"))
    conn = connect(server, "gla_hr_master")
    cur = conn.cursor()

    ves_names = {t.lower() for t in ves["tables"]}
    created = 0
    for t, cols in ehr["tables"].items():
        if t.lower() in VIEW_TABLES or t.lower() in ves_names:
            continue
        sql = build_create(t, cols, ehr_identity(cols), extra_cols=EXTRA_COLUMNS.get(t))
        try:
            cur.execute(sql)
            created += 1
        except Exception as e:
            print(f"  skip eHR table {t}: {e}")
    print(f"created {created} eHR tables")

    for t, cols in ves["tables"].items():
        ident = "id" if any(c["column"] == "id" for c in cols) else None
        cur.execute(build_create(t, cols, ident, decimal_default="DECIMAL(14,2)",
                                 extra_cols=EXTRA_COLUMNS.get(t)))
    print(f"created {len(ves['tables'])} HR app tables")
    # canteen app writes the full shift name (e.g. 'General Shift 1') into this column
    cur.execute("ALTER TABLE canteen_logs ALTER COLUMN shift NVARCHAR(100) NULL")

    # Tables created by the app's own migrations (migrations/10,18,19,20,21)
    for f in ("10_create_system_settings.sql", "18_create_shift_allocations.sql",
              "19_create_bonus_payments.sql", "20_create_appraisals.sql",
              "21_create_final_settlements.sql"):
        text = open(os.path.join(ROOT, "migrations", f), encoding="utf-8", errors="ignore").read()
        for batch in text.split("\nGO"):
            b = batch.strip()
            if not b or b.upper().startswith("USE "):
                continue
            cur.execute(b)
    for ddl in CLIENT_REVIEW_DDL:
        cur.execute(ddl)
    for code, name, calc, desc, sort in DEDUCTION_TYPES:
        cur.execute("INSERT INTO deduction_types (code, name, calc_type, description, sort_order) VALUES (?, ?, ?, ?, ?)",
                    (code, name, calc, desc, sort))
    cur.execute("""CREATE TABLE blacklisted_tokens (id INT IDENTITY(1,1) PRIMARY KEY,
                   jti NVARCHAR(255) UNIQUE NOT NULL, token NVARCHAR(MAX) NOT NULL,
                   blacklisted_at DATETIME2 DEFAULT GETDATE(), expires_at DATETIME2 NOT NULL)""")

    # Eview: the payroll system's live employee view
    cur.execute("""
CREATE VIEW dbo.Eview AS
SELECT
  e.vCode, e.vMr AS Mr, e.nEmp_id, e.nEmpNo, e.Empno3007, e.vName, e.fGender, e.Age, e.fSingle,
  ISNULL(ec.nBranch_id, 1) AS nBranch_id, ISNULL(b.vBranch, '') AS vBranch, b.vShrtname AS bCODE,
  ISNULL(d.vDepartment, '') AS vDepartment, d.vShort AS DPCODE, ISNULL(ec.nDept_id, 0) AS nDept_id,
  ec.nlevel_id, ISNULL(ec.nDivision_id, 0) AS nDivision_id, dv.vDivision,
  ISNULL(ec.nCat_id, 0) AS nCat_id, c.vCategory, c.vSName, c.vSName AS CCODE, c.nHrs, c.fPeriod,
  ec.nDesig_id, dg.vDesignation,
  ISNULL(e.nBloodGrp_id, 0) AS nBloodGrp_id, ISNULL(bg.blood_group_name, '') AS vBloodGroup,
  ec.nGroup_id AS ngroup_id, d.nDeptType_id AS ndepttype_id, ec.MSkill_id, ec.nEmpComFrm_id,
  CASE WHEN ISNULL(ec.nHostel_id, 0) > 0 THEN 1 ELSE 0 END AS nHostel, ec.nHostel_id, ec.nRoom_id,
  CAST(NULL AS VARCHAR(200)) AS MskillName, CAST(NULL AS VARCHAR(200)) AS vEmpComFrm,
  CASE WHEN ec.nRoom_id IS NOT NULL THEN 'Room ' + CAST(ec.nRoom_id AS VARCHAR(10)) END AS vRoom,
  h.vHostel, ec.nBusNo_id,
  CASE WHEN ec.nBusNo_id IS NOT NULL THEN 'TN 37 BUS ' + CAST(ec.nBusNo_id AS VARCHAR(10)) END AS vBusNo,
  e.nAppFNo, e.DOB, e.DOJ, ISNULL(e.Live, 1) AS Live, c.vDay, c.nHrs AS CHrs, c.nPFBased, c.ESIDay,
  e.ActDOB AS ACTDOB, e.ActDOJ AS ACTDOJ, ISNULL(e.nLate, 0) AS nLate,
  ISNULL(ec.nReportingTo_id, 0) AS nReportingTo_id, ISNULL(r.vName, '') AS ReportingName,
  e.HCode, c.nOTExtPay AS OTPayType, ec.wUnit_id, e.vEmpNo, ISNULL(e.nSid, 0) AS nSid,
  c.grp, c.grpName, e.nConPF,
  CASE WHEN ISNULL(e.Live, 1) = 0 THEN 1 ELSE 0 END AS LeftI,
  ISNULL(e.DOLI, '1900-01-01') AS DOLI, ISNULL(e.vRelation, '') AS Relation,
  ISNULL(rl.vRelation, '') AS RelationType, c.nCatGrp_id, d.nDeptOtRedHrs, d.nDeptOtextpay,
  ISNULL(e.nAppL, 0) AS nAppL, ISNULL(e.nAgeProf, 0) AS nAgeProf, ISNULL(ec.nFBEnd_id, 0) AS nFBEnd_id,
  CAST('' AS NVARCHAR(500)) AS vFBEnd, ISNULL(e.nAppOrder, 0) AS nAppOrder,
  ISNULL(ec.nJobRole_id, 0) AS nJobrole_id, jr.vJRoleName, ec.nGrade_id, ec.nSection_id AS nsection_id,
  s.vsection, g.vGrade AS vgrade, e.nCostCenter_id AS Costid, 0 AS nCOrder, ISNULL(e.nPhoto, 0) AS nPhoto,
  ISNULL(e.AccessCode, '') AS AccessCode, e.ESIDOJ, ISNULL(e.vSalLedger, '') AS SalLedger,
  ISNULL(e.vLoanLedger, '') AS LoanLedger, ISNULL(e.vSavingsLedger, '') AS SavingsLedger,
  ISNULL(e.nCostCenter_id, 0) AS CostCenterid, CAST('' AS VARCHAR(300)) AS CostCenter,
  ISNULL(e.nSalaryCenter_id, 0) AS SalaryCenterid, ISNULL(e.nAttInc, 0) AS nAttInc,
  ISNULL(e.nIntrem, 0) AS nIntrem, ISNULL(e.nNSA, 0) AS nNSA, CAST('' AS VARCHAR(200)) AS SalaryCenter,
  ISNULL(CONVERT(VARCHAR(10), e.RDOL, 103), '') AS DOL, ISNULL(ec.nPRMT, 0) AS nPRMT, e.DORA,
  e.nNoticeDys, e.RDOL, e.ROL, e.DOJ AS ADOJ, CAST('' AS VARCHAR(2000)) AS DPath, b.vBranchshrt AS branshrt,
  ISNULL(d.nOTSHR, 0) AS OTHR, ISNULL(ec.nlevel_id, 0) AS DLevel, ISNULL(e.nConfirm, 0) AS Confirm,
  ec.SALHR AS SalHr, e.nConESI, ISNULL(ec.nEmpComp_id, 0) AS EmpCompid,
  CAST(CAST(ISNULL(ec.nExpYr, 0) AS DECIMAL(5,1)) AS VARCHAR(20)) + ' Yrs' AS EmpExperience
FROM dbo.Employee e
OUTER APPLY (SELECT TOP 1 x.* FROM dbo.EmployeeCompany x WHERE x.nEmp_id = e.nEmp_id
             ORDER BY ISNULL(x.Live, 1) DESC, x.DOA DESC, x.nEmpComp_id DESC) ec
LEFT JOIN dbo.Branch b ON b.nBranch_id = ec.nBranch_id
LEFT JOIN dbo.Department d ON d.nDept_id = ec.nDept_id
LEFT JOIN dbo.Division dv ON dv.nDivision_id = ec.nDivision_id
LEFT JOIN dbo.Category c ON c.nCat_id = ec.nCat_id
LEFT JOIN dbo.designation dg ON dg.nDesig_id = ec.nDesig_id
LEFT JOIN dbo.blood_groups bg ON bg.id = e.nBloodGrp_id
LEFT JOIN dbo.Hostel h ON h.nHostel_id = ec.nHostel_id
LEFT JOIN dbo.Employee r ON r.nEmp_id = ec.nReportingTo_id
LEFT JOIN dbo.Relation rl ON rl.nRelation_id = e.nRelation_id
LEFT JOIN dbo.JobRole jr ON jr.nJobRole_id = ec.nJobRole_id
LEFT JOIN dbo.Section s ON s.nsection_id = ec.nSection_id
LEFT JOIN dbo.Grade g ON g.nGrade_id = ec.nGrade_id
""")
    cur.execute("""CREATE VIEW dbo.Vhostel AS SELECT nHostel_id, ISNULL(vAdress1, '') AS vAddress1, vAdress2,
                   vAdress3, CAST('Coimbatore' AS NVARCHAR(50)) AS City, CAST('Tamil Nadu' AS NVARCHAR(50)) AS State,
                   CAST('India' AS NVARCHAR(50)) AS Country, vZipcode AS PinCode, iLocation_id AS Cityid,
                   nRegion_id AS Stateid, nCountry_id AS Countryid, vLandMark FROM dbo.Hostel""")
    cur.execute("""CREATE VIEW dbo.VAddress2 AS SELECT nEmp_id, ISNULL(vAddress1, '') AS vAddress1, vAddress2,
                   vAddress3, CAST('Coimbatore' AS NVARCHAR(50)) AS City, CAST('Tamil Nadu' AS NVARCHAR(50)) AS State,
                   CAST('India' AS NVARCHAR(50)) AS Country, nPincode AS PinCode, nCity_id AS Cityid,
                   nRegion_id AS Stateid, nCountry_id AS Countryid FROM dbo.EAddress WHERE fAddrs_Type = 1""")
    conn.close()

    # punch database
    conn = connect(server, "etimetracklite1")
    cur = conn.cursor()
    cur.execute("""CREATE TABLE Punch_Tym (
        id INT IDENTITY(1,1) PRIMARY KEY, employee_id NVARCHAR(50), employee_name NVARCHAR(200),
        punch_date NVARCHAR(10), punch_in_time NVARCHAR(10), punch_out_time NVARCHAR(10),
        total_hours DECIMAL(6,2), status NVARCHAR(20), late_entry INT DEFAULT 0, early_exit INT DEFAULT 0,
        overtime_hours DECIMAL(6,2) DEFAULT 0, created_at DATETIME2 DEFAULT GETDATE(), updated_at NVARCHAR(40))""")
    cur.execute("""CREATE TABLE Devices (DeviceId INT IDENTITY(1,1) PRIMARY KEY, DeviceFName NVARCHAR(100),
        DeviceSName NVARCHAR(50), SerialNumber NVARCHAR(50), IpAddress NVARCHAR(50), DeviceDirection NVARCHAR(10))""")
    cur.execute("""INSERT INTO Devices (DeviceFName, DeviceSName, SerialNumber, IpAddress, DeviceDirection) VALUES
        ('Main Gate - IN', 'GATE-IN', 'BJ2C201160101', '192.168.1.201', 'in'),
        ('Main Gate - OUT', 'GATE-OUT', 'BJ2C201160102', '192.168.1.202', 'out')""")
    conn.close()


def device_log_ddl(name):
    return f"""CREATE TABLE [{name}] (
        DeviceLogId INT IDENTITY(1,1) PRIMARY KEY, DownloadDate DATETIME, DeviceId INT,
        UserId NVARCHAR(50), LogDate DATETIME, Direction NVARCHAR(255), AttDirection NVARCHAR(255),
        C1 NVARCHAR(255), C2 NVARCHAR(255), C3 NVARCHAR(255), C4 NVARCHAR(255), C5 NVARCHAR(255),
        C6 NVARCHAR(255), C7 NVARCHAR(255), WorkCode NVARCHAR(255), UpdateFlag INT DEFAULT 0,
        EmployeeImage VARBINARY(MAX), FileName NVARCHAR(255), LongItude NVARCHAR(50),
        LatItude NVARCHAR(50), IsApproved INT, CreatedDate DATETIME DEFAULT GETDATE(),
        LastModifiedDate DATETIME, LocationAddress NVARCHAR(500), BodyTemperature DECIMAL(5,2),
        IsMaskOn INT)"""


# --------------------------------------------------------------------------
# people
# --------------------------------------------------------------------------
def make_employees():
    plan = ([("Management", 4)] + [("Staff", 38)] + [("WorkMen", 78)] +
            [("Trainee", 20)] + [("NAPS Trainee", 16)])
    cat_id = {c[1]: c[0] for c in CATEGORIES}
    used_names = set()
    emps = []
    empno = 1001
    for cat, n in plan:
        for i in range(n):
            female = rnd.random() < (0.30 if cat in ("Staff", "Trainee", "NAPS Trainee") else 0.15)
            while True:
                first = rnd.choice(FEMALE_FIRST if female else MALE_FIRST)
                last = rnd.choice(LAST_NAMES)
                if (first, last) not in used_names:
                    used_names.add((first, last))
                    break
            if cat == "Management":
                desig = [4, 5, 14, 26][i]
                dept = [3, 3, 7, 10][i]
                gross = [185000, 140000, 110000, 95000][i]
                doj = date(2012 + i, rnd.randint(1, 12), rnd.randint(1, 28))
            elif cat == "Staff":
                dept = rnd.choice([1, 4, 5, 6, 7, 7, 7, 8, 9, 10, 10, 11, 12])
                desig = rnd.choice({1: [1], 4: [6, 7], 5: [8, 9], 6: [11, 12, 13], 7: [15, 16, 17, 21, 20],
                                    8: [24], 9: [25], 10: [27, 29], 11: [32], 12: [33, 34, 36]}[dept])
                gross = rnd.choice(range(22000, 62000, 500))
                doj = date(rnd.randint(2014, 2025), rnd.randint(1, 12), rnd.randint(1, 28))
            elif cat == "WorkMen":
                dept = rnd.choice([7, 7, 7, 7, 10, 10, 5, 12, 12, 2])
                desig = rnd.choice({7: [18, 19, 22, 20], 10: [28, 30, 31], 5: [10],
                                    12: [35, 37, 38], 2: [2, 3]}[dept])
                gross = rnd.choice(range(13500, 24500, 250))
                doj = date(rnd.randint(2015, 2026), rnd.randint(1, 12), rnd.randint(1, 28))
            elif cat == "Trainee":
                dept = rnd.choice([7, 7, 10, 6, 5])
                desig = {7: 23, 10: 28, 6: 13, 5: 10}[dept]
                gross = rnd.choice(range(11000, 15500, 250))
                doj = date(rnd.randint(2024, 2026), rnd.randint(1, 12), rnd.randint(1, 28))
            else:
                dept = rnd.choice([7, 7, 10, 12])
                desig = {7: 23, 10: 31, 12: 38}[dept]
                gross = rnd.choice(range(9500, 12500, 250))
                doj = date(rnd.randint(2025, 2026), rnd.randint(1, 12), rnd.randint(1, 28))
            if doj > TODAY:
                doj = TODAY - timedelta(days=rnd.randint(30, 300))
            # shifts (ids used by the canteen app)
            if cat in ("Management", "Staff"):
                shift = rnd.choice([5, 6, 6])
            elif female:
                shift = 11
            else:
                shift = rnd.choice([2, 2, 2, 5, 12, 13, 4])
            age = rnd.randint(19, 24) if cat in ("Trainee", "NAPS Trainee") else rnd.randint(23, 55)
            dob = date(TODAY.year - age, rnd.randint(1, 12), rnd.randint(1, 28))
            emps.append(dict(
                no=empno, first=first, last=last, name=f"{first} {last}", female=female, cat=cat,
                cat_id=cat_id[cat], dept=dept, desig=desig, gross=gross, doj=doj, dob=dob,
                shift=shift, division=rnd.choice([1, 1, 2, 3]) if cat != "Management" else 1,
                blood=rnd.randint(1, 8), married=rnd.random() < (0.2 if age < 26 else 0.75),
                level={"Management": 7, "Staff": rnd.choice([3, 4, 5]), "WorkMen": rnd.choice([1, 2]),
                       "Trainee": 1, "NAPS Trainee": 1}[cat],
                live=1, hostel=(rnd.choice([1, 2]) if (not female and cat in ("WorkMen", "Trainee", "NAPS Trainee")
                                                       and rnd.random() < 0.25) else None),
                pf=(cat != "NAPS Trainee"), esi=(gross <= 21000 and cat != "NAPS Trainee"),
            ))
            empno += 1
    # a few employees who have left the company (for resign / F&F screens)
    for e in rnd.sample([x for x in emps if x["cat"] in ("WorkMen", "Staff")], 6):
        e["live"] = 0
        e["resign_date"] = TODAY - timedelta(days=rnd.randint(20, 120))
        e["lwd"] = e["resign_date"] + timedelta(days=rnd.choice([15, 30]))
        if e["lwd"] >= TODAY:
            e["lwd"] = TODAY - timedelta(days=3)
    # two employees serving notice (still live)
    for e in rnd.sample([x for x in emps if x["live"] == 1 and x["cat"] == "WorkMen"], 2):
        e["notice"] = TODAY - timedelta(days=rnd.randint(3, 12))
    # new joiners this month
    for e in rnd.sample([x for x in emps if x["cat"] in ("WorkMen", "Trainee") and x["live"] == 1], 3):
        e["doj"] = TODAY.replace(day=min(rnd.randint(1, 10), TODAY.day))
    # client-review fields: notice period, district, employee-wise EL entitlement
    for e in emps:
        e["notice_days"] = {"Management": 90, "Staff": 60, "WorkMen": 30, "Trainee": 15, "NAPS Trainee": 15}[e["cat"]]
        e["native_district"] = rnd.choice(NATIVE_DISTRICTS[:4] + ["Coimbatore"] * 4 + NATIVE_DISTRICTS)
        yrs = (TODAY - e["doj"]).days / 365.0
        if e["cat"] == "Management":
            e["el_ent"] = 18.0
        elif e["cat"] == "Staff":
            e["el_ent"] = 15.0 if yrs >= 5 else 12.0
        elif e["cat"] == "WorkMen":
            e["el_ent"] = 12.0 if yrs >= 3 else (9.0 if yrs >= 1 else 6.0)
        elif e["cat"] == "Trainee":
            e["el_ent"] = 6.0
        else:
            e["el_ent"] = 0.0
    # reporting manager
    for e in emps:
        if e["cat"] == "Management":
            e["reports_to"] = 1001 if e["no"] != 1001 else None
        elif e["cat"] == "Staff":
            e["reports_to"] = rnd.choice([1002, 1003, 1004])
        else:
            sups = [x["no"] for x in emps if x["cat"] == "Staff" and x["dept"] == e["dept"]]
            e["reports_to"] = rnd.choice(sups) if sups else 1004
    return emps


def phone():
    return str(rnd.choice([9, 8, 7, 6])) + "".join(str(rnd.randint(0, 9)) for _ in range(9))


# --------------------------------------------------------------------------
# seed gla_hr_master
# --------------------------------------------------------------------------
def seed_master(server, emps):
    conn = connect(server, "gla_hr_master")
    cur = conn.cursor()
    dept_name = {d[0]: d[1] for d in DEPARTMENTS}
    desig_name = {d[0]: d[1] for d in DESIGNATIONS}  # (id, name, dept)
    div_name = {d[0]: d[1] for d in DIVISIONS}
    shift_by_id = {s[0]: s for s in SHIFTS}

    # ---- eHR masters
    insert_rows(cur, "Branch", [BRANCH], identity=True)
    insert_rows(cur, "workingBranch", [{"nWrkBranch_id": 1, "vWBranch": "Coimbatore Plant",
                                        "vDescription": "Main manufacturing unit"}], identity=True)
    insert_rows(cur, "Department", [{"nDept_id": i, "vDepartment": n, "vShort": s, "vDesc": n, "Live": 1,
                                     "nDeptOtextpay": 0, "nDeptOtRedHrs": 1, "nOTSHR": 0}
                                    for i, n, s in DEPARTMENTS], identity=True)
    insert_rows(cur, "designation", [{"nDesig_id": i, "vDesignation": n, "vShort": n[:10], "Live": 1,
                                      "nLevel": 1, "nOrder": i, "nDept_id": d} for i, n, d in DESIGNATIONS],
                identity=True)
    insert_rows(cur, "Category", [{"nCat_id": i, "vCategory": n, "vSName": s, "Live": lv, "nHrs": 8,
                                   "fPeriod": 1, "vDay": "Sunday", "ESIDay": 26, "nPFBased": 1,
                                   "grp": 0, "grpName": "Others", "nOrd": i, "nOTExtPay": 1.5, "nWODays": 4}
                                  for i, n, s, lv in CATEGORIES], identity=True)
    insert_rows(cur, "Division", [{"nDivision_id": i, "vDivision": n, "nBranch_id": 1, "Live": 1,
                                   "vShort": n[:10], "vDesc": n} for i, n in DIVISIONS], identity=True)
    insert_rows(cur, "Shift", [{"nShift_id": i, "vShift": n, "vSrtName": s, "vFrm": f, "vTo": t, "nHrs": h,
                                "FHrs": h, "SHrs": h, "nBhrs": 0.5, "nOTAft": int(h * 60), "OTHrs": 0,
                                "nBranch_id": 1, "Live": lv, "nHalfDay": h / 2, "nAsFullday": h,
                                "vActualTo": t, "Normal": 1}
                               for i, n, s, f, t, h, lv in SHIFTS], identity=True)
    insert_rows(cur, "Levels", [{"nlevel_id": i, "vlevel": n, "live": 1, "ngrd_id": 1} for i, n in LEVELS],
                identity=True)
    insert_rows(cur, "Grade", [{"nGrade_id": 1, "vGrade": "A", "nLevel": 1, "nGrdSrtOrder": 1},
                               {"nGrade_id": 2, "vGrade": "B", "nLevel": 2, "nGrdSrtOrder": 2},
                               {"nGrade_id": 3, "vGrade": "C", "nLevel": 3, "nGrdSrtOrder": 3}], identity=True)
    insert_rows(cur, "Section", [{"nsection_id": i, "vsection": n, "Live": 1, "vDesc": n} for i, n in
                                 [(1, "CNC Section"), (2, "VMC Section"), (3, "Fabrication"), (4, "Inspection"),
                                  (5, "Office")]], identity=True)
    insert_rows(cur, "JobRole", [{"nJobRole_id": i, "vJRoleName": n, "QPCode": f"QP{i:03d}", "QPLink": "",
                                  "nTranType_id": 1, "nJLevel": 1, "nCertificate": 0, "nTrainValue": 0}
                                 for i, n in [(1, "Machine Operator"), (2, "Quality Checker"),
                                              (3, "Maintenance Technician"), (4, "Office Staff")]], identity=True)
    insert_rows(cur, "Groups", [{"nGroup_id": 1, "vGroup": "Plant", "nGrpSrtOrder": 1},
                                {"nGroup_id": 2, "vGroup": "Office", "nGrpSrtOrder": 2}], identity=True)
    insert_rows(cur, "Hostel", [{"nHostel_id": i, "vHostel": n, "Capacity": c, "Live": lv,
                                 "vAdress1": "Near VES Plant", "vAdress2": "Coimbatore", "vZipcode": "641659"}
                                for i, n, c, lv in HOSTELS], identity=True)
    insert_rows(cur, "Languages", [{"nLang_id": i + 1, "vLanguage": n} for i, n in enumerate(LANGUAGES)],
                identity=True)
    insert_rows(cur, "Relation", [{"nRelation_id": i + 1, "vRelation": n, "Live": 1} for i, n in enumerate(RELATIONS)],
                identity=True)
    insert_rows(cur, "Qualification", [{"nQual_id": i + 1, "vQualification": n, "nQualType": 1, "Live": 1}
                                       for i, n in enumerate(QUALIFICATIONS)], identity=True)
    insert_rows(cur, "Qualification_Branch", [{"nQB_id": i + 1, "vQualBranch": n, "Live": 1}
                                              for i, n in enumerate(QUAL_BRANCHES)], identity=True)
    insert_rows(cur, "Universities", [{"nUniversity_id": i + 1, "vUniversity": n, "nLocation_id": 0, "Live": 1}
                                      for i, n in enumerate(UNIVERSITIES)], identity=True)
    insert_rows(cur, "Colleges", [{"nCollege_id": i + 1, "vCollege": n, "nLocation_id": 1, "fSchool": 0,
                                   "nUniversity_id": 1, "Live": 1} for i, n in enumerate(COLLEGES)], identity=True)
    insert_rows(cur, "Gender", [{"nGender_id": 1, "Gendername": "Male"}, {"nGender_id": 2, "Gendername": "Female"}],
                identity=True)
    insert_rows(cur, "Months", [{"nMonth_id": m, "vMonth": calendar.month_name[m], "vShrtName": calendar.month_abbr[m],
                                 "vMonNo": f"{m:02d}", "monthno": m, "nDays": calendar.monthrange(TODAY.year, m)[1],
                                 "wDays": 26, "Live": 1, "monthn": m} for m in range(1, 13)], identity=True)
    insert_rows(cur, "Location", [{"nLocation_id": i + 1, "vLocation": a, "nRegion_id": 1, "vLocationType": 1, "Live": 1}
                                  for i, (a, _) in enumerate(AREAS)], identity=True)

    # ---- HR app lookup tables
    insert_rows(cur, "blood_groups", [{"id": i + 1, "blood_group_name": b, "description": f"Blood group {b}"}
                                      for i, b in enumerate(BLOOD_GROUPS)], identity=True)
    insert_rows(cur, "departments", [{"dept_id": i, "dept_name": n, "dept_short": s, "description": n}
                                     for i, n, s in DEPARTMENTS])
    insert_rows(cur, "designations", [{"designation_id": i, "designation_name": n, "description": n}
                                      for i, n, _ in DESIGNATIONS])
    insert_rows(cur, "divisions", [{"division_id": i, "division_name": n, "dept_id": None, "description": n}
                                   for i, n in DIVISIONS])
    insert_rows(cur, "master_departments", [{"dept_name": n, "dept_code": s, "description": n, "is_active": 1}
                                            for _, n, s in DEPARTMENTS])
    insert_rows(cur, "master_designations", [{"designation_name": n, "designation_code": f"D{i:02d}",
                                              "category": None, "description": n, "is_active": 1}
                                             for i, n, _ in DESIGNATIONS])
    insert_rows(cur, "master_divisions", [{"division_name": n, "division_code": f"DV{i}", "description": n,
                                           "is_active": 1} for i, n in DIVISIONS])
    insert_rows(cur, "master_branches", [{"branch_name": BRANCH["vBranch"], "branch_code": "CBE",
                                          "address": BRANCH["vAdress1"] + ", " + BRANCH["vAdress2"], "is_active": 1}])

    # ---- employees (eHR)
    E, EC, EA, ECON, EP, AMEN, EST, EREL, EEXP, ELANG, TPF, NESI = ([] for _ in range(12))
    for k, e in enumerate(emps, start=1):
        no = e["no"]
        area, pin = rnd.choice(AREAS)
        addr1 = f"{rnd.randint(1, 250)}, {rnd.choice(STREETS)}"
        mob = phone()
        e["phone"] = mob
        e["email"] = f"{e['first'].lower()}.{e['last'].lower()}@ves.com"
        e["area"], e["pin"], e["addr1"] = area, pin, addr1
        father = rnd.choice(MALE_FIRST) + " " + e["last"]
        E.append(dict(
            nEmp_id=no, vCode=str(no), vEmpNo=str(no), nEmpNo=no, Empno3007=no,
            vMr="Ms." if e["female"] else "Mr.", vName=e["name"], vLname=e["last"],
            fGender=2 if e["female"] else 1, DOB=e["dob"], Age=str(TODAY.year - e["dob"].year),
            DOJ=e["doj"], ESIDOJ=e["doj"] if e["esi"] else None, ActDOB=e["dob"], ActDOJ=e["doj"],
            fSingle=2 if e["married"] else 1,
            DOM=(date(min(e["dob"].year + 25, TODAY.year - 1), 5, 10) if e["married"] else None),
            nBloodGrp_id=e["blood"], Live=e["live"], D=datetime.combine(e["doj"], time(10)), U=1,
            nConPF=2 if e["pf"] else 0, nConESI=1 if e["esi"] else 0, vRelation=father, nRelation_id=1,
            nSid=e["shift"], nLate=0, nAppL=0, nAgeProf=1, nAppOrder=k, nPhoto=0,
            AccessCode=str(no), vSalLedger="Salary Payable", vLoanLedger="Staff Loan",
            vSavingsLedger="Savings", nCostCenter_id=e["dept"], nSalaryCenter_id=1, nConfirm=1, nLock=0,
            nOvertime=1 if e["cat"] in ("WorkMen", "Trainee", "NAPS Trainee") else 0, nCO=1, nLateMns=15,
            nEarlyMns=15, nAttInc=1 if e["cat"] == "WorkMen" else 0, nIntrem=0, nNSA=0,
            nPTEli=1 if e["cat"] in ("Staff", "Management") else 0, nBonusEli=1, nGradEli=1, nELEncashEli=1,
            nMinWage=round(e["gross"] * 0.6, 0), nOTWage=round(e["gross"] / 26 / 8, 2), nPFWage=min(xround(e["gross"] * 0.50), PF_WAGE_CEILING),
            ShiftType=1, nVPFPer=0, nBus_id=None, nRoom=None, nAppFNo=f"APP{no}",
            DOLI=e.get("resign_date") or e.get("notice"), RDOL=e.get("lwd"), DOLA=e.get("lwd"),
            nNoticeDys=e["notice_days"],
            ROL=("Better opportunity" if e.get("resign_date") or e.get("notice") else None),
            nResigFNo=(f"RES{no}" if e.get("resign_date") else None),
            LRemark=("Relieved after notice period" if e.get("resign_date") else None),
            nFFEli=0, nUniformDebit=0, nOthDebit=0, nRefund=0, nIDDebit=0,
        ))
        pf_amt = xround(min(xround(e["gross"] * 0.50), PF_WAGE_CEILING) * 0.12) if e["pf"] else 0
        esi_amt = xround((e["gross"] - xround(e["gross"] * 0.10)) * 0.0075) if e["esi"] else 0
        bus = rnd.choice([1, 2, 3, 4]) if (not e["hostel"] and e["cat"] == "WorkMen" and rnd.random() < 0.4) else None
        e["bus"] = bus
        EC.append(dict(
            nEmpComp_id=k, nEmp_id=no, nDesig_id=e["desig"], nCat_id=e["cat_id"],
            vCatCode={"Staff": "S001", "WorkMen": "W001", "Management": "M001", "Trainee": "T001",
                      "NAPS Trainee": "N001"}[e["cat"]],
            nBranch_id=1, nDept_id=e["dept"], nDivision_id=e["division"], nSection_id=rnd.choice([1, 2, 3, 4, 5]),
            DOA=e["doj"], RLive=1, Live=1, D=datetime.combine(e["doj"], time(10)), U=1, wUnit_id=1,
            nSalary=e["gross"], nGross=e["gross"], CTC=round(e["gross"] * 12 + (pf_amt + round(e["gross"] * 0.0325 if e["esi"] else 0)) * 12),
            nPF=pf_amt, nESI=esi_amt, nEPF=pf_amt, nEESI=round(e["gross"] * 0.0325) if e["esi"] else 0,
            nNetPay=e["gross"] - pf_amt - esi_amt, cnNetPay=e["gross"] - pf_amt - esi_amt,
            nBonus=round(e["gross"] * 0.0833), nGraduity=round(e["gross"] * 0.6 * 15 / 26 / 12),
            nEL=0, nGrade_id=1 if e["cat"] in ("Management", "Staff") else 2, nlevel_id=e["level"],
            nReportingTo_id=e["reports_to"], nJobRole_id=4 if e["cat"] in ("Staff", "Management") else 1,
            nGroup_id=2 if e["cat"] in ("Staff", "Management") else 1,
            nHostel_id=e["hostel"], nRoom_id=(rnd.randint(1, 30) if e["hostel"] else None), nBusNo_id=bus,
            nExpYr=round((TODAY - e["doj"]).days / 365.0, 1), nSlab=0, SALHR=round(e["gross"] / 26 / 8, 2),
            nCostingType_id=1, nApprove1_id=e["reports_to"], nPRMT=0, TRNSF=0,
        ))
        e["district"] = "Coimbatore"
        EA.append(dict(nEempAdrs_id=len(EA) + 1, nEmp_id=no, fAddrs_Type=1, vAddress1=addr1, vAddress2=area,
                       vAddress3="Coimbatore", nCity_id=1, nRegion_id=1, nCountry_id=1, nPincode=pin, D=NOW, U=1,
                       Live=1, nDistrict_id=1, nState_id=1, LandMark="Near Bus Stop", IsHostel=0,
                       vDistrict=e["district"]))
        if e["hostel"]:
            EA.append(dict(nEempAdrs_id=len(EA) + 1, nEmp_id=no, fAddrs_Type=2, vAddress1=HOSTELS[e["hostel"] - 1][1],
                           vAddress2="Kaduvettipalayam", vAddress3="Coimbatore", nCity_id=1, nRegion_id=1,
                           nCountry_id=1, nPincode=641659, D=NOW, U=1, Live=1, nDistrict_id=1, nState_id=1,
                           LandMark="VES Hostel", IsHostel=1, vDistrict="Coimbatore"))
        ECON.append(dict(nEContact_id=k, nEmp_id=no, vPContactNos=mob, vMobileNos=mob, vEmailid=e["email"],
                         vWatsApp=mob, Live=1))
        uan = f"10{rnd.randint(10**9, 10**10 - 1)}"
        esino = f"{rnd.randint(10**9, 10**10 - 1)}"
        e["uan"], e["esino"] = uan, esino
        EP.append(dict(nEProof_id=k, nEmp_id=no, nPFNo=(f"TNCBE00123450000{no}" if e["pf"] else "0"),
                       nESINo=(esino if e["esi"] else "0"), nUANNo=(uan if e["pf"] else None),
                       AdhNo=f"{rnd.randint(2000, 9999)} {rnd.randint(1000, 9999)} {rnd.randint(1000, 9999)}",
                       naadharno=None, nPANNo=("".join(rnd.choice("ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(5))
                                               + f"{rnd.randint(1000, 9999)}" + rnd.choice("ABCDEFGHJK")),
                       vAcNo=str(rnd.randint(10**11, 10**12 - 1)), vAccName=e["name"].upper(), nbank_id=1,
                       nAcType_id=1, PFDOJ=e["doj"] if e["pf"] else None, ESIDOJ=e["doj"] if e["esi"] else None,
                       nPFBranch_id=1, nESIBranch_id=1, Live=1, D=NOW, U=1))
        if e["pf"]:
            TPF.append(dict(nempno=no, vname=e["name"], PFno=f"TNCBE00123450000{no}", UANNo=uan, nemp_id=no))
        if e["esi"]:
            NESI.append(dict(vempno=no, uan=uan, vname=e["name"], nesi=esino, nemp_id=no))
        AMEN.append(dict(nAmenities_id=k, nEmp_id=no, nHostel_id=e["hostel"],
                         nRoom_id=(EC[-1]["nRoom_id"]), nBus_id=bus, nCanteen=1, nBreakFast=1 if e["hostel"] else 0,
                         nLunch=1, nDinner=1 if e["hostel"] else 0, nUser_id=1, D=NOW,
                         nHostel=1 if e["hostel"] else 0, nTransport=1 if bus else 0, nBusFare=(500 if bus else 0)))
        q = {"Management": 12, "Staff": rnd.choice([4, 5, 7, 8]), "WorkMen": rnd.choice([1, 2, 3, 4]),
             "Trainee": rnd.choice([4, 5, 6]), "NAPS Trainee": rnd.choice([3, 4])}[e["cat"]]
        EST.append(dict(nEStudy_id=len(EST) + 1, nEmp_id=no, nQual_id=q, nQB_id=rnd.randint(1, 10),
                        nCollegeSchool_id=rnd.randint(1, 12), nUniversityBoard_id=rnd.randint(1, 6),
                        nPercentage=rnd.randint(55, 92), nYearodCom=str(e["dob"].year + 21), Live=1))
        EREL.append(dict(nERelation_id=len(EREL) + 1, nEmp_id=no, vRelationName=father, nRelation_id=1,
                         Dob=date(e["dob"].year - 28, 3, 15), nAge=TODAY.year - e["dob"].year + 28,
                         vOccupication="Farmer", ESInom=1, PFnom=1, Share=100, nActive=1, D=NOW, U=0, Live=1))
        if e["cat"] in ("Staff", "Management"):
            EEXP.append(dict(nExperience_id=len(EEXP) + 1, nEmp_id=no, cCompany=rnd.choice(
                ["LMW Ltd", "Pricol Ltd", "Roots Industries", "Elgi Equipments", "Suguna Pumps"]),
                cYearFrom=str(e["doj"].year - 4), cYearTo=str(e["doj"].year), nExpYears=4,
                cDesignation=desig_name[e["desig"]], nLastSalary=round(e["gross"] * 0.8), D=NOW, U=0, Live=1))
        ELANG.append(dict(nEmpLang_id=len(ELANG) + 1, nemp_id=no, nLang_id=1, nread=1, nwrite=1, nspeak=1,
                          Live=1, nUnderstand=1))
        ELANG.append(dict(nEmpLang_id=len(ELANG) + 1, nemp_id=no, nLang_id=2, nread=1,
                          nwrite=1 if e["cat"] != "WorkMen" else 0, nspeak=1, Live=1, nUnderstand=1))
    insert_rows(cur, "Employee", E, identity=True)
    insert_rows(cur, "EmployeeCompany", EC, identity=True)
    insert_rows(cur, "EAddress", EA, identity=True)
    insert_rows(cur, "EContact", ECON, identity=True)
    insert_rows(cur, "EProofNos", EP, identity=True)
    insert_rows(cur, "EmpAmenities", AMEN, identity=True)
    insert_rows(cur, "EStudies", EST, identity=True)
    insert_rows(cur, "ERelation", EREL, identity=True)
    insert_rows(cur, "EExperience", EEXP, identity=True)
    insert_rows(cur, "EmpLanguages", ELANG, identity=True)
    insert_rows(cur, "TPFNo", TPF)
    insert_rows(cur, "nesi", NESI)
    print(f"seeded {len(E)} employees")

    # ---- users (HR application logins)
    def h(pw):
        return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=8)).decode()

    users = [
        dict(employee_id="1", username="admin", email="admin@ves.com", password_hash=h("admin123"),
             full_name="System Administrator", role="Admin", department="Admin", position="Administrator"),
        dict(employee_id="2", username="hr_manager", email="hr@ves.com", password_hash=h("hr123"),
             full_name="Lakshmi Narayanan", role="HR", department="HRD", position="Senior HR Executive"),
        dict(employee_id="3", username="md", email="md@ves.com", password_hash=h("md123"),
             full_name="Managing Director", role="MD", department="Admin", position="Managing Director"),
    ]
    for u in users:
        u.update(hire_date=date(2015, 4, 1), is_active=1, account_status="Active", leave_balance=12,
                 must_change_password=0, created_at=NOW, updated_at=NOW, gender="Male", city="Coimbatore",
                 branch_id=1, branch_name=BRANCH["vBranch"], branch_code="CBE")
    usernames = set()
    shared_hash = {}
    for e in emps:
        un = f"{e['first'].lower()}.{e['last'].lower()}"
        if un in usernames:
            un = f"{un}{e['no']}"
        usernames.add(un)
        e["username"] = un
        pw = f"Ves@{e['no']}"
        shared_hash[e["no"]] = h(pw)
        s = shift_by_id[e["shift"]]
        users.append(dict(
            employee_id=str(e["no"]), username=un, email=e["email"], password_hash=shared_hash[e["no"]],
            full_name=e["name"], role="Employee", employee_category=e["cat"], shift=e["shift"],
            department=dept_name[e["dept"]], position=desig_name[e["desig"]], division=div_name[e["division"]],
            hire_date=e["doj"], salary=e["gross"], gross_salary=e["gross"], ctc=EC[e["no"] - 1001]["CTC"],
            phone=e["phone"], address=e["addr1"], address_line2=e["area"], city="Coimbatore",
            pincode=str(e["pin"]), emergency_contact=E[e["no"] - 1001]["vRelation"] + " - " + phone(),
            leave_balance=int(e["el_ent"]), el_entitlement=e["el_ent"], district=e["district"],
            notice_period_days=e["notice_days"], is_active=e["live"],
            account_status="Active" if e["live"] else "Inactive",
            gender="Female" if e["female"] else "Male", date_of_birth=e["dob"], blood_group_id=e["blood"],
            marital_status="Married" if e["married"] else "Single", address_type="Permanent",
            designation_id=e["desig"], reporting_to_id=e["reports_to"],
            reporting_manager_name=next((x["name"] for x in emps if x["no"] == e["reports_to"]), None),
            branch_id=1, branch_name=BRANCH["vBranch"], branch_code="CBE", grade_id=1, grade_name="A",
            level_id=e["level"], level_name=f"L{e['level']}", category_id=e["cat_id"],
            working_hours_per_day=s[5], shift_code=s[2], shift_period=f"{s[3]}-{s[4]}", shift_day="Mon-Sat",
            pf_contribution=EC[e["no"] - 1001]["nPF"], esi_contribution=EC[e["no"] - 1001]["nESI"],
            net_pay=EC[e["no"] - 1001]["nNetPay"], salary_per_hour=round(e["gross"] / 26 / 8, 2),
            pf_applicable=1 if e["pf"] else 0, pf_contribution_enabled=1 if e["pf"] else 0,
            esi_applicable=1 if e["esi"] else 0, esi_date_of_joining=e["doj"] if e["esi"] else None,
            experience=f"{round((TODAY - e['doj']).days / 365.0, 1)} Yrs",
            date_of_leaving=e.get("lwd"), left_status=0 if e["live"] else 1, confirmation_status=1,
            actual_date_of_birth=e["dob"], actual_date_of_joining=e["doj"],
            resignation_date=e.get("resign_date") or e.get("notice"), relieving_date=e.get("lwd"),
            hostel_flag=1 if e["hostel"] else 0, hostel_id=e["hostel"],
            hostel_name=HOSTELS[e["hostel"] - 1][1] if e["hostel"] else None,
            bus_id=e["bus"], bus_number=(f"TN 37 BUS {e['bus']}" if e["bus"] else None),
            room_number=(str(EC[e["no"] - 1001]["nRoom_id"]) if e["hostel"] else None),
            employee_code=str(e["no"]), access_code=str(e["no"]), must_change_password=0,
            created_at=datetime.combine(e["doj"], time(10)), updated_at=NOW,
            last_login=(NOW - timedelta(days=rnd.randint(0, 20))) if rnd.random() < 0.5 else None,
        ))
    cols = sorted({k for u in users for k in u})
    insert_rows(cur, "users", [{c: u.get(c) for c in cols} for u in users])
    print(f"seeded {len(users)} user logins")

    # ---- system settings / holidays
    cur.execute("UPDATE system_settings SET setting_value = 'VES Engineering Services' WHERE setting_key = 'company_name'")
    hol = []
    for y in (TODAY.year - 1, TODAY.year, TODAY.year + 1):
        for d, n in tn_holidays(y):
            hol.append(dict(holiday_date=d, holiday_name=n, day_of_week=d.strftime("%A"), year=y, created_at=NOW))
    insert_rows(cur, "holidays", hol)
    holidays = {d["holiday_date"] for d in hol}
    conn.close()
    return holidays


# --------------------------------------------------------------------------
# attendance + punches
# --------------------------------------------------------------------------
def build_attendance(emps, holidays):
    """Returns dict (empno, date) -> (in_dt, out_dt or None, status)"""
    shift_by_id = {s[0]: s for s in SHIFTS}
    start = add_months(TODAY.replace(day=1), -2)
    att = {}
    leave_days = {}
    d = start
    while d <= TODAY:
        if d.weekday() != 6 and d not in holidays:
            for e in emps:
                if e["doj"] > d:
                    continue
                if not e["live"] and e.get("lwd") and d > e["lwd"]:
                    continue
                r = rnd.random()
                if r < 0.045:
                    att[(e["no"], d)] = (None, None, "Absent")
                    continue
                if r < 0.065:
                    att[(e["no"], d)] = (None, None, "Leave")
                    leave_days.setdefault(e["no"], []).append(d)
                    continue
                s = shift_by_id[e["shift"]]
                fh, fm = map(int, s[3].split(":"))
                th, tm = map(int, s[4].split(":"))
                sin = datetime.combine(d, time(fh, fm))
                sout = datetime.combine(d, time(th, tm))
                if sout <= sin:
                    sout += timedelta(days=1)
                late = rnd.random() < 0.09
                in_dt = sin + timedelta(minutes=(rnd.randint(16, 55) if late else rnd.randint(-20, 10)),
                                        seconds=rnd.randint(0, 59))
                ot = 0
                if e["cat"] in ("WorkMen", "Trainee", "NAPS Trainee") and rnd.random() < 0.3:
                    ot = rnd.choice([60, 90, 120, 150, 180, 240])
                out_dt = sout + timedelta(minutes=rnd.randint(0, 20) + ot, seconds=rnd.randint(0, 59))
                if rnd.random() < 0.03:
                    out_dt = sout - timedelta(minutes=rnd.randint(30, 120))  # early exit
                if d == TODAY:
                    if in_dt > NOW:
                        continue
                    if out_dt > NOW:
                        out_dt = None
                att[(e["no"], d)] = (in_dt, out_dt, "Late" if late else "Present")
        d += timedelta(days=1)
    return att, leave_days


def seed_punches(server, emps, att):
    conn = connect(server, "etimetracklite1")
    cur = conn.cursor()
    by_table = {}
    for (no, d), (i, o, st) in att.items():
        if i is None:
            continue
        by_table.setdefault(f"DeviceLogs_{d.month}_{d.year}", []).append((no, i, o))
    for name, rows in sorted(by_table.items()):
        cur.execute(device_log_ddl(name))
        data = []
        for no, i, o in rows:
            data.append(dict(DownloadDate=i + timedelta(minutes=5), DeviceId=1, UserId=str(no), LogDate=i,
                             Direction="in", AttDirection="in", C1="in", WorkCode="0", UpdateFlag=0,
                             IsApproved=1, CreatedDate=i, LastModifiedDate=i))
            if o is not None:
                data.append(dict(DownloadDate=o + timedelta(minutes=5), DeviceId=2, UserId=str(no), LogDate=o,
                                 Direction="out", AttDirection="out", C1="out", WorkCode="0", UpdateFlag=0,
                                 IsApproved=1, CreatedDate=o, LastModifiedDate=o))
        data.sort(key=lambda r: r["LogDate"])
        insert_rows(cur, name, data)
        print(f"  {name}: {len(data)} punches")
    # an empty table for next month too, as the device software pre-creates it
    nm = add_months(TODAY.replace(day=1), 1)
    cur.execute(device_log_ddl(f"DeviceLogs_{nm.month}_{nm.year}"))

    # Punch_Tym (self check-in summary table) for the last 30 days
    names = {e["no"]: e["name"] for e in emps}
    pt = []
    for (no, d), (i, o, st) in att.items():
        if i is None or (TODAY - d).days > 30:
            continue
        hrs = round((o - i).total_seconds() / 3600, 2) if o else None
        pt.append(dict(employee_id=str(no), employee_name=names[no], punch_date=d.isoformat(),
                       punch_in_time=i.strftime("%H:%M:%S"), punch_out_time=o.strftime("%H:%M:%S") if o else None,
                       total_hours=hrs, status="Present", late_entry=1 if st == "Late" else 0,
                       early_exit=1 if (o and o.time() < time(16, 30) and i.time() < time(10)) else 0,
                       overtime_hours=max(0, round(hrs - 9, 2)) if hrs else 0, updated_at=NOW.isoformat()))
    insert_rows(cur, "Punch_Tym", pt)
    conn.close()


# --------------------------------------------------------------------------
# payroll (ESalary / EMonthDays / ESalarySplitup / AttInc / Bonus)
# --------------------------------------------------------------------------
def seed_payroll(server, emps, holidays):
    conn = connect(server, "gla_hr_master")
    cur = conn.cursor()
    first = add_months(TODAY.replace(day=1), -19)
    S, MD, SP, AI = [], [], [], []
    sal_id = days_id = ai_id = 0
    for (y, m) in month_iter(first, TODAY):
        mstart = date(y, m, 1)
        mend = date(y, m, calendar.monthrange(y, m)[1])
        sundays = sum(1 for i in range(mend.day) if date(y, m, i + 1).weekday() == 6)
        hols = sum(1 for hd in holidays if hd.year == y and hd.month == m and hd.weekday() != 6)
        work_days = mend.day - sundays
        datelog = y * 100 + m
        for e in emps:
            if e["doj"] > mend:
                continue
            if not e["live"] and e.get("lwd") and e["lwd"] < mstart:
                continue
            gross = float(e["gross"])
            if (y, m) < (TODAY.year, 4):
                gross = round(gross * 0.93, 0)  # salary before this year's April increment
            bas, hra = xround(gross * 0.50), xround(gross * 0.25)
            oth = xround(gross * 0.15)
            spl = xround(gross * 0.10)  # washing allowance
            sal_days = 26.0
            eligible = work_days - hols
            if e["doj"] > mstart:
                eligible = sum(1 for i in range(e["doj"].day - 1, mend.day)
                               if date(y, m, i + 1).weekday() != 6)
            if not e["live"] and e.get("lwd") and e["lwd"] <= mend:
                eligible = sum(1 for i in range(0, e["lwd"].day) if date(y, m, i + 1).weekday() != 6)
            absent = rnd.choice([0, 0, 0, 0.5, 1, 1, 2, 3])
            el = rnd.choice([0, 0, 0, 1, 1, 2]) if e["cat"] in ("Staff", "WorkMen") else 0
            present = max(0.0, min(sal_days, eligible - absent - el))
            paid = min(sal_days, present + el + hols)
            lop = max(0.0, sal_days - paid)
            earned = xround(gross / sal_days * paid)
            ot_days = rnd.choice([0, 0, 1, 2]) if e["cat"] in ("WorkMen", "Trainee", "NAPS Trainee") else 0
            ot_hours = (rnd.choice([0, 4, 8, 12, 16, 20, 24, 30]) + ot_days * 8) if e["cat"] in ("WorkMen", "Trainee", "NAPS Trainee") else 0
            hr_rate = gross / 26 / 8
            ot_pay = round(ot_hours * hr_rate * 1.5)
            allowance = 500 if e["cat"] == "WorkMen" and rnd.random() < 0.3 else 0
            grosspay = earned + ot_pay + allowance
            # PF / ESI as per the client's 'PF Calculation Model.xlsx':
            #   earned components = ROUND(earned * 50% / 25% / 15% / 10%)
            #   PF salary  = earned BA & DA, capped at PF_WAGE_CEILING; EPF = ROUND(12%)
            #   ESI salary = earned BA&DA + HRA + OA, only when fixed gross <= 21000; ESI = ROUND(0.75%)
            e_ba, e_hra, e_oa = xround(earned * 0.50), xround(earned * 0.25), xround(earned * 0.15)
            pf_gross = e_ba
            pf_wage = min(pf_gross, PF_WAGE_CEILING)
            pf = xround(pf_wage * 0.12) if e["pf"] else 0
            esi_gross = (e_ba + e_hra + e_oa) if (e["esi"] and gross <= 21000) else 0
            esi = xround(esi_gross * 0.0075) if e["esi"] else 0
            esi_f = round(esi_gross * 0.0325) if e["esi"] else 0
            ptax = (1250 if gross > 75000 else 690 if gross > 45000 else 315 if gross > 30000 else 0) \
                if m in (9, 3) else 0
            tds = round(gross * 0.08) if e["cat"] == "Management" else 0
            mess = rnd.choice([0, 300, 450, 600]) if e["cat"] in ("WorkMen", "Trainee", "NAPS Trainee") else 0
            room = 750 if e["hostel"] else 0
            dress = 250 if (e["doj"].year == y and e["doj"].month == m) else 0
            saladv = rnd.choice([0] * 9 + [1000, 2000]) if e["cat"] == "WorkMen" else 0
            tot_ded = pf + esi + ptax + tds + mess + room + dress + saladv
            net = grosspay - tot_ded
            sal_id += 1
            S.append(dict(
                nSalary_id=sal_id, nEmpComp_id=e["no"] - 1000, nEmp_id=e["no"], FrmDt=mstart, ToDt=mend,
                nMonth_id=m, nYear=y, nDateLog_id=datelog, nGrossPay=grosspay, nPFGrossPay=pf_gross,
                nESIGrossPay=esi_gross, nAllowance=allowance, nIncentives=0, nOTPay=ot_pay,
                nDaySal=gross / 26, nPFDaySal=round(pf_gross / 26, 2), nLOP=round(gross - earned),
                nPF=pf, nESI=esi, nPF_F=pf,
                nPF_S=round(min(pf_gross, EPS_WAGE_CEILING) * 0.005) if e["pf"] else 0, nESI_F=esi_f,
                nPFPer=12 if e["pf"] else 0, nESIPer=0.75 if e["esi"] else 0, nMess=mess, nMastery=room,
                nSalAdv=saladv, nDress=dress, nDeduction=tot_ded, nNetPay=net, nPay=net, PaidAmt=net,
                nPaidStaus=1, nProTax=ptax, nTDS=tds, nBonus=0, nOTD=ot_days, nTDays=sal_days, nOTH=ot_hours,
                RLive=1, nSal=gross, nHrSal=round(hr_rate, 2), nEarned=earned, nTotDedtn=tot_ded,
                nCTC=gross + (pf if e["pf"] else 0) + esi_f, nPStatus=1, nPrDys=present, nLOPDays=lop,
                nOTHours=ot_hours, nstatus=1, nFixedSal=gross, SalLock=1,
                ACCNO=None, PFNO=(f"TNCBE00123450000{e['no']}" if e["pf"] else None),
                UANNO=e["uan"] if e["pf"] else None, ESINO=e["esino"] if e["esi"] else None, nBank_id=1,
                nPayType=1, nPF_A=round(pf_wage * 0.005) if e["pf"] else 0, nPF_E=0, nVPF=0,
                BonusEli=1, GradEli=1, ELEncashEli=1, nPFELi=2 if e["pf"] else 0, nESIEli=2 if e["esi"] else 0,
            ))
            days_id += 1
            MD.append(dict(nDays_id=days_id, FrmDt=mstart, ToDt=mend, nMonth_id=m, nYear=y, nDays=mend.day,
                           nDateLog_id=datelog, nEmp_id=e["no"], nSalDays=sal_days, nDuty=present, nX=absent,
                           nWO=sundays, nEL=el, nHH=hols, nOTDays=ot_days, nLOPD=lop, nOTH=ot_hours,
                           EL_ADD=1 if e["cat"] in ("Staff", "WorkMen") else 0, EL_UTL=el, nPDays=present,
                           Verifiyed=1, Approved=1, AttLock=1, nWHRS=present * 8, nShiftHRS=8, D=NOW, U=1))
            SP.append(dict(nemp_id=e["no"], ndatelog_id=datelog, dot=mend, bas=bas, hra=hra, conv=0, other=oth, spl=spl))
            ai_id += 1
            AI.append(dict(nAInc_id=ai_id, nEmp_id=e["no"], nMonth_id=m, nyear=y, ndatelog_Id=datelog,
                           nPDays=present + el + hols, nSDays=float(eligible), nPMPDays=0, nPMSDays=0,
                           nIncAmt=1500 if present + el + hols >= eligible else 0, dof=mstart, dot=mend))
    insert_rows(cur, "ESalary", S, identity=True)
    insert_rows(cur, "EMonthDays", MD, identity=True)
    insert_rows(cur, "ESalarySplitup", SP)
    insert_rows(cur, "AttInc", AI, identity=True)
    print(f"seeded {len(S)} monthly salary records ({first:%b %Y} - {TODAY:%b %Y})")

    # eHR Bonus table for last FY
    fy = TODAY.year - 1 if TODAY.month >= 4 else TODAY.year - 2
    B = []
    for e in emps:
        earned = sum(s["nEarned"] for s in S if s["nEmp_id"] == e["no"] and
                     ((s["nYear"] == fy and s["nMonth_id"] >= 4) or (s["nYear"] == fy + 1 and s["nMonth_id"] <= 3)))
        if earned:
            B.append(dict(nBonus_id=len(B) + 1, nemp_id=e["no"], nempcomp_id=e["no"] - 1000, nyear=fy,
                          nBonus=round(earned * 0.0833), D=NOW, U=1, ntax=0, nEarnedBonus=round(earned * 0.0833)))
    insert_rows(cur, "Bonus", B, identity=True)
    conn.close()
    return S


# --------------------------------------------------------------------------
# HR app transactional data
# --------------------------------------------------------------------------
def seed_hr_app(server, emps, att, leave_days, salaries):
    conn = connect(server, "gla_hr_master")
    cur = conn.cursor()
    live = [e for e in emps if e["live"]]
    shift_by_id = {s[0]: s for s in SHIFTS}

    # attendance (HR app table) - last 60 days
    A = []
    for (no, d), (i, o, st) in att.items():
        if (TODAY - d).days > 60:
            continue
        hrs = round((o - i).total_seconds() / 3600, 2) if (i and o) else None
        A.append(dict(employee_id=str(no), date=d, clock_in=i.time().replace(microsecond=0) if i else None,
                      clock_out=o.time().replace(microsecond=0) if o else None,
                      status="Present" if st in ("Present", "Late") else st, hours_worked=hrs,
                      notes="Late entry" if st == "Late" else None, created_at=NOW, updated_at=NOW))
    insert_rows(cur, "attendance", A)

    # leave balances + applications + history
    LB, LA, LH = [], [], []
    for e in emps:
        for y in (TODAY.year - 1, TODAY.year):
            used = 0.0
            if y == TODAY.year:
                used = float(min(len(leave_days.get(e["no"], [])), 6))
            elig = e["el_ent"] > 0
            cf = rnd.choice([0, 1, 2, 3]) if (elig and y == TODAY.year) else 0
            tot = e["el_ent"] + cf
            used = min(used, tot)
            LB.append(dict(employee_id=str(e["no"]), leave_year=y, casual_leave=12, sick_leave=12, earned_leave=15,
                           maternity_leave=0, paternity_leave=0, comp_off=0, carried_forward=cf,
                           carry_forward_expiry=date(y, 3, 31) if cf else None, el_total=tot, el_used=used,
                           el_available=max(0, tot - used), carry_forward_days=cf, created_at=NOW, updated_at=NOW))
    insert_rows(cur, "leave_balances", LB)
    reasons = ["Family function", "Not feeling well", "Personal work", "Native place visit",
               "Medical checkup", "Child school meeting", "House shifting", "Festival at native",
               "Bank work", "Marriage function of relative"]
    app_id = 0
    for e in rnd.sample([x for x in live if x["cat"] in ("Staff", "WorkMen")], 45):
        for _ in range(rnd.choice([1, 1, 2])):
            app_id += 1
            past = rnd.random() < 0.7
            st = rnd.choice(["Approved", "Approved", "Approved", "Rejected"]) if past else "Pending"
            sd = (TODAY - timedelta(days=rnd.randint(5, 80))) if past else (TODAY + timedelta(days=rnd.randint(1, 20)))
            while sd.weekday() == 6:
                sd += timedelta(days=1)
            ndays = rnd.choice([1, 1, 1, 2, 3])
            ed = sd + timedelta(days=ndays - 1)
            lt = "EL" if rnd.random() < 0.8 else "LOP"
            applied = datetime.combine(sd - timedelta(days=rnd.randint(1, 7)), time(rnd.randint(9, 17), rnd.randint(0, 59)))
            LA.append(dict(id=app_id, employee_id=str(e["no"]), leave_type=lt, start_date=sd, end_date=ed,
                           total_days=ndays, reason=rnd.choice(reasons), status=st, applied_on=applied,
                           reviewed_by=("hr_manager" if st != "Pending" else None),
                           reviewed_on=(applied + timedelta(days=1) if st != "Pending" else None),
                           reviewer_comments=({"Approved": "Approved", "Rejected": "Production target - please reschedule"}
                                              .get(st)), created_at=applied, is_half_day=0, half_day_session=None))
            LH.append(dict(employee_id=str(e["no"]), application_id=app_id, action_type="APPLIED",
                           action_by=e["username"], action_date=applied, leave_days=ndays, balance_before=12,
                           balance_after=12, remarks=f"Leave applied: {lt} for {ndays} day(s)", created_at=applied,
                           leave_year=sd.year, leave_type=lt))
            if st != "Pending":
                LH.append(dict(employee_id=str(e["no"]), application_id=app_id, action_type=st.upper(),
                               action_by="hr_manager", action_date=applied + timedelta(days=1), leave_days=ndays,
                               balance_before=12, balance_after=(12 - ndays if st == "Approved" and lt == "EL" else 12),
                               remarks=f"Leave {st.lower()} by HR", created_at=applied + timedelta(days=1),
                               leave_year=sd.year, leave_type=lt))
    insert_rows(cur, "leave_applications", LA, identity=True)
    insert_rows(cur, "leave_history", LH)

    # shift allocations
    SA = []
    for e in live:
        s = shift_by_id[e["shift"]]
        SA.append(dict(employee_id=str(e["no"]), shift_id=s[0], shift_name=s[1],
                       start_date=max(e["doj"], date(TODAY.year, 1, 1)), end_date=None,
                       notes="Initial allocation", created_by="hr_manager", created_at=NOW, updated_at=NOW))
    for e in rnd.sample([x for x in live if x["cat"] == "WorkMen"], 12):
        st = TODAY + timedelta(days=rnd.randint(1, 10))
        sid = rnd.choice([2, 4, 12, 13])
        SA.append(dict(employee_id=str(e["no"]), shift_id=sid, shift_name=shift_by_id[sid][1], start_date=st,
                       end_date=st + timedelta(days=13), notes="Rotation - production requirement",
                       created_by="hr_manager", created_at=NOW, updated_at=NOW))
    insert_rows(cur, "shift_allocations", SA)

    # bonus payments for last FY (finalized for half, draft for some)
    fy = TODAY.year - 1 if TODAY.month >= 4 else TODAY.year - 2
    BP = []
    for e in emps:
        earned = sum(s["nEarned"] for s in salaries if s["nEmp_id"] == e["no"] and
                     ((s["nYear"] == fy and s["nMonth_id"] >= 4) or (s["nYear"] == fy + 1 and s["nMonth_id"] <= 3)))
        if not earned or rnd.random() < 0.15:
            continue
        xg = rnd.choice([0, 0, 0.02, 0.05])
        ba, xa = round(earned * 0.0833, 2), round(earned * xg, 2)
        tot = ba + xa
        BP.append(dict(employee_id=str(e["no"]), fy_start_year=fy, earned_gross=earned, bonus_pct=0.0833,
                       ex_gratia_pct=xg, bonus_amount=ba, ex_gratia_amt=xa, total_amount=tot, eligibility_pct=1.0,
                       net_amount=tot, status=rnd.choice(["Paid", "Paid", "Draft"]),
                       notes="Diwali bonus", created_by="hr_manager", created_at=NOW, updated_at=NOW))
    insert_rows(cur, "bonus_payments", BP)

    # appraisals
    labels = {1: "Poor", 2: "Needs Improvement", 3: "Meets Expectations", 4: "Exceeds Expectations", 5: "Outstanding"}
    pct = {1: 0.0, 2: 0.03, 3: 0.06, 4: 0.10, 5: 0.15}
    AP = []
    for e in rnd.sample([x for x in live if x["cat"] in ("Staff", "WorkMen", "Management")], 40):
        r = rnd.choices([2, 3, 3, 4, 4, 5], k=1)[0]
        before = float(e["gross"]) * 0.93
        AP.append(dict(employee_id=str(e["no"]), review_date=date(TODAY.year, 4, rnd.randint(1, 25)),
                       reviewer_name=rnd.choice(["Lakshmi Narayanan", "Plant Manager", "Production Manager"]),
                       rating=r, rating_label=labels[r], appraisal_pct=pct[r], before_salary=round(before, 2),
                       after_salary=round(before * (1 + pct[r]), 2),
                       comments=rnd.choice(["Good team player", "Consistent output, punctual",
                                            "Needs to improve quality awareness", "Handled new machine well",
                                            "Excellent ownership on shop floor"]),
                       status=rnd.choice(["Final", "Final", "Draft"]), created_by="hr_manager",
                       created_at=NOW, updated_at=NOW))
    insert_rows(cur, "appraisal_records", AP)

    # full & final settlements for resigned employees
    FF = []
    for e in [x for x in emps if not x["live"]]:
        gross = float(e["gross"])
        dw = float(min(26, e["lwd"].day))
        pend = round(gross * dw / 26, 2)
        bonus = round(gross * 0.0833 * max(1, e["lwd"].month - 3), 2)
        el_days = float(rnd.randint(2, 10))
        enc = round(gross / 26 * el_days, 2)
        idd, uni = 100.0, 250.0
        st = rnd.choice(["Paid", "Approved", "Draft"])
        FF.append(dict(employee_id=str(e["no"]), resignation_date=e["resign_date"], last_working_date=e["lwd"],
                       monthly_gross=gross, days_worked=dw, pending_salary=pend,
                       bonus_breakdown_json=json.dumps([{"fy": f"FY {e['lwd'].year}-{(e['lwd'].year + 1) % 100:02d}",
                                                         "amount": bonus}]),
                       pending_bonus_total=bonus, unused_el_days=el_days, el_encashment=enc, id_card_debit=idd,
                       uniform_debit=uni, other_debit=0, refund_amount=0,
                       net_payable=round(pend + bonus + enc - idd - uni, 2), status=st,
                       notes="Full & final settlement", created_by="hr_manager", created_at=NOW, updated_at=NOW))
    insert_rows(cur, "final_settlements", FF)

    # OT entries + regularisation
    OT = []
    for (no, d), (i, o, st) in att.items():
        if i and o and (TODAY - d).days <= 30 and (o - i).total_seconds() / 3600 > 10 and rnd.random() < 0.5:
            hrs = round((o - i).total_seconds() / 3600 - 8.5, 1)
            e = emps[no - 1001]
            OT.append(dict(employee_id=str(no), date=d, ot_hours=max(0.5, hrs), holiday_ot_hours=0,
                           shift_name=shift_by_id[e["shift"]][1], entered_by="hr_manager", created_at=NOW))
    insert_rows(cur, "ot_entries", OT)
    REG = []
    for (no, d), (i, o, st) in rnd.sample([kv for kv in att.items() if kv[1][2] in ("Late", "Absent")
                                           and (TODAY - kv[0][1]).days <= 30], 25):
        REG.append(dict(employee_id=str(no), date=d, original_clock_in=i.strftime("%H:%M:%S") if i else None,
                        original_clock_out=o.strftime("%H:%M:%S") if o else None, corrected_clock_in="08:00:00",
                        corrected_clock_out="16:30:00", original_status=st, corrected_status="Present",
                        corrected_hours_worked=8.5,
                        reason=rnd.choice(["Biometric not working", "Official duty - customer visit",
                                           "Forgot to punch", "Gate pass approved by supervisor"]),
                        applied_by="hr_manager", created_at=NOW))
    insert_rows(cur, "attendance_regularisation", REG)

    # canteen logs + meal tokens (last 30 days)
    CL, MT = [], []
    for (no, d), (i, o, st) in att.items():
        if i is None or (TODAY - d).days > 30:
            continue
        e = emps[no - 1001]
        if e["cat"] in ("Management",) or rnd.random() < 0.25:
            continue
        sh = shift_by_id[e["shift"]][1]
        lunch_t = time(12, rnd.randint(0, 59), rnd.randint(0, 59))
        if d == TODAY and datetime.combine(d, lunch_t) > NOW:
            continue
        CL.append(dict(employee_id=str(no), date=d, time=lunch_t, shift=sh, meal_type="Lunch", status="Approved",
                       rejection_reason=None, created_at=datetime.combine(d, lunch_t), amount=30, is_ot_meal=0,
                       employee_name=e["name"], employee_category=e["cat"]))
        if e["hostel"]:
            bt = time(7, rnd.randint(0, 59))
            CL.append(dict(employee_id=str(no), date=d, time=bt, shift=sh, meal_type="Breakfast", status="Approved",
                           rejection_reason=None, created_at=datetime.combine(d, bt), amount=20, is_ot_meal=0,
                           employee_name=e["name"], employee_category=e["cat"]))
        if o and (o - i).total_seconds() > 11 * 3600 and rnd.random() < 0.6:
            dt_ = time(19, rnd.randint(30, 59))
            CL.append(dict(employee_id=str(no), date=d, time=dt_, shift=sh, meal_type="Dinner", status="Approved",
                           rejection_reason=None, created_at=datetime.combine(d, dt_), amount=40, is_ot_meal=1,
                           employee_name=e["name"], employee_category=e["cat"]))
        if rnd.random() < 0.02:
            CL.append(dict(employee_id=str(no), date=d, time=time(13, 10), shift=sh, meal_type="Lunch",
                           status="Rejected", rejection_reason="Already Served",
                           created_at=datetime.combine(d, time(13, 10)), amount=0, is_ot_meal=0,
                           employee_name=e["name"], employee_category=e["cat"]))
        if e["cat"] in ("WorkMen", "Trainee", "NAPS Trainee"):
            MT.append(dict(employee_id=str(no), token_date=d, shift=e["shift"], meal_type="Lunch",
                           status="Redeemed" if d < TODAY else "Issued",
                           redeemed_at=datetime.combine(d, lunch_t) if d < TODAY else None,
                           generated_at=datetime.combine(d, time(6, 0)), amount=30, is_ot_meal=0))
    for r in CL:
        r.update(quantity=1, entry_source="Scanner", remarks=None, entered_by=None)
    # a few manual meal entries made by HR (guests / OT snacks / missed scans)
    rates = {"Breakfast": 20, "Lunch": 30, "Dinner": 40, "Snacks": 15}
    for back in (0, 1, 2):
        d = TODAY - timedelta(days=back)
        if d.weekday() == 6:
            continue
        for e in rnd.sample(live, 6):
            meal = rnd.choice(["Lunch", "Snacks", "Dinner", "Breakfast"])
            qty = rnd.choice([1, 1, 1, 2])
            t = {"Breakfast": time(8, 15), "Lunch": time(13, 5), "Snacks": time(16, 30), "Dinner": time(20, 10)}[meal]
            if d == TODAY and datetime.combine(d, t) > NOW:
                t = time(max(0, NOW.hour - 1), 0)
            CL.append(dict(employee_id=str(e["no"]), date=d, time=t, shift=shift_by_id[e["shift"]][1], meal_type=meal,
                           status="Approved", rejection_reason=None, created_at=datetime.combine(d, t),
                           amount=rates[meal] * qty, is_ot_meal=1 if meal in ("Snacks", "Dinner") else 0,
                           employee_name=e["name"], employee_category=e["cat"], quantity=qty,
                           entry_source="Manual", entered_by="hr_manager",
                           remarks=rnd.choice(["Biometric scan missed", "OT snacks", "Guest meal for visitor",
                                               "Late shift extension", None])))
    insert_rows(cur, "canteen_logs", CL)
    insert_rows(cur, "meal_tokens", MT)

    # employee-wise deductions (fixed amounts; PF/ESI are auto from Gross)
    ED = []
    for e in live:
        def add(code, amount, enabled=1):
            ED.append(dict(employee_id=str(e["no"]), deduction_code=code, is_enabled=enabled, amount=amount,
                           updated_by="hr_manager", updated_at=NOW))
        if e["cat"] in ("Staff", "Management"):
            add("PT", 208 if e["gross"] > 21000 else 0, 1 if e["gross"] > 21000 else 0)
        if e["cat"] == "Management":
            add("TDS", round(e["gross"] * 0.08))
        if e["cat"] in ("WorkMen", "Trainee", "NAPS Trainee"):
            add("FOOD", rnd.choice([450, 600, 750]))
        if e["hostel"]:
            add("ROOM", 750)
        if e["cat"] == "WorkMen" and rnd.random() < 0.12:
            add("ADVANCE", rnd.choice([1000, 1500, 2000]))
        if (TODAY - e["doj"]).days < 120 and e["cat"] != "Management":
            add("UNIFORM", 250)
    insert_rows(cur, "employee_deductions", ED)

    # exit tracking records for resigned / notice-period employees
    reasons = [("Resignation", "Better Opportunity", "Got an offer with higher salary in Tiruppur"),
               ("Resignation", "Personal / Family Reasons", "Moving back to native place to take care of parents"),
               ("Resignation", "Higher Studies", "Joining full-time diploma course"),
               ("Absconding", "Other", "Not reported to duty for more than 10 days, no response to calls"),
               ("Resignation", "Long Working Hours / Shift", "Unable to continue night shift rotation"),
               ("Termination", "Misconduct / Disciplinary", "Repeated safety violations after written warnings"),
               ("Resignation", "Relocation", "Spouse transferred to Chennai"),
               ("Resignation", "Salary / Compensation", "Expecting higher increment")]
    EX = []
    for k, e in enumerate([x for x in emps if not x["live"] or x.get("notice")]):
        et, rs, det = reasons[k % len(reasons)]
        if e["live"] and et != "Resignation":  # people serving notice have resigned
            et, rs, det = reasons[0]
        rdate = e.get("resign_date") or e.get("notice")
        lwd = e.get("lwd") or (rdate + timedelta(days=e["notice_days"]))
        exited = not e["live"]
        EX.append(dict(employee_id=str(e["no"]), exit_type=et, exit_reason=rs, reason_details=det,
                       resignation_date=rdate, last_working_date=lwd, notice_period_days=e["notice_days"],
                       notice_served_days=(lwd - rdate).days if exited else (TODAY - rdate).days,
                       exit_interview_done=1 if exited and et == "Resignation" else 0,
                       exit_interview_notes=("Employee satisfied with team; suggested better canteen food"
                                             if exited and et == "Resignation" else None),
                       assets_returned=1 if exited else 0,
                       ff_status=rnd.choice(["Paid", "Processed"]) if exited else "Pending",
                       rehire_eligible=0 if et in ("Termination", "Absconding") else 1,
                       remarks=None, created_by="hr_manager", created_at=NOW, updated_at=NOW))
    insert_rows(cur, "employee_exits", EX)

    # HR app payroll table (employee self-service payslip) from ESalary
    PR = []
    for s in salaries:
        PR.append(dict(employee_id=str(s["nEmp_id"]), month=f"{s['nYear']}-{s['nMonth_id']:02d}",
                       basic_salary=s["nFixedSal"], allowances=s["nAllowance"], overtime_pay=s["nOTPay"],
                       deductions=s["nTotDedtn"], net_pay=s["nNetPay"], worked_days=int(s["nPrDys"]),
                       leave_days=int(s["nLOPDays"]), processed_by="hr_manager",
                       processed_at=datetime.combine(date(s["nYear"], s["nMonth_id"], 28), time(18))))
    insert_rows(cur, "payroll", PR)

    # employee documents (metadata only)
    DOCS = []
    for e in rnd.sample(live, 30):
        for dt, nm in rnd.sample([("Aadhaar", "Aadhaar Card"), ("PAN", "PAN Card"), ("Photo", "Passport Photo"),
                                  ("Certificate", "Education Certificate"), ("Bank", "Bank Passbook")], 2):
            st = rnd.choice(["Approved", "Approved", "Pending", "Rejected"])
            DOCS.append(dict(employee_id=str(e["no"]), document_type=dt, document_name=nm,
                             file_path=f"uploads/{e['no']}/{dt.lower()}.pdf", uploaded_by=e["username"],
                             uploaded_at=NOW - timedelta(days=rnd.randint(1, 60)), approval_status=st,
                             approved_by=("hr_manager" if st != "Pending" else None),
                             approved_at=(NOW - timedelta(days=rnd.randint(0, 5)) if st != "Pending" else None),
                             notes=("Image not clear, please re-upload" if st == "Rejected" else None)))
    insert_rows(cur, "employee_documents", DOCS)

    # audit logs
    AL = []
    for k in range(150):
        t = NOW - timedelta(minutes=rnd.randint(10, 60 * 24 * 20))
        who = rnd.choice(["hr_manager", "admin", "md"] + [e["username"] for e in rnd.sample(live, 5)])
        act = rnd.choice(["LOGIN_SUCCESS", "LOGIN_SUCCESS", "LEAVE_APPROVED", "EMPLOYEE_UPDATED",
                          "SHIFT_ALLOCATION_CREATED", "LOGOUT", "DOCUMENT_APPROVED"])
        AL.append(dict(user_id=who, action=act, details=json.dumps({"source": "demo"}), ip_address="192.168.1."
                       + str(rnd.randint(10, 200)), user_agent="Mozilla/5.0", timestamp=t))
    insert_rows(cur, "audit_logs", AL)

    print(f"seeded attendance={len(A)} leaves={len(LA)} bonus={len(BP)} appraisals={len(AP)} "
          f"F&F={len(FF)} canteen={len(CL)} OT={len(OT)}")

    # keep identity counters in line with employee numbers for new hires
    cur.execute("DECLARE @m INT = (SELECT MAX(nEmp_id) FROM Employee); DBCC CHECKIDENT ('Employee', RESEED, @m)")
    cur.execute("DECLARE @m INT = (SELECT MAX(nEmpComp_id) FROM EmployeeCompany); DBCC CHECKIDENT ('EmployeeCompany', RESEED, @m)")
    conn.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default=".\\SQLEXPRESS")
    args = ap.parse_args()
    print(f"Building demo databases on {args.server} (today = {TODAY})")
    create_databases(args.server)
    create_schema(args.server)
    emps = make_employees()
    holidays = seed_master(args.server, emps)
    att, leave_days = build_attendance(emps, holidays)
    seed_punches(args.server, emps, att)
    salaries = seed_payroll(args.server, emps, holidays)
    seed_hr_app(args.server, emps, att, leave_days, salaries)
    if NEEDS_RESTART:
        print("\nNOTE: restart the 'SQL Server (SQLEXPRESS)' service once so SQL logins work "
              "(setup_new_machine.bat does this automatically).")
        sys.exit(3)
    print("\nDone. Logins: admin/admin123 (Admin), hr_manager/hr123 (HR), md/md123 (MD),")
    print("employees: <firstname>.<lastname> / Ves@<employee no>  (e.g. see users table)")


if __name__ == "__main__":
    main()
