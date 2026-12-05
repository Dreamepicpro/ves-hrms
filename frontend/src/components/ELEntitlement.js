import React, { useEffect, useMemo, useState } from 'react';
import apiClient from '../utils/apiClient';

// Earned Leave (EL) — employee-wise manual entitlement (client review 24-11-2026).
// No default of 12 days: HR enters each employee's yearly entitlement.
const ELEntitlement = () => {
  const thisYear = new Date().getFullYear();
  const [year, setYear] = useState(thisYear);
  const [rows, setRows] = useState([]);
  const [edits, setEdits] = useState({});
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [search, setSearch] = useState('');
  const [department, setDepartment] = useState('');
  const [onlyMissing, setOnlyMissing] = useState(false);
  const [bulkValue, setBulkValue] = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const res = await apiClient.get(`/api/hr/el-entitlements?year=${year}`);
      setRows(res.data.employees || []);
      setEdits({});
    } catch (e) {
      alert(e.response?.data?.error || 'Failed to load EL entitlements');
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [year]);

  const departments = useMemo(() => [...new Set(rows.map(r => r.department).filter(Boolean))].sort(), [rows]);
  const filtered = rows.filter(r => {
    if (department && r.department !== department) return false;
    if (onlyMissing && r.entitlement_set) return false;
    const s = search.trim().toLowerCase();
    if (s && !String(r.employee_id).toLowerCase().includes(s) && !(r.full_name || '').toLowerCase().includes(s)) return false;
    return true;
  });

  const valueOf = (r) => (edits[r.employee_id] !== undefined ? edits[r.employee_id] : (r.el_entitlement ?? ''));
  const changed = Object.keys(edits).filter(id => {
    const r = rows.find(x => String(x.employee_id) === String(id));
    return r && String(edits[id]) !== String(r.el_entitlement ?? '') && edits[id] !== '';
  });

  const applyBulk = () => {
    if (bulkValue === '' || isNaN(Number(bulkValue))) return;
    const next = { ...edits };
    filtered.forEach(r => { next[r.employee_id] = bulkValue; });
    setEdits(next);
  };

  const save = async () => {
    if (changed.length === 0) return;
    setSaving(true);
    try {
      const items = changed.map(id => ({ employee_id: id, el_entitlement: Number(edits[id]) }));
      const res = await apiClient.put('/api/hr/el-entitlements', { year, items });
      alert(`EL entitlement saved for ${res.data.saved} employee(s)`);
      load();
    } catch (e) {
      alert(e.response?.data?.error || 'Failed to save');
    } finally {
      setSaving(false);
    }
  };

  const notSet = rows.filter(r => !r.entitlement_set).length;
  const fmt = (v) => (v === null || v === undefined || v === '' ? '-' : Number(v).toString());

  return (
    <div>
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-4">
        <div className="bg-white rounded-lg shadow p-4 border-l-4 border-teal-500">
          <p className="text-xs text-gray-500 uppercase">Employees</p>
          <p className="text-2xl font-bold text-teal-700">{rows.length}</p>
        </div>
        <div className="bg-white rounded-lg shadow p-4 border-l-4 border-amber-500">
          <p className="text-xs text-gray-500 uppercase">Entitlement not entered</p>
          <p className="text-2xl font-bold text-amber-600">{notSet}</p>
        </div>
        <div className="bg-white rounded-lg shadow p-4 border-l-4 border-blue-500">
          <p className="text-xs text-gray-500 uppercase">Total EL entitled ({year})</p>
          <p className="text-2xl font-bold text-blue-700">{rows.reduce((s, r) => s + (Number(r.el_entitlement) || 0), 0)}</p>
        </div>
        <div className="bg-white rounded-lg shadow p-4 border-l-4 border-purple-500">
          <p className="text-xs text-gray-500 uppercase">EL used ({year})</p>
          <p className="text-2xl font-bold text-purple-700">{rows.reduce((s, r) => s + (Number(r.el_used) || 0), 0)}</p>
        </div>
      </div>

      <div className="bg-white rounded-lg shadow-md p-4 mb-4">
        <div className="flex flex-wrap gap-3 items-end">
          <div>
            <label className="block text-xs font-medium text-gray-600 mb-1">Year</label>
            <select value={year} onChange={(e) => setYear(Number(e.target.value))} className="px-3 py-2 border border-gray-300 rounded-md text-sm">
              {[thisYear + 1, thisYear, thisYear - 1].map(y => <option key={y} value={y}>{y}</option>)}
            </select>
          </div>
          <div className="flex-1 min-w-[200px]">
            <label className="block text-xs font-medium text-gray-600 mb-1">Search</label>
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Employee ID or name"
              className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-600 mb-1">Department</label>
            <select value={department} onChange={(e) => setDepartment(e.target.value)} className="px-3 py-2 border border-gray-300 rounded-md text-sm">
              <option value="">All Departments</option>
              {departments.map(d => <option key={d} value={d}>{d}</option>)}
            </select>
          </div>
          <label className="flex items-center text-sm text-gray-700 pb-2">
            <input type="checkbox" checked={onlyMissing} onChange={(e) => setOnlyMissing(e.target.checked)} className="mr-2" />
            Only not entered
          </label>
          <div className="flex items-end gap-2">
            <div>
              <label className="block text-xs font-medium text-gray-600 mb-1">Set for filtered list</label>
              <input type="number" min="0" step="0.5" value={bulkValue} onChange={(e) => setBulkValue(e.target.value)} placeholder="Days"
                className="w-24 px-3 py-2 border border-gray-300 rounded-md text-sm" />
            </div>
            <button onClick={applyBulk} className="px-3 py-2 bg-gray-700 text-white rounded-md text-sm hover:bg-gray-800">Apply</button>
          </div>
          <button onClick={save} disabled={saving || changed.length === 0}
            className="px-4 py-2 bg-teal-600 text-white rounded-md text-sm hover:bg-teal-700 disabled:opacity-50">
            <i className="fas fa-save mr-2"></i>{saving ? 'Saving...' : `Save (${changed.length})`}
          </button>
        </div>
        <p className="text-xs text-gray-500 mt-2">
          <i className="fas fa-info-circle mr-1"></i>
          Enter each employee's yearly Earned Leave entitlement. Available EL = Entitlement + Carry forward − Used. No default value is assigned.
        </p>
      </div>

      <div className="bg-white rounded-lg shadow-md overflow-x-auto">
        <table className="min-w-full divide-y divide-gray-200 text-sm">
          <thead className="bg-gray-50">
            <tr>
              {['Emp ID', 'Name', 'Department', 'Category', 'EL Entitlement (days)', 'Carry Fwd', 'Total', 'Used', 'Available'].map(h => (
                <th key={h} className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200">
            {loading ? (
              <tr><td colSpan="9" className="px-4 py-8 text-center text-gray-500"><i className="fas fa-spinner fa-spin mr-2"></i>Loading...</td></tr>
            ) : filtered.length === 0 ? (
              <tr><td colSpan="9" className="px-4 py-8 text-center text-gray-500">No employees found</td></tr>
            ) : filtered.map(r => {
              const isEdited = edits[r.employee_id] !== undefined && String(edits[r.employee_id]) !== String(r.el_entitlement ?? '');
              return (
                <tr key={r.employee_id} className={isEdited ? 'bg-yellow-50' : 'hover:bg-gray-50'}>
                  <td className="px-4 py-2 font-medium">{r.employee_id}</td>
                  <td className="px-4 py-2">{r.full_name}</td>
                  <td className="px-4 py-2 text-gray-600">{r.department}</td>
                  <td className="px-4 py-2 text-gray-600">{r.employee_category}</td>
                  <td className="px-4 py-2">
                    <input type="number" min="0" max="365" step="0.5" value={valueOf(r)}
                      onChange={(e) => setEdits({ ...edits, [r.employee_id]: e.target.value })}
                      placeholder="Not set"
                      className={`w-28 px-2 py-1 border rounded text-right ${r.entitlement_set || isEdited ? 'border-gray-300' : 'border-amber-400 bg-amber-50'}`} />
                  </td>
                  <td className="px-4 py-2 text-gray-600">{fmt(r.carry_forward_days)}</td>
                  <td className="px-4 py-2 text-gray-600">{fmt(r.el_total)}</td>
                  <td className="px-4 py-2 text-gray-600">{fmt(r.el_used)}</td>
                  <td className="px-4 py-2 font-semibold text-teal-700">{fmt(r.el_available)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export default ELEntitlement;
