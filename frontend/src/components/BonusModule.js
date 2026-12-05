import React, { useState, useEffect, useCallback } from 'react';
import apiClient from '../utils/apiClient';

// FY selector — generate a window of 5 years around the current FY.
const currentFY = () => {
  const now = new Date();
  return now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1;
};

const fyLabel = (fy) => `FY ${fy}-${String((fy + 1) % 100).padStart(2, '0')}`;

const BonusModule = () => {
  const [fy, setFy] = useState(currentFY());
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [filterCategory, setFilterCategory] = useState('');
  const [dirtyKeys, setDirtyKeys] = useState(new Set());

  const loadData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await apiClient.get(`/api/hr/bonus?fy=${fy}`);
      setRows(res.data.rows || []);
      setDirtyKeys(new Set());
    } catch (e) {
      setError(e.response?.data?.error || e.message || 'Failed to load bonus data');
    } finally {
      setLoading(false);
    }
  }, [fy]);

  useEffect(() => { loadData(); }, [loadData]);

  // Recompute amounts locally as HR edits ex_gratia_pct / eligibility_pct.
  // The server is still source of truth; this is only for the in-grid preview.
  const recompute = (row) => {
    const bp = Number(row.bonus_pct || 0);
    const xp = Number(row.ex_gratia_pct || 0);
    const elig = Number(row.eligibility_pct || 0);
    const eg = Number(row.earned_gross || 0);
    const bonus_amount = Math.round(eg * bp);
    const ex_gratia_amt = Math.round(eg * xp);
    const total_amount = bonus_amount + ex_gratia_amt;
    const net_amount = Math.round(total_amount * elig);
    return { ...row, bonus_amount, ex_gratia_amt, total_amount, net_amount };
  };

  const updateRow = (employee_id, field, value) => {
    setRows((prev) => prev.map((r) => {
      if (r.employee_id !== employee_id) return r;
      const updated = { ...r, [field]: value };
      return recompute(updated);
    }));
    setDirtyKeys((prev) => new Set(prev).add(employee_id));
  };

  // Parse user-typed percentages: input is shown as "8.33" but stored as 0.0833.
  // We use the same convention HR sees in the Excel: typed value / 100.
  const pctInput = (val) => {
    const n = Number(val);
    if (Number.isNaN(n)) return 0;
    return n / 100;
  };
  const pctDisplay = (ratio) => {
    if (ratio == null) return '';
    return (Number(ratio) * 100).toFixed(2);
  };

  const handleSaveAll = async () => {
    const toSave = rows.filter((r) => dirtyKeys.has(r.employee_id));
    if (toSave.length === 0) {
      alert('No changes to save.');
      return;
    }
    setSaving(true);
    setError('');
    try {
      const payload = {
        fy_start_year: fy,
        rows: toSave.map((r) => ({
          employee_id: r.employee_id,
          ex_gratia_pct: Number(r.ex_gratia_pct || 0),
          eligibility_pct: Number(r.eligibility_pct || 1),
          status: r.status === 'New' ? 'Draft' : r.status,
          notes: r.notes || null,
        })),
      };
      const res = await apiClient.post('/api/hr/bonus', payload);
      alert(`Saved ${res.data.saved} rows. Skipped (locked): ${res.data.skipped_locked || 0}. Errors: ${res.data.errors?.length || 0}.`);
      await loadData();
    } catch (e) {
      setError(e.response?.data?.error || e.message || 'Save failed');
    } finally {
      setSaving(false);
    }
  };

  const handleFinalize = async (rowId) => {
    if (!rowId) { alert('Save the row first before finalising.'); return; }
    if (!window.confirm('Finalize this bonus row? Once Paid, it can only be re-opened by Admin.')) return;
    try {
      await apiClient.post(`/api/hr/bonus/${rowId}/finalize`);
      await loadData();
    } catch (e) {
      alert('Finalize failed: ' + (e.response?.data?.error || e.message));
    }
  };

  const filteredRows = rows.filter((r) => {
    const matchesSearch = !search ||
      r.name?.toLowerCase().includes(search.toLowerCase()) ||
      r.employee_id?.toLowerCase().includes(search.toLowerCase());
    const matchesCategory = !filterCategory || r.category === filterCategory;
    return matchesSearch && matchesCategory;
  });

  const categories = Array.from(new Set(rows.map((r) => r.category).filter(Boolean))).sort();

  const fyOptions = [];
  for (let y = currentFY() + 1; y >= currentFY() - 4; y--) fyOptions.push(y);

  // Aggregate totals for the FY (across filtered set)
  const totals = filteredRows.reduce((acc, r) => {
    acc.earned += Number(r.earned_gross || 0);
    acc.bonus += Number(r.bonus_amount || 0);
    acc.exgratia += Number(r.ex_gratia_amt || 0);
    acc.net += Number(r.net_amount || 0);
    return acc;
  }, { earned: 0, bonus: 0, exgratia: 0, net: 0 });

  return (
    <div>
      <div className="bg-gradient-to-r from-amber-500 to-orange-600 rounded-lg p-6 mb-6 text-white">
        <h2 className="text-2xl font-bold mb-2">Bonus Module</h2>
        <p className="text-amber-50">Statutory bonus (8.33%) + Ex Gratia + Eligibility — FY April to March</p>
      </div>

      {/* Filters / FY selector */}
      <div className="bg-white rounded-lg shadow p-4 mb-4">
        <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
          <select
            value={fy}
            onChange={(e) => setFy(Number(e.target.value))}
            className="px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-amber-500"
          >
            {fyOptions.map((y) => (
              <option key={y} value={y}>{fyLabel(y)}</option>
            ))}
          </select>
          <input
            type="text"
            placeholder="Search by name or ID..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-amber-500"
          />
          <select
            value={filterCategory}
            onChange={(e) => setFilterCategory(e.target.value)}
            className="px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-amber-500"
          >
            <option value="">All Categories</option>
            {categories.map((c) => (<option key={c} value={c}>{c}</option>))}
          </select>
          <button
            onClick={loadData}
            disabled={loading}
            className="px-4 py-2 bg-gray-200 text-gray-700 rounded-lg hover:bg-gray-300 disabled:opacity-50"
          >
            {loading ? 'Loading...' : 'Reload'}
          </button>
          <button
            onClick={handleSaveAll}
            disabled={saving || dirtyKeys.size === 0}
            className="px-4 py-2 bg-amber-600 text-white rounded-lg hover:bg-amber-700 disabled:opacity-50"
          >
            {saving ? 'Saving...' : `Save All (${dirtyKeys.size})`}
          </button>
        </div>
      </div>

      {/* Totals strip */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-4">
        <div className="bg-white rounded-lg shadow p-3">
          <p className="text-xs text-gray-500">Employees</p>
          <p className="text-xl font-bold text-gray-800">{filteredRows.length}</p>
        </div>
        <div className="bg-white rounded-lg shadow p-3">
          <p className="text-xs text-gray-500">Earned Gross (sum)</p>
          <p className="text-xl font-bold text-gray-800">₹{totals.earned.toLocaleString('en-IN')}</p>
        </div>
        <div className="bg-white rounded-lg shadow p-3">
          <p className="text-xs text-gray-500">Bonus (sum)</p>
          <p className="text-xl font-bold text-amber-600">₹{totals.bonus.toLocaleString('en-IN')}</p>
        </div>
        <div className="bg-white rounded-lg shadow p-3">
          <p className="text-xs text-gray-500">Ex Gratia (sum)</p>
          <p className="text-xl font-bold text-orange-600">₹{totals.exgratia.toLocaleString('en-IN')}</p>
        </div>
        <div className="bg-white rounded-lg shadow p-3">
          <p className="text-xs text-gray-500">Net Payable (sum)</p>
          <p className="text-xl font-bold text-green-600">₹{totals.net.toLocaleString('en-IN')}</p>
        </div>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-2 rounded-lg mb-3">
          {error}
        </div>
      )}

      {/* Bonus Grid */}
      <div className="bg-white rounded-lg shadow overflow-x-auto">
        <table className="min-w-full text-sm divide-y divide-gray-200">
          <thead className="bg-gray-50 sticky top-0">
            <tr>
              <th className="px-2 py-2 text-left font-medium text-gray-500">SNo</th>
              <th className="px-2 py-2 text-left font-medium text-gray-500">EmpNo</th>
              <th className="px-2 py-2 text-left font-medium text-gray-500">Name</th>
              <th className="px-2 py-2 text-left font-medium text-gray-500">Category</th>
              <th className="px-2 py-2 text-left font-medium text-gray-500">Department</th>
              <th className="px-2 py-2 text-right font-medium text-gray-500">Earned Gross</th>
              <th className="px-2 py-2 text-right font-medium text-gray-500" title="Fixed at 8.33% per statute">Bonus % (fixed)</th>
              <th className="px-2 py-2 text-right font-medium text-gray-500">Ex Gratia % (edit)</th>
              <th className="px-2 py-2 text-right font-medium text-gray-500">Total %</th>
              <th className="px-2 py-2 text-right font-medium text-gray-500">Bonus Amt</th>
              <th className="px-2 py-2 text-right font-medium text-gray-500">Ex Gratia Amt</th>
              <th className="px-2 py-2 text-right font-medium text-gray-500">Total</th>
              <th className="px-2 py-2 text-right font-medium text-gray-500">Eligibility % (edit)</th>
              <th className="px-2 py-2 text-right font-medium text-gray-500">Net Final</th>
              <th className="px-2 py-2 text-left font-medium text-gray-500">Status</th>
              <th className="px-2 py-2"></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200">
            {filteredRows.map((r) => {
              const isPaid = r.status === 'Paid';
              const isDirty = dirtyKeys.has(r.employee_id);
              return (
                <tr key={r.employee_id} className={isPaid ? 'bg-gray-50' : (isDirty ? 'bg-yellow-50' : '')}>
                  <td className="px-2 py-1.5">{r.sno}</td>
                  <td className="px-2 py-1.5 font-medium">{r.employee_id}</td>
                  <td className="px-2 py-1.5">{r.name}</td>
                  <td className="px-2 py-1.5"><span className="text-xs">{r.category}</span></td>
                  <td className="px-2 py-1.5 text-xs text-gray-500">{r.department}</td>
                  <td className="px-2 py-1.5 text-right">₹{Number(r.earned_gross).toLocaleString('en-IN')}</td>
                  <td className="px-2 py-1.5 text-right text-gray-500">{pctDisplay(r.bonus_pct)}%</td>
                  <td className="px-2 py-1.5 text-right">
                    <input
                      type="number" step="0.01" min="0" max="100"
                      value={pctDisplay(r.ex_gratia_pct)}
                      onChange={(e) => updateRow(r.employee_id, 'ex_gratia_pct', pctInput(e.target.value))}
                      disabled={isPaid}
                      className="w-20 px-1 py-0.5 text-right border border-gray-300 rounded disabled:bg-gray-100"
                    />
                  </td>
                  <td className="px-2 py-1.5 text-right text-gray-500">
                    {(Number(r.bonus_pct) * 100 + Number(r.ex_gratia_pct || 0) * 100).toFixed(2)}%
                  </td>
                  <td className="px-2 py-1.5 text-right">₹{Number(r.bonus_amount).toLocaleString('en-IN')}</td>
                  <td className="px-2 py-1.5 text-right">₹{Number(r.ex_gratia_amt).toLocaleString('en-IN')}</td>
                  <td className="px-2 py-1.5 text-right font-medium">₹{Number(r.total_amount).toLocaleString('en-IN')}</td>
                  <td className="px-2 py-1.5 text-right">
                    <input
                      type="number" step="0.01" min="0" max="100"
                      value={pctDisplay(r.eligibility_pct)}
                      onChange={(e) => updateRow(r.employee_id, 'eligibility_pct', pctInput(e.target.value))}
                      disabled={isPaid}
                      className="w-20 px-1 py-0.5 text-right border border-gray-300 rounded disabled:bg-gray-100"
                    />
                  </td>
                  <td className="px-2 py-1.5 text-right font-semibold text-green-700">₹{Number(r.net_amount).toLocaleString('en-IN')}</td>
                  <td className="px-2 py-1.5">
                    <span className={`px-2 py-0.5 text-xs rounded-full ${
                      r.status === 'Paid' ? 'bg-green-100 text-green-700' :
                      r.status === 'Cancelled' ? 'bg-red-100 text-red-700' :
                      r.status === 'Draft' ? 'bg-blue-100 text-blue-700' :
                      'bg-gray-100 text-gray-600'
                    }`}>{r.status}</span>
                  </td>
                  <td className="px-2 py-1.5 text-right">
                    {!isPaid && r.id && (
                      <button
                        onClick={() => handleFinalize(r.id)}
                        className="text-xs text-amber-700 hover:underline"
                      >Finalize</button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-gray-500 mt-3">
        * Bonus % is fixed at 8.33% per the Payment of Bonus Act minimum.
        Earned Gross = sum of monthly nEarned for April–March of selected FY (auto-computed).
        Yellow rows have unsaved edits.
      </p>
    </div>
  );
};

export default BonusModule;
