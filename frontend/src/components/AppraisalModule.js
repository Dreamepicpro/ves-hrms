import React, { useState, useEffect, useCallback } from 'react';
import apiClient from '../utils/apiClient';

const RATING_OPTIONS = [
  { value: 5, label: 'Outstanding' },
  { value: 4, label: 'Exceeds Expectations' },
  { value: 3, label: 'Meets Expectations' },
  { value: 2, label: 'Below Expectations' },
  { value: 1, label: 'Unsatisfactory' },
];

const ratingColor = (rating) => ({
  5: 'bg-green-100 text-green-700',
  4: 'bg-emerald-100 text-emerald-700',
  3: 'bg-blue-100 text-blue-700',
  2: 'bg-amber-100 text-amber-700',
  1: 'bg-red-100 text-red-700',
}[rating] || 'bg-gray-100 text-gray-600');

const todayISO = () => new Date().toISOString().slice(0, 10);

const AppraisalModule = () => {
  const [employees, setEmployees] = useState([]);
  const [latest, setLatest] = useState([]);           // latest appraisal per employee
  const [selectedEmp, setSelectedEmp] = useState(null);
  const [historyRows, setHistoryRows] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(false);

  // Modal state for create / edit
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState({
    review_date: todayISO(),
    reviewer_name: '',
    rating: 3,
    appraisal_pct: 5,    // shown as percent e.g. 5 -> 0.05
    before_salary: '',
    after_salary: '',
    after_salary_manual: false,
    comments: '',
  });
  const [saving, setSaving] = useState(false);

  const loadEmployees = useCallback(async () => {
    setLoading(true);
    try {
      const [empRes, latestRes] = await Promise.all([
        apiClient.get('/api/hr/employees/search?status=active&per_page=500'),
        apiClient.get('/api/hr/appraisals'),
      ]);
      setEmployees(empRes.data.employees || []);
      setLatest(latestRes.data.appraisals || []);
    } catch (e) {
      console.error('Load failed', e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadEmployees(); }, [loadEmployees]);

  const loadHistory = async (emp) => {
    setSelectedEmp(emp);
    setHistoryLoading(true);
    setHistoryRows([]);
    try {
      const res = await apiClient.get(`/api/hr/appraisals?employee_id=${encodeURIComponent(emp.employee_id)}`);
      setHistoryRows(res.data.appraisals || []);
    } catch (e) {
      console.error('History load failed', e);
    } finally {
      setHistoryLoading(false);
    }
  };

  // Compute after_salary from before * (1 + appraisal_pct/100) unless manually overridden.
  const computeAfter = (before, pct) => {
    const b = Number(before || 0);
    const p = Number(pct || 0) / 100;
    return Math.round(b * (1 + p) * 100) / 100;
  };

  const openCreateForm = () => {
    setEditingId(null);
    setForm({
      review_date: todayISO(),
      reviewer_name: '',
      rating: 3,
      appraisal_pct: 5,
      before_salary: selectedEmp?.salary || '',
      after_salary: selectedEmp?.salary ? computeAfter(selectedEmp.salary, 5) : '',
      after_salary_manual: false,
      comments: '',
    });
    setShowForm(true);
  };

  const openEditForm = (appraisal) => {
    setEditingId(appraisal.id);
    setForm({
      review_date: appraisal.review_date,
      reviewer_name: appraisal.reviewer_name,
      rating: appraisal.rating,
      appraisal_pct: Number(appraisal.appraisal_pct) * 100,
      before_salary: appraisal.before_salary,
      after_salary: appraisal.after_salary,
      after_salary_manual: true,
      comments: appraisal.comments || '',
    });
    setShowForm(true);
  };

  const handleFormChange = (field, value) => {
    setForm((prev) => {
      const next = { ...prev, [field]: value };
      if ((field === 'before_salary' || field === 'appraisal_pct') && !next.after_salary_manual) {
        next.after_salary = computeAfter(
          field === 'before_salary' ? value : next.before_salary,
          field === 'appraisal_pct' ? value : next.appraisal_pct,
        );
      }
      return next;
    });
  };

  const handleSave = async () => {
    if (!selectedEmp) return;
    if (!form.reviewer_name) { alert('Reviewer name is required.'); return; }
    setSaving(true);
    try {
      const payload = {
        employee_id: selectedEmp.employee_id,
        review_date: form.review_date,
        reviewer_name: form.reviewer_name,
        rating: Number(form.rating),
        appraisal_pct: Number(form.appraisal_pct) / 100,    // convert back to ratio
        before_salary: Number(form.before_salary || 0),
        after_salary: form.after_salary_manual ? Number(form.after_salary || 0) : undefined,
        comments: form.comments,
      };
      if (editingId) {
        await apiClient.put(`/api/hr/appraisals/${editingId}`, payload);
      } else {
        await apiClient.post('/api/hr/appraisals', payload);
      }
      setShowForm(false);
      setEditingId(null);
      await loadEmployees();
      await loadHistory(selectedEmp);
    } catch (e) {
      alert('Save failed: ' + (e.response?.data?.error || e.message));
    } finally {
      setSaving(false);
    }
  };

  const handleFinalize = async (id) => {
    if (!window.confirm('Finalize this appraisal? It becomes read-only.')) return;
    try {
      await apiClient.post(`/api/hr/appraisals/${id}/finalize`);
      await loadHistory(selectedEmp);
    } catch (e) {
      alert('Finalize failed: ' + (e.response?.data?.error || e.message));
    }
  };

  const handleReopen = async (id) => {
    try {
      await apiClient.post(`/api/hr/appraisals/${id}/reopen`);
      await loadHistory(selectedEmp);
    } catch (e) {
      alert('Reopen failed (Admin/MD only): ' + (e.response?.data?.error || e.message));
    }
  };

  const handleDelete = async (id) => {
    if (!window.confirm('Delete this appraisal? Cannot be undone.')) return;
    try {
      await apiClient.delete(`/api/hr/appraisals/${id}`);
      await loadHistory(selectedEmp);
      await loadEmployees();
    } catch (e) {
      alert('Delete failed (Admin/MD only): ' + (e.response?.data?.error || e.message));
    }
  };

  const filteredEmployees = employees.filter((emp) => {
    if (!search) return true;
    return emp.full_name?.toLowerCase().includes(search.toLowerCase())
        || emp.employee_id?.toLowerCase().includes(search.toLowerCase());
  });

  const latestByEmp = {};
  latest.forEach((a) => { latestByEmp[a.employee_id] = a; });

  return (
    <div>
      <div className="bg-gradient-to-r from-indigo-500 to-purple-600 rounded-lg p-6 mb-6 text-white">
        <h2 className="text-2xl font-bold mb-2">Appraisal Module</h2>
        <p className="text-indigo-100">Per-employee appraisal records with 5-level rating scale and auto-computed After Salary</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Left — Employee list */}
        <div className="bg-white rounded-lg shadow p-4 lg:col-span-1">
          <input
            type="text"
            placeholder="Search by name or ID..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg mb-3 focus:ring-2 focus:ring-indigo-500"
          />
          <div className="overflow-y-auto" style={{maxHeight: '60vh'}}>
            {loading ? (
              <div className="text-center py-6 text-gray-400">Loading employees...</div>
            ) : (
              <ul className="divide-y divide-gray-100">
                {filteredEmployees.map((emp) => {
                  const last = latestByEmp[emp.employee_id];
                  const isSelected = selectedEmp?.employee_id === emp.employee_id;
                  return (
                    <li
                      key={emp.employee_id}
                      onClick={() => loadHistory(emp)}
                      className={`px-3 py-2 cursor-pointer hover:bg-indigo-50 ${isSelected ? 'bg-indigo-100' : ''}`}
                    >
                      <div className="flex justify-between items-center">
                        <div>
                          <div className="font-medium text-gray-800 text-sm">{emp.full_name}</div>
                          <div className="text-xs text-gray-500">{emp.employee_id} • {emp.department}</div>
                        </div>
                        {last ? (
                          <span className={`text-xs px-2 py-0.5 rounded-full ${ratingColor(last.rating)}`}>
                            {last.rating_label}
                          </span>
                        ) : (
                          <span className="text-xs text-gray-400">No reviews</span>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </div>

        {/* Right — detail */}
        <div className="bg-white rounded-lg shadow p-4 lg:col-span-2">
          {!selectedEmp ? (
            <div className="text-center py-12 text-gray-400">
              <p className="text-lg">Select an employee from the left to view appraisal history.</p>
            </div>
          ) : (
            <div>
              <div className="flex justify-between items-start mb-4">
                <div>
                  <h3 className="text-xl font-semibold">{selectedEmp.full_name}</h3>
                  <p className="text-sm text-gray-500">
                    {selectedEmp.employee_id} • {selectedEmp.department} • {selectedEmp.position}
                  </p>
                </div>
                <button
                  onClick={openCreateForm}
                  className="px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700"
                >
                  + New Appraisal
                </button>
              </div>

              {historyLoading ? (
                <div className="text-center py-6 text-gray-400">Loading history...</div>
              ) : historyRows.length === 0 ? (
                <div className="text-center py-6 text-gray-400">No appraisals on record.</div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full text-sm divide-y divide-gray-200">
                    <thead className="bg-gray-50">
                      <tr>
                        <th className="px-3 py-2 text-left text-xs font-medium text-gray-500">Date</th>
                        <th className="px-3 py-2 text-left text-xs font-medium text-gray-500">Reviewer</th>
                        <th className="px-3 py-2 text-left text-xs font-medium text-gray-500">Rating</th>
                        <th className="px-3 py-2 text-right text-xs font-medium text-gray-500">%</th>
                        <th className="px-3 py-2 text-right text-xs font-medium text-gray-500">Before</th>
                        <th className="px-3 py-2 text-right text-xs font-medium text-gray-500">After</th>
                        <th className="px-3 py-2 text-left text-xs font-medium text-gray-500">Status</th>
                        <th className="px-3 py-2"></th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-200">
                      {historyRows.map((a) => (
                        <tr key={a.id} className="hover:bg-gray-50">
                          <td className="px-3 py-2">{a.review_date}</td>
                          <td className="px-3 py-2">{a.reviewer_name}</td>
                          <td className="px-3 py-2">
                            <span className={`text-xs px-2 py-0.5 rounded-full ${ratingColor(a.rating)}`}>
                              {a.rating} · {a.rating_label}
                            </span>
                          </td>
                          <td className="px-3 py-2 text-right">{(a.appraisal_pct * 100).toFixed(2)}%</td>
                          <td className="px-3 py-2 text-right">₹{Number(a.before_salary).toLocaleString('en-IN')}</td>
                          <td className="px-3 py-2 text-right font-medium">₹{Number(a.after_salary).toLocaleString('en-IN')}</td>
                          <td className="px-3 py-2">
                            <span className={`text-xs px-2 py-0.5 rounded-full ${
                              a.status === 'Final' ? 'bg-green-100 text-green-700' : 'bg-blue-100 text-blue-700'
                            }`}>{a.status}</span>
                          </td>
                          <td className="px-3 py-2 text-right space-x-2 whitespace-nowrap">
                            {a.status === 'Draft' && (
                              <>
                                <button onClick={() => openEditForm(a)} className="text-xs text-indigo-600 hover:underline">Edit</button>
                                <button onClick={() => handleFinalize(a.id)} className="text-xs text-green-600 hover:underline">Finalize</button>
                              </>
                            )}
                            {a.status === 'Final' && (
                              <button onClick={() => handleReopen(a.id)} className="text-xs text-amber-600 hover:underline">Reopen</button>
                            )}
                            <button onClick={() => handleDelete(a.id)} className="text-xs text-red-600 hover:underline">Delete</button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {a_comments_panel(historyRows)}
            </div>
          )}
        </div>
      </div>

      {/* Create / Edit Modal */}
      {showForm && selectedEmp && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg shadow-xl max-w-2xl w-full p-6 max-h-[90vh] overflow-y-auto">
            <h3 className="text-lg font-semibold mb-4">
              {editingId ? 'Edit' : 'New'} Appraisal · {selectedEmp.full_name} ({selectedEmp.employee_id})
            </h3>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Review Date *</label>
                <input type="date" value={form.review_date}
                  onChange={(e) => handleFormChange('review_date', e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg" />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Reviewer Name *</label>
                <input type="text" value={form.reviewer_name}
                  onChange={(e) => handleFormChange('reviewer_name', e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg" />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Rating *</label>
                <select value={form.rating}
                  onChange={(e) => handleFormChange('rating', Number(e.target.value))}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg">
                  {RATING_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>{o.value} · {o.label}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Appraisal % *</label>
                <input type="number" step="0.01" value={form.appraisal_pct}
                  onChange={(e) => handleFormChange('appraisal_pct', e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg" />
                <p className="text-xs text-gray-500 mt-1">e.g. 10 means a 10% raise (After = Before × 1.10)</p>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Before Salary *</label>
                <input type="number" step="0.01" value={form.before_salary}
                  onChange={(e) => handleFormChange('before_salary', e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg" />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">After Salary
                  <label className="ml-2 text-xs text-gray-500">
                    <input type="checkbox" className="mr-1"
                      checked={form.after_salary_manual}
                      onChange={(e) => setForm((p) => ({ ...p, after_salary_manual: e.target.checked }))} />
                    Manual override
                  </label>
                </label>
                <input type="number" step="0.01" value={form.after_salary}
                  onChange={(e) => handleFormChange('after_salary', e.target.value)}
                  disabled={!form.after_salary_manual}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg disabled:bg-gray-100" />
              </div>
              <div className="col-span-2">
                <label className="block text-sm font-medium text-gray-700 mb-1">Comments</label>
                <textarea value={form.comments}
                  onChange={(e) => handleFormChange('comments', e.target.value)}
                  rows={3}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg" />
              </div>
            </div>
            <div className="flex gap-3 mt-6">
              <button onClick={() => setShowForm(false)} disabled={saving}
                className="flex-1 px-4 py-2 border border-gray-300 rounded-lg hover:bg-gray-50">Cancel</button>
              <button onClick={handleSave} disabled={saving}
                className="flex-1 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50">
                {saving ? 'Saving...' : (editingId ? 'Save Changes' : 'Create Draft')}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

// Comments rollup card for the latest review
function a_comments_panel(historyRows) {
  const last = historyRows[0];
  if (!last || !last.comments) return null;
  return (
    <div className="mt-4 bg-gray-50 border border-gray-200 rounded-lg p-3">
      <p className="text-xs text-gray-500 mb-1">Latest review comments ({last.review_date})</p>
      <p className="text-sm text-gray-700 whitespace-pre-wrap">{last.comments}</p>
    </div>
  );
}

export default AppraisalModule;
