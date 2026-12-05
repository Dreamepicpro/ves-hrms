"""Simulate exact API endpoint code to see what JSON gets returned"""
import json
from engine.Db_connection import get_ehr_db_connection

print("=== TESTING EXACT ENDPOINT CODE ===\n")

# Sections endpoint
try:
    ehr_conn = get_ehr_db_connection()
    cursor = ehr_conn.cursor()
    cursor.execute("SELECT nsection_id as id, vsection as name FROM Section WHERE Live = 1 ORDER BY vsection")
    sections = cursor.fetchall()
    ehr_conn.close()
    result = {'sections': [dict(sec) for sec in sections]}
    print(f"SECTIONS: {json.dumps(result, default=str)}")
except Exception as e:
    print(f"SECTIONS ERROR: {e}")

# Grades endpoint
try:
    ehr_conn = get_ehr_db_connection()
    cursor = ehr_conn.cursor()
    cursor.execute("SELECT nGrade_id as id, vGrade as name FROM Grade ORDER BY vGrade")
    grades = cursor.fetchall()
    ehr_conn.close()
    result = {'grades': [dict(grade) for grade in grades]}
    print(f"GRADES: {json.dumps(result, default=str)}")
except Exception as e:
    print(f"GRADES ERROR: {e}")

# Levels endpoint
try:
    ehr_conn = get_ehr_db_connection()
    cursor = ehr_conn.cursor()
    cursor.execute("SELECT nlevel_id as id, vlevel as name FROM Levels WHERE live = 1 ORDER BY vlevel")
    levels = cursor.fetchall()
    ehr_conn.close()
    result = {'levels': [dict(level) for level in levels]}
    print(f"LEVELS: {json.dumps(result, default=str)}")
except Exception as e:
    print(f"LEVELS ERROR: {e}")

# Categories endpoint
try:
    ehr_conn = get_ehr_db_connection()
    cursor = ehr_conn.cursor()
    cursor.execute("SELECT nCat_id as id, vCategory as category_name, vSName as category_code FROM Category WHERE Live = 1 ORDER BY vCategory")
    categories = cursor.fetchall()
    ehr_conn.close()
    result = {'categories': [dict(cat) for cat in categories]}
    print(f"CATEGORIES: {json.dumps(result, default=str)}")
except Exception as e:
    print(f"CATEGORIES ERROR: {e}")

# Job Roles endpoint
try:
    ehr_conn = get_ehr_db_connection()
    cursor = ehr_conn.cursor()
    cursor.execute("SELECT nJobRole_id as id, vJRoleName as name FROM JobRole ORDER BY vJRoleName")
    job_roles = cursor.fetchall()
    ehr_conn.close()
    result = {'job_roles': [dict(jr) for jr in job_roles]}
    print(f"JOB_ROLES: {json.dumps(result, default=str)}")
except Exception as e:
    print(f"JOB_ROLES ERROR: {e}")

# Relation Types endpoint
try:
    ehr_conn = get_ehr_db_connection()
    cursor = ehr_conn.cursor()
    cursor.execute("SELECT nRelation_id as id, vRelation as name FROM Relation WHERE Live = 1 ORDER BY vRelation")
    relation_types = cursor.fetchall()
    ehr_conn.close()
    result = {'relation_types': [dict(rt) for rt in relation_types]}
    print(f"RELATION_TYPES: {json.dumps(result, default=str)}")
except Exception as e:
    print(f"RELATION_TYPES ERROR: {e}")

# Blood Groups endpoint
try:
    ehr_conn = get_ehr_db_connection()
    cursor = ehr_conn.cursor()
    cursor.execute("SELECT nBloodGrp_id as id, vBloodGroup as blood_group FROM BloodGroup WHERE Live = 1 ORDER BY vBloodGroup")
    bgs = cursor.fetchall()
    ehr_conn.close()
    result = {'blood_groups': [dict(bg) for bg in bgs]}
    print(f"BLOOD_GROUPS: {json.dumps(result, default=str)}")
except Exception as e:
    print(f"BLOOD_GROUPS ERROR: {e}")

# Departments
try:
    from engine.Db_connection import get_db_connection
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM departments ORDER BY department_name")
    depts = cursor.fetchall()
    conn.close()
    print(f"DEPARTMENTS: {json.dumps([dict(d) for d in depts], default=str)[:500]}")
except Exception as e:
    print(f"DEPARTMENTS ERROR: {e}")

# Divisions
try:
    from engine.Db_connection import get_db_connection
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM divisions ORDER BY division_name")
    divs = cursor.fetchall()
    conn.close()
    print(f"DIVISIONS: {json.dumps([dict(d) for d in divs], default=str)[:500]}")
except Exception as e:
    print(f"DIVISIONS ERROR: {e}")

print("\n=== DONE ===")
