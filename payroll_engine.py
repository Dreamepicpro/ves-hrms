"""Monthly payroll of the HRMS.

The rules were worked out from the client's own payroll of July to December 2026
and compared with it person by person. PF follows the client's
'PF Calculation Model.xlsx' (12-12-2026): 12% of Basic & DA, wage limit 25,000.
"""
import calendar
import math
from datetime import date, datetime, timedelta

FULL_DAY_HOURS, HALF_DAY_HOURS = 6.5, 4.0
OT_CATEGORIES = ('WorkMen', 'Trainee', 'NAPS Trainee')   # Staff: only for Sundays and holidays, or when HR enters it
RUN_BASE = 200000   # rows calculated here have nDateLog_id = year * 100 + month; the old software's stay below


def r0(n):
    n = float(n or 0)
    return int(math.floor(abs(n) + 0.5 + 1e-9)) * (1 if n >= 0 else -1)


def num(v):
    return float(v or 0)


def day_value(hours):
    return 1.0 if hours >= FULL_DAY_HOURS else 0.5 if hours >= HALF_DAY_HOURS else 0.0


def auto_overtime(hours, clock_in, off_day, shift_name='', by_hour=False):
    """Overtime slabs the client pays. off_day = Sunday or holiday.
    by_hour = the few people paid for each full hour after 10 hours (drivers)."""
    if off_day:
        return 16.0 if hours >= 15.5 else 12.0 if hours >= 10.5 else 8.0 if hours >= FULL_DAY_HOURS else 0.0
    if by_hour:
        return float(max(0, math.floor(hours - 9.75)))
    if hours >= 15.5:
        return 8.0
    if clock_in and int(clock_in[:2]) >= 18:
        return 4.0 if hours >= 11.6 else 0.0
    if '(2-3)' in (shift_name or '') or shift_name == 'General Shift 3':
        if hours >= 12.9:
            return math.floor((hours - 8.4) * 2) / 2
        if 10.35 <= hours < 11.4:
            return 2.0
    return 3.5 if hours >= 11.4 else 0.0


def calc_pay(salary, category, on_roll, esi_on, present, holiday, leave, ot_hours, month,
             fixed=None, pt_default=209, lwf=20, ot_rate=None, pf_share=0.50, pf_limit=25000):
    """Pay of one person for one month. fixed = {deduction code: amount}."""
    fixed = dict(fixed or {})
    paid = present + holiday + leave
    earned = r0(salary / 26 * paid)
    if category == 'Management':
        earned = min(earned, r0(salary))
    ot_pay = r0((ot_rate or salary / 208) * ot_hours)   # salary / 26 days / 8 hours
    gross = earned + ot_pay
    pf_wage = min(r0(earned * pf_share), pf_limit) if on_roll else 0
    pf = r0(pf_wage * 0.12)
    eps = r0(min(pf_wage, 15000) * 0.0833)
    esi_wage = r0(earned * 0.90) if esi_on and salary <= 21000 else 0
    esi = r0(esi_wage * 0.0075)
    pt = fixed.pop('PT', pt_default if on_roll else 0) if paid > 0 else 0
    if month == 12 and on_roll and paid > 0:
        fixed['LWF'] = fixed.get('LWF', lwf)
    ded = {'nPF': pf, 'nESI': esi, 'nProTax': pt, 'nTDS': fixed.pop('TDS', 0), 'nMess': fixed.pop('FOOD', 0),
           'nMastery': fixed.pop('ROOM', 0), 'nSalAdv': fixed.pop('ADVANCE', 0), 'nDress': fixed.pop('UNIFORM', 0)}
    ded['nDeduction'] = sum(fixed.values())
    total = sum(ded.values())
    out = dict(ded, paid=paid, nEarned=earned, nOTPay=ot_pay, nGrossPay=gross, nPFGrossPay=pf_wage, nESIGrossPay=esi_wage,
               nPF_F=eps, nPF_S=pf - eps, nPF_A=r0(pf_wage * 0.005), nPF_E=r0(pf_wage * 0.005),
               nESI_F=int(math.ceil(esi_wage * 0.0325 - 1e-9)), nTotDedtn=total, nNetPay=max(0, gross - total), short=total > gross)
    out['nCTC'] = gross + pf + out['nESI_F']
    return out


