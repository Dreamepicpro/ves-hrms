import React, { useState, useEffect, useCallback } from 'react';
import apiClient from '../utils/apiClient';

// Shift-wise attendance monitoring (Req 5). For a selected date, shows each
// shift with Present / Absent / Total counts and an expandable employee list.
const ShiftAttendance = () => {
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [shifts, setShifts] = useState([]);
  const [totals, setTotals] = useState({ total: 0, present: 0, absent: 0 });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [expanded, setExpanded] = useState({}); // shift_name -> bool

  const load = useCallback(async (d) => {
    setLoading(true);
    setError('');
    try {
      const res = await apiClient.get(`/api/hr/attendance/shift-summary?date=${d}`);
      setShifts(res.data.shifts || []);
      setTotals(res.data.totals || { total: 0, present: 0, absent: 0 });
    } catch (e) {
      setError(e.response?.data?.error || e.message || 'Failed to load shift summary');
      setShifts([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(date); }, [date, load]);

  const toggle = (name) => setExpanded((prev) => ({ ...prev, [name]: !prev[name] }));

  const pct = (n, d) => (d > 0 ? Math.round((n / d) * 100) : 0);

  const statusBadge = (status) => {
    const cls = {
      'Present': 'bg-green-100 text-green-700',
      'Late': 'bg-amber-100 text-amber-700',
      'WFH': 'bg-blue-100 text-blue-700',
      'Half Day': 'bg-amber-100 text-amber-700',
      'Absent': 'bg-red-100 text-red-700',
    }[status] || 'bg-gray-100 text-gray-500';
    return <span className={`px-2 py-0.5 text-xs rounded-full ${cls}`}>{status}</span>;
  };

  return (
    <div>
      <div className="bg-white rounded-lg shadow p-4 mb-4 flex items-center gap-3 flex-wrap">
        <label className="text-sm font-medium text-gray-700">Date:</label>
        <input
          type="date"
          value={date}
          onChange={(e) => setDate(e.target.value)}
          className="px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
        />
        <button onClick={() => load(date)} disabled={loading}
          className="px-4 py-2 bg-gray-200 text-gray-700 rounded-lg hover:bg-gray-300 disabled:opacity-50">
          {loading ? 'Loading...' : 'Refresh'}
        </button>
      </div>

      {/* Totals */}
      <div className="grid grid-cols-3 gap-3 mb-4">
        <div className="bg-white rounded-lg shadow p-3 text-center">
          <p className="text-xs text-gray-500">Total Employees</p>
          <p className="text-2xl font-bold text-gray-800">{totals.total}</p>
        </div>
        <div className="bg-white rounded-lg shadow p-3 text-center">
          <p className="text-xs text-gray-500">Present</p>
          <p className="text-2xl font-bold text-green-600">{totals.present}</p>
        </div>
        <div className="bg-white rounded-lg shadow p-3 text-center">
          <p className="text-xs text-gray-500">Absent / No Record</p>
          <p className="text-2xl font-bold text-red-600">{totals.absent}</p>
        </div>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-2 rounded-lg mb-3">{error}</div>
      )}

      {/* Shift cards */}
      <div className="space-y-3">
        {shifts.length === 0 && !loading ? (
          <div className="bg-white rounded-lg shadow p-6 text-center text-gray-400">No data for this date.</div>
        ) : shifts.map((s) => (
          <div key={s.shift_name} className="bg-white rounded-lg shadow overflow-hidden">
            <div
              onClick={() => toggle(s.shift_name)}
              className="p-4 flex items-center justify-between cursor-pointer hover:bg-gray-50"
            >
              <div className="flex items-center gap-3">
                <i className={`fas fa-chevron-${expanded[s.shift_name] ? 'down' : 'right'} text-gray-400`}></i>
                <span className="font-semibold text-gray-800">{s.shift_name}</span>
                <span className="text-xs text-gray-400">({s.total} employees)</span>
              </div>
              <div className="flex items-center gap-4 text-sm">
                <span className="text-green-600 font-medium">{s.present} present</span>
                <span className="text-red-600 font-medium">{s.absent} absent</span>
                <div className="w-32 bg-gray-200 rounded-full h-2">
                  <div className="bg-green-500 h-2 rounded-full" style={{ width: `${pct(s.present, s.total)}%` }}></div>
                </div>
                <span className="text-gray-500 w-10 text-right">{pct(s.present, s.total)}%</span>
              </div>
            </div>
            {expanded[s.shift_name] && (
              <div className="border-t overflow-x-auto">
                <table className="min-w-full text-sm divide-y divide-gray-100">
                  <thead className="bg-gray-50">
                    <tr>
                      <th className="px-4 py-2 text-left text-xs font-medium text-gray-500">Emp ID</th>
                      <th className="px-4 py-2 text-left text-xs font-medium text-gray-500">Name</th>
                      <th className="px-4 py-2 text-left text-xs font-medium text-gray-500">Department</th>
                      <th className="px-4 py-2 text-left text-xs font-medium text-gray-500">In</th>
                      <th className="px-4 py-2 text-left text-xs font-medium text-gray-500">Out</th>
                      <th className="px-4 py-2 text-left text-xs font-medium text-gray-500">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {s.employees.map((e) => (
                      <tr key={e.employee_id} className="hover:bg-gray-50">
                        <td className="px-4 py-1.5 font-medium">{e.employee_id}</td>
                        <td className="px-4 py-1.5">{e.full_name}</td>
                        <td className="px-4 py-1.5 text-gray-500">{e.department}</td>
                        <td className="px-4 py-1.5">{e.clock_in ? e.clock_in.slice(0, 5) : '-'}</td>
                        <td className="px-4 py-1.5">{e.clock_out ? e.clock_out.slice(0, 5) : '-'}</td>
                        <td className="px-4 py-1.5">{statusBadge(e.status)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};

export default ShiftAttendance;
