import React, { useState, useEffect, useCallback } from 'react';
import apiClient from '../utils/apiClient';

const AttendanceRegularisation = () => {
    const [subTab, setSubTab] = useState('regularisation'); // 'regularisation' or 'ot-entry'

    // ============ ATTENDANCE REGULARISATION STATE ============
    const [regDate, setRegDate] = useState(new Date().toISOString().slice(0, 10));
    const [regEmployeeSearch, setRegEmployeeSearch] = useState('');
    const [regEmployeeResults, setRegEmployeeResults] = useState([]);
    const [selectedEmployee, setSelectedEmployee] = useState(null);
    const [existingAttendance, setExistingAttendance] = useState(null);
    const [regForm, setRegForm] = useState({
        corrected_clock_in: '',
        corrected_clock_out: '',
        corrected_status: 'Present',
        reason: '',
    });
    const [regHistory, setRegHistory] = useState([]);
    const [regLoading, setRegLoading] = useState(false);
    const [regSaving, setRegSaving] = useState(false);
    const [regMessage, setRegMessage] = useState(null);

    // Roster of ALL active employees for the selected date (Req 7)
    const [rosterRows, setRosterRows] = useState([]);
    const [rosterLoading, setRosterLoading] = useState(false);
    const [rosterSearch, setRosterSearch] = useState('');

    // ============ MANUAL OT ENTRY STATE ============
    const [otDate, setOtDate] = useState(new Date().toISOString().slice(0, 10));
    const [otDepartment, setOtDepartment] = useState('');
    const [otEmployees, setOtEmployees] = useState([]);
    const [otHistory, setOtHistory] = useState([]);
    const [otLoading, setOtLoading] = useState(false);
    const [otSaving, setOtSaving] = useState(false);
    const [otMessage, setOtMessage] = useState(null);
    const [departments, setDepartments] = useState([]);

    // ============ FETCH FUNCTIONS ============

    // Search employees for regularisation
    const searchEmployees = async (query) => {
        if (!query || query.length < 2) {
            setRegEmployeeResults([]);
            return;
        }
        try {
            const res = await apiClient.get(`/api/hr/employees/search?search=${query}&status=active&per_page=10`);
            setRegEmployeeResults(res.data.employees || []);
        } catch (err) {
            console.error('Search employees error:', err);
        }
    };

    // Load existing attendance for selected employee + date
    const loadAttendance = async (empId, date) => {
        try {
            const res = await apiClient.get(`/api/hr/attendance?date=${date}&employee_id=${empId}`);
            const records = res.data.attendance || [];
            const match = records.find(r => r.employee_id === empId);
            setExistingAttendance(match || null);
            if (match) {
                setRegForm(prev => ({
                    ...prev,
                    corrected_clock_in: match.clock_in ? match.clock_in.slice(0, 5) : '',
                    corrected_clock_out: match.clock_out ? match.clock_out.slice(0, 5) : '',
                    corrected_status: match.status || 'Present',
                }));
            }
        } catch (err) {
            console.error('Load attendance error:', err);
            setExistingAttendance(null);
        }
    };

    // Fetch regularisation history
    const fetchRegHistory = useCallback(async () => {
        setRegLoading(true);
        try {
            const res = await apiClient.get('/api/hr/attendance-regularisation');
            setRegHistory(res.data.records || []);
        } catch (err) {
            console.error('Fetch reg history error:', err);
        } finally {
            setRegLoading(false);
        }
    }, []);

    // Load roster of ALL active employees for a date (Req 7)
    const loadRoster = useCallback(async (date) => {
        setRosterLoading(true);
        try {
            const res = await apiClient.get(`/api/hr/attendance-regularisation/roster?date=${date}`);
            setRosterRows(res.data.roster || []);
        } catch (err) {
            console.error('Load roster error:', err);
            setRosterRows([]);
        } finally {
            setRosterLoading(false);
        }
    }, []);

    // Fetch departments
    const fetchDepartments = useCallback(async () => {
        try {
            const res = await apiClient.get('/api/hr/departments');
            setDepartments(res.data.departments || []);
        } catch (err) {
            console.error('Fetch departments error:', err);
        }
    }, []);

    // Load employees for OT entry
    const loadOTEmployees = async () => {
        setOtLoading(true);
        try {
            let url = `/api/hr/employees/search?status=active&per_page=200`;
            if (otDepartment) url += `&department=${encodeURIComponent(otDepartment)}`;
            const res = await apiClient.get(url);
            const emps = (res.data.employees || []).map(emp => ({
                ...emp,
                ot_hours: '',
                holiday_ot_hours: '',
            }));
            setOtEmployees(emps);
        } catch (err) {
            console.error('Load OT employees error:', err);
        } finally {
            setOtLoading(false);
        }
    };

    // Fetch OT history
    const fetchOTHistory = useCallback(async () => {
        setOtLoading(true);
        try {
            const res = await apiClient.get('/api/hr/ot-entry');
            setOtHistory(res.data.entries || []);
        } catch (err) {
            console.error('Fetch OT history error:', err);
        } finally {
            setOtLoading(false);
        }
    }, []);

    useEffect(() => {
        fetchRegHistory();
        fetchOTHistory();
        fetchDepartments();
    }, [fetchRegHistory, fetchOTHistory, fetchDepartments]);

    // Reload roster whenever the regularisation date changes
    useEffect(() => {
        loadRoster(regDate);
    }, [regDate, loadRoster]);

    // ============ HANDLERS ============

    // Select employee for regularisation
    const handleSelectEmployee = (emp) => {
        setSelectedEmployee(emp);
        setRegEmployeeResults([]);
        setRegEmployeeSearch(emp.employee_id + ' - ' + emp.full_name);
        loadAttendance(emp.employee_id, regDate);
    };

    // Apply attendance regularisation
    const handleApplyRegularisation = async (e) => {
        e.preventDefault();
        if (!selectedEmployee) {
            setRegMessage({ type: 'error', text: 'Please select an employee' });
            return;
        }
        if (!regForm.reason.trim()) {
            setRegMessage({ type: 'error', text: 'Reason is mandatory' });
            return;
        }

        setRegSaving(true);
        setRegMessage(null);
        try {
            const res = await apiClient.post('/api/hr/attendance-regularisation', {
                employee_id: selectedEmployee.employee_id,
                date: regDate,
                ...regForm,
            });
            setRegMessage({ type: 'success', text: res.data.message });
            setRegForm({ corrected_clock_in: '', corrected_clock_out: '', corrected_status: 'Present', reason: '' });
            setSelectedEmployee(null);
            setRegEmployeeSearch('');
            setExistingAttendance(null);
            fetchRegHistory();
            loadRoster(regDate);
        } catch (err) {
            setRegMessage({ type: 'error', text: err.response?.data?.error || 'Failed to apply regularisation' });
        } finally {
            setRegSaving(false);
        }
    };

    // Update OT hours in employee grid
    const handleOTChange = (index, field, value) => {
        setOtEmployees(prev => {
            const updated = [...prev];
            updated[index] = { ...updated[index], [field]: value };
            return updated;
        });
    };

    // Save OT entries
    const handleSaveOT = async () => {
        const entries = otEmployees
            .filter(e => (parseFloat(e.ot_hours) > 0 || parseFloat(e.holiday_ot_hours) > 0))
            .map(e => ({
                employee_id: e.employee_id,
                ot_hours: parseFloat(e.ot_hours) || 0,
                holiday_ot_hours: parseFloat(e.holiday_ot_hours) || 0,
                shift_name: e.shift || '',
            }));

        if (entries.length === 0) {
            setOtMessage({ type: 'error', text: 'Enter OT hours for at least one employee' });
            return;
        }

        setOtSaving(true);
        setOtMessage(null);
        try {
            const res = await apiClient.post('/api/hr/ot-entry', { date: otDate, entries });
            setOtMessage({ type: 'success', text: res.data.message });
            // Reset OT hours
            setOtEmployees(prev => prev.map(e => ({ ...e, ot_hours: '', holiday_ot_hours: '' })));
            fetchOTHistory();
        } catch (err) {
            setOtMessage({ type: 'error', text: err.response?.data?.error || 'Failed to save OT entries' });
        } finally {
            setOtSaving(false);
        }
    };

    // Delete OT entry
    const handleDeleteOT = async (id) => {
        if (!window.confirm('Delete this OT entry?')) return;
        try {
            await apiClient.delete(`/api/hr/ot-entry/${id}`);
            fetchOTHistory();
        } catch (err) {
            alert('Failed to delete OT entry');
        }
    };

    // ============ RENDER ============
    return (
        <div className="space-y-6">
            {/* Header */}
            <div className="bg-gradient-to-r from-indigo-600 via-blue-600 to-cyan-500 rounded-2xl p-6 text-white shadow-lg">
                <h2 className="text-2xl font-bold flex items-center gap-3">
                    <i className="fas fa-user-clock text-3xl opacity-90"></i>
                    Attendance Regularisation & OT Entry
                </h2>
                <p className="mt-1 text-blue-100 text-sm">Correct punch records and manage overtime hours</p>
            </div>

            {/* Sub-tab Navigation */}
            <div className="bg-white rounded-xl shadow-sm border overflow-hidden">
                <div className="flex border-b">
                    <button
                        onClick={() => setSubTab('regularisation')}
                        className={`flex-1 py-3.5 px-6 text-sm font-semibold transition-all ${subTab === 'regularisation'
                                ? 'bg-indigo-50 text-indigo-700 border-b-3 border-indigo-600'
                                : 'text-gray-500 hover:text-gray-700 hover:bg-gray-50'
                            }`}
                        style={subTab === 'regularisation' ? { borderBottomWidth: '3px', borderBottomColor: '#4F46E5' } : {}}
                    >
                        <i className="fas fa-calendar-check mr-2"></i>
                        Attendance Regularisation
                    </button>
                    <button
                        onClick={() => setSubTab('ot-entry')}
                        className={`flex-1 py-3.5 px-6 text-sm font-semibold transition-all ${subTab === 'ot-entry'
                                ? 'bg-amber-50 text-amber-700 border-b-3 border-amber-600'
                                : 'text-gray-500 hover:text-gray-700 hover:bg-gray-50'
                            }`}
                        style={subTab === 'ot-entry' ? { borderBottomWidth: '3px', borderBottomColor: '#D97706' } : {}}
                    >
                        <i className="fas fa-clock mr-2"></i>
                        Manual OT Entry
                    </button>
                </div>

                {/* ============ ATTENDANCE REGULARISATION TAB ============ */}
                {subTab === 'regularisation' && (
                    <div className="p-6">
                        {/* Regularisation Form */}
                        <form onSubmit={handleApplyRegularisation} className="bg-gradient-to-br from-slate-50 to-indigo-50 rounded-xl p-5 border border-indigo-100 mb-6">
                            <h3 className="text-lg font-semibold text-gray-800 mb-4 flex items-center gap-2">
                                <i className="fas fa-edit text-indigo-500"></i>
                                Apply Correction
                            </h3>

                            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-4">
                                {/* Date */}
                                <div>
                                    <label className="block text-xs font-semibold text-gray-600 mb-1 uppercase tracking-wide">Date</label>
                                    <input
                                        type="date"
                                        value={regDate}
                                        onChange={(e) => {
                                            setRegDate(e.target.value);
                                            if (selectedEmployee) loadAttendance(selectedEmployee.employee_id, e.target.value);
                                        }}
                                        className="w-full px-3 py-2 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-indigo-400 focus:border-transparent"
                                    />
                                </div>

                                {/* Employee Search */}
                                <div className="relative md:col-span-2">
                                    <label className="block text-xs font-semibold text-gray-600 mb-1 uppercase tracking-wide">Employee (ID or Name)</label>
                                    <input
                                        type="text"
                                        value={regEmployeeSearch}
                                        onChange={(e) => {
                                            setRegEmployeeSearch(e.target.value);
                                            searchEmployees(e.target.value);
                                            if (!e.target.value) setSelectedEmployee(null);
                                        }}
                                        placeholder="Type employee ID or name..."
                                        className="w-full px-3 py-2 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-indigo-400 focus:border-transparent"
                                    />
                                    {/* Dropdown */}
                                    {regEmployeeResults.length > 0 && (
                                        <div className="absolute z-20 w-full mt-1 bg-white border border-gray-200 rounded-lg shadow-lg max-h-48 overflow-y-auto">
                                            {regEmployeeResults.map((emp) => (
                                                <button
                                                    key={emp.employee_id}
                                                    type="button"
                                                    onClick={() => handleSelectEmployee(emp)}
                                                    className="w-full text-left px-4 py-2.5 hover:bg-indigo-50 transition-colors text-sm border-b border-gray-50 last:border-0"
                                                >
                                                    <span className="font-semibold text-indigo-700">{emp.employee_id}</span>
                                                    <span className="text-gray-600 ml-2">— {emp.full_name}</span>
                                                    <span className="text-gray-400 text-xs ml-2">({emp.department})</span>
                                                </button>
                                            ))}
                                        </div>
                                    )}
                                </div>
                            </div>

                            {/* Selected Employee Info */}
                            {selectedEmployee && (
                                <div className="bg-white rounded-lg p-4 border border-indigo-100 mb-4">
                                    <div className="flex items-center justify-between mb-3">
                                        <div>
                                            <span className="text-sm font-bold text-indigo-700">{selectedEmployee.employee_id}</span>
                                            <span className="text-sm text-gray-700 ml-2">{selectedEmployee.full_name}</span>
                                            <span className="text-xs text-gray-400 ml-2 bg-gray-100 px-2 py-0.5 rounded">{selectedEmployee.department}</span>
                                        </div>
                                        {existingAttendance && (
                                            <span className={`text-xs font-semibold px-2.5 py-1 rounded-full ${existingAttendance.status === 'Present' ? 'bg-green-100 text-green-700' :
                                                    existingAttendance.status === 'Absent' ? 'bg-red-100 text-red-700' :
                                                        'bg-yellow-100 text-yellow-700'
                                                }`}>
                                                Current: {existingAttendance.status}
                                            </span>
                                        )}
                                    </div>

                                    {existingAttendance ? (
                                        <div className="text-xs text-gray-500 flex gap-6">
                                            <span><i className="fas fa-sign-in-alt text-green-500 mr-1"></i> Clock In: <strong>{existingAttendance.clock_in || 'N/A'}</strong></span>
                                            <span><i className="fas fa-sign-out-alt text-red-500 mr-1"></i> Clock Out: <strong>{existingAttendance.clock_out || 'N/A'}</strong></span>
                                            <span><i className="fas fa-hourglass-half text-blue-500 mr-1"></i> Hours: <strong>{existingAttendance.hours_worked || 0}</strong></span>
                                        </div>
                                    ) : (
                                        <p className="text-xs text-amber-600"><i className="fas fa-exclamation-triangle mr-1"></i> No attendance record found for this date</p>
                                    )}
                                </div>
                            )}

                            {/* Correction Fields */}
                            {selectedEmployee && (
                                <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-4">
                                    <div>
                                        <label className="block text-xs font-semibold text-gray-600 mb-1 uppercase tracking-wide">Corrected Clock In</label>
                                        <input
                                            type="time"
                                            value={regForm.corrected_clock_in}
                                            onChange={(e) => setRegForm(prev => ({ ...prev, corrected_clock_in: e.target.value }))}
                                            className="w-full px-3 py-2 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-indigo-400"
                                        />
                                    </div>
                                    <div>
                                        <label className="block text-xs font-semibold text-gray-600 mb-1 uppercase tracking-wide">Corrected Clock Out</label>
                                        <input
                                            type="time"
                                            value={regForm.corrected_clock_out}
                                            onChange={(e) => setRegForm(prev => ({ ...prev, corrected_clock_out: e.target.value }))}
                                            className="w-full px-3 py-2 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-indigo-400"
                                        />
                                    </div>
                                    <div>
                                        <label className="block text-xs font-semibold text-gray-600 mb-1 uppercase tracking-wide">Status</label>
                                        <select
                                            value={regForm.corrected_status}
                                            onChange={(e) => setRegForm(prev => ({ ...prev, corrected_status: e.target.value }))}
                                            className="w-full px-3 py-2 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-indigo-400 bg-white"
                                        >
                                            <option value="Present">Present</option>
                                            <option value="Absent">Absent</option>
                                            <option value="Half Day">Half Day</option>
                                            <option value="On Duty">On Duty</option>
                                            <option value="Work From Home">Work From Home</option>
                                            <option value="Late">Late</option>
                                        </select>
                                    </div>
                                    <div>
                                        <label className="block text-xs font-semibold text-gray-600 mb-1 uppercase tracking-wide">Reason <span className="text-red-500">*</span></label>
                                        <input
                                            type="text"
                                            value={regForm.reason}
                                            onChange={(e) => setRegForm(prev => ({ ...prev, reason: e.target.value }))}
                                            placeholder="Justification..."
                                            className="w-full px-3 py-2 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-indigo-400"
                                            required
                                        />
                                    </div>
                                </div>
                            )}

                            {/* Messages */}
                            {regMessage && (
                                <div className={`mb-4 px-4 py-2.5 rounded-lg text-sm font-medium ${regMessage.type === 'success' ? 'bg-green-50 text-green-700 border border-green-200' : 'bg-red-50 text-red-700 border border-red-200'
                                    }`}>
                                    <i className={`fas ${regMessage.type === 'success' ? 'fa-check-circle' : 'fa-exclamation-circle'} mr-2`}></i>
                                    {regMessage.text}
                                </div>
                            )}

                            {/* Submit */}
                            {selectedEmployee && (
                                <button
                                    type="submit"
                                    disabled={regSaving}
                                    className="px-6 py-2.5 bg-indigo-600 text-white rounded-lg text-sm font-semibold hover:bg-indigo-700 transition-all disabled:opacity-50 shadow-md hover:shadow-lg"
                                >
                                    {regSaving ? (
                                        <><i className="fas fa-spinner fa-spin mr-2"></i> Applying...</>
                                    ) : (
                                        <><i className="fas fa-check mr-2"></i> Apply Correction</>
                                    )}
                                </button>
                            )}
                        </form>

                        {/* Employee Roster for the selected date (Req 7 — shows ALL employees) */}
                        <div className="bg-white rounded-xl border mb-6">
                            <div className="p-4 border-b bg-gray-50 rounded-t-xl flex items-center justify-between flex-wrap gap-2">
                                <h3 className="text-sm font-bold text-gray-700">
                                    <i className="fas fa-users text-indigo-400 mr-2"></i>
                                    Employees on {regDate} ({rosterRows.length})
                                </h3>
                                <input
                                    type="text"
                                    placeholder="Filter by name or ID..."
                                    value={rosterSearch}
                                    onChange={(e) => setRosterSearch(e.target.value)}
                                    className="px-3 py-1.5 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-indigo-400"
                                />
                            </div>
                            <div className="overflow-x-auto" style={{ maxHeight: '420px' }}>
                                {rosterLoading ? (
                                    <div className="p-6 text-center text-gray-400"><i className="fas fa-spinner fa-spin mr-2"></i>Loading roster...</div>
                                ) : (
                                    <table className="min-w-full divide-y divide-gray-200 text-sm">
                                        <thead className="bg-gray-50 sticky top-0">
                                            <tr>
                                                <th className="px-3 py-2 text-left text-xs font-medium text-gray-500">Emp ID</th>
                                                <th className="px-3 py-2 text-left text-xs font-medium text-gray-500">Name</th>
                                                <th className="px-3 py-2 text-left text-xs font-medium text-gray-500">Department</th>
                                                <th className="px-3 py-2 text-left text-xs font-medium text-gray-500">In</th>
                                                <th className="px-3 py-2 text-left text-xs font-medium text-gray-500">Out</th>
                                                <th className="px-3 py-2 text-left text-xs font-medium text-gray-500">Status</th>
                                                <th className="px-3 py-2"></th>
                                            </tr>
                                        </thead>
                                        <tbody className="divide-y divide-gray-100">
                                            {rosterRows
                                                .filter(r => !rosterSearch ||
                                                    r.full_name?.toLowerCase().includes(rosterSearch.toLowerCase()) ||
                                                    r.employee_id?.toLowerCase().includes(rosterSearch.toLowerCase()))
                                                .map((r) => (
                                                <tr key={r.employee_id} className={`hover:bg-indigo-50 ${selectedEmployee?.employee_id === r.employee_id ? 'bg-indigo-100' : ''}`}>
                                                    <td className="px-3 py-1.5 font-medium">{r.employee_id}</td>
                                                    <td className="px-3 py-1.5">{r.full_name}</td>
                                                    <td className="px-3 py-1.5 text-gray-500">{r.department}</td>
                                                    <td className="px-3 py-1.5">{r.clock_in ? r.clock_in.slice(0,5) : '-'}</td>
                                                    <td className="px-3 py-1.5">{r.clock_out ? r.clock_out.slice(0,5) : '-'}</td>
                                                    <td className="px-3 py-1.5">
                                                        <span className={`px-2 py-0.5 text-xs rounded-full ${
                                                            r.status === 'Present' ? 'bg-green-100 text-green-700' :
                                                            r.status === 'Absent' ? 'bg-red-100 text-red-700' :
                                                            r.status === 'Half Day' ? 'bg-amber-100 text-amber-700' :
                                                            'bg-gray-100 text-gray-500'
                                                        }`}>{r.status}</span>
                                                    </td>
                                                    <td className="px-3 py-1.5 text-right">
                                                        <button
                                                            onClick={() => handleSelectEmployee({ employee_id: r.employee_id, full_name: r.full_name })}
                                                            className="text-xs text-indigo-600 hover:underline font-medium"
                                                        >Regularise</button>
                                                    </td>
                                                </tr>
                                            ))}
                                        </tbody>
                                    </table>
                                )}
                            </div>
                        </div>

                        {/* Regularisation History */}
                        <div className="bg-white rounded-xl border">
                            <div className="p-4 border-b bg-gray-50 rounded-t-xl flex items-center justify-between">
                                <h3 className="text-sm font-bold text-gray-700">
                                    <i className="fas fa-history text-indigo-400 mr-2"></i>
                                    Regularisation History ({regHistory.length})
                                </h3>
                            </div>
                            <div className="overflow-x-auto">
                                <table className="min-w-full divide-y divide-gray-200">
                                    <thead className="bg-gray-50">
                                        <tr>
                                            {['Date', 'Employee', 'Dept', 'Original In/Out', 'Corrected In/Out', 'Status', 'Reason', 'Applied By', 'Time'].map((h) => (
                                                <th key={h} className="px-3 py-2.5 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">{h}</th>
                                            ))}
                                        </tr>
                                    </thead>
                                    <tbody className="divide-y divide-gray-100">
                                        {regHistory.length === 0 ? (
                                            <tr><td colSpan={9} className="px-4 py-8 text-center text-gray-400 text-sm">No regularisation records yet</td></tr>
                                        ) : (
                                            regHistory.map((r) => (
                                                <tr key={r.id} className="hover:bg-indigo-50/30 transition-colors">
                                                    <td className="px-3 py-2 text-xs font-medium text-gray-700">{r.date}</td>
                                                    <td className="px-3 py-2 text-xs">
                                                        <span className="font-semibold text-indigo-600">{r.employee_id}</span>
                                                        <span className="text-gray-500 ml-1">{r.full_name}</span>
                                                    </td>
                                                    <td className="px-3 py-2 text-xs text-gray-500">{r.department}</td>
                                                    <td className="px-3 py-2 text-xs text-gray-400">
                                                        {r.original_clock_in || '—'} / {r.original_clock_out || '—'}
                                                    </td>
                                                    <td className="px-3 py-2 text-xs font-medium text-green-700">
                                                        {r.corrected_clock_in || '—'} / {r.corrected_clock_out || '—'}
                                                    </td>
                                                    <td className="px-3 py-2">
                                                        <span className={`text-xs px-2 py-0.5 rounded font-medium ${r.corrected_status === 'Present' ? 'bg-green-100 text-green-700' :
                                                                r.corrected_status === 'Absent' ? 'bg-red-100 text-red-700' :
                                                                    'bg-amber-100 text-amber-700'
                                                            }`}>{r.corrected_status}</span>
                                                    </td>
                                                    <td className="px-3 py-2 text-xs text-gray-600 max-w-xs truncate" title={r.reason}>{r.reason}</td>
                                                    <td className="px-3 py-2 text-xs text-gray-500">{r.applied_by}</td>
                                                    <td className="px-3 py-2 text-xs text-gray-400">{/^\d/.test(r.created_at || '') ? r.created_at.slice(0, 16) : '—'}</td>
                                                </tr>
                                            ))
                                        )}
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    </div>
                )}

                {/* ============ MANUAL OT ENTRY TAB ============ */}
                {subTab === 'ot-entry' && (
                    <div className="p-6">
                        {/* OT Entry Controls */}
                        <div className="bg-gradient-to-br from-amber-50 to-orange-50 rounded-xl p-5 border border-amber-100 mb-6">
                            <h3 className="text-lg font-semibold text-gray-800 mb-4 flex items-center gap-2">
                                <i className="fas fa-business-time text-amber-500"></i>
                                Enter Overtime Hours
                            </h3>

                            <div className="flex flex-wrap items-end gap-4 mb-4">
                                <div>
                                    <label className="block text-xs font-semibold text-gray-600 mb-1 uppercase tracking-wide">OT Date</label>
                                    <input
                                        type="date"
                                        value={otDate}
                                        onChange={(e) => setOtDate(e.target.value)}
                                        className="px-3 py-2 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-amber-400 focus:border-transparent"
                                    />
                                </div>
                                <div>
                                    <label className="block text-xs font-semibold text-gray-600 mb-1 uppercase tracking-wide">Department</label>
                                    <select
                                        value={otDepartment}
                                        onChange={(e) => setOtDepartment(e.target.value)}
                                        className="px-3 py-2 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-amber-400 bg-white min-w-[180px]"
                                    >
                                        <option value="">All Departments</option>
                                        {departments.map((d) => (
                                            <option key={d.name || d} value={d.name || d}>{d.name || d}</option>
                                        ))}
                                    </select>
                                </div>
                                <button
                                    onClick={loadOTEmployees}
                                    disabled={otLoading}
                                    className="px-5 py-2 bg-amber-600 text-white rounded-lg text-sm font-semibold hover:bg-amber-700 transition-all shadow-md"
                                >
                                    {otLoading ? (
                                        <><i className="fas fa-spinner fa-spin mr-2"></i> Loading...</>
                                    ) : (
                                        <><i className="fas fa-users mr-2"></i> Load Employees</>
                                    )}
                                </button>
                            </div>

                            {/* OT Messages */}
                            {otMessage && (
                                <div className={`mb-4 px-4 py-2.5 rounded-lg text-sm font-medium ${otMessage.type === 'success' ? 'bg-green-50 text-green-700 border border-green-200' : 'bg-red-50 text-red-700 border border-red-200'
                                    }`}>
                                    <i className={`fas ${otMessage.type === 'success' ? 'fa-check-circle' : 'fa-exclamation-circle'} mr-2`}></i>
                                    {otMessage.text}
                                </div>
                            )}

                            {/* Employee OT Grid */}
                            {otEmployees.length > 0 && (
                                <>
                                    <div className="bg-white rounded-lg border overflow-x-auto mb-4" style={{ maxHeight: '450px', overflowY: 'auto' }}>
                                        <table className="min-w-full divide-y divide-gray-200">
                                            <thead className="bg-amber-50 sticky top-0">
                                                <tr>
                                                    <th className="px-3 py-2.5 text-left text-xs font-bold text-gray-600 uppercase w-12">#</th>
                                                    <th className="px-3 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Emp ID</th>
                                                    <th className="px-3 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Employee Name</th>
                                                    <th className="px-3 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Department</th>
                                                    <th className="px-3 py-2.5 text-left text-xs font-bold text-gray-600 uppercase">Shift</th>
                                                    <th className="px-3 py-2.5 text-center text-xs font-bold text-amber-700 uppercase">
                                                        <i className="fas fa-clock mr-1"></i>OT Hours
                                                    </th>
                                                    <th className="px-3 py-2.5 text-center text-xs font-bold text-red-600 uppercase">
                                                        <i className="fas fa-calendar-day mr-1"></i>Holiday OT Hrs
                                                    </th>
                                                </tr>
                                            </thead>
                                            <tbody className="divide-y divide-gray-100">
                                                {otEmployees.map((emp, idx) => (
                                                    <tr key={emp.employee_id} className="hover:bg-amber-50/40 transition-colors">
                                                        <td className="px-3 py-1.5 text-xs text-gray-400">{idx + 1}</td>
                                                        <td className="px-3 py-1.5 text-xs font-semibold text-indigo-600">{emp.employee_id}</td>
                                                        <td className="px-3 py-1.5 text-xs text-gray-700">{emp.full_name}</td>
                                                        <td className="px-3 py-1.5 text-xs text-gray-500">{emp.department}</td>
                                                        <td className="px-3 py-1.5 text-xs text-gray-500">{emp.shift || '—'}</td>
                                                        <td className="px-3 py-1.5 text-center">
                                                            <input
                                                                type="number"
                                                                step="0.5"
                                                                min="0"
                                                                max="12"
                                                                value={emp.ot_hours}
                                                                onChange={(e) => handleOTChange(idx, 'ot_hours', e.target.value)}
                                                                className="w-20 px-2 py-1 border border-gray-200 rounded text-sm text-center focus:ring-2 focus:ring-amber-300 focus:border-transparent"
                                                                placeholder="0"
                                                            />
                                                        </td>
                                                        <td className="px-3 py-1.5 text-center">
                                                            <input
                                                                type="number"
                                                                step="0.5"
                                                                min="0"
                                                                max="12"
                                                                value={emp.holiday_ot_hours}
                                                                onChange={(e) => handleOTChange(idx, 'holiday_ot_hours', e.target.value)}
                                                                className="w-20 px-2 py-1 border border-gray-200 rounded text-sm text-center focus:ring-2 focus:ring-red-300 focus:border-transparent"
                                                                placeholder="0"
                                                            />
                                                        </td>
                                                    </tr>
                                                ))}
                                            </tbody>
                                        </table>
                                    </div>

                                    {/* Save Button */}
                                    <div className="flex items-center justify-between">
                                        <span className="text-xs text-gray-500">
                                            <i className="fas fa-info-circle mr-1"></i>
                                            Regular OT = 1.5× hourly rate | Holiday OT = 2× hourly rate
                                        </span>
                                        <button
                                            onClick={handleSaveOT}
                                            disabled={otSaving}
                                            className="px-6 py-2.5 bg-amber-600 text-white rounded-lg text-sm font-bold hover:bg-amber-700 transition-all shadow-md hover:shadow-lg"
                                        >
                                            {otSaving ? (
                                                <><i className="fas fa-spinner fa-spin mr-2"></i> Saving...</>
                                            ) : (
                                                <><i className="fas fa-save mr-2"></i> Save OT Entries</>
                                            )}
                                        </button>
                                    </div>
                                </>
                            )}

                            {otEmployees.length === 0 && !otLoading && (
                                <div className="text-center py-8 text-gray-400 text-sm">
                                    <i className="fas fa-clock text-4xl mb-3 text-amber-200"></i>
                                    <p>Select a date and click <strong>Load Employees</strong> to enter overtime hours</p>
                                </div>
                            )}
                        </div>

                        {/* OT Entry History */}
                        <div className="bg-white rounded-xl border">
                            <div className="p-4 border-b bg-gray-50 rounded-t-xl">
                                <h3 className="text-sm font-bold text-gray-700">
                                    <i className="fas fa-list text-amber-400 mr-2"></i>
                                    OT Entry History ({otHistory.length})
                                </h3>
                            </div>
                            <div className="overflow-x-auto">
                                <table className="min-w-full divide-y divide-gray-200">
                                    <thead className="bg-gray-50">
                                        <tr>
                                            {['Date', 'Employee', 'Department', 'Shift', 'OT Hours', 'Holiday OT', 'Entered By', 'Time', 'Action'].map((h) => (
                                                <th key={h} className="px-3 py-2.5 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">{h}</th>
                                            ))}
                                        </tr>
                                    </thead>
                                    <tbody className="divide-y divide-gray-100">
                                        {otHistory.length === 0 ? (
                                            <tr><td colSpan={9} className="px-4 py-8 text-center text-gray-400 text-sm">No OT entries yet</td></tr>
                                        ) : (
                                            otHistory.map((ot) => (
                                                <tr key={ot.id} className="hover:bg-amber-50/30 transition-colors">
                                                    <td className="px-3 py-2 text-xs font-medium text-gray-700">{ot.date}</td>
                                                    <td className="px-3 py-2 text-xs">
                                                        <span className="font-semibold text-indigo-600">{ot.employee_id}</span>
                                                        <span className="text-gray-500 ml-1">{ot.full_name}</span>
                                                    </td>
                                                    <td className="px-3 py-2 text-xs text-gray-500">{ot.department}</td>
                                                    <td className="px-3 py-2 text-xs text-gray-500">{ot.shift_name || '—'}</td>
                                                    <td className="px-3 py-2 text-xs">
                                                        <span className="font-bold text-amber-700 bg-amber-50 px-2 py-0.5 rounded">{ot.ot_hours}h</span>
                                                    </td>
                                                    <td className="px-3 py-2 text-xs">
                                                        {ot.holiday_ot_hours > 0 ? (
                                                            <span className="font-bold text-red-600 bg-red-50 px-2 py-0.5 rounded">{ot.holiday_ot_hours}h</span>
                                                        ) : (
                                                            <span className="text-gray-300">0</span>
                                                        )}
                                                    </td>
                                                    <td className="px-3 py-2 text-xs text-gray-500">{ot.entered_by}</td>
                                                    <td className="px-3 py-2 text-xs text-gray-400">{/^\d/.test(ot.created_at || '') ? ot.created_at.slice(0, 16) : '—'}</td>
                                                    <td className="px-3 py-2">
                                                        <button
                                                            onClick={() => handleDeleteOT(ot.id)}
                                                            className="text-red-400 hover:text-red-600 transition-colors text-xs"
                                                            title="Delete"
                                                        >
                                                            <i className="fas fa-trash-alt"></i>
                                                        </button>
                                                    </td>
                                                </tr>
                                            ))
                                        )}
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    </div>
                )}
            </div>
        </div>
    );
};

export default AttendanceRegularisation;