def month_attendance(first, last, today, person, live, manual, holidays, leaves, ot_entries):
    """Count the days and overtime of one person. Returns (totals, problems)."""
    emp, cat = person['emp'], person['category']
    t = dict(x=0.0, hh=0.0, el=0.0, ot=0.0, wo=0, working=0, absent=0.0)
    missing, d = [], first
    while d <= last:
        ds, d2 = d.isoformat(), d
        d += timedelta(days=1)
        sunday, holiday = d2.weekday() == 6, ds in holidays
        t['working'] += not sunday
        if d2 < person['joined'] or (person['left'] and d2 > person['left']) or d2 > today:
            continue
        paid_holiday = holiday and (person['on_roll'] or cat == 'Management')
        off = sunday or holiday
        t['hh'] += paid_holiday
        t['wo'] += off and not paid_holiday
        rec, fixed_status = live.get((emp, ds)), manual.get((emp, ds))
        value = hours = 0.0
        if cat == 'Management':
            value = 0.0 if off else 1.0
        elif rec:
            hours = num(rec['hours_worked'])
            status = (fixed_status or rec['status'] or '').lower().replace(' ', '-')
            if status in ('absent', 'leave'):
                value = hours = 0.0
            elif status == 'half-day':
                value = 0.5
            elif fixed_status or (not hours and not rec['clock_in']):
                value = 1.0
            else:
                value = day_value(hours)
                if rec['clock_in'] and not rec['clock_out'] and d2 < today:
                    missing.append(d2.day)
        if not off:
            away = leaves.get((emp, ds), 0)
            if away < 0:                      # approved leave without pay
                value = min(value, 1 + away)
            elif away:
                away = min(away, 1 - value)
                t['el'] += away
            t['x'] += value
            t['absent'] += max(0, 1 - value - max(away, 0))
        if (emp, ds) in ot_entries:           # HR's own entry always wins
            t['ot'] += ot_entries[(emp, ds)]
        elif hours and (cat in OT_CATEGORIES or off):
            t['ot'] += auto_overtime(hours, rec['clock_in'], off, person['shift_name'], person['by_hour'])
    problems = []
    if missing:
        problems.append('No out punch on day ' + ', '.join(map(str, missing)) + '. Not counted until corrected in Attendance Regularisation')
    return t, problems


def _day(v):
    try:
        d = datetime.strptime(str(v)[:10], '%Y-%m-%d').date()
        return d if d.year > 1901 else None
    except (TypeError, ValueError):
        return None


