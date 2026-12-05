import React, { useEffect, useState } from 'react';
import apiClient from '../utils/apiClient';

// Exit Tracking (client review 24-11-2026): a reporting module with provision
// to record the reason for exit and other exit details for each employee.
const blank = {
  id: null, employee_id: '', exit_type: 'Resignation', exit_reason: '', reason_details: '',
  resignation_date: '', last_working_date: '', notice_period_days: '', notice_served_days: '',
  exit_interview_done: false, exit_interview_notes: '', assets_returned: false, ff_status: 'Pending',
  rehire_eligible: true, remarks: '', deactivate: true,
};

const ExitTracking = () => {
  const [options, setOptions] = useState({ exit_types: [], exit_reasons: [], ff_statuses: [] });
  const [data, setData] = useState({ exits: [], summary: {} });
  const [loading, setLoading] = useState(false);
  const [filters, setFilters] = useState({ date_from: '', date_to: '', exit_type: '', reason: '', department: '', search: '' });
  const [modal, setModal] = useState(null);
  const [saving, setSaving] = useState(false);
  const [empLookup, setEmpLookup] = useState(null);

  const load = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams(Object.entries(filters).filter(([, v]) => v));
      const res = await apiClient.get(`/api/hr/exits?${params.toString()}`);
      setData(res.data);
    } catch (e) {
      alert(e.response?.data?.error || 'Failed to load exits');
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => {
    apiClient.get('/api/hr/exits/options').then(r => setOptions(r.data)).catch(() => {});
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const lookupEmployee = async (id) => {
    setEmpLookup(null);
    if (!id) return;
    try {
      const res = await apiClient.get(`/api/hr/employees/${id}`);
      const e = res.data.employee;
      setEmpLookup({ name: e.full_name, department: e.department, designation: e.position, notice: e.resign_notice_days });
      setModal(m => (m && !m.notice_period_days && e.resign_notice_days ? { ...m, notice_period_days: e.resign_notice_days } : m));
    } catch (err) {
      setEmpLookup({ error: 'Employee not found' });
    }
  };

  const openNew = () => { setEmpLookup(null); setModal({ ...blank }); };
  const openEdit = (r) => {
    setEmpLookup({ name: r.full_name, department: r.department, designation: r.designation });
    setModal({
      ...blank, ...r,
      resignation_date: (r.resignation_date || '').slice(0, 10), last_working_date: (r.last_working_date || '').slice(0, 10),
      notice_period_days: r.notice_period_days ?? '', notice_served_days: r.notice_served_days ?? '',
      exit_interview_done: !!r.exit_interview_done, assets_returned: !!r.assets_returned,
      rehire_eligible: !!r.rehire_eligible, deactivate: r.status === 'Exited' && !r.is_active,
    });
  };

  const save = async () => {
    if (!modal.employee_id || !modal.exit_type || !modal.exit_reason) {
      alert('Employee ID, Exit Type and Reason for Exit are required');
      return;
    }
    setSaving(true);
    try {
      const res = await apiClient.post('/api/hr/exits', modal);
      setModal(null);
      load();
      alert('Exit details saved' + (res.data.deactivated ? ' — employee marked inactive' : ''));
    } catch (e) {
      alert(e.response?.data?.error || 'Failed to save');
    } finally {
      setSaving(false);
    }
  };

  const remove = async (r) => {
    if (!window.confirm(`Delete exit record of ${r.full_name}?`)) return;
    await apiClient.delete(`/api/hr/exits/${r.id}`);
    load();
  };

  const exportCsv = () => {
    const header = ['Emp ID', 'Name', 'Department', 'Designation', 'Category', 'Date of Joining', 'Exit Type', 'Reason for Exit',
      'Details', 'Resignation Date', 'Last Working Date', 'Notice Period', 'Notice Served', 'Tenure (yrs)', 'Exit Interview',
      'Assets Returned', 'F&F Status', 'Rehire Eligible', 'Status', 'Remarks'];
    const q = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const lines = data.exits.map(r => [r.employee_id, q(r.full_name), q(r.department), q(r.designation), r.category,
      (r.hire_date || '').slice(0, 10), r.exit_type, q(r.exit_reason), q(r.reason_details), (r.resignation_date || '').slice(0, 10),
      (r.last_working_date || '').slice(0, 10), r.notice_period_days ?? '', r.notice_served_days ?? '', r.tenure_years ?? '',
      r.exit_interview_done ? 'Done' : 'Pending', r.assets_returned ? 'Yes' : 'No', r.ff_status, r.rehire_eligible ? 'Yes' : 'No',
      r.status, q(r.remarks)].join(','));
    const blob = new Blob([[header.join(','), ...lines].join('\n')], { type: 'text/csv' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `Exit_Report_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
  };

  const s = data.summary || {};
  const departments = (s.by_department || []).map(([d]) => d);
  const input = 'w-full px-3 py-2 border border-gray-300 rounded-md text-sm';
  const d10 = (v) => (v ? String(v).slice(0, 10) : '-');
  const bar = (items, color) => {
    const max = Math.max(1, ...items.map(([, n]) => n));
    return items.slice(0, 6).map(([label, n]) => (
      <div key={label} className="mb-2">
        <div className="flex justify-between text-sm"><span className="text-gray-600">{label}</span><span className="font-medium">{n}</span></div>
        <div className="w-full bg-gray-200 rounded-full h-2"><div className={`${color} h-2 rounded-full`} style={{ width: `${(n / max) * 100}%` }}></div></div>
      </div>
    ));
  };

  return (
    <div>
      <div className="mb-6 flex flex-wrap justify-between items-start gap-3">
        <div>
          <h2 className="text-2xl font-bold text-gray-900 mb-2">Exit Tracking &amp; Report</h2>
          <p className="text-gray-600">Record the reason for exit and exit details, and report on employee exits</p>
        </div>
        <div className="flex gap-2">
          <button onClick={exportCsv} disabled={!data.exits.length} className="px-4 py-2 bg-green-600 text-white rounded-md text-sm hover:bg-green-700 disabled:opacity-50">
            <i className="fas fa-download mr-2"></i>Export CSV
          </button>
          <button onClick={openNew} className="px-4 py-2 bg-red-600 text-white rounded-md text-sm hover:bg-red-700">
            <i className="fas fa-plus mr-2"></i>Record Exit
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
        {[['Total Exits', s.total, 'border-gray-500'], ['Exited', s.exited, 'border-red-500'], ['Serving Notice', s.serving_notice, 'border-amber-500'],
          ['F&F Pending', s.ff_pending, 'border-purple-500'], ['Exit Interviews Pending', s.interviews_pending, 'border-blue-500']].map(([l, v, c]) => (
          <div key={l} className={`bg-white rounded-lg shadow p-4 border-l-4 ${c}`}>
            <p className="text-xs text-gray-500 uppercase">{l}</p>
            <p className="text-2xl font-bold text-gray-800">{v || 0}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
        <div className="bg-white rounded-lg shadow-md p-5"><h3 className="font-medium text-gray-900 mb-3">Reasons for Exit</h3>{bar(s.by_reason || [], 'bg-red-500')}</div>
        <div className="bg-white rounded-lg shadow-md p-5"><h3 className="font-medium text-gray-900 mb-3">Exit Type</h3>{bar(s.by_type || [], 'bg-amber-500')}</div>
        <div className="bg-white rounded-lg shadow-md p-5"><h3 className="font-medium text-gray-900 mb-3">By Department</h3>{bar(s.by_department || [], 'bg-blue-500')}</div>
      </div>

      <div className="bg-white rounded-lg shadow-md p-4 mb-4">
        <div className="grid grid-cols-2 md:grid-cols-7 gap-3 items-end">
          <div><label className="block text-xs text-gray-600 mb-1">From (LWD)</label><input type="date" value={filters.date_from} onChange={(e) => setFilters({ ...filters, date_from: e.target.value })} className={input} /></div>
          <div><label className="block text-xs text-gray-600 mb-1">To (LWD)</label><input type="date" value={filters.date_to} onChange={(e) => setFilters({ ...filters, date_to: e.target.value })} className={input} /></div>
          <div><label className="block text-xs text-gray-600 mb-1">Exit Type</label>
            <select value={filters.exit_type} onChange={(e) => setFilters({ ...filters, exit_type: e.target.value })} className={input}>
              <option value="">All</option>{options.exit_types.map(t => <option key={t}>{t}</option>)}</select></div>
          <div><label className="block text-xs text-gray-600 mb-1">Reason</label>
            <select value={filters.reason} onChange={(e) => setFilters({ ...filters, reason: e.target.value })} className={input}>
              <option value="">All</option>{options.exit_reasons.map(t => <option key={t}>{t}</option>)}</select></div>
          <div><label className="block text-xs text-gray-600 mb-1">Department</label>
            <select value={filters.department} onChange={(e) => setFilters({ ...filters, department: e.target.value })} className={input}>
              <option value="">All</option>{departments.map(t => <option key={t}>{t}</option>)}</select></div>
          <div><label className="block text-xs text-gray-600 mb-1">Search</label><input value={filters.search} onChange={(e) => setFilters({ ...filters, search: e.target.value })} placeholder="ID / name" className={input} /></div>
          <button onClick={load} className="px-4 py-2 bg-blue-600 text-white rounded-md text-sm hover:bg-blue-700"><i className="fas fa-search mr-2"></i>Search</button>
        </div>
      </div>

      <div className="bg-white rounded-lg shadow-md overflow-x-auto">
        <table className="min-w-full divide-y divide-gray-200 text-sm">
          <thead className="bg-gray-50">
            <tr>
              {['Employee', 'Department', 'Exit Type', 'Reason for Exit', 'Resignation', 'Last Working Day', 'Notice', 'Tenure', 'Interview', 'Assets', 'F&F', 'Status', ''].map(h => (
                <th key={h} className="px-3 py-3 text-left text-xs font-medium text-gray-500 uppercase whitespace-nowrap">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200">
            {loading ? (
              <tr><td colSpan="13" className="px-4 py-8 text-center text-gray-500"><i className="fas fa-spinner fa-spin mr-2"></i>Loading...</td></tr>
            ) : data.exits.length === 0 ? (
              <tr><td colSpan="13" className="px-4 py-8 text-center text-gray-500">No exit records found</td></tr>
            ) : data.exits.map(r => (
              <tr key={r.id} className="hover:bg-gray-50">
                <td className="px-3 py-2"><div className="font-medium text-gray-900">{r.full_name}</div><div className="text-xs text-gray-500">{r.employee_id} · {r.designation}</div></td>
                <td className="px-3 py-2 text-gray-600">{r.department}</td>
                <td className="px-3 py-2">{r.exit_type}</td>
                <td className="px-3 py-2"><div>{r.exit_reason}</div>{r.reason_details && <div className="text-xs text-gray-500 max-w-xs truncate" title={r.reason_details}>{r.reason_details}</div>}</td>
                <td className="px-3 py-2 whitespace-nowrap">{d10(r.resignation_date)}</td>
                <td className="px-3 py-2 whitespace-nowrap">{d10(r.last_working_date)}</td>
                <td className="px-3 py-2 whitespace-nowrap">{r.notice_served_days ?? '-'} / {r.notice_period_days ?? '-'} d</td>
                <td className="px-3 py-2 whitespace-nowrap">{r.tenure_years != null ? `${r.tenure_years} yrs` : '-'}</td>
                <td className="px-3 py-2"><span className={`px-2 py-0.5 text-xs rounded-full ${r.exit_interview_done ? 'bg-green-100 text-green-700' : 'bg-yellow-100 text-yellow-700'}`}>{r.exit_interview_done ? 'Done' : 'Pending'}</span></td>
                <td className="px-3 py-2"><span className={`px-2 py-0.5 text-xs rounded-full ${r.assets_returned ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'}`}>{r.assets_returned ? 'Returned' : 'Pending'}</span></td>
                <td className="px-3 py-2"><span className={`px-2 py-0.5 text-xs rounded-full ${r.ff_status === 'Paid' ? 'bg-green-100 text-green-700' : r.ff_status === 'Processed' ? 'bg-blue-100 text-blue-700' : 'bg-gray-100 text-gray-700'}`}>{r.ff_status}</span></td>
                <td className="px-3 py-2"><span className={`px-2 py-0.5 text-xs rounded-full ${r.status === 'Exited' ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-700'}`}>{r.status}</span></td>
                <td className="px-3 py-2 whitespace-nowrap text-right">
                  <button onClick={() => openEdit(r)} className="text-blue-600 hover:text-blue-800 mr-3" title="Edit"><i className="fas fa-edit"></i></button>
                  <button onClick={() => remove(r)} className="text-red-500 hover:text-red-700" title="Delete"><i className="fas fa-trash"></i></button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {modal && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-[100] p-4">
          <div className="bg-white rounded-lg shadow-xl max-w-3xl w-full max-h-[90vh] flex flex-col">
            <div className="bg-gradient-to-r from-red-600 to-orange-500 px-6 py-4 flex justify-between items-center rounded-t-lg">
              <h3 className="text-lg font-semibold text-white"><i className="fas fa-door-open mr-2"></i>{modal.id ? 'Edit Exit Details' : 'Record Employee Exit'}</h3>
              <button onClick={() => setModal(null)} className="text-white text-xl"><i className="fas fa-times"></i></button>
            </div>
            <div className="p-6 overflow-y-auto grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Employee ID <span className="text-red-500">*</span></label>
                <input value={modal.employee_id} disabled={!!modal.id} onChange={(e) => setModal({ ...modal, employee_id: e.target.value })}
                  onBlur={(e) => lookupEmployee(e.target.value.trim())} className={input + (modal.id ? ' bg-gray-100' : '')} placeholder="e.g. 1041" />
                {empLookup && (empLookup.error
                  ? <p className="text-xs text-red-600 mt-1">{empLookup.error}</p>
                  : <p className="text-xs text-gray-600 mt-1">{empLookup.name} · {empLookup.department} · {empLookup.designation}</p>)}
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Exit Type <span className="text-red-500">*</span></label>
                <select value={modal.exit_type} onChange={(e) => setModal({ ...modal, exit_type: e.target.value })} className={input}>
                  {options.exit_types.map(t => <option key={t}>{t}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Reason for Exit <span className="text-red-500">*</span></label>
                <select value={modal.exit_reason} onChange={(e) => setModal({ ...modal, exit_reason: e.target.value })} className={input}>
                  <option value="">Select reason</option>
                  {options.exit_reasons.map(t => <option key={t}>{t}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">F&amp;F Status</label>
                <select value={modal.ff_status} onChange={(e) => setModal({ ...modal, ff_status: e.target.value })} className={input}>
                  {options.ff_statuses.map(t => <option key={t}>{t}</option>)}
                </select>
              </div>
              <div className="md:col-span-2">
                <label className="block text-sm font-medium text-gray-700 mb-1">Reason Details</label>
                <textarea rows="2" value={modal.reason_details || ''} onChange={(e) => setModal({ ...modal, reason_details: e.target.value })} className={input} placeholder="Explain the reason for exit" />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Resignation / Intimation Date</label>
                <input type="date" value={modal.resignation_date} onChange={(e) => setModal({ ...modal, resignation_date: e.target.value })} className={input} />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Last Working Date</label>
                <input type="date" value={modal.last_working_date} min={modal.resignation_date || undefined} onChange={(e) => setModal({ ...modal, last_working_date: e.target.value })} className={input} />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Notice Period (days)</label>
                <input type="number" min="0" value={modal.notice_period_days} onChange={(e) => setModal({ ...modal, notice_period_days: e.target.value })} className={input} />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Notice Served (days)</label>
                <input type="number" min="0" value={modal.notice_served_days} onChange={(e) => setModal({ ...modal, notice_served_days: e.target.value })} className={input} />
              </div>
              <div className="md:col-span-2 grid grid-cols-2 md:grid-cols-4 gap-3">
                {[['exit_interview_done', 'Exit interview done'], ['assets_returned', 'Assets / ID card returned'], ['rehire_eligible', 'Eligible for rehire'], ['deactivate', 'Mark employee inactive after LWD']].map(([k, l]) => (
                  <label key={k} className="flex items-center text-sm text-gray-700">
                    <input type="checkbox" checked={!!modal[k]} onChange={(e) => setModal({ ...modal, [k]: e.target.checked })} className="mr-2" />{l}
                  </label>
                ))}
              </div>
              <div className="md:col-span-2">
                <label className="block text-sm font-medium text-gray-700 mb-1">Exit Interview Notes</label>
                <textarea rows="2" value={modal.exit_interview_notes || ''} onChange={(e) => setModal({ ...modal, exit_interview_notes: e.target.value })} className={input} />
              </div>
              <div className="md:col-span-2">
                <label className="block text-sm font-medium text-gray-700 mb-1">Other Remarks</label>
                <textarea rows="2" value={modal.remarks || ''} onChange={(e) => setModal({ ...modal, remarks: e.target.value })} className={input} />
              </div>
            </div>
            <div className="px-6 py-4 border-t flex justify-end gap-3">
              <button onClick={() => setModal(null)} className="px-4 py-2 border border-gray-300 rounded-md text-sm hover:bg-gray-50">Cancel</button>
              <button onClick={save} disabled={saving} className="px-5 py-2 bg-red-600 text-white rounded-md text-sm hover:bg-red-700 disabled:opacity-50">
                <i className="fas fa-save mr-2"></i>{saving ? 'Saving...' : 'Save Exit Details'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default ExitTracking;
