import pyodbc

conn_str = (
    "DRIVER={SQL Server};"
    "SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=VES_HRMS;"
    "UID=sa;"
    "PWD=Ehr@123;"
)

conn = pyodbc.connect(conn_str)
print("Connected!")
conn.close()
