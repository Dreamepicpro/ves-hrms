import React, { useState, useEffect, useCallback } from 'react';
import apiClient from '../utils/apiClient';

const fmt = (n) => '₹' + Number(n || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const todayISO = () => new Date().toISOString().slice(0, 10);

const statusBadge = (status) => {
  const cls = {
    'Draft': 'bg-blue-100 text-blue-700',
    'Approved': 'bg-amber-100 text-amber-700',
    'Paid': 'bg-green-100 text-green-700',
  }[status] || 'bg-gray-100 text-gray-600';
  return <span className={`text-xs px-2 py-0.5 rounded-full ${cls}`}>{status}</span>;
};

const FFSettlement = () => {
  const [employees, setEmployees] = useState([]);
  const [settlements, setSettlements] = useState([]);
  const [search, setSearch] = useState('');

  const [selectedEmp, setSelectedEmp] = useState(null);
  const [resignDate, setResignDate] = useState(todayISO());
  const [lwdDate, setLwdDate] = useState(todayISO());

  const [preview, setPreview] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(false);

  // Override fields applied to preview before save
  const [idDebit, setIdDebit] = useState(0);
  const [uniDebit, setUniDebit] = useState(0);
  const [othDebit, setOthDebit] = useState(0);
  const [refund, setRefund] = useState(0);
  const [notes, setNotes] = useState('');

  const [saving, setSaving] = useState(false);

  const loadEmployees = useCallback(async () => {
    try {
      const [empRes, sRes] = await Promise.all([
        apiClient.get('/api/hr/employees/search?status=all&per_page=500'),
        apiClient.get('/api/hr/settlement'),
      ]);
      setEmployees(empRes.data.employees || []);
      setSettlements(sRes.data.settlements || []);
    } catch (e) {
      console.error('Load failed', e);
    }
  }, []);

  useEffect(() => { loadEmployees(); }, [loadEmployees]);

  const handlePreview = async () => {
    if (!selectedEmp) return;
    setPreviewLoading(true);
    setPreview(null);
    try {
      const res = await apiClient.get(
        `/api/hr/settlement/${encodeURIComponent(selectedEmp.employee_id)}/compute`,
        { params: { resignation_date: resignDate, last_working_date: lwdDate } }
      );
      setPreview(res.data);
      // Initialize override fields from defaults the server computed
      setIdDebit(res.data.deductions.id_card_debit || 0);
      setUniDebit(res.data.deductions.uniform_debit || 0);
      setOthDebit(res.data.deductions.other_debit || 0);
      setRefund(res.data.deductions.refund_amount || 0);
    } catch (e) {
      alert('Compute failed: ' + (e.response?.data?.error || e.message));
    } finally {
      setPreviewLoading(false);
    }
  };

  // Live net recompute as HR edits deductions
  const liveNet = preview ? Math.round((
    Number(preview.pending_salary.amount) +
    Number(preview.pending_bonus.total) +
    Number(preview.el_encashment.amount) -
    Number(idDebit || 0) -
    Number(uniDebit || 0) -
    Number(othDebit || 0) +
    Number(refund || 0)
  ) * 100) / 100 : 0;

  const handleSave = async () => {
    if (!preview) return;
    setSaving(true);
    try {
      const payload = {
        employee_id: selectedEmp.employee_id,
        resignation_date: resignDate,
        last_working_date: lwdDate,
        monthly_gross: preview.pending_salary.monthly_gross,
        days_worked: preview.pending_salary.days_worked,
        pending_salary: preview.pending_salary.amount,
        bonus_breakdown: preview.pending_bonus.breakdown,
        pending_bonus_total: preview.pending_bonus.total,
        unused_el_days: preview.el_encashment.unused_days,
        el_encashment: preview.el_encashment.amount,
        id_card_debit: Number(idDebit || 0),
        uniform_debit: Number(uniDebit || 0),
        other_debit: Number(othDebit || 0),
        refund_amount: Number(refund || 0),
        notes: notes || null,
      };
      await apiClient.post('/api/hr/settlement', payload);
      alert('Settlement saved as Draft.');
      setPreview(null); setSelectedEmp(null); setNotes('');
      await loadEmployees();
    } catch (e) {
      alert('Save failed: ' + (e.response?.data?.error || e.message));
    } finally {
      setSaving(false);
    }
  };

  const handleApprove = async (id) => {
    if (!window.confirm('Approve this settlement?')) return;
    try {
      await apiClient.post(`/api/hr/settlement/${id}/approve`);
      await loadEmployees();
    } catch (e) {
      alert('Approve failed: ' + (e.response?.data?.error || e.message));
    }
  };

  const handlePay = async (id) => {
    if (!window.confirm('Mark as Paid? This is terminal — Employee.nFFEli will be set to 1.')) return;
    try {
      await apiClient.post(`/api/hr/settlement/${id}/pay`);
      await loadEmployees();
    } catch (e) {
      alert('Pay failed: ' + (e.response?.data?.error || e.message));
    }
  };

  const filteredEmployees = employees.filter((emp) => {
    if (!search) return true;
    return emp.full_name?.toLowerCase().includes(search.toLowerCase())
        || emp.employee_id?.toLowerCase().includes(search.toLowerCase());
  });

  return (
    <div>
      <div className="bg-gradient-to-r from-rose-600 to-pink-600 rounded-lg p-6 mb-6 text-white">
        <h2 className="text-2xl font-bold mb-2">Full & Final Settlement</h2>
        <p className="text-rose-100">Pending Salary + Pending Bonus (multi-FY) + EL Encashment − debits + refund</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Left — Employee picker */}
        <div className="bg-white rounded-lg shadow p-4 lg:col-span-1">
          <h3 className="font-semibold mb-3">1. Select employee</h3>
          <input
            type="text"
            placeholder="Search by name or ID..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg mb-3 focus:ring-2 focus:ring-rose-500"
          />
          <div className="overflow-y-auto" style={{maxHeight: '60vh'}}>
            <ul className="divide-y divide-gray-100">
              {filteredEmployees.map((emp) => {
                const isSelected = selectedEmp?.employee_id === emp.employee_id;
                return (
                  <li key={emp.employee_id}
                      onClick={() => { setSelectedEmp(emp); setPreview(null); }}
                      className={`px-3 py-2 cursor-pointer hover:bg-rose-50 ${isSelected ? 'bg-rose-100' : ''}`}>
                    <div className="flex justify-between items-center">
                      <div>
                        <div className="font-medium text-gray-800 text-sm">{emp.full_name}</div>
                        <div className="text-xs text-gray-500">{emp.employee_id} • {emp.department}</div>
                      </div>
                      {!emp.is_active && <span className="text-xs text-red-500">inactive</span>}
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        </div>

        {/* Right — Compute + preview + save */}
        <div className="bg-white rounded-lg shadow p-4 lg:col-span-2">
          {!selectedEmp ? (
            <div className="text-center py-12 text-gray-400">
              <p className="text-lg">Select an employee from the left to begin.</p>
            </div>
          ) : (
            <div>
              <h3 className="font-semibold mb-3">2. Confirm dates and compute</h3>
              <div className="grid grid-cols-3 gap-3 mb-4">
                <div>
                  <p className="text-xs text-gray-500">Employee</p>
                  <p className="font-medium">{selectedEmp.full_name}</p>
                  <p className="text-xs text-gray-400">{selectedEmp.employee_id}</p>
                </div>
                <div>
                  <label className="block text-xs text-gray-500 mb-1">Resignation Date</label>
                  <input type="date" value={resignDate}
                    onChange={(e) => setResignDate(e.target.value)}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg" />
                </div>
                <div>
                  <label className="block text-xs text-gray-500 mb-1">Last Working Date</label>
                  <input type="date" value={lwdDate}
                    onChange={(e) => setLwdDate(e.target.value)}
                    min={resignDate}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg" />
                </div>
              </div>
              <button
                onClick={handlePreview}
                disabled={previewLoading}
                className="px-4 py-2 bg-rose-600 text-white rounded-lg hover:bg-rose-700 disabled:opacity-50"
              >
                {previewLoading ? 'Computing...' : 'Compute Preview'}
              </button>

              {preview && (
                <div className="mt-6">
                  <h3 className="font-semibold mb-3">3. Review & edit</h3>

                  {/* Pending Salary */}
                  <div className="border border-gray-200 rounded-lg p-3 mb-3">
                    <div className="flex justify-between items-center mb-2">
                      <h4 className="font-medium text-rose-700">Pending Salary</h4>
                      <span className="text-lg font-bold">{fmt(preview.pending_salary.amount)}</span>
                    </div>
                    <p className="text-xs text-gray-500">
                      Monthly Gross: {fmt(preview.pending_salary.monthly_gross)} ÷ 26 × {preview.pending_salary.days_worked} days
                    </p>
                  </div>

                  {/* Pending Bonus breakdown */}
                  <div className="border border-gray-200 rounded-lg p-3 mb-3">
                    <div className="flex justify-between items-center mb-2">
                      <h4 className="font-medium text-rose-700">Pending Bonus</h4>
                      <span className="text-lg font-bold">{fmt(preview.pending_bonus.total)}</span>
                    </div>
                    {preview.pending_bonus.breakdown.length === 0 ? (
                      <p className="text-xs text-gray-500">No bonus periods applicable.</p>
                    ) : (
                      <table className="w-full text-sm">
                        <thead className="text-xs text-gray-500">
                          <tr>
                            <th className="text-left">FY</th>
                            <th className="text-left">Type</th>
                            <th className="text-right">Earned Gross</th>
                            <th className="text-right">Ex Gratia %</th>
                            <th className="text-right">Amount</th>
                            <th className="text-left">Note</th>
                          </tr>
                        </thead>
                        <tbody>
                          {preview.pending_bonus.breakdown.map((b, i) => (
                            <tr key={i} className={b.paid ? 'text-gray-400 italic' : ''}>
                              <td>{b.fy_label}</td>
                              <td>{b.completed_fy ? 'Full' : `Pro-rated (${b.months_in_range}mo)`}</td>
                              <td className="text-right">{fmt(b.earned_gross)}</td>
                              <td className="text-right">{(Number(b.ex_gratia_pct || 0) * 100).toFixed(2)}%</td>
                              <td className="text-right">{fmt(b.amount)}</td>
                              <td className="text-xs">{b.note}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </div>

                  {/* EL Encashment */}
                  <div className="border border-gray-200 rounded-lg p-3 mb-3">
                    <div className="flex justify-between items-center mb-2">
                      <h4 className="font-medium text-rose-700">EL Encashment</h4>
                      <span className="text-lg font-bold">{fmt(preview.el_encashment.amount)}</span>
                    </div>
                    <p className="text-xs text-gray-500">
                      {preview.el_encashment.unused_days} unused days × ({fmt(preview.pending_salary.monthly_gross)} ÷ 26)
                    </p>
                  </div>

                  {/* Deductions & Refund (editable) */}
                  <div className="border border-gray-200 rounded-lg p-3 mb-3">
                    <h4 className="font-medium text-gray-700 mb-2">Deductions & Refund</h4>
                    <div className="grid grid-cols-4 gap-3">
                      <div>
                        <label className="block text-xs text-gray-500 mb-1">ID Card Debit</label>
                        <input type="number" step="0.01" value={idDebit}
                          onChange={(e) => setIdDebit(e.target.value)}
                          className="w-full px-2 py-1 border border-gray-300 rounded" />
                      </div>
                      <div>
                        <label className="block text-xs text-gray-500 mb-1">Uniform Debit</label>
                        <input type="number" step="0.01" value={uniDebit}
                          onChange={(e) => setUniDebit(e.target.value)}
                          className="w-full px-2 py-1 border border-gray-300 rounded" />
                      </div>
                      <div>
                        <label className="block text-xs text-gray-500 mb-1">Other Debit</label>
                        <input type="number" step="0.01" value={othDebit}
                          onChange={(e) => setOthDebit(e.target.value)}
                          className="w-full px-2 py-1 border border-gray-300 rounded" />
                      </div>
                      <div>
                        <label className="block text-xs text-gray-500 mb-1">Refund</label>
                        <input type="number" step="0.01" value={refund}
                          onChange={(e) => setRefund(e.target.value)}
                          className="w-full px-2 py-1 border border-gray-300 rounded" />
                      </div>
                    </div>
                  </div>

                  <div className="border-2 border-rose-300 bg-rose-50 rounded-lg p-3 mb-4">
                    <div className="flex justify-between items-center">
                      <span className="text-lg font-semibold text-rose-800">Net Payable</span>
                      <span className="text-2xl font-bold text-rose-700">{fmt(liveNet)}</span>
                    </div>
                  </div>

                  <textarea
                    placeholder="Notes (optional)..."
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    rows={2}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg mb-3"
                  />

                  <button
                    onClick={handleSave}
                    disabled={saving}
                    className="w-full px-4 py-2 bg-rose-600 text-white rounded-lg hover:bg-rose-700 disabled:opacity-50"
                  >
                    {saving ? 'Saving...' : 'Save Settlement (Draft)'}
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Existing settlements */}
      <div className="bg-white rounded-lg shadow p-4 mt-6">
        <h3 className="font-semibold mb-3">Saved Settlements</h3>
        {settlements.length === 0 ? (
          <p className="text-sm text-gray-500">No settlements recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm divide-y divide-gray-200">
              <thead className="bg-gray-50">
                <tr>
                  <th className="px-3 py-2 text-left text-xs font-medium text-gray-500">EmpNo</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-gray-500">Name</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-gray-500">Resign</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-gray-500">LWD</th>
                  <th className="px-3 py-2 text-right text-xs font-medium text-gray-500">Salary</th>
                  <th className="px-3 py-2 text-right text-xs font-medium text-gray-500">Bonus</th>
                  <th className="px-3 py-2 text-right text-xs font-medium text-gray-500">EL</th>
                  <th className="px-3 py-2 text-right text-xs font-medium text-gray-500">Net</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-gray-500">Status</th>
                  <th className="px-3 py-2"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {settlements.map((s) => (
                  <tr key={s.id} className="hover:bg-gray-50">
                    <td className="px-3 py-2">{s.employee_id}</td>
                    <td className="px-3 py-2">{s.employee_name}</td>
                    <td className="px-3 py-2">{s.resignation_date}</td>
                    <td className="px-3 py-2">{s.last_working_date}</td>
                    <td className="px-3 py-2 text-right">{fmt(s.pending_salary)}</td>
                    <td className="px-3 py-2 text-right">{fmt(s.pending_bonus_total)}</td>
                    <td className="px-3 py-2 text-right">{fmt(s.el_encashment)}</td>
                    <td className="px-3 py-2 text-right font-semibold text-rose-700">{fmt(s.net_payable)}</td>
                    <td className="px-3 py-2">{statusBadge(s.status)}</td>
                    <td className="px-3 py-2 space-x-2 whitespace-nowrap">
                      {s.status === 'Draft' && (
                        <button onClick={() => handleApprove(s.id)} className="text-xs text-amber-600 hover:underline">Approve</button>
                      )}
                      {s.status === 'Approved' && (
                        <button onClick={() => handlePay(s.id)} className="text-xs text-green-600 hover:underline">Pay</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};

export default FFSettlement;
