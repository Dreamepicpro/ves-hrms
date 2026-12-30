import React, { useState, useEffect } from 'react';
import apiClient from '../utils/apiClient';

// Custom requests sent from the employee portal, shown under Leave Approvals
const EmployeeRequests = () => {
  const [items, setItems] = useState([]);
  const [remarks, setRemarks] = useState({});
  const [error, setError] = useState('');

  const load = async () => {
    try {
      const response = await apiClient.get('/api/hr/custom-requests');
      setItems(response.data.requests || []);
    } catch (e) {
      setError('Could not load the employee requests');
    }
  };

  useEffect(() => { load(); }, []);

  const answer = async (id, status) => {
    try {
      await apiClient.put(`/api/hr/custom-requests/${id}`, { status, remarks: remarks[id] || '' });
      setError('');
      load();
    } catch (e) {
      setError(e.response?.data?.error || 'Could not update the request');
    }
  };

  return (
    <div className="bg-white rounded-lg shadow-md mt-8 p-6">
      <h3 className="text-lg font-medium text-gray-900 mb-4">Other Employee Requests</h3>
      {error && <p className="text-sm text-red-700 mb-2">{error}</p>}
      {items.length === 0 && <p className="text-sm text-gray-500">No requests.</p>}
      {items.map(r => (
        <div key={r.id} className="border rounded-lg p-4 mb-3 text-sm">
          <div className="flex justify-between">
            <span className="font-medium text-gray-900">{r.subject}</span>
            <span className={r.status === 'Pending' ? 'text-orange-600' : r.status === 'Rejected' ? 'text-red-600' : 'text-green-700'}>{r.status}</span>
          </div>
          <p className="text-gray-600">{r.employee_id} {r.full_name}, {r.department || 'no department'}. {r.request_type}, {r.created_at}</p>
          {r.description && <p className="text-gray-800 mt-1">{r.description}</p>}
          {r.status === 'Pending' ? (
            <div className="flex space-x-2 mt-3">
              <input type="text" placeholder="Reply to the employee" className="flex-1 rounded-md border-gray-300 text-sm" maxLength={500}
                value={remarks[r.id] || ''} onChange={(e) => setRemarks({ ...remarks, [r.id]: e.target.value })} />
              <button onClick={() => answer(r.id, 'Approved')} className="text-white px-3 py-1 rounded" style={{ backgroundColor: '#4169E1' }}>Approve</button>
              <button onClick={() => answer(r.id, 'Rejected')} className="bg-red-600 text-white px-3 py-1 rounded">Reject</button>
            </div>
          ) : r.hr_remarks && <p className="text-gray-700 mt-1">HR: {r.hr_remarks}</p>}
        </div>
      ))}
    </div>
  );
};

export default EmployeeRequests;