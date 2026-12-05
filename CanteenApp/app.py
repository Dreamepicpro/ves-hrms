"""
Canteen Verification App - Standalone Flask Backend
Port: 5001
No login required. Canteen in-charge scans/enters Employee ID to verify meal eligibility.
"""
import pyodbc
from flask import Flask, request, jsonify, render_template
from datetime import datetime, date

app = Flask(__name__)

# --- Database Connection Strings ------------------------------------------------
# Both former databases (ves_hrms + eHR) now live in gla_hr_master after the
# consolidation migration. Both connection strings point there; the two helper
# functions remain so existing call sites don't need to change.

HRMS_CONN_STR = (
    "DRIVER={SQL Server};"
    "SERVER=.\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;"
    "UID=sa;"
    "PWD=Ehr@123;"
    "Trusted_Connection=yes;"
    "TrustServerCertificate=yes;"
)

EHR_CONN_STR = (
    "DRIVER={SQL Server};"
    "SERVER=.\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;"
    "UID=sa;"
    "PWD=Ehr@123;"
)


def get_hrms_connection():
    """Get a fresh pyodbc connection to ves_hrms."""
    return pyodbc.connect(HRMS_CONN_STR, autocommit=False)


def get_ehr_connection():
    """Get a fresh pyodbc connection to eHR (Deeproots)."""
    return pyodbc.connect(EHR_CONN_STR, autocommit=False)


# --- Meal / Shift Rules --------------------------------------------------------
#
# eHR Shift table mapping (nShift_id -> vShift):
#   ID 2  = FIRST       (08:00-16:30) - daytime workers
#   ID 3  = SECOND      (16:30-01:00) - evening/night workers
#   ID 4  = THIRD       (01:00-08:00) - night shift workers
#   ID 5  = GN_8_4.30   (08:00-16:30) - general shift variant
#   ID 6  = GN_9_5.30   (09:00-17:30) - general shift variant
#   ID 7  = HOUSEKEEPING(07:30-16:00)
#   ID 8  = NILL        (08:00-18:30)
#   ID 11 = GN_FEMALE   (08:00-16:30)
#   ID 12 = GN_3.5_4.5  (08:00-16:30)
#   ID 13 = GN_2_3      (08:00-16:30)
#
# Rule: If a shift's working hours overlap morning, they get Breakfast/Lunch.
#       If evening, they get Dinner.

# Shifts that work during the day (08:00-16:30-ish) => Breakfast + Lunch
DAY_SHIFTS = [2, 4, 5, 6, 7, 8, 11, 12, 13]
# Shifts that work evening/night (16:30-01:00) => Dinner
EVENING_SHIFTS = [3]

MEAL_WINDOWS = [
    # (start_hour, end_hour, meal_type, eligible_shift_ids)
    (6,  11, "Breakfast", DAY_SHIFTS),
    (11, 15, "Lunch",     DAY_SHIFTS),
    (19, 23, "Dinner",    EVENING_SHIFTS),
]


def detect_meal(now_hour):
    """Return (meal_type, eligible_shift_ids) based on current hour, or None."""
    for start, end, meal, shifts in MEAL_WINDOWS:
        if start <= now_hour < end:
            return meal, shifts
    return None, None


