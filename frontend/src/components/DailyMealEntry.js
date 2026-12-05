import React, { useEffect, useState } from 'react';
import apiClient from '../utils/apiClient';

// Daily meal entry report (client review 24-11-2026): record meals manually
// (missed scans, guests, OT snacks) and review the employee-wise meal details
// for a day — scanner and manual entries together.
const todayISO = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};
const emptyForm = { employee_id: '', meal_type: 'Lunch', quantity: 1, is_ot_meal: false, remarks: '' };

const DailyMealEntry = () => {
  const [date, setDate] = useState(todayISO());
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const [saving, setSaving] = useState(false);
  const [view, setView] = useState('employees');
  const [department, setDepartment] = useState('');
  const [search, setSearch] = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const res = await apiClient.get(`/api/hr/meal-entries/daily?date=${date}`);
      setReport(res.data);
    } catch (e) {
      alert(e.response?.data?.error || 'Failed to load meal report');
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [date]);

  const rates = report?.rates || {};
  const amountPreview = (rates[form.meal_type] || 0) * (Number(form.quantity) || 0);

  const save = async (e) => {
    e.preventDefault();
    if (!form.employee_id.trim()) { alert('Enter Employee ID'); return; }
    setSaving(true);
    try {
      const res = await apiClient.post('/api/hr/meal-entries', { ...form, date });
      setForm({ ...emptyForm, meal_type: form.meal_type });
      await load();
      alert(res.data.message || 'Meal entry saved');
    } catch (err) {
      alert(err.response?.data?.error || 'Failed to save meal entry');
    } finally {
      setSaving(false);
    }
  };

  const remove = async (id) => {
    if (!window.confirm('Delete this manual meal entry?')) return;
    try {
      await apiClient.delete(`/api/hr/meal-entries/${id}`);
      load();
    } catch (err) {
      alert(err.response?.data?.error || 'Failed to delete');
    }
  };

  const s = report?.summary || {};
  const match = (r) => {
    if (department && (r.department || '') !== department) return false;
    const q = search.trim().toLowerCase();
    return !q || String(r.employee_id).toLowerCase().includes(q) || (r.full_name || '').toLowerCase().includes(q);
  };
  const employees = (report?.employees || []).filter(match);
  const entries = (report?.entries || []).filter(match);
  const departments = [...new Set((report?.employees || []).map(r => r.department).filter(Boolean))].sort();

  const exportCsv = () => {
    let lines;
    if (view === 'employees') {
      lines = [['Date', 'Emp ID', 'Name', 'Department', 'Category', 'Breakfast', 'Lunch', 'Dinner', 'Snacks', 'OT Meals', 'Total Meals', 'Amount'].join(',')]
        .concat(employees.map(r => [date, r.employee_id, `"${r.full_name || ''}"`, `"${r.department || ''}"`, r.category || '',
          r.breakfast, r.lunch, r.dinner, r.snacks, r.ot_meals, r.total_meals, r.amount].join(',')));
    } else {
      lines = [['Date', 'Time', 'Emp ID', 'Name', 'Department', 'Meal', 'Qty', 'Amount', 'OT', 'Source', 'Status', 'Remarks'].join(',')]
        .concat(entries.map(r => [date, r.time, r.employee_id, `"${r.full_name || ''}"`, `"${r.department || ''}"`, r.meal_type,
          r.quantity, r.amount, r.is_ot_meal ? 'Yes' : 'No', r.entry_source, r.status, `"${r.remarks || r.rejection_reason || ''}"`].join(',')));
    }
    const blob = new Blob([lines.join('\n')], { type: 'text/csv' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `Daily_Meal_Report_${date}.csv`;
    a.click();
  };

  const card = (label, value, color) => (
    <div className={`bg-white rounded-lg shadow p-3 border-l-4 ${color}`}>
      <p className="text-xs text-gray-500 uppercase">{label}</p>
      <p className="text-xl font-bold text-gray-800">{value}</p>
    </div>
  );

  return (
    <div className="bg-white rounded-lg shadow-md mb-8">
      <div className="px-6 py-4 border-b border-gray-200 flex flex-wrap justify-between items-center gap-3">
        <div>
          <h3 className="text-lg font-semibold text-gray-900"><i className="fas fa-clipboard-list text-orange-500 mr-2"></i>Daily Meal Entry Report</h3>
          <p className="text-xs text-gray-500">Record employee meals and review the day's meal details (canteen scanner + manual entries)</p>
        </div>
        <div className="flex items-center gap-2">
          <input type="date" value={date} max={todayISO()} onChange={(e) => setDate(e.target.value)}
            className="px-3 py-2 border border-gray-300 rounded-md text-sm" />
          <button onClick={load} className="px-3 py-2 bg-blue-600 text-white rounded-md text-sm hover:bg-blue-700"><i className="fas fa-sync-alt"></i></button>
          <button onClick={exportCsv} disabled={!report} className="px-3 py-2 text-white rounded-md text-sm disabled:opacity-50" style={{ backgroundColor: '#4169E1' }}>
            <i className="fas fa-download mr-1"></i>Export CSV
          </button>
        </div>
      </div>

      {/* Entry form */}
      <form onSubmit={save} className="px-6 py-4 bg-orange-50 border-b border-orange-100 grid grid-cols-2 md:grid-cols-7 gap-3 items-end">
        <div className="col-span-2 md:col-span-1">
          <label className="block text-xs font-medium text-gray-600 mb-1">Employee ID *</label>
          <input value={form.employee_id} onChange={(e) => setForm({ ...form, employee_id: e.target.value })} placeholder="e.g. 1010"
            className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm" />
        </div>
        <div>
          <label className="block text-xs font-medium text-gray-600 mb-1">Meal *</label>
          <select value={form.meal_type} onChange={(e) => setForm({ ...form, meal_type: e.target.value })} className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm">
            {(report?.meal_types || ['Breakfast', 'Lunch', 'Dinner', 'Snacks']).map(m => <option key={m} value={m}>{m}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-gray-600 mb-1">Qty</label>
          <input type="number" min="1" max="20" value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })}
            className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm" />
        </div>
        <div>
          <label className="block text-xs font-medium text-gray-600 mb-1">Amount</label>
          <div className="px-3 py-2 bg-white border border-gray-200 rounded-md text-sm text-gray-700">Rs. {amountPreview}</div>
        </div>
        <label className="flex items-center text-sm text-gray-700 pb-2">
          <input type="checkbox" checked={form.is_ot_meal} onChange={(e) => setForm({ ...form, is_ot_meal: e.target.checked })} className="mr-2" />OT meal
        </label>
        <div className="col-span-2 md:col-span-1">
          <label className="block text-xs font-medium text-gray-600 mb-1">Remarks</label>
          <input value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} placeholder="Missed scan, guest..."
            className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm" />
        </div>
        <button type="submit" disabled={saving} className="px-4 py-2 bg-orange-500 text-white rounded-md text-sm hover:bg-orange-600 disabled:opacity-50">
          <i className="fas fa-plus mr-1"></i>{saving ? 'Saving...' : 'Add Entry'}
        </button>
      </form>

      {/* Summary */}
      <div className="px-6 py-4 grid grid-cols-2 md:grid-cols-4 lg:grid-cols-8 gap-3">
        {card('Employees', s.employees || 0, 'border-blue-500')}
        {card('Breakfast', s.breakfast || 0, 'border-orange-400')}
        {card('Lunch', s.lunch || 0, 'border-yellow-400')}
        {card('Dinner', s.dinner || 0, 'border-indigo-400')}
        {card('Snacks', s.snacks || 0, 'border-pink-400')}
        {card('OT Meals', s.ot_meals || 0, 'border-purple-500')}
        {card('Total Meals', s.total_meals || 0, 'border-green-500')}
        {card('Amount', `Rs. ${s.total_amount || 0}`, 'border-amber-500')}
      </div>

      <div className="px-6 pb-2 flex flex-wrap gap-3 items-center">
        <div className="flex border rounded-md overflow-hidden text-sm">
          <button onClick={() => setView('employees')} className={`px-3 py-1.5 ${view === 'employees' ? 'bg-orange-500 text-white' : 'bg-white text-gray-600'}`}>Employee-wise</button>
          <button onClick={() => setView('entries')} className={`px-3 py-1.5 ${view === 'entries' ? 'bg-orange-500 text-white' : 'bg-white text-gray-600'}`}>All Entries</button>
        </div>
        <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search ID / name"
          className="px-3 py-1.5 border border-gray-300 rounded-md text-sm" />
        <select value={department} onChange={(e) => setDepartment(e.target.value)} className="px-3 py-1.5 border border-gray-300 rounded-md text-sm">
          <option value="">All Departments</option>
          {departments.map(d => <option key={d} value={d}>{d}</option>)}
        </select>
        <span className="text-xs text-gray-500">Manual entries: {s.manual_entries || 0} · Scanner: {s.scanner_entries || 0} · Rejected: {s.rejected || 0}</span>
      </div>

      <div className="overflow-x-auto max-h-[480px] overflow-y-auto">
        {view === 'employees' ? (
          <table className="min-w-full divide-y divide-gray-200 text-sm">
            <thead className="bg-gray-50 sticky top-0">
              <tr>
                {['Emp ID', 'Name', 'Department', 'Category', 'Breakfast', 'Lunch', 'Dinner', 'Snacks', 'OT Meals', 'Total', 'Amount'].map(h => (
                  <th key={h} className="px-4 py-2 text-left text-xs font-medium text-gray-500 uppercase">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200">
              {loading ? (
                <tr><td colSpan="11" className="px-4 py-6 text-center text-gray-500"><i className="fas fa-spinner fa-spin mr-2"></i>Loading...</td></tr>
              ) : employees.length === 0 ? (
                <tr><td colSpan="11" className="px-4 py-6 text-center text-gray-500">No meals recorded for {date}</td></tr>
              ) : employees.map(r => (
                <tr key={r.employee_id} className="hover:bg-gray-50">
                  <td className="px-4 py-2 font-medium">{r.employee_id}</td>
                  <td className="px-4 py-2">{r.full_name}</td>
                  <td className="px-4 py-2 text-gray-600">{r.department}</td>
                  <td className="px-4 py-2 text-gray-600">{r.category}</td>
                  <td className="px-4 py-2">{r.breakfast || '-'}</td>
                  <td className="px-4 py-2">{r.lunch || '-'}</td>
                  <td className="px-4 py-2">{r.dinner || '-'}</td>
                  <td className="px-4 py-2">{r.snacks || '-'}</td>
                  <td className="px-4 py-2">{r.ot_meals || '-'}</td>
                  <td className="px-4 py-2 font-semibold">{r.total_meals}</td>
                  <td className="px-4 py-2">Rs. {r.amount}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <table className="min-w-full divide-y divide-gray-200 text-sm">
            <thead className="bg-gray-50 sticky top-0">
              <tr>
                {['Time', 'Emp ID', 'Name', 'Meal', 'Qty', 'Amount', 'Source', 'Status', 'Remarks', ''].map(h => (
                  <th key={h} className="px-4 py-2 text-left text-xs font-medium text-gray-500 uppercase">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200">
              {entries.length === 0 ? (
                <tr><td colSpan="10" className="px-4 py-6 text-center text-gray-500">No entries for {date}</td></tr>
              ) : entries.map(r => (
                <tr key={r.id} className="hover:bg-gray-50">
                  <td className="px-4 py-2">{r.time}</td>
                  <td className="px-4 py-2 font-medium">{r.employee_id}</td>
                  <td className="px-4 py-2">{r.full_name}</td>
                  <td className="px-4 py-2">{r.meal_type}{r.is_ot_meal ? <span className="ml-1 px-1.5 text-xs rounded bg-purple-100 text-purple-700">OT</span> : null}</td>
                  <td className="px-4 py-2">{r.quantity}</td>
                  <td className="px-4 py-2">Rs. {r.amount}</td>
                  <td className="px-4 py-2">
                    <span className={`px-2 py-0.5 text-xs rounded-full ${r.entry_source === 'Manual' ? 'bg-orange-100 text-orange-700' : 'bg-gray-100 text-gray-600'}`}>{r.entry_source}</span>
                  </td>
                  <td className="px-4 py-2">
                    <span className={`px-2 py-0.5 text-xs rounded-full ${r.status === 'Approved' ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'}`}>{r.status}</span>
                  </td>
                  <td className="px-4 py-2 text-gray-500">{r.remarks || r.rejection_reason || '-'}</td>
                  <td className="px-4 py-2 text-right">
                    {r.entry_source === 'Manual' && (
                      <button onClick={() => remove(r.id)} className="text-red-500 hover:text-red-700" title="Delete"><i className="fas fa-trash"></i></button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
};

export default DailyMealEntry;