def load_month(cur, year, month, live, salary_sql, today=None, only=None):
    """Read everything the month needs and calculate each person. Saves nothing."""
    today = today or date.today()
    first, last = date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])
    a, b = first.isoformat(), last.isoformat()

    def rows(sql, *p):
        cur.execute(sql, p) if p else cur.execute(sql)
        return cur.fetchall()
    salary = {str(r['emp']).strip(): num(r['gross']) for r in rows(salary_sql)}
    holidays = {str(r['holiday_date'])[:10] for r in rows("SELECT holiday_date FROM holidays WHERE holiday_date >= ? AND holiday_date <= ?", a, b)}
    manual = {(str(r['employee_id']).strip(), str(r['date'])[:10]): r['corrected_status']
              for r in rows("SELECT employee_id, date, corrected_status FROM attendance_regularisation WHERE date >= ? AND date <= ? ORDER BY id", a, b)}
    ot = {(str(r['employee_id']).strip(), str(r['date'])[:10]): num(r['ot_hours']) + num(r['holiday_ot_hours'])
          for r in rows("SELECT employee_id, date, ot_hours, holiday_ot_hours FROM ot_entries WHERE date >= ? AND date <= ?", a, b)}
    leaves = {}
    for r in rows("SELECT employee_id, leave_type, start_date, end_date, is_half_day FROM leave_applications WHERE status = 'Approved' AND start_date <= ? AND end_date >= ?", b, a):
        d, end, part = _day(r['start_date']), _day(r['end_date']), 0.5 if r['is_half_day'] else 1.0
        while d and end and d <= end:
            leaves[(str(r['employee_id']).strip(), d.isoformat())] = -part if r['leave_type'] == 'LOP' else part
            d += timedelta(days=1)
    fixed = {}
    for r in rows("SELECT employee_id, deduction_code, amount FROM employee_deductions WHERE is_enabled = 1 AND deduction_code NOT IN ('PF', 'ESI')"):
        fixed.setdefault(str(r['employee_id']).strip(), {})[r['deduction_code']] = num(r['amount'])
    settings = {r['setting_key']: num(r['setting_value']) for r in rows("SELECT setting_key, setting_value FROM system_settings WHERE setting_key LIKE 'payroll%'")}
    was = {r['nEmp_id']: r for r in rows("""SELECT * FROM (SELECT nEmp_id, nPFELi, nESIEli, UANNO, ESINO, PFNO, ACCNO, nBank_id, nPayType, nLvl,
                ROW_NUMBER() OVER (PARTITION BY nEmp_id ORDER BY nYear DESC, nMonth_id DESC) n FROM ESalary WHERE RLive = 1) z WHERE n = 1""")}
    people = rows("""SELECT v.nEmp_id, v.vEmpNo, v.vName, v.vCategory, e.DOJ, e.DOLA, e.RDOL, e.DOLI, u.is_active, e.nConPF, e.nConESI, s.vShift,
                            u.pf_applicable, u.esi_applicable,
                            (SELECT MAX(nEmpComp_id) FROM EmployeeCompany c WHERE c.nEmp_id = v.nEmp_id AND c.RLive = 1) comp
                     FROM Eview v JOIN Employee e ON e.nEmp_id = v.nEmp_id LEFT JOIN Shift s ON s.nShift_id = e.nSid
                     JOIN users u ON u.employee_id = v.vEmpNo COLLATE DATABASE_DEFAULT AND u.role = 'Employee'""")
    done, warnings, idle, seen = [], [], [], set()
    for r in people:
        emp, left, joined = str(r['vEmpNo']).strip(), _day(r['DOLA']) or _day(r['RDOL']) or (_day(r['DOLI']) if not r['is_active'] else None), _day(r['DOJ']) or first
        if emp in seen or (only and emp != str(only)) or joined > last or (left and left < first):
            continue
        seen.add(emp)
        old = was.get(r['nEmp_id']) or {}
        on_roll = bool(r['pf_applicable']) if r['pf_applicable'] is not None else old.get('nPFELi') == 2 if old else num(r['nConPF']) > 0
        esi_on = bool(r['esi_applicable']) if r['esi_applicable'] is not None else old.get('nESIEli') == 2 if old else num(r['nConESI']) > 0
        p = dict(emp=emp, category=r['vCategory'], joined=joined, left=left, on_roll=on_roll, shift_name=r['vShift'] or '', by_hour=bool(settings.get('payroll_ot_by_hour_' + emp)))
        t, problems = month_attendance(first, last, today, p, live, manual, holidays, leaves, ot)
        pay = calc_pay(salary.get(emp, 0), r['vCategory'], on_roll, esi_on, t['x'], t['hh'], t['el'], t['ot'], month, fixed.get(emp),
                       settings.get('payroll_professional_tax', 209), settings.get('payroll_lwf', 20), settings.get('payroll_ot_rate_' + emp))
        if not salary.get(emp):
            problems.append('No salary on file, so no pay was calculated')
        elif not t['x'] and not t['el'] and not t['ot']:
            idle.append(emp + ' ' + str(r['vName'] or '').strip())
        elif pay['short']:
            problems.append('Deductions are more than the pay')
        warnings += [{'employee_id': emp, 'name': r['vName'], 'issue': x} for x in problems]
        if salary.get(emp) and (t['x'] or t['el'] or t['ot']):
            done.append(dict(p, id=r['nEmp_id'], comp=r['comp'], name=r['vName'], salary=salary[emp], esi_on=esi_on and salary[emp] <= 21000, t=t, pay=pay, old=old))
    known = {str(r['vEmpNo'] or '').strip() for r in rows("SELECT vEmpNo FROM Employee")}
    unknown = sorted({emp for emp, _ in live if emp and emp not in known})
    if unknown and not only:
        warnings.insert(0, {'employee_id': '', 'name': 'Not in the employee list', 'issue': 'These IDs have punches this month. Add them in Employee Master to pay them: ' + ', '.join(unknown)})
    if idle:
        warnings.append({'employee_id': '', 'name': str(len(idle)) + ' employees', 'issue': 'No attendance this month, so no pay was calculated: ' + ', '.join(idle)})
    return done, warnings, first, last