# --- Routes -------------------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/canteen/check", methods=["POST"])
def check_employee():
    """
    Core endpoint.  Receives { "employee_id": "..." }
    Returns JSON with result and overlay colour.
    """
    data = request.get_json(silent=True) or {}
    employee_id = (data.get("employee_id") or "").strip()

    if not employee_id:
        return jsonify({"status": "error", "message": "Employee ID required"}), 400

    now = datetime.now()
    today = date.today()
    current_hour = now.hour

    # 1. Detect meal window
    meal_type, eligible_shifts = detect_meal(current_hour)
    if meal_type is None:
        return jsonify({
            "result": "REJECTED",
            "reason": "No Meal Service Now",
            "employee_id": employee_id,
            "name": "",
            "meal": "",
            "shift": "",
            "time": now.strftime("%H:%M:%S"),
        })

    try:
        # 2. Look up employee name from ves_hrms.users
        hrms_conn = get_hrms_connection()
        hrms_cursor = hrms_conn.cursor()

        hrms_cursor.execute(
            "SELECT employee_id, full_name FROM users WHERE employee_id = ?",
            (employee_id,)
        )
        user_row = hrms_cursor.fetchone()

        if not user_row:
            hrms_conn.close()
            return jsonify({
                "result": "REJECTED",
                "reason": "Employee Not Found",
                "employee_id": employee_id,
                "name": "",
                "meal": meal_type,
                "shift": "",
                "time": now.strftime("%H:%M:%S"),
            })

        full_name = user_row[1]

        # 3. Get shift from eHR (same source as HR Dashboard Shift Allocation)
        ehr_conn = get_ehr_connection()
        ehr_cursor = ehr_conn.cursor()

        ehr_cursor.execute("""
            SELECT e.nSid, s.nShift_id, s.vShift
            FROM Eview e
            LEFT JOIN Shift s ON e.nSid = s.nShift_id
            WHERE e.vEmpNo = ?
        """, (str(employee_id),))

        ehr_row = ehr_cursor.fetchone()
        ehr_conn.close()

        if ehr_row and ehr_row[1] is not None:
            emp_shift_id = int(ehr_row[1])
            emp_shift_name = ehr_row[2] or ""
        else:
            emp_shift_id = None
            emp_shift_name = "Not Assigned"

        # 4. Shift eligibility check
        if emp_shift_id is None or emp_shift_id not in eligible_shifts:
            # Log the rejection
            hrms_cursor.execute(
                "INSERT INTO canteen_logs "
                "(employee_id, date, time, shift, meal_type, status, rejection_reason) "
                "VALUES (?, ?, ?, ?, ?, 'Rejected', ?)",
                (employee_id, today.isoformat(), now.strftime("%H:%M:%S"),
                 emp_shift_name, meal_type, "Wrong Shift")
            )
            hrms_conn.commit()
            hrms_conn.close()
            return jsonify({
                "result": "REJECTED",
                "reason": "Wrong Shift",
                "employee_id": employee_id,
                "name": full_name,
                "meal": meal_type,
                "shift": emp_shift_name,
                "time": now.strftime("%H:%M:%S"),
            })

        # 5. Duplicate check - already served this meal today?
        hrms_cursor.execute(
            "SELECT COUNT(*) FROM canteen_logs "
            "WHERE employee_id = ? AND date = ? AND meal_type = ? AND status = 'Approved'",
            (employee_id, today.isoformat(), meal_type)
        )
        count = hrms_cursor.fetchone()[0]

        if count > 0:
            hrms_cursor.execute(
                "INSERT INTO canteen_logs "
                "(employee_id, date, time, shift, meal_type, status, rejection_reason) "
                "VALUES (?, ?, ?, ?, ?, 'Rejected', ?)",
                (employee_id, today.isoformat(), now.strftime("%H:%M:%S"),
                 emp_shift_name, meal_type, "Already Served")
            )
            hrms_conn.commit()
            hrms_conn.close()
            return jsonify({
                "result": "REJECTED",
                "reason": "Already Served",
                "employee_id": employee_id,
                "name": full_name,
                "meal": meal_type,
                "shift": emp_shift_name,
                "time": now.strftime("%H:%M:%S"),
            })

        # 6. All checks passed -> Approve
        hrms_cursor.execute(
            "INSERT INTO canteen_logs "
            "(employee_id, date, time, shift, meal_type, status, rejection_reason) "
            "VALUES (?, ?, ?, ?, ?, 'Approved', NULL)",
            (employee_id, today.isoformat(), now.strftime("%H:%M:%S"),
             emp_shift_name, meal_type)
        )
        hrms_conn.commit()
        hrms_conn.close()

        return jsonify({
            "result": "ACCEPTED",
            "reason": "",
            "employee_id": employee_id,
            "name": full_name,
            "meal": meal_type,
            "shift": emp_shift_name,
            "time": now.strftime("%H:%M:%S"),
        })

    except Exception as e:
        return jsonify({
            "result": "ERROR",
            "reason": str(e),
            "employee_id": employee_id,
            "name": "",
            "meal": meal_type or "",
            "shift": "",
            "time": now.strftime("%H:%M:%S"),
        }), 500


# --- Start --------------------------------------------------------------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)
