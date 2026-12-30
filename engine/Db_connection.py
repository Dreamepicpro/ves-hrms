# ============================================================
# DATABASE CONNECTION FUNCTION
# ============================================================
# This handles SQL Server connections with dict-like row access
# ============================================================
import sqlite3, os, re
from engine.logger_engine import *
import pyodbc
from dotenv import load_dotenv

CHECKINOUT_DB_PATH = os.path.join(os.path.dirname(__file__), 'CheckInOut_DB.db')
DATABASE_PATH = os.path.join(os.path.dirname(__file__), 'ves_hrms.db')

# SQL Server connection settings.
# Both the local app data (former ves_hrms tables) and the master/payroll
# data (former eHR tables) live in one main database after the consolidation
# migration in /migrations. The values below can be overridden in .env:
#   HRMS_SQL_SERVER      SQL Server name        (default .\\SQLEXPRESS)
#   HRMS_MAIN_DB         main HR database       (default gla_hr_master)
#   HRMS_PUNCH_DB        attendance database    (default etimetracklite1)
#   HRMS_SQL_AUTH        "windows" = log in as the Windows user, no password
#   HRMS_PUNCH_READONLY  1 = refuse any write to the attendance database
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'))
SQL_SERVER = os.getenv('HRMS_SQL_SERVER', '.\\SQLEXPRESS')
MAIN_DB = os.getenv('HRMS_MAIN_DB', 'gla_hr_master')
PUNCH_DB = os.getenv('HRMS_PUNCH_DB', 'etimetracklite1')
WINDOWS_AUTH = os.getenv('HRMS_SQL_AUTH', '').strip().lower() == 'windows'
PUNCH_READONLY = os.getenv('HRMS_PUNCH_READONLY', '0').strip() == '1'


def build_conn_str(database):
    """Connection string for one database, using the settings above."""
    auth = "Trusted_Connection=yes;" if WINDOWS_AUTH else "UID=sa;PWD=Ehr@123;"
    return ("DRIVER={SQL Server};"
            f"SERVER={SQL_SERVER};DATABASE={database};{auth}")


SQLSERVER_CONN_STR = build_conn_str(MAIN_DB)
if not WINDOWS_AUTH:
    SQLSERVER_CONN_STR += "Trusted_Connection=yes;TrustServerCertificate=yes;"


class DictRow(dict):
    """Dict subclass that also supports attribute access like sqlite3.Row"""
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(f"No attribute '{name}'")

    def __getitem__(self, key):
        # Support positional access (row[0]) like pyodbc / sqlite3 rows
        if isinstance(key, int) and not super().__contains__(key):
            return list(self.values())[key]
        return super().__getitem__(key)
    
    def keys(self):
        return super().keys()


class DictCursor:
    """Wrapper cursor that returns dict-like rows for pyodbc compatibility"""
    def __init__(self, cursor):
        self._cursor = cursor
        self._columns = None
        
    def execute(self, sql, params=None):
        if params:
            self._cursor.execute(sql, params)
        else:
            self._cursor.execute(sql)
        # Get column names after execute
        if self._cursor.description:
            self._columns = [col[0] for col in self._cursor.description]
        return self
        
    def fetchone(self):
        row = self._cursor.fetchone()
        if row is not None and self._columns:
            return DictRow(zip(self._columns, row))
        return row
        
    def fetchall(self):
        rows = self._cursor.fetchall()
        if rows and self._columns:
            return [DictRow(zip(self._columns, row)) for row in rows]
        return rows
    
    @property
    def rowcount(self):
        return self._cursor.rowcount
    
    @property
    def lastrowid(self):
        """Get last inserted row ID using SQL Server's SCOPE_IDENTITY()"""
        try:
            self._cursor.execute("SELECT SCOPE_IDENTITY() AS id")
            result = self._cursor.fetchone()
            return result[0] if result else None
        except:
            return None
    
    @property
    def description(self):
        return self._cursor.description
        
    def close(self):
        self._cursor.close()


class ReadOnlyCursor(DictCursor):
    """Cursor that only accepts SELECT statements (live attendance database)"""
    def execute(self, sql, params=None):
        text = re.sub(r'--[^\n]*|/\*.*?\*/', ' ', sql, flags=re.S)
        text = re.sub(r"'(?:[^']|'')*'", "''", text)
        if (not re.match(r'\s*(SELECT|WITH)\b', text, re.I)
                or re.search(r'\b(INSERT|UPDATE|DELETE|MERGE|INTO|EXEC|EXECUTE|CREATE|ALTER|DROP|TRUNCATE)\b', text, re.I)):
            raise PermissionError('The attendance database is read-only for this application')
        return super().execute(sql, params)


