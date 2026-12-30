import React, { useState, useEffect } from 'react';
import apiClient from '../utils/apiClient';

const EMPTY = { id: null, name: '', department_id: '' };

// Manage Designations: the same list the employee form uses
const Designations = () => {
  const [items, setItems] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [form, setForm] = useState(EMPTY);
  const [search, setSearch] = useState('');
  const [message, setMessage] = useState(null);

  const load = async () => {
    try {
      const [list, depts] = await Promise.all([
        apiClient.get('/api/hr/designation-list'),
        apiClient.get('/api/hr/master/departments')
      ]);
      setItems(list.data.designations || []);
      setDepartments(depts.data.departments || []);
    } catch (error) {
      setMessage({ ok: false, text: 'Could not load the designations' });
    }
  };

  useEffect(() => { load(); }, []);

  const run = async (call) => {
    try {
      const response = await call();
      setMessage({ ok: true, text: response.data.message });
      setForm(EMPTY);
      load();
    } catch (error) {
      setMessage({ ok: false, text: error.response?.data?.error || 'Could not save' });
    }
  };

  const save = (e) => {
    e.preventDefault();
    run(() => form.id
      ? apiClient.put(`/api/hr/designation-list/${form.id}`, form)
      : apiClient.post('/api/hr/designation-list', form));
  };

  const remove = (d) => {
    if (window.confirm(`Remove the designation ${d.name}?`)) run(() => apiClient.delete(`/api/hr/designation-list/${d.id}`));
  };

  const input = 'mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500';
  const shown = items.filter(d => `${d.name} ${d.department || ''}`.toLowerCase().includes(search.toLowerCase()));

  return (
    <div>
      <div className="mb-6">
        <h2 className="text-2xl font-bold text-gray-900 mb-2">Designation Management</h2>
        <p className="text-gray-600">Designations offered in the employee form, by department</p>
      </div>
      {message && <p className={`mb-4 text-sm ${message.ok ? 'text-green-700' : 'text-red-700'}`}>{message.text}</p>}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        <div className="bg-white rounded-lg shadow-md p-6">
          <h3 className="text-lg font-medium text-gray-900 mb-4">{form.id ? 'Edit Designation' : 'Add New Designation'}</h3>
          <form className="space-y-4" onSubmit={save}>
            <div>
              <label className="block text-sm font-medium text-gray-700">Designation Title</label>
              <input type="text" required maxLength={50} className={input} value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700">Department</label>
              <select required className={input} value={form.department_id || ''}
                onChange={(e) => setForm({ ...form, department_id: e.target.value })}>
                <option value="">Select department</option>
                {departments.map(d => <option key={d.id} value={d.id}>{d.department_name}</option>)}
              </select>
            </div>
            <button type="submit" className="w-full text-white py-2 px-4 rounded-md" style={{ backgroundColor: '#4169E1' }}>
              {form.id ? 'Save Changes' : 'Create Designation'}
            </button>
            {form.id && (
              <button type="button" onClick={() => setForm(EMPTY)} className="w-full py-2 px-4 rounded-md bg-gray-100 text-gray-700">Cancel</button>
            )}
          </form>
        </div>
        <div className="bg-white rounded-lg shadow-md p-6">
          <h3 className="text-lg font-medium text-gray-900 mb-4">Current Designations ({items.length})</h3>
          <input type="text" placeholder="Search..." className={input} value={search} onChange={(e) => setSearch(e.target.value)} />
          <div className="space-y-4 mt-4 max-h-96 overflow-y-auto">
            {shown.map(d => (
              <div key={d.id} className="border rounded-lg p-4 hover:bg-gray-50 flex justify-between items-start">
                <div>
                  <h4 className="font-medium text-gray-900">{d.name}</h4>
                  <p className="text-sm text-gray-600">{d.department || 'Any department'}, {d.employees} employees</p>
                </div>
                {d.name !== 'Others' && (
                  <div className="flex space-x-2">
                    <button onClick={() => setForm({ id: d.id, name: d.name, department_id: d.department_id })} className="text-blue-600 hover:text-blue-800 text-sm">Edit</button>
                    <button onClick={() => remove(d)} className="text-red-600 hover:text-red-800 text-sm">Delete</button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};

export default Designations;