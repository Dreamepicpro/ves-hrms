import React, { useEffect, useMemo, useState } from 'react';
import apiClient from '../utils/apiClient';

// Deductions (client review 24-11-2026): PF, ESI, tax, food, room rent and
// other deductions — employee-wise monthly summary + deduction type master.
const DeductionsManager = () => {
  const [data, setData] = useState({ deduction_types: [], rows: [], totals: {} });
  const [allTypes, setAllTypes] = useState([]);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [department, setDepartment] = useState('');
  const [showTypes, setShowTypes] = useState(false);
  const [newType, setNewType] = useState({ name: '', default_amount: '' });
  const [editing, setEditing] = useState(null);

  const load = async () => {
    setLoading(true);
    try {
      const [sum, types] = await Promise.all([
        apiClient.get('/api/hr/deductions/summary'),
        apiClient.get('/api/hr/deduction-types?all=1'),
      ]);
      setData(sum.data);
      setAllTypes(types.data.deduction_types || []);
    } catch (e) {
      alert(e.response?.data?.error || 'Failed to load deductions');
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, []);

  const types = data.deduction_types || [];
  const departments = useMemo(() => [...new Set((data.rows || []).map(r => r.department).filter(Boolean))].sort(), [data.rows]);
  const rows = (data.rows || []).filter(r => {
    if (department && r.department !== department) return false;
    const s = search.trim().toLowerCase();
    return !s || String(r.employee_id).toLowerCase().includes(s) || (r.full_name || '').toLowerCase().includes(s);
  });
  const totals = {};
  types.forEach(t => { totals[t.code] = rows.reduce((s, r) => s + (r.deductions[t.code] || 0), 0); });
  const gross = rows.reduce((s, r) => s + r.gross_salary, 0);
  const totalDed = rows.reduce((s, r) => s + r.total_deductions, 0);
  const money = (n) => (Number(n) || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 });

  const exportCsv = () => {
    const header = ['Emp ID', 'Name', 'Department', 'Category', 'Gross', ...types.map(t => t.name), 'Total Deductions', 'Net Salary'];
    const lines = rows.map(r => [r.employee_id, `"${r.full_name}"`, `"${r.department || ''}"`, r.category || '', r.gross_salary,
      ...types.map(t => r.deductions[t.code] || 0), r.total_deductions, r.net_salary].join(','));
    const blob = new Blob([[header.join(','), ...lines].join('\n')], { type: 'text/csv' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `Employee_Deductions_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
  };

  const addType = async () => {
    if (!newType.name.trim()) return;
    try {
      await apiClient.post('/api/hr/deduction-types', newType);
      setNewType({ name: '', default_amount: '' });
      load();
    } catch (e) {
      alert(e.response?.data?.error || 'Failed to add');
    }
  };
  const updateType = async (t, patch) => {
    try {
      await apiClient.put(`/api/hr/deduction-types/${t.id}`, patch);
      setEditing(null);
      load();
    } catch (e) {
      alert(e.response?.data?.error || 'Failed to update');
    }
  };

  return (
    <div>
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-4">
        <div className="bg-white rounded-lg shadow p-4 border-l-4 border-blue-500">
          <p className="text-xs text-gray-500 uppercase">Employees</p>
          <p className="text-2xl font-bold text-blue-700">{rows.length}</p>
        </div>
        <div className="bg-white rounded-lg shadow p-4 border-l-4 border-green-500">
          <p className="text-xs text-gray-500 uppercase">Total Gross / month</p>
          <p className="text-2xl font-bold text-green-700">&#8377;{money(gross)}</p>
        </div>
        <div className="bg-white rounded-lg shadow p-4 border-l-4 border-red-500">
          <p className="text-xs text-gray-500 uppercase">Total Deductions / month</p>
          <p className="text-2xl font-bold text-red-600">&#8377;{money(totalDed)}</p>
        </div>
        <div className="bg-white rounded-lg shadow p-4 border-l-4 border-purple-500">
          <p className="text-xs text-gray-500 uppercase">Net Payable / month</p>
          <p className="text-2xl font-bold text-purple-700">&#8377;{money(gross - totalDed)}</p>
        </div>
      </div>

      <div className="bg-white rounded-lg shadow-md p-4 mb-4">
        <div className="flex flex-wrap gap-3 items-end">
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
          <button onClick={() => setShowTypes(!showTypes)} className="px-4 py-2 bg-gray-700 text-white rounded-md text-sm hover:bg-gray-800">
            <i className="fas fa-list mr-2"></i>Deduction Types
          </button>
          <button onClick={exportCsv} disabled={rows.length === 0} className="px-4 py-2 bg-green-600 text-white rounded-md text-sm hover:bg-green-700 disabled:opacity-50">
            <i className="fas fa-download mr-2"></i>Export CSV
          </button>
        </div>
        <p className="text-xs text-gray-500 mt-2">
          <i className="fas fa-info-circle mr-1"></i>
          PF and ESI are calculated automatically from Gross. Tax, food, room rent and other amounts are set per employee in
          Employee Master → Edit → Salary &amp; CTC → Deductions.
        </p>
      </div>

      {showTypes && (
        <div className="bg-white rounded-lg shadow-md p-4 mb-4">
          <h3 className="font-semibold text-gray-800 mb-3">Deduction Types</h3>
          <table className="min-w-full text-sm mb-3">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-3 py-2 text-left">Code</th><th className="px-3 py-2 text-left">Name</th>
                <th className="px-3 py-2 text-left">Calculation</th><th className="px-3 py-2 text-right">Default Amount</th>
                <th className="px-3 py-2 text-center">Active</th><th className="px-3 py-2"></th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {allTypes.map(t => (
                <tr key={t.id}>
                  <td className="px-3 py-2 font-mono text-xs">{t.code}</td>
                  <td className="px-3 py-2">
                    {editing?.id === t.id ? (
                      <input value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} className="px-2 py-1 border rounded" />
                    ) : t.name}
                  </td>
                  <td className="px-3 py-2 text-gray-500">{t.calc_type === 'auto' ? 'Automatic' : 'Fixed amount'}</td>
                  <td className="px-3 py-2 text-right">
                    {editing?.id === t.id && t.calc_type !== 'auto' ? (
                      <input type="number" value={editing.default_amount} onChange={(e) => setEditing({ ...editing, default_amount: e.target.value })} className="w-24 px-2 py-1 border rounded text-right" />
                    ) : (t.calc_type === 'auto' ? '-' : money(t.default_amount))}
                  </td>
                  <td className="px-3 py-2 text-center">
                    <input type="checkbox" checked={!!t.is_active} disabled={t.calc_type === 'auto'} onChange={(e) => updateType(t, { is_active: e.target.checked })} />
                  </td>
                  <td className="px-3 py-2 text-right">
                    {editing?.id === t.id ? (
                      <>
                        <button onClick={() => updateType(t, { name: editing.name, default_amount: editing.default_amount })} className="text-green-600 mr-3">Save</button>
                        <button onClick={() => setEditing(null)} className="text-gray-500">Cancel</button>
                      </>
                    ) : (
                      <button onClick={() => setEditing({ id: t.id, name: t.name, default_amount: t.default_amount })} className="text-blue-600">Edit</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="flex gap-2">
            <input value={newType.name} onChange={(e) => setNewType({ ...newType, name: e.target.value })} placeholder="New deduction name (e.g. LWF, Loan EMI)"
              className="flex-1 px-3 py-2 border border-gray-300 rounded-md text-sm" />
            <input type="number" value={newType.default_amount} onChange={(e) => setNewType({ ...newType, default_amount: e.target.value })} placeholder="Default amount"
              className="w-40 px-3 py-2 border border-gray-300 rounded-md text-sm" />
            <button onClick={addType} disabled={!newType.name.trim()} className="px-4 py-2 bg-blue-600 text-white rounded-md text-sm hover:bg-blue-700 disabled:opacity-50">
              <i className="fas fa-plus mr-1"></i>Add
            </button>
          </div>
        </div>
      )}

      <div className="bg-white rounded-lg shadow-md overflow-x-auto">
        <table className="min-w-full divide-y divide-gray-200 text-sm">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-3 py-3 text-left text-xs font-medium text-gray-500 uppercase">Emp ID</th>
              <th className="px-3 py-3 text-left text-xs font-medium text-gray-500 uppercase">Name</th>
              <th className="px-3 py-3 text-left text-xs font-medium text-gray-500 uppercase">Department</th>
              <th className="px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">Gross</th>
              {types.map(t => <th key={t.code} className="px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase whitespace-nowrap">{t.name}</th>)}
              <th className="px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">Total Ded.</th>
              <th className="px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">Net</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200">
            {loading ? (
              <tr><td colSpan={types.length + 6} className="px-4 py-8 text-center text-gray-500"><i className="fas fa-spinner fa-spin mr-2"></i>Loading...</td></tr>
            ) : rows.map(r => (
              <tr key={r.employee_id} className="hover:bg-gray-50">
                <td className="px-3 py-2 font-medium">{r.employee_id}</td>
                <td className="px-3 py-2 whitespace-nowrap">{r.full_name}</td>
                <td className="px-3 py-2 text-gray-600">{r.department}</td>
                <td className="px-3 py-2 text-right">{money(r.gross_salary)}</td>
                {types.map(t => <td key={t.code} className={`px-3 py-2 text-right ${r.deductions[t.code] ? '' : 'text-gray-300'}`}>{money(r.deductions[t.code])}</td>)}
                <td className="px-3 py-2 text-right font-semibold text-red-600">{money(r.total_deductions)}</td>
                <td className="px-3 py-2 text-right font-semibold text-green-700">{money(r.net_salary)}</td>
              </tr>
            ))}
          </tbody>
          {!loading && rows.length > 0 && (
            <tfoot className="bg-gray-100 font-semibold">
              <tr>
                <td className="px-3 py-2" colSpan="3">TOTAL</td>
                <td className="px-3 py-2 text-right">{money(gross)}</td>
                {types.map(t => <td key={t.code} className="px-3 py-2 text-right">{money(totals[t.code])}</td>)}
                <td className="px-3 py-2 text-right text-red-600">{money(totalDed)}</td>
                <td className="px-3 py-2 text-right text-green-700">{money(gross - totalDed)}</td>
              </tr>
            </tfoot>
          )}
        </table>
      </div>
    </div>
  );
};

export default DeductionsManager;
