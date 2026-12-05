import React, { useState, useEffect } from 'react';
import apiClient from '../utils/apiClient';

const ShiftAllocation = () => {
    const [employees, setEmployees] = useState([]);
    const [shifts, setShifts] = useState([]);
    const [loading, setLoading] = useState(true);
    const [searchTerm, setSearchTerm] = useState('');
    const [filterDepartment, setFilterDepartment] = useState('');
    const [filterCategory, setFilterCategory] = useState('');
    const [filterDivision, setFilterDivision] = useState('');
    const [departments, setDepartments] = useState([]);
    const [categories, setCategories] = useState([]);
    const [divisions, setDivisions] = useState([]);

    // Modal states
    const [showAssignModal, setShowAssignModal] = useState(false);
    const [selectedEmployee, setSelectedEmployee] = useState(null);
    const [selectedShift, setSelectedShift] = useState('');
    const [selectedStartDate, setSelectedStartDate] = useState('');
    const [selectedEndDate, setSelectedEndDate] = useState('');
    const [assigning, setAssigning] = useState(false);

    // Bulk assignment states
    const [selectedEmployees, setSelectedEmployees] = useState([]);
    const [showBulkModal, setShowBulkModal] = useState(false);
    const [bulkShift, setBulkShift] = useState('');
    const [bulkStartDate, setBulkStartDate] = useState('');
    const [bulkEndDate, setBulkEndDate] = useState('');
    const [bulkAssigning, setBulkAssigning] = useState(false);

    // Schedule history modal states
    const [showHistoryModal, setShowHistoryModal] = useState(false);
    const [historyEmployee, setHistoryEmployee] = useState(null);
    const [historyRows, setHistoryRows] = useState([]);
    const [historyLoading, setHistoryLoading] = useState(false);

    // Helper to get today as YYYY-MM-DD
    const todayISO = () => new Date().toISOString().slice(0, 10);

    useEffect(() => {
        loadData();
    }, []);

    const loadData = async () => {
        setLoading(true);
        try {
            const [empRes, shiftRes, deptRes, catRes, divRes] = await Promise.all([
                apiClient.get('/api/hr/employees/search?status=active&per_page=500'),
                apiClient.get('/api/shifts/lookup'),
                apiClient.get('/api/hr/master/departments'),
                apiClient.get('/api/hr/lookup/categories'),
                apiClient.get('/api/hr/master/divisions')
            ]);

            setEmployees(empRes.data.employees || []);
            setShifts(shiftRes.data.shifts || []);
            setDepartments(deptRes.data.departments || []);
            setCategories(catRes.data.categories || []);
            setDivisions(divRes.data.divisions || []);
        } catch (error) {
            console.error('Error loading data:', error);
        } finally {
            setLoading(false);
        }
    };

    // Filter employees
    const filteredEmployees = employees.filter(emp => {
        const matchesSearch = !searchTerm ||
            emp.full_name?.toLowerCase().includes(searchTerm.toLowerCase()) ||
            emp.employee_id?.toLowerCase().includes(searchTerm.toLowerCase());
        const matchesDept = !filterDepartment || emp.department === filterDepartment;
        const matchesCat = !filterCategory || emp.employee_category === filterCategory || String(emp.category_id) === String(filterCategory);
        const matchesDivision = !filterDivision || emp.division === filterDivision;
        return matchesSearch && matchesDept && matchesCat && matchesDivision;
    });

    // Open assign modal
    const handleOpenAssign = (employee) => {
        setSelectedEmployee(employee);
        setSelectedShift(employee.shift || '');
        setSelectedStartDate(todayISO());
        setSelectedEndDate('');
        setShowAssignModal(true);
    };

    // Open schedule history modal
    const handleOpenHistory = async (employee) => {
        setHistoryEmployee(employee);
        setShowHistoryModal(true);
        setHistoryLoading(true);
        setHistoryRows([]);
        try {
            const res = await apiClient.get(`/api/hr/shift-allocations?employee_id=${encodeURIComponent(employee.employee_id)}`);
            setHistoryRows(res.data.allocations || []);
        } catch (error) {
            console.error('Error loading shift history:', error);
            alert('Failed to load shift history');
        } finally {
            setHistoryLoading(false);
        }
    };

    // Assign shift to single employee. Uses the new date-range endpoint so
    // single-shift and date-range flows share one code path. The backend syncs
    // Employee.nSid + users.shift automatically when the range covers today.
    const handleAssignShift = async () => {
        if (!selectedEmployee || !selectedShift || !selectedStartDate) return;
        if (!selectedEndDate) {
            alert('Please select the To Date.');
            return;
        }

        if (selectedEndDate < selectedStartDate) {
            alert('To Date must be on or after From Date.');
            return;
        }

        setAssigning(true);
        try {
            await apiClient.post('/api/hr/shift-allocations', {
                employee_id: selectedEmployee.employee_id,
                shift_id: Number(selectedShift),
                start_date: selectedStartDate,
                end_date: selectedEndDate || null,
                notes: '',
            });

            // If the new allocation starts today (or earlier) and isn't ended,
            // it's the current shift — update local list optimistically.
            const today = todayISO();
            if (selectedStartDate <= today && (!selectedEndDate || selectedEndDate >= today)) {
                setEmployees(prev => prev.map(emp =>
                    emp.employee_id === selectedEmployee.employee_id
                        ? { ...emp, shift: selectedShift }
                        : emp
                ));
            }

            setShowAssignModal(false);
            setSelectedEmployee(null);
            alert('Shift allocation saved successfully!');
        } catch (error) {
            console.error('Error assigning shift:', error);
            const msg = error.response?.data?.error || error.message || 'Failed to assign shift';
            alert('Failed to assign shift: ' + msg);
        } finally {
            setAssigning(false);
        }
    };

    // Toggle employee selection for bulk
    const toggleEmployeeSelection = (employeeId) => {
        setSelectedEmployees(prev =>
            prev.includes(employeeId)
                ? prev.filter(id => id !== employeeId)
                : [...prev, employeeId]
        );
    };

    // Select all visible employees
    const selectAllVisible = () => {
        const visibleIds = filteredEmployees.map(e => e.employee_id);
        setSelectedEmployees(visibleIds);
    };

    // Bulk assign shifts (uses date-range endpoint per employee)
    const handleBulkAssign = async () => {
        if (!bulkShift || selectedEmployees.length === 0 || !bulkStartDate) return;
        if (!bulkEndDate) {
            alert('Please select the To Date.');
            return;
        }

        if (bulkEndDate < bulkStartDate) {
            alert('To Date must be on or after From Date.');
            return;
        }

        setBulkAssigning(true);
        try {
            let successCount = 0;
            let failCount = 0;

            for (const empId of selectedEmployees) {
                try {
                    await apiClient.post('/api/hr/shift-allocations', {
                        employee_id: empId,
                        shift_id: Number(bulkShift),
                        start_date: bulkStartDate,
                        end_date: bulkEndDate || null,
                        notes: 'Bulk assignment',
                    });
                    successCount++;
                } catch {
                    failCount++;
                }
            }

            // Refresh data
            await loadData();
            setShowBulkModal(false);
            setSelectedEmployees([]);
            setBulkShift('');
            setBulkStartDate('');
            setBulkEndDate('');

            alert(`Bulk assignment complete!\nSuccess: ${successCount}\nFailed: ${failCount}`);
        } catch (error) {
            console.error('Bulk assign error:', error);
            alert('Bulk assignment failed');
        } finally {
            setBulkAssigning(false);
        }
    };

    // Open bulk assign modal — also pre-populate start date with today
    const handleOpenBulk = () => {
        setBulkStartDate(todayISO());
        setBulkEndDate('');
        setShowBulkModal(true);
    };

    // Delete an allocation from the history modal (Admin only on backend)
    const handleDeleteAllocation = async (allocId) => {
        if (!window.confirm('Delete this allocation? This cannot be undone.')) return;
        try {
            await apiClient.delete(`/api/hr/shift-allocations/${allocId}`);
            setHistoryRows(prev => prev.filter(r => r.id !== allocId));
        } catch (error) {
            const msg = error.response?.data?.error || error.message || 'Failed to delete';
            alert('Delete failed: ' + msg);
        }
    };

    // Get shift name by ID
    const getShiftName = (shiftId) => {
        const shift = shifts.find(s => String(s.id) === String(shiftId));
        return shift ? shift.name : 'Not Assigned';
    };

    // Get OT threshold (convert from minutes to hours)
    const getOTThreshold = (shiftId) => {
        const shift = shifts.find(s => String(s.id) === String(shiftId));
        if (!shift) return '-';
        // nOTAft is stored in minutes, convert to hours
        const otHours = shift.ot_threshold_mins ? (shift.ot_threshold_mins / 60).toFixed(1) : '-';
        return otHours + 'h';
    };

    if (loading) {
        return (
            <div className="flex items-center justify-center h-64">
                <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
            </div>
        );
    }

    return (
        <div>
            {/* Header */}
            <div className="bg-gradient-to-r from-purple-600 to-indigo-600 rounded-lg p-6 mb-6 text-white">
                <h2 className="text-2xl font-bold mb-2">Shift Allocation Management</h2>
                <p className="text-purple-100">Assign and manage employee shifts with OT thresholds from eHR system</p>
            </div>

            {/* Stats Cards */}
            <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
                <div className="bg-white rounded-lg shadow p-4">
                    <p className="text-sm text-gray-500">Total Employees</p>
                    <p className="text-2xl font-bold text-gray-800">{employees.length}</p>
                </div>
                <div className="bg-white rounded-lg shadow p-4">
                    <p className="text-sm text-gray-500">Active Shifts</p>
                    <p className="text-2xl font-bold text-blue-600">{shifts.length}</p>
                </div>
                <div className="bg-white rounded-lg shadow p-4">
                    <p className="text-sm text-gray-500">Selected for Bulk</p>
                    <p className="text-2xl font-bold text-purple-600">{selectedEmployees.length}</p>
                </div>
                <div className="bg-white rounded-lg shadow p-4">
                    <p className="text-sm text-gray-500">Filtered Results</p>
                    <p className="text-2xl font-bold text-green-600">{filteredEmployees.length}</p>
                </div>
            </div>

            {/* Filters */}
            <div className="bg-white rounded-lg shadow p-4 mb-6">
                <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
                    <input
                        type="text"
                        placeholder="Search by name or ID..."
                        value={searchTerm}
                        onChange={(e) => setSearchTerm(e.target.value)}
                        className="px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                    />
                    <select
                        value={filterDepartment}
                        onChange={(e) => setFilterDepartment(e.target.value)}
                        className="px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                    >
                        <option value="">All Departments</option>
                        {departments.map(d => (
                            <option key={d.id} value={d.department_name || d.dept_name}>{d.department_name || d.dept_name}</option>
                        ))}
                    </select>
                    <select
                        value={filterDivision}
                        onChange={(e) => setFilterDivision(e.target.value)}
                        className="px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                    >
                        <option value="">All Divisions</option>
                        {divisions.map(d => (
                            <option key={d.id} value={d.division_name}>{d.division_name}</option>
                        ))}
                    </select>
                    <select
                        value={filterCategory}
                        onChange={(e) => setFilterCategory(e.target.value)}
                        className="px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                    >
                        <option value="">All Categories</option>
                        {categories.map(c => (
                            <option key={c.id} value={c.category_name}>{c.category_name}</option>
                        ))}
                    </select>
                    <div className="flex gap-2">
                        <button
                            onClick={selectAllVisible}
                            className="flex-1 px-4 py-2 bg-purple-600 text-white rounded-lg hover:bg-purple-700"
                        >
                            Select All
                        </button>
                        <button
                            onClick={() => selectedEmployees.length > 0 && handleOpenBulk()}
                            disabled={selectedEmployees.length === 0}
                            className="flex-1 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50"
                        >
                            Bulk Assign ({selectedEmployees.length})
                        </button>
                    </div>
                </div>
            </div>

            {/* Employee Table */}
            <div className="bg-white rounded-lg shadow overflow-hidden">
                <table className="min-w-full divide-y divide-gray-200">
                    <thead className="bg-gray-50">
                        <tr>
                            <th className="px-4 py-3 text-left">
                                <input
                                    type="checkbox"
                                    checked={selectedEmployees.length === filteredEmployees.length && filteredEmployees.length > 0}
                                    onChange={() => {
                                        if (selectedEmployees.length === filteredEmployees.length) {
                                            setSelectedEmployees([]);
                                        } else {
                                            selectAllVisible();
                                        }
                                    }}
                                    className="h-4 w-4 text-blue-600 rounded"
                                />
                            </th>
                            <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Emp ID</th>
                            <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Name</th>
                            <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Department</th>
                            <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Category</th>
                            <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Current Shift</th>
                            <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">OT Threshold</th>
                            <th className="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase">Actions</th>
                        </tr>
                    </thead>
                    <tbody className="bg-white divide-y divide-gray-200">
                        {filteredEmployees.map((emp) => (
                            <tr key={emp.employee_id} className={`hover:bg-gray-50 ${selectedEmployees.includes(emp.employee_id) ? 'bg-blue-50' : ''}`}>
                                <td className="px-4 py-3">
                                    <input
                                        type="checkbox"
                                        checked={selectedEmployees.includes(emp.employee_id)}
                                        onChange={() => toggleEmployeeSelection(emp.employee_id)}
                                        className="h-4 w-4 text-blue-600 rounded"
                                    />
                                </td>
                                <td className="px-4 py-3 text-sm font-medium text-gray-900">{emp.employee_id}</td>
                                <td className="px-4 py-3 text-sm text-gray-900">{emp.full_name}</td>
                                <td className="px-4 py-3 text-sm text-gray-500">{emp.department || '-'}</td>
                                <td className="px-4 py-3">
                                    <span className={`px-2 py-1 text-xs rounded-full ${emp.employee_category === 'W001'
                                            ? 'bg-orange-100 text-orange-800'
                                            : 'bg-blue-100 text-blue-800'
                                        }`}>
                                        {emp.employee_category || 'N/A'}
                                    </span>
                                </td>
                                <td className="px-4 py-3 text-sm">
                                    <span className={`px-2 py-1 rounded ${emp.shift ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-500'}`}>
                                        {getShiftName(emp.shift)}
                                    </span>
                                </td>
                                <td className="px-4 py-3 text-sm font-medium text-blue-600">
                                    {getOTThreshold(emp.shift)}
                                </td>
                                <td className="px-4 py-3 text-right whitespace-nowrap">
                                    <button
                                        onClick={() => handleOpenHistory(emp)}
                                        className="mr-2 px-3 py-1 bg-gray-200 text-gray-700 text-sm rounded hover:bg-gray-300"
                                        title="View shift allocation history"
                                    >
                                        History
                                    </button>
                                    <button
                                        onClick={() => handleOpenAssign(emp)}
                                        className="px-3 py-1 bg-blue-600 text-white text-sm rounded hover:bg-blue-700"
                                    >
                                        Assign Shift
                                    </button>
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>

                {filteredEmployees.length === 0 && (
                    <div className="text-center py-8 text-gray-500">
                        No employees found matching your criteria
                    </div>
                )}
            </div>

            {/* Single Assign Modal */}
            {showAssignModal && selectedEmployee && (
                <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
                    <div className="bg-white rounded-lg shadow-xl max-w-md w-full p-6">
                        <h3 className="text-lg font-semibold mb-4">Assign Shift</h3>
                        <div className="mb-4">
                            <p className="text-sm text-gray-600">Employee:</p>
                            <p className="font-medium">{selectedEmployee.full_name} ({selectedEmployee.employee_id})</p>
                        </div>
                        <div className="mb-4">
                            <p className="text-sm text-gray-600">Category:</p>
                            <span className={`px-2 py-1 text-xs rounded-full ${selectedEmployee.employee_category === 'W001'
                                    ? 'bg-orange-100 text-orange-800'
                                    : 'bg-blue-100 text-blue-800'
                                }`}>
                                {selectedEmployee.employee_category || 'N/A'}
                            </span>
                            {selectedEmployee.employee_category === 'W001' && (
                                <p className="text-xs text-orange-600 mt-1">* Worker category - OT hours will be calculated</p>
                            )}
                        </div>
                        <div className="mb-4">
                            <label className="block text-sm font-medium text-gray-700 mb-2">Select Shift</label>
                            <select
                                value={selectedShift}
                                onChange={(e) => setSelectedShift(e.target.value)}
                                className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                            >
                                <option value="">-- Select Shift --</option>
                                {shifts.map(s => (
                                    <option key={s.id} value={s.id}>
                                        {s.name} ({s.hours}h) - OT after {(s.ot_threshold_mins / 60).toFixed(1)}h
                                    </option>
                                ))}
                            </select>
                        </div>
                        <div className="grid grid-cols-2 gap-3 mb-2">
                            <div>
                                <label className="block text-sm font-medium text-gray-700 mb-1">From Date *</label>
                                <input
                                    type="date"
                                    value={selectedStartDate}
                                    onChange={(e) => setSelectedStartDate(e.target.value)}
                                    className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                                />
                            </div>
                            <div>
                                <label className="block text-sm font-medium text-gray-700 mb-1">To Date *</label>
                                <input
                                    type="date"
                                    value={selectedEndDate}
                                    onChange={(e) => setSelectedEndDate(e.target.value)}
                                    min={selectedStartDate || undefined}
                                    className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                                />
                            </div>
                        </div>
                        <p className="text-xs text-gray-500 mb-6">
                            The shift applies to every day from the From Date to the To Date.
                            If the range covers today, the current shift will update.
                        </p>
                        <div className="flex gap-3">
                            <button
                                onClick={() => setShowAssignModal(false)}
                                className="flex-1 px-4 py-2 border border-gray-300 rounded-lg hover:bg-gray-50"
                            >
                                Cancel
                            </button>
                            <button
                                onClick={handleAssignShift}
                                disabled={!selectedShift || !selectedStartDate || !selectedEndDate || assigning}
                                className="flex-1 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
                            >
                                {assigning ? 'Assigning...' : 'Save Allocation'}
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {/* Bulk Assign Modal */}
            {showBulkModal && (
                <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
                    <div className="bg-white rounded-lg shadow-xl max-w-md w-full p-6">
                        <h3 className="text-lg font-semibold mb-4">Bulk Shift Assignment</h3>
                        <div className="mb-4">
                            <p className="text-sm text-gray-600">Selected Employees:</p>
                            <p className="font-medium text-lg text-purple-600">{selectedEmployees.length} employees</p>
                        </div>
                        <div className="mb-4">
                            <label className="block text-sm font-medium text-gray-700 mb-2">Assign Shift to All</label>
                            <select
                                value={bulkShift}
                                onChange={(e) => setBulkShift(e.target.value)}
                                className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                            >
                                <option value="">-- Select Shift --</option>
                                {shifts.map(s => (
                                    <option key={s.id} value={s.id}>
                                        {s.name} ({s.hours}h) - OT after {(s.ot_threshold_mins / 60).toFixed(1)}h
                                    </option>
                                ))}
                            </select>
                        </div>
                        <div className="grid grid-cols-2 gap-3 mb-6">
                            <div>
                                <label className="block text-sm font-medium text-gray-700 mb-1">From Date *</label>
                                <input
                                    type="date"
                                    value={bulkStartDate}
                                    onChange={(e) => setBulkStartDate(e.target.value)}
                                    className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                                />
                            </div>
                            <div>
                                <label className="block text-sm font-medium text-gray-700 mb-1">To Date *</label>
                                <input
                                    type="date"
                                    value={bulkEndDate}
                                    onChange={(e) => setBulkEndDate(e.target.value)}
                                    min={bulkStartDate || undefined}
                                    className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                                />
                            </div>
                        </div>
                        <div className="flex gap-3">
                            <button
                                onClick={() => setShowBulkModal(false)}
                                className="flex-1 px-4 py-2 border border-gray-300 rounded-lg hover:bg-gray-50"
                            >
                                Cancel
                            </button>
                            <button
                                onClick={handleBulkAssign}
                                disabled={!bulkShift || !bulkStartDate || !bulkEndDate || bulkAssigning}
                                className="flex-1 px-4 py-2 bg-purple-600 text-white rounded-lg hover:bg-purple-700 disabled:opacity-50"
                            >
                                {bulkAssigning ? 'Assigning...' : `Assign to ${selectedEmployees.length} Employees`}
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {/* Shift Legend */}
            <div className="mt-6 bg-white rounded-lg shadow p-4">
                <h4 className="font-semibold mb-3">Available Shifts (from eHR)</h4>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                    {shifts.map(s => (
                        <div key={s.id} className="border rounded-lg p-3 bg-gray-50">
                            <p className="font-medium text-gray-800">{s.name}</p>
                            <p className="text-xs text-gray-500">Hours: {s.hours}h</p>
                            <p className="text-xs text-blue-600">OT after: {(s.ot_threshold_mins / 60).toFixed(1)}h</p>
                        </div>
                    ))}
                </div>
            </div>

            {/* Shift Allocation History Modal */}
            {showHistoryModal && historyEmployee && (
                <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
                    <div className="bg-white rounded-lg shadow-xl max-w-3xl w-full p-6 max-h-[90vh] overflow-y-auto">
                        <div className="flex justify-between items-start mb-4">
                            <div>
                                <h3 className="text-lg font-semibold">Shift Allocation History</h3>
                                <p className="text-sm text-gray-600">
                                    {historyEmployee.full_name} ({historyEmployee.employee_id})
                                </p>
                            </div>
                            <button
                                onClick={() => setShowHistoryModal(false)}
                                className="text-gray-400 hover:text-gray-600 text-2xl leading-none"
                            >&times;</button>
                        </div>

                        {historyLoading ? (
                            <div className="text-center py-8 text-gray-500">Loading...</div>
                        ) : historyRows.length === 0 ? (
                            <div className="text-center py-8 text-gray-500">No allocations recorded.</div>
                        ) : (
                            <table className="min-w-full divide-y divide-gray-200">
                                <thead className="bg-gray-50">
                                    <tr>
                                        <th className="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase">Shift</th>
                                        <th className="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase">From Date</th>
                                        <th className="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase">To Date</th>
                                        <th className="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase">Notes</th>
                                        <th className="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase">By</th>
                                        <th className="px-3 py-2"></th>
                                    </tr>
                                </thead>
                                <tbody className="bg-white divide-y divide-gray-200">
                                    {historyRows.map(row => (
                                        <tr key={row.id} className="hover:bg-gray-50">
                                            <td className="px-3 py-2 text-sm">{row.shift_name}</td>
                                            <td className="px-3 py-2 text-sm">{row.start_date}</td>
                                            <td className="px-3 py-2 text-sm">{row.end_date || <span className="text-green-600">ongoing</span>}</td>
                                            <td className="px-3 py-2 text-xs text-gray-500">{row.notes}</td>
                                            <td className="px-3 py-2 text-xs text-gray-500">{row.created_by}</td>
                                            <td className="px-3 py-2 text-right">
                                                <button
                                                    onClick={() => handleDeleteAllocation(row.id)}
                                                    className="text-xs text-red-600 hover:underline"
                                                    title="Admin only"
                                                >Delete</button>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        )}

                        <div className="mt-4 flex justify-end">
                            <button
                                onClick={() => setShowHistoryModal(false)}
                                className="px-4 py-2 border border-gray-300 rounded-lg hover:bg-gray-50"
                            >Close</button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
};

export default ShiftAllocation;