def save_month(cur, year, month, first, last, done, only=None):
    """Replace this month's rows calculated here. The caller commits."""
    log = year * 100 + month
    clause, args = (' AND nEmp_id IN (SELECT nEmp_id FROM Employee WHERE vEmpNo = ?)', (str(only),)) if only else ('', ())
    for table in ('ESalary', 'EMonthDays', 'ESalarySplit'):
        cur.execute('DELETE FROM ' + table + ' WHERE nDateLog_id = ?' + clause, (log,) + args)

    def insert(table, row):
        cur.execute('INSERT INTO %s (%s) VALUES (%s)' % (table, ', '.join(row), ', '.join('?' * len(row))), tuple(row.values()))
    for p in done:
        t, pay, sal, old = p['t'], p['pay'], p['salary'], p['old']
        base = {'nEmp_id': p['id'], 'FrmDt': first.isoformat(), 'ToDt': last.isoformat(), 'nMonth_id': month, 'nYear': year, 'nDateLog_id': log}
        money = {k: pay[k] for k in ('nGrossPay', 'nPFGrossPay', 'nESIGrossPay', 'nOTPay', 'nEarned', 'nPF', 'nESI', 'nPF_F', 'nPF_S', 'nPF_A', 'nPF_E', 'nESI_F',
                                     'nProTax', 'nTDS', 'nMess', 'nMastery', 'nSalAdv', 'nDress', 'nDeduction', 'nTotDedtn', 'nNetPay', 'nCTC')}
        insert('ESalary', dict(base, nEmpComp_id=p['comp'], RLive=1, nPStatus=1, nstatus=1, nAllowance=0, nPay=pay['nNetPay'],
                               nSal=sal, nFixedSal=sal, nDaySal=r0(sal / 26), nHrSal=r0(sal / 208), nLOP=r0(sal / 26 * t['absent']),
                               nPrDys=pay['paid'], nLOPDays=t['absent'], nOTHours=t['ot'], nTDays=t['working'],
                               nPFELi=2 if p['on_roll'] else 1, nESIEli=2 if p['esi_on'] else 0,
                               **dict(money, **{k: old.get(k) for k in ('UANNO', 'ESINO', 'PFNO', 'ACCNO', 'nBank_id', 'nPayType', 'nLvl')})))
        insert('EMonthDays', dict(base, nDays=(last - first).days + 1, nSalDays=t['working'], nDuty=26, nX=t['x'], nWO=t['wo'], nHH=t['hh'], nEL=t['el'],
                                  nAA=t['absent'], nLOPD=t['absent'], nOTH=t['ot'], nOTDays=0))
        for variable, share in ((1, 0.50), (3, 0.25), (8, 0.15), (16, 0.10)):   # Basic & DA, HRA, OA, WA; view ESalarySplitup reads these
            insert('ESalarySplit', {'nEmp_id': p['id'], 'nVariable_id': variable, 'nDateLog_id': log, 'DOT': last.isoformat(), 'nEarnings': r0(sal * share)})