class DictConnection:
    """Wrapper connection that returns DictCursor for dict-like row access"""
    def __init__(self, conn):
        self._conn = conn
        
    def cursor(self):
        return DictCursor(self._conn.cursor())
    
    def commit(self):
        self._conn.commit()
        
    def close(self):
        self._conn.close()
        
    def rollback(self):
        self._conn.rollback()


class ReadOnlyConnection(DictConnection):
    """Connection whose cursors refuse writes"""
    def cursor(self):
        return ReadOnlyCursor(self._conn.cursor())


def clear_all_sessions_on_startup():
    """Clear all active_session_id on server restart"""
    try:
        conn = pyodbc.connect(SQLSERVER_CONN_STR, autocommit=True)
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET active_session_id = NULL WHERE role IN ('HR', 'Admin', 'MD')")
        cleared_count = cursor.rowcount
        conn.commit()
        conn.close()
        logger.info(f"Cleared {cleared_count} active sessions on startup")
    except Exception as e:
        logger.error(f"Failed to clear sessions on startup: {e}")


def get_db_connection():
    """Connect to SQL Server database with dict-like row access"""
    try:
        conn = pyodbc.connect(SQLSERVER_CONN_STR, autocommit=True)
        return DictConnection(conn)
    except Exception as e:
        logger.error(f"Database connection error: {e}")
        return None


def get_checkinout_db_connection():
    """
    Get database connection to etimetracklite1 SQL Server database
    Used for reading punch/attendance data from DeviceLogs_MM_YYYY tables
    """
    try:
        conn_str = build_conn_str(PUNCH_DB)
        connection = pyodbc.connect(conn_str)
        log_db('CONNECT', 'etimetracklite1', 'etimetracklite1 connection established')
        return ReadOnlyConnection(connection) if PUNCH_READONLY else DictConnection(connection)
    except Exception as err:
        logger.error(f"etimetracklite1 connection error: {err}", extra={'user': '-', 'ip': '-', 'endpoint': 'checkinout_db_connect'})
        return None


def get_ehr_db_connection():
    """
    Legacy alias kept so 220+ existing call sites keep working without churn.
    After the consolidation migration the former eHR master/payroll tables
    (Employee, Eview, EmployeeCompany, Department, designation, Shift, ...)
    live in gla_hr_master alongside the former ves_hrms app tables.
    Both this function and get_db_connection() now point at the same DB.
    """
    try:
        conn_str = build_conn_str(MAIN_DB)
        connection = pyodbc.connect(conn_str)
        log_db('CONNECT', 'gla_hr_master', 'gla_hr_master connection established (via ehr alias)')
        return DictConnection(connection)
    except Exception as err:
        logger.error(f"gla_hr_master connection error: {err}", extra={'user': '-', 'ip': '-', 'endpoint': 'ehr_db_connect'})
        return None


def get_punch_table_name(year=None, month=None):

    """
    Get the dynamic DeviceLogs table name for the specified month/year
    Table format: DeviceLogs_MM_YYYY (e.g., DeviceLogs_12_2025 for December 2025)
    
    Args:
        year: Year (default: current year)
        month: Month (default: current month)
    
    Returns:
        Table name string like 'DeviceLogs_12_2025'
    """
    from datetime import datetime
    if year is None:
        year = datetime.now().year
    if month is None:
        month = datetime.now().month
    return f"DeviceLogs_{month}_{year}"


def get_available_punch_tables():
    """
    Get list of all available DeviceLogs tables in etimetracklite1
    Returns list of table names sorted descending (newest first)
    """
    try:
        conn = get_checkinout_db_connection()
        if not conn:
            return []
        
        cursor = conn.cursor()
        cursor.execute("""
            SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES 
            WHERE TABLE_NAME LIKE 'DeviceLogs_%' 
            ORDER BY TABLE_NAME DESC
        """)
        tables = [row['TABLE_NAME'] for row in cursor.fetchall()]
        conn.close()
        return tables
    except Exception as e:
        logger.error(f"Error getting punch tables: {e}")
        return []
