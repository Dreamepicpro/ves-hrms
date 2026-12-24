import React, { useState, useEffect } from 'react';
import apiClient from '../utils/apiClient';

// FormField component - MUST be outside to prevent re-renders
const FormField = ({ label, required, children, fullWidth, hint }) => (
  <div className={fullWidth ? 'md:col-span-2' : ''}>
    <label className="block text-sm font-medium text-gray-700 mb-1">
      {label} {required && <span className="text-red-500">*</span>}
    </label>
    {children}
    {hint && <p className="mt-1 text-xs text-gray-500">{hint}</p>}
  </div>
);

// ---------------------------------------------------------------------------
// Employee-wise deductions (client review 24-11-2026): PF & ESI are automatic
// from Gross (when applicable); tax, food, room rent and other deductions are
// monthly amounts. New deduction types can be added here when the full list
// is shared.
const DeductionsEditor = ({ formData, setFormData, sal, money }) => {
  const [types, setTypes] = useState([]);
  const [newType, setNewType] = useState('');
  const [adding, setAdding] = useState(false);

  const loadTypes = async () => {
    try {
      const res = await apiClient.get('/api/hr/deduction-types');
      setTypes(res.data.deduction_types || []);
    } catch (e) {
      setTypes([]);
    }
  };
  useEffect(() => { loadTypes(); }, []);

  const values = {};
  (formData.deductions || []).forEach(d => { values[d.code] = d; });

  const setValue = (code, patch) => {
    setFormData(prev => {
      const list = [...(prev.deductions || [])];
      const idx = list.findIndex(d => d.code === code);
      const base = idx >= 0 ? list[idx] : { code, enabled: false, amount: 0 };
      const next = { ...base, ...patch };
      if (idx >= 0) list[idx] = next; else list.push(next);
      return { ...prev, deductions: list };
    });
  };

  const addType = async () => {
    if (!newType.trim()) return;
    setAdding(true);
    try {
      const res = await apiClient.post('/api/hr/deduction-types', { name: newType.trim() });
      setNewType('');
      await loadTypes();
      if (res.data.code) setValue(res.data.code, { enabled: true, amount: 0 });
    } catch (e) {
      alert(e.response?.data?.error || 'Failed to add deduction type');
    } finally {
      setAdding(false);
    }
  };

  const pfOn = formData.pf_applicable === true || formData.pf_applicable === 1;
  const esiOn = formData.esi_applicable === true || formData.esi_applicable === 1;
  const rows = types.map(t => {
    if (t.code === 'PF') return { ...t, enabled: pfOn, amount: pfOn ? sal.pf_deduction : 0, auto: true };
    if (t.code === 'ESI') return { ...t, enabled: esiOn, amount: esiOn ? sal.esi_deduction : 0, auto: true };
    const v = values[t.code] || {};
    return { ...t, enabled: !!v.enabled, amount: v.amount ?? '', auto: false };
  });
  const total = rows.reduce((s, r) => s + (r.enabled ? (Number(r.amount) || 0) : 0), 0);
  const gross = Number(formData.gross_salary) || 0;

  return (
    <div className="md:col-span-3 mt-2">
      <h4 className="text-md font-semibold text-gray-700 mb-2"><i className="fas fa-minus-circle text-red-500 mr-2"></i>Deductions (monthly)</h4>
      <div className="border rounded-lg overflow-hidden">
        <table className="min-w-full text-sm">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-3 py-2 text-left font-medium text-gray-600">Deduction</th>
              <th className="px-3 py-2 text-center font-medium text-gray-600 w-28">Applicable</th>
              <th className="px-3 py-2 text-right font-medium text-gray-600 w-44">Amount &#8377;</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {rows.map(r => (
              <tr key={r.code} className={r.enabled ? '' : 'text-gray-400'}>
                <td className="px-3 py-2">
                  <div className="font-medium">{r.name}</div>
                  <div className="text-xs text-gray-400">{r.auto ? 'Auto-calculated — set PF/ESI Applicable in the PF/ESI tab' : (r.description || '')}</div>
                </td>
                <td className="px-3 py-2 text-center">
                  {r.auto ? (
                    <input type="checkbox" checked={r.enabled}
                      onChange={(e) => setFormData(prev => ({ ...prev, [r.code === 'PF' ? 'pf_applicable' : 'esi_applicable']: e.target.checked }))}
                      className="h-4 w-4 text-blue-600 border-gray-300 rounded" />
                  ) : (
                    <input type="checkbox" checked={r.enabled}
                      onChange={(e) => setValue(r.code, { enabled: e.target.checked, amount: values[r.code]?.amount ?? r.default_amount ?? 0 })}
                      className="h-4 w-4 text-blue-600 border-gray-300 rounded" />
                  )}
                </td>
                <td className="px-3 py-2 text-right">
                  {r.auto ? (
                    <span className="font-medium">{money(r.amount)}</span>
                  ) : (
                    <input type="number" min="0" value={r.amount} disabled={!r.enabled}
                      onChange={(e) => setValue(r.code, { amount: e.target.value })}
                      className="w-36 px-2 py-1 border border-gray-300 rounded text-right disabled:bg-gray-100" />
                  )}
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot className="bg-gray-50 font-semibold">
            <tr>
              <td className="px-3 py-2">Total Deductions</td>
              <td></td>
              <td className="px-3 py-2 text-right text-red-600">&#8377; {money(total)}</td>
            </tr>
            <tr>
              <td className="px-3 py-2">Net Pay after Deductions</td>
              <td></td>
              <td className="px-3 py-2 text-right text-green-700">&#8377; {money(Math.max(0, gross - total))}</td>
            </tr>
          </tfoot>
        </table>
      </div>
      <div className="flex gap-2 mt-2">
        <input type="text" value={newType} onChange={(e) => setNewType(e.target.value)} placeholder="Add another deduction type (e.g. LWF, Loan EMI)"
          onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addType(); } }}
          className="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm" />
        <button type="button" onClick={addType} disabled={adding || !newType.trim()}
          className="px-4 py-2 bg-gray-700 text-white rounded-lg text-sm hover:bg-gray-800 disabled:opacity-50">
          <i className="fas fa-plus mr-1"></i>Add Type
        </button>
      </div>
    </div>
  );
};

// ---------------------------------------------------------------------------
// Salary calculator — mirrors the 'Salary and CTC' sheet (Software data 29-05-2026.xlsx).
// HR enters only Gross; everything else is derived. Returns all derived fields,
// rounded the same way the Excel does (ROUND / ROUNDUP).
// ---------------------------------------------------------------------------
const round0 = (n) => Math.round(n);
export const PF_WAGE_CEILING = 25000;  // PF salary (Basic & DA) ceiling - client's PF model
export const ESI_GROSS_LIMIT = 21000;  // ESI applies only when gross <= 21,000
const roundUp0 = (n) => Math.ceil(n - 1e-9);

export const computeSalaryFromGross = (grossInput) => {
  const gross = Number(grossInput) || 0;
  const basic_da = round0(gross * 0.50);                 // C: Basic & DA
  const hra = round0(gross * 0.25);                      // D: HRA
  const oa = round0(gross * 0.15);                       // E: Other Allowance
  const wa = round0(gross * 0.10);                       // F: Washing Allowance
  const per_day_salary = round0(gross / 26);            // G: Per Day Salary
  // PF / ESI per the client's 'PF Calculation Model.xlsx' (12-12-2026)
  const esi_salary_base = basic_da + hra + oa;           // H: ESI Salary (BA&DA + HRA + OA)
  const esi_salary = gross <= ESI_GROSS_LIMIT ? esi_salary_base : 0; // I: ESI only if gross<=21000
  const pf_salary_base = basic_da;                       // J: PF Salary = Basic & DA
  const pf_salary = Math.min(pf_salary_base, PF_WAGE_CEILING); // K: capped at 25,000
  const esi_deduction = round0(esi_salary * 0.0075);    // L: employee ESI 0.75%
  const pf_deduction = round0(pf_salary * 0.12);        // M: employee PF 12%
  const esi_contribution = roundUp0(esi_salary * 0.0325); // N: employer ESI 3.25%
  const pf_contribution = pf_deduction;                 // O: employer PF == employee PF
  const net_salary = gross - esi_deduction - pf_deduction; // P: Net
  const bonus = round0(gross * 0.0833);                 // Q: Bonus 8.33%
  const ctc = gross + esi_contribution + pf_contribution + bonus; // R: CTC
  const ot_wage_per_hour = round0((gross / 26) / 8);    // S: OT wages per hour
  return {
    basic_da, hra, oa, wa, per_day_salary,
    esi_salary, pf_salary,
    esi_deduction, pf_deduction,
    esi_contribution, pf_contribution,
    net_salary, bonus, ctc, ot_wage_per_hour,
  };
};

// Map calculator output onto the formData field names the rest of the app uses.
const applySalaryToForm = (gross) => {
  const c = computeSalaryFromGross(gross);
  return {
    gross_salary: gross,
    salary: c.per_day_salary,          // "Day Salary" = per-day
    basic_da: c.basic_da,
    hra: c.hra,
    other_allowance: c.oa,
    washing_allowance: c.wa,
    per_day_salary: c.per_day_salary,
    esi_salary: c.esi_salary,
    pf_salary: c.pf_salary,
    esi_deduction: c.esi_deduction,
    pf_deduction: c.pf_deduction,
    esi_contribution: c.esi_contribution,
    pf_contribution: c.pf_contribution,
    net_salary: c.net_salary,
    bonus_amount: c.bonus,
    ctc: c.ctc,
    ot_wage: c.ot_wage_per_hour,
  };
};

// "Others" option for Department / Designation (client feedback 12-12-2026)
const isOthers = (list, id, nameKey) => {
  if (!id) return false;
  const row = (list || []).find(x => String(x.id) === String(id));
  return !!row && String(row[nameKey] || '').trim().toLowerCase() === 'others';
};

// Designations of the selected department (+ ones not tied to a department, e.g. Others).
// The employee's current designation is always kept in the list.
const designationsForDept = (list, deptId, currentId) => {
  const all = list || [];
  if (!deptId) {
    const seen = new Set();
    return all.filter(d => {
      const k = String(d.designation_name || '').trim().toLowerCase();
      if (seen.has(k) && String(d.id) !== String(currentId)) return false;
      seen.add(k);
      return true;
    });
  }
  return all.filter(d => d.department_id == null || String(d.department_id) === String(deptId)
    || String(d.id) === String(currentId));
};

export const AddEditEmployeeModal = ({
  show, isEdit, formData, setFormData, formErrors, masterData, onSubmit, onClose, submitLoading
}) => {
  const [activeSection, setActiveSection] = useState('personal');
  const [lookupData, setLookupData] = useState({
    sections: [], grades: [], levels: [], categories: [], jobRoles: [], relationTypes: [], maritalStatus: [],
    qualifications: [], qualBranches: [], colleges: [], universities: [],
    languages: [], shifts: [], workingBranches: [], hostels: []
  });
  const [lookupLoading, setLookupLoading] = useState(true);
  const formContentRef = React.useRef(null);

  useEffect(() => {
    if (show) fetchLookupData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [show]);

  const fetchLookupData = async () => {
    setLookupLoading(true);
    try {
      const results = await Promise.allSettled([
        apiClient.get('/api/hr/lookup/sections'),
        apiClient.get('/api/hr/lookup/grades'),
        apiClient.get('/api/hr/lookup/levels'),
        apiClient.get('/api/hr/lookup/categories'),
        apiClient.get('/api/hr/lookup/job-roles'),
        apiClient.get('/api/hr/lookup/relation-types'),
        apiClient.get('/api/hr/lookup/marital-status'),
        apiClient.get('/api/hr/lookup/qualifications'),
        apiClient.get('/api/hr/lookup/qualification-branches'),
        apiClient.get('/api/hr/lookup/colleges'),
        apiClient.get('/api/hr/lookup/universities'),
        apiClient.get('/api/hr/lookup/languages'),
        apiClient.get('/api/hr/lookup/shifts'),
        apiClient.get('/api/hr/lookup/working-branches'),
        apiClient.get('/api/hr/lookup/hostels')
      ]);
      const [sections, grades, levels, categories, jobRoles, relationTypes, maritalStatus, qualifications, qualBranches, colleges, universities, languages, shifts, workingBranches, hostels] = results;
      setLookupData({
        sections: sections.status === 'fulfilled' ? (sections.value.data.sections || []) : [],
        grades: grades.status === 'fulfilled' ? (grades.value.data.grades || []) : [],
        levels: levels.status === 'fulfilled' ? (levels.value.data.levels || []) : [],
        categories: categories.status === 'fulfilled' ? (categories.value.data.categories || []) : [],
        jobRoles: jobRoles.status === 'fulfilled' ? (jobRoles.value.data.job_roles || []) : [],
        relationTypes: relationTypes.status === 'fulfilled' ? (relationTypes.value.data.relation_types || []) : [],
        maritalStatus: maritalStatus.status === 'fulfilled' ? (maritalStatus.value.data.marital_status || []) : [],
        qualifications: qualifications.status === 'fulfilled' ? (qualifications.value.data.qualifications || []) : [],
        qualBranches: qualBranches.status === 'fulfilled' ? (qualBranches.value.data.branches || []) : [],
        colleges: colleges.status === 'fulfilled' ? (colleges.value.data.colleges || []) : [],
        universities: universities.status === 'fulfilled' ? (universities.value.data.universities || []) : [],
        languages: languages.status === 'fulfilled' ? (languages.value.data.languages || []) : [],
        shifts: shifts.status === 'fulfilled' ? (shifts.value.data.shifts || []) : [],
        workingBranches: workingBranches.status === 'fulfilled' ? (workingBranches.value.data.working_branches || []) : [],
        hostels: hostels.status === 'fulfilled' ? (hostels.value.data.hostels || []) : []
      });
    } catch (error) {
      // silently handle
    } finally {
      setLookupLoading(false);
    }
  };

  if (!show) return null;

  const sections = [
    { id: 'personal', label: 'Personal', icon: 'fa-user' },
    { id: 'company', label: 'Company', icon: 'fa-briefcase' },
    { id: 'pfesi', label: 'PF/ESI/Bank', icon: 'fa-university' },
    { id: 'salary', label: 'Salary & CTC', icon: 'fa-money-bill-wave' },
    { id: 'address', label: 'Address', icon: 'fa-map-marker-alt' },
    { id: 'amenities', label: 'Amenities', icon: 'fa-building' },
    { id: 'experience', label: 'Experience', icon: 'fa-briefcase' },
    { id: 'qualification', label: 'Qualification', icon: 'fa-graduation-cap' },
    { id: 'languages', label: 'Languages', icon: 'fa-language' },
    { id: 'resign', label: 'Resign', icon: 'fa-sign-out-alt' },
    { id: 'updatelog', label: 'Update Log', icon: 'fa-history' },
    { id: 'system', label: 'Login', icon: 'fa-cog' }
  ];

  const genderOptions = [{ value: 'M', label: 'Male' }, { value: 'F', label: 'Female' }];
  const accountTypes = [{ value: 'savings', label: 'Savings' }, { value: 'current', label: 'Current' }];

  const handleChange = (field, value) => {
    // When Gross changes, auto-derive all dependent salary fields (read-only in UI).
    if (field === 'gross_salary') {
      setFormData(prev => ({ ...prev, ...applySalaryToForm(value) }));
      return;
    }
    setFormData(prev => ({ ...prev, [field]: value }));
  };

  // Derived salary values for display (recomputed from current gross each render)
  const sal = applySalaryToForm(formData.gross_salary || 0);
  const money = (n) => (Number(n) || 0).toLocaleString('en-IN');
  const inputClass = (error) => `w-full px-3 py-2 border rounded-lg focus:ring-2 focus:ring-blue-500 ${error ? 'border-red-500' : 'border-gray-300'}`;
  const selectClass = "w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500";
  const readOnlyClass = "w-full px-3 py-2 border border-gray-200 rounded-lg bg-gray-100 text-gray-700 cursor-not-allowed text-right";
  const checkboxClass = "h-4 w-4 text-blue-600 focus:ring-blue-500 border-gray-300 rounded";

  const calculateAge = (dob) => {
    if (!dob) return '';
    const today = new Date();
    const birthDate = new Date(dob);
    let age = today.getFullYear() - birthDate.getFullYear();
    if (today.getMonth() < birthDate.getMonth() || (today.getMonth() === birthDate.getMonth() && today.getDate() < birthDate.getDate())) age--;
    return age;
  };

  return (
    <div className="fixed inset-0 bg-gray-600 bg-opacity-50 z-[100] flex items-center justify-center p-4">
      <div className="relative bg-white rounded-lg shadow-xl max-w-6xl w-full max-h-[90vh] flex flex-col overflow-hidden">
        {/* Header */}
        <div className="bg-gradient-to-r from-blue-600 to-purple-600 px-6 py-4 flex items-center justify-between flex-shrink-0">
          <h3 className="text-xl font-semibold text-white">
            <i className={`fas ${isEdit ? 'fa-edit' : 'fa-user-plus'} mr-2`}></i>
            {isEdit ? 'Edit Employee' : 'Add New Employee'}
          </h3>
          <button onClick={onClose} className="text-white hover:text-gray-200"><i className="fas fa-times text-xl"></i></button>
        </div>

        {/* Progress */}
        <div className="px-6 py-2 bg-gray-50 border-b flex-shrink-0">
          <div className="flex items-center justify-between text-xs text-gray-600">
            <span>Step {sections.findIndex(s => s.id === activeSection) + 1}/{sections.length}</span>
            <div className="flex-1 mx-4 bg-gray-200 rounded-full h-2">
              <div className="bg-blue-600 h-2 rounded-full transition-all" style={{ width: `${((sections.findIndex(s => s.id === activeSection) + 1) / sections.length) * 100}%` }}></div>
            </div>
          </div>
        </div>

        {/* Tabs */}
        <div className="border-b bg-gray-50 px-4 overflow-x-auto flex-shrink-0">
          <nav className="flex space-x-1">
            {sections.map(section => (
              <button key={section.id} type="button" onClick={() => { setActiveSection(section.id); setTimeout(() => formContentRef.current?.scrollTo(0, 0), 0); }}
                className={`py-2 px-3 border-b-2 font-medium text-xs whitespace-nowrap ${activeSection === section.id ? 'border-blue-500 text-blue-600' : 'border-transparent text-gray-500 hover:text-gray-700'}`}>
                <i className={`fas ${section.icon} mr-1`}></i>{section.label}
              </button>
            ))}
          </nav>
        </div>

        {/* Form Content */}
        <form onSubmit={onSubmit} className="flex-1 overflow-y-auto p-6" ref={formContentRef}>

          {/* Loading Indicator */}
          {lookupLoading && (
            <div className="flex items-center justify-center py-8">
              <div className="text-center">
                <i className="fas fa-spinner fa-spin text-3xl text-blue-600 mb-2"></i>
                <p className="text-sm text-gray-600">Loading form data...</p>
              </div>
            </div>
          )}

          {/* ========== 1. PERSONAL INFO ========== */}
          {!lookupLoading && activeSection === 'personal' && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2"><i className="fas fa-user text-blue-600 mr-2"></i>Personal Information</h4>

              <FormField label="Employee ID" required>
                <input type="text" value={formData.employee_id || ''} onChange={(e) => handleChange('employee_id', e.target.value)} className={inputClass(formErrors.employee_id)} disabled={isEdit} />
              </FormField>
              <FormField label="Full Name" required>
                <input type="text" value={formData.full_name || ''} onChange={(e) => handleChange('full_name', e.target.value)} className={inputClass(formErrors.full_name)} required />
              </FormField>
              <FormField label="Last Name">
                <input type="text" value={formData.last_name || ''} onChange={(e) => handleChange('last_name', e.target.value)} className={selectClass} />
              </FormField>

              <FormField label="Gender" required>
                <select value={formData.gender || ''} onChange={(e) => handleChange('gender', e.target.value)} className={inputClass(formErrors.gender)}>
                  <option value="">Select</option>
                  {genderOptions.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
              </FormField>
              <FormField label="Date of Birth" required>
                <input type="date" value={formData.date_of_birth || ''} max={new Date().toISOString().split('T')[0]} onChange={(e) => { handleChange('date_of_birth', e.target.value); handleChange('age', calculateAge(e.target.value)); }} className={inputClass(formErrors.date_of_birth)} />
              </FormField>
              <FormField label="Age">
                <input type="number" value={formData.age || calculateAge(formData.date_of_birth)} className={selectClass} readOnly disabled />
              </FormField>

              <FormField label="Blood Group" required>
                <select value={formData.blood_group_id || ''} onChange={(e) => handleChange('blood_group_id', e.target.value)} className={inputClass(formErrors.blood_group_id)}>
                  <option value="">Select</option>
                  {(masterData.blood_groups || []).map(bg => <option key={bg.id} value={bg.id}>{bg.blood_group}</option>)}
                </select>
              </FormField>
              <FormField label="Marital Status">
                <select value={formData.marital_status || ''} onChange={(e) => handleChange('marital_status', e.target.value)} className={selectClass}>
                  <option value="">Select</option>
                  {lookupData.maritalStatus.map(ms => <option key={ms.id} value={ms.id}>{ms.name}</option>)}
                </select>
              </FormField>
              <FormField label="Date of Marriage">
                <input type="date" value={formData.date_of_marriage || ''} onChange={(e) => handleChange('date_of_marriage', e.target.value)} className={selectClass} />
              </FormField>

              <FormField label="Relation Name">
                <input type="text" value={formData.emergency_contact || ''} onChange={(e) => handleChange('emergency_contact', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Relation Type">
                <select value={formData.relation_type || ''} onChange={(e) => handleChange('relation_type', e.target.value)} className={selectClass}>
                  <option value="">Select</option>
                  {lookupData.relationTypes.map(rt => <option key={rt.id} value={rt.id}>{rt.name}</option>)}
                </select>
              </FormField>
              <FormField label="Mobile Number" required hint="10 digits">
                <input type="tel" value={formData.mobile || ''} onChange={(e) => handleChange('mobile', e.target.value.replace(/\D/g, '').slice(0, 10))} className={inputClass(formErrors.mobile)} maxLength="10" />
              </FormField>

              <FormField label="WhatsApp">
                <input type="tel" value={formData.whatsapp || ''} onChange={(e) => handleChange('whatsapp', e.target.value)} className={selectClass} maxLength="10" />
              </FormField>
              <FormField label="Landline">
                <input type="tel" value={formData.landline || ''} onChange={(e) => handleChange('landline', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Email">
                <input type="email" value={formData.email || ''} onChange={(e) => handleChange('email', e.target.value)} className={inputClass(formErrors.email)} />
              </FormField>
            </div>
          )}

          {/* ========== 2. COMPANY / EMPLOYMENT ========== */}
          {!lookupLoading && activeSection === 'company' && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2"><i className="fas fa-briefcase text-blue-600 mr-2"></i>Company / Employment Details</h4>

              <FormField label="Category" required>
                <select value={formData.employee_category || ''} onChange={(e) => handleChange('employee_category', e.target.value)} className={inputClass(formErrors.employee_category)}>
                  <option value="">Select</option>
                  {lookupData.categories.map(c => <option key={c.id} value={c.id}>{c.category_name}</option>)}
                </select>
              </FormField>
              <FormField label="Division">
                <select value={formData.division_id || ''} onChange={(e) => handleChange('division_id', e.target.value)} className={selectClass}>
                  <option value="">Select</option>
                  {(masterData.divisions || []).map(d => <option key={d.id} value={d.id}>{d.division_name}</option>)}
                </select>
              </FormField>
              <FormField label="Branch">
                <select value={formData.branch_id || ''} onChange={(e) => handleChange('branch_id', e.target.value)} className={selectClass}>
                  <option value="">Select</option>
                  {(masterData.branches || []).map(b => <option key={b.id} value={b.id}>{b.branch_name}</option>)}
                </select>
              </FormField>

              <FormField label="Working Branch">
                <select value={formData.working_branch_id || ''} onChange={(e) => handleChange('working_branch_id', e.target.value)} className={selectClass}>
                  <option value="">Select</option>
                  {lookupData.workingBranches.map(wb => <option key={wb.id} value={wb.id}>{wb.name}</option>)}
                </select>
              </FormField>
              <FormField label="Department" required>
                <select value={formData.department_id || ''} onChange={(e) => handleChange('department_id', e.target.value)} className={inputClass(formErrors.department_id)}>
                  <option value="">Select</option>
                  {(masterData.departments || []).map(d => <option key={d.id} value={d.id}>{d.department_name}</option>)}
                </select>
                {isOthers(masterData.departments, formData.department_id, 'department_name') && (
                  <input type="text" value={formData.department_other || ''} onChange={(e) => handleChange('department_other', e.target.value)} className={inputClass(formErrors.department_other) + ' mt-2'} placeholder="Type the department name" maxLength="50" />
                )}
              </FormField>
              <FormField label="Designation">
                <select value={formData.designation_id || ''} onChange={(e) => handleChange('designation_id', e.target.value)} className={selectClass}>
                  <option value="">Select</option>
                  {designationsForDept(masterData.designations, formData.department_id, formData.designation_id).map(d => <option key={d.id} value={d.id}>{d.designation_name}</option>)}
                </select>
                {isOthers(masterData.designations, formData.designation_id, 'designation_name') && (
                  <input type="text" value={formData.designation_other || ''} onChange={(e) => handleChange('designation_other', e.target.value)} className={inputClass(formErrors.designation_other) + ' mt-2'} placeholder="Type the designation" maxLength="100" />
                )}
              </FormField>

              <FormField label="Grade">
                <select value={formData.grade_id || ''} onChange={(e) => handleChange('grade_id', e.target.value)} className={selectClass}>
                  <option value="">Select</option>
                  {lookupData.grades.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}
                </select>
              </FormField>

              <FormField label="Job Role">
                <select value={formData.job_role_id || ''} onChange={(e) => handleChange('job_role_id', e.target.value)} className={selectClass}>
                  <option value="">Select</option>
                  {lookupData.jobRoles.map(jr => <option key={jr.id} value={jr.id}>{jr.name}</option>)}
                </select>
              </FormField>
              <FormField label="Shift">
                <select value={formData.shift || ''} onChange={(e) => handleChange('shift', e.target.value)} className={selectClass}>
                  <option value="">Select</option>
                  {lookupData.shifts.map(sh => <option key={sh.id} value={sh.id}>{sh.name}</option>)}
                </select>
              </FormField>
              <FormField label="Date of Joining">
                <input type="date" value={formData.hire_date || ''} onChange={(e) => handleChange('hire_date', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Notice Period (Days)" required>
                <input type="number" min="0" value={formData.resign_notice_days ?? ''} onChange={(e) => handleChange('resign_notice_days', e.target.value)} className={inputClass(formErrors.resign_notice_days)} placeholder="e.g. 30" />
              </FormField>

              <FormField label="Costing Type">
                <input type="text" value={formData.costing_type_id || ''} onChange={(e) => handleChange('costing_type_id', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Skill Type">
                <input type="text" value={formData.skill_type || ''} onChange={(e) => handleChange('skill_type', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Reporting To 1">
                <input type="text" value={formData.reporting_to1 || ''} onChange={(e) => handleChange('reporting_to1', e.target.value)} className={selectClass} />
              </FormField>

              <FormField label="Reporting To 2">
                <input type="text" value={formData.reporting_to2 || ''} onChange={(e) => handleChange('reporting_to2', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Approver 1">
                <input type="text" value={formData.approver1 || ''} onChange={(e) => handleChange('approver1', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Approver 2">
                <input type="text" value={formData.approver2 || ''} onChange={(e) => handleChange('approver2', e.target.value)} className={selectClass} />
              </FormField>
            </div>
          )}

          {/* ========== 3. PF/ESI/BANK ========== */}
          {!lookupLoading && activeSection === 'pfesi' && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2"><i className="fas fa-shield-alt text-blue-600 mr-2"></i>PF Details</h4>
              <FormField label="PF Applicable">
                <div className="flex items-center gap-4">
                  <label className="flex items-center"><input type="radio" name="pf_applicable" checked={formData.pf_applicable === true} onChange={() => handleChange('pf_applicable', true)} className="mr-1" />Yes</label>
                  <label className="flex items-center"><input type="radio" name="pf_applicable" checked={formData.pf_applicable === false} onChange={() => handleChange('pf_applicable', false)} className="mr-1" />No</label>
                </div>
              </FormField>
              <FormField label="PF Number">
                <input type="text" value={formData.pf_number || ''} onChange={(e) => handleChange('pf_number', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="UAN Number" hint={formData.uan_number && formData.uan_number.length !== 12 ? `Must be exactly 12 digits (${formData.uan_number.length} entered)` : 'Exactly 12 digits'}>
                <input type="text" inputMode="numeric" value={formData.uan_number || ''} onChange={(e) => handleChange('uan_number', e.target.value.replace(/\D/g, '').slice(0, 12))} className={inputClass(formErrors.uan_number || (formData.uan_number && formData.uan_number.length !== 12))} maxLength="12" placeholder="12-digit UAN" />
              </FormField>
              <FormField label="PF Joining Date">
                <input type="date" value={formData.pf_joining_date || ''} onChange={(e) => handleChange('pf_joining_date', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="PF Branch">
                <input type="text" value={formData.pf_branch || ''} onChange={(e) => handleChange('pf_branch', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="VPF %">
                <input type="number" value={formData.vpf_percent || ''} onChange={(e) => handleChange('vpf_percent', e.target.value)} className={selectClass} min="0" max="100" step="0.01" />
              </FormField>

              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2 mt-4"><i className="fas fa-hospital text-green-600 mr-2"></i>ESI Details</h4>
              <FormField label="ESI Applicable">
                <div className="flex items-center gap-4">
                  <label className="flex items-center"><input type="radio" name="esi_applicable" checked={formData.esi_applicable === true} onChange={() => handleChange('esi_applicable', true)} className="mr-1" />Yes</label>
                  <label className="flex items-center"><input type="radio" name="esi_applicable" checked={formData.esi_applicable === false} onChange={() => handleChange('esi_applicable', false)} className="mr-1" />No</label>
                </div>
              </FormField>
              <FormField label="ESI Number">
                <input type="text" value={formData.esi_number || ''} onChange={(e) => handleChange('esi_number', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="ESI Joining Date">
                <input type="date" value={formData.esi_joining_date || ''} onChange={(e) => handleChange('esi_joining_date', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="ESI Branch">
                <input type="text" value={formData.esi_branch || ''} onChange={(e) => handleChange('esi_branch', e.target.value)} className={selectClass} />
              </FormField>

              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2 mt-4"><i className="fas fa-university text-purple-600 mr-2"></i>Bank Account</h4>
              <FormField label="Bank Name">
                <input type="text" value={formData.bank_name || ''} onChange={(e) => handleChange('bank_name', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Branch Name">
                <input type="text" value={formData.bank_branch || ''} onChange={(e) => handleChange('bank_branch', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Account Number">
                <input type="text" value={formData.account_number || ''} onChange={(e) => handleChange('account_number', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Account Holder Name">
                <input type="text" value={formData.account_holder_name || ''} onChange={(e) => handleChange('account_holder_name', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="IFSC Code">
                <input type="text" value={formData.ifsc_code || ''} onChange={(e) => handleChange('ifsc_code', e.target.value.toUpperCase())} className={selectClass} />
              </FormField>
              <FormField label="Account Type">
                <select value={formData.account_type || 'savings'} onChange={(e) => handleChange('account_type', e.target.value)} className={selectClass}>
                  {accountTypes.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
                </select>
              </FormField>

              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2 mt-4"><i className="fas fa-id-card text-yellow-600 mr-2"></i>Aadhaar &amp; PAN</h4>
              <FormField label="Aadhaar Card Number" required hint="12-digit unique ID">
                <input type="text" value={formData.aadhaar_number || ''} onChange={(e) => handleChange('aadhaar_number', e.target.value.replace(/\D/g, '').slice(0, 12))} className={inputClass(formErrors.aadhaar_number)} maxLength="12" />
              </FormField>
              <FormField label="PAN Number" hint="ABCDE1234F format">
                <input type="text" value={formData.pan_number || ''} onChange={(e) => handleChange('pan_number', e.target.value.toUpperCase().slice(0, 10))} className={selectClass} maxLength="10" />
              </FormField>
            </div>
          )}

          {/* ========== 4. SALARY & CTC ========== */}
          {!lookupLoading && activeSection === 'salary' && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2"><i className="fas fa-money-bill-wave text-green-600 mr-2"></i>Salary Details</h4>
              <FormField label="Gross Salary &#8377;" hint="Enter Gross only — everything below is auto-calculated">
                <input type="number" value={formData.gross_salary || ''} onChange={(e) => handleChange('gross_salary', e.target.value)} className={selectClass + ' font-semibold'} min="0" />
              </FormField>
              <FormField label="Per Day Salary &#8377;">
                <input type="text" value={money(sal.per_day_salary)} readOnly className={readOnlyClass} />
              </FormField>
              <FormField label="OT Wage / hour &#8377;">
                <input type="text" value={money(sal.ot_wage)} readOnly className={readOnlyClass} />
              </FormField>

              <h4 className="md:col-span-3 text-md font-semibold text-gray-700 mt-2">Salary Breakup (auto)</h4>
              <FormField label="Basic & DA (50%)">
                <input type="text" value={money(sal.basic_da)} readOnly className={readOnlyClass} />
              </FormField>
              <FormField label="HRA (25%)">
                <input type="text" value={money(sal.hra)} readOnly className={readOnlyClass} />
              </FormField>
              <FormField label="Other Allowance (15%)">
                <input type="text" value={money(sal.other_allowance)} readOnly className={readOnlyClass} />
              </FormField>
              <FormField label="Washing Allowance (10%)">
                <input type="text" value={money(sal.washing_allowance)} readOnly className={readOnlyClass} />
              </FormField>
              <FormField label="ESI Salary">
                <input type="text" value={money(sal.esi_salary)} readOnly className={readOnlyClass} />
              </FormField>
              <FormField label="PF Salary (Basic & DA, max 25,000)">
                <input type="text" value={money(sal.pf_salary)} readOnly className={readOnlyClass} />
              </FormField>

              <h4 className="md:col-span-3 text-md font-semibold text-gray-700 mt-2">Deductions & Contributions (auto)</h4>
              <FormField label="ESI Deduction (0.75%)">
                <input type="text" value={money(sal.esi_deduction)} readOnly className={readOnlyClass} />
              </FormField>
              <FormField label="PF Deduction (12%)">
                <input type="text" value={money(sal.pf_deduction)} readOnly className={readOnlyClass} />
              </FormField>
              <FormField label="ESI Contribution (3.25%)">
                <input type="text" value={money(sal.esi_contribution)} readOnly className={readOnlyClass} />
              </FormField>
              <FormField label="PF Contribution (employer)">
                <input type="text" value={money(sal.pf_contribution)} readOnly className={readOnlyClass} />
              </FormField>

              <h4 className="md:col-span-3 text-md font-semibold text-gray-700 mt-2">Totals (auto)</h4>
              <FormField label="Net Salary &#8377;">
                <input type="text" value={money(sal.net_salary)} readOnly className={readOnlyClass + ' font-semibold text-green-700'} />
              </FormField>
              <FormField label="Bonus (8.33%) &#8377;">
                <input type="text" value={money(sal.bonus_amount)} readOnly className={readOnlyClass} />
              </FormField>
              <FormField label="CTC &#8377;">
                <input type="text" value={money(sal.ctc)} readOnly className={readOnlyClass + ' font-semibold text-blue-700'} />
              </FormField>

              <DeductionsEditor formData={formData} setFormData={setFormData} sal={sal} money={money} />

              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2 mt-4"><i className="fas fa-umbrella-beach text-teal-600 mr-2"></i>Earned Leave (EL)</h4>
              <FormField label="EL Entitlement (days / year)" hint="Entered per employee — no default is applied">
                <input type="number" min="0" max="365" step="0.5" value={formData.el_entitlement ?? ''} onChange={(e) => handleChange('el_entitlement', e.target.value)} className={selectClass} placeholder="e.g. 12" />
              </FormField>

              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2 mt-4"><i className="fas fa-cog text-gray-600 mr-2"></i>Payroll Settings</h4>
              <FormField label="PT Applicable">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.pt_applicable === true} onChange={(e) => handleChange('pt_applicable', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Yes</span>
                </label>
              </FormField>
              <FormField label="Bonus Eligible">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.bonus_eligible === true} onChange={(e) => handleChange('bonus_eligible', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Yes</span>
                </label>
              </FormField>
              <FormField label="Gratuity Eligible">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.gratuity_eligible === true} onChange={(e) => handleChange('gratuity_eligible', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Yes</span>
                </label>
              </FormField>
              <FormField label="EL Encash Eligible">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.el_encash_eligible === true} onChange={(e) => handleChange('el_encash_eligible', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Yes</span>
                </label>
              </FormField>
              <FormField label="Att. Incentive">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.att_incentive === true} onChange={(e) => handleChange('att_incentive', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Yes</span>
                </label>
              </FormField>

              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2 mt-4"><i className="fas fa-clock text-blue-600 mr-2"></i>Attendance Settings</h4>
              <FormField label="Shift Type">
                <select value={formData.shift_type || ''} onChange={(e) => handleChange('shift_type', e.target.value)} className={selectClass}>
                  <option value="">General</option>
                  <option value="1">Shift 1</option>
                  <option value="2">Shift 2</option>
                  <option value="3">Shift 3</option>
                </select>
              </FormField>
              <FormField label="Late Grace (mins)">
                <input type="number" value={formData.late_grace_mins || 0} onChange={(e) => handleChange('late_grace_mins', e.target.value)} className={selectClass} min="0" />
              </FormField>
              <FormField label="Early Grace (mins)">
                <input type="number" value={formData.early_grace_mins || 0} onChange={(e) => handleChange('early_grace_mins', e.target.value)} className={selectClass} min="0" />
              </FormField>
              <FormField label="Comp Off Eligible">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.comp_off_eligible === true} onChange={(e) => handleChange('comp_off_eligible', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Yes</span>
                </label>
              </FormField>
              <FormField label="Overtime Eligible">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.overtime_eligible === true} onChange={(e) => handleChange('overtime_eligible', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Yes</span>
                </label>
              </FormField>
            </div>
          )}

          {/* ========== 5. ADDRESS & CONTACT ========== */}
          {!lookupLoading && activeSection === 'address' && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2"><i className="fas fa-home text-green-600 mr-2"></i>Permanent Address</h4>
              <FormField label="Address Line 1" fullWidth>
                <input type="text" value={formData.perm_address1 || ''} onChange={(e) => handleChange('perm_address1', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Address Line 2" fullWidth>
                <input type="text" value={formData.perm_address2 || ''} onChange={(e) => handleChange('perm_address2', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Address Line 3" fullWidth>
                <input type="text" value={formData.perm_address3 || ''} onChange={(e) => handleChange('perm_address3', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="City">
                <input type="text" value={formData.perm_city || ''} onChange={(e) => handleChange('perm_city', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="District" required>
                <input type="text" value={formData.perm_district || ''} onChange={(e) => handleChange('perm_district', e.target.value)} className={inputClass(formErrors.perm_district)} />
              </FormField>
              <FormField label="State">
                <input type="text" value={formData.perm_state || ''} onChange={(e) => handleChange('perm_state', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Country">
                <input type="text" value={formData.perm_country || 'India'} onChange={(e) => handleChange('perm_country', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="PIN Code" required hint="6 digits">
                <input type="text" value={formData.perm_pincode || ''} onChange={(e) => handleChange('perm_pincode', e.target.value.replace(/\D/g, '').slice(0, 6))} className={inputClass(formErrors.perm_pincode)} maxLength="6" />
              </FormField>
              <FormField label="Landmark">
                <input type="text" value={formData.perm_landmark || ''} onChange={(e) => handleChange('perm_landmark', e.target.value)} className={selectClass} />
              </FormField>

              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2 mt-4"><i className="fas fa-map-marker-alt text-orange-600 mr-2"></i>Current Address</h4>
              <div className="md:col-span-3 flex gap-6">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.same_as_permanent || false} onChange={(e) => handleChange('same_as_permanent', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2 text-sm text-gray-700">Same as Permanent Address</span>
                </label>
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.is_hostel || false} onChange={(e) => handleChange('is_hostel', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2 text-sm text-gray-700">Staying in Company Hostel</span>
                </label>
              </div>
              {!formData.same_as_permanent && (
                <>
                  <FormField label="Address Line 1" fullWidth>
                    <input type="text" value={formData.temp_address1 || ''} onChange={(e) => handleChange('temp_address1', e.target.value)} className={selectClass} />
                  </FormField>
                  <FormField label="Address Line 2" fullWidth>
                    <input type="text" value={formData.temp_address2 || ''} onChange={(e) => handleChange('temp_address2', e.target.value)} className={selectClass} />
                  </FormField>
                  <FormField label="Address Line 3" fullWidth>
                    <input type="text" value={formData.temp_address3 || ''} onChange={(e) => handleChange('temp_address3', e.target.value)} className={selectClass} />
                  </FormField>
                  <FormField label="City">
                    <input type="text" value={formData.temp_city || ''} onChange={(e) => handleChange('temp_city', e.target.value)} className={selectClass} />
                  </FormField>
                  <FormField label="District">
                    <input type="text" value={formData.temp_district || ''} onChange={(e) => handleChange('temp_district', e.target.value)} className={selectClass} />
                  </FormField>
                  <FormField label="State">
                    <input type="text" value={formData.temp_state || ''} onChange={(e) => handleChange('temp_state', e.target.value)} className={selectClass} />
                  </FormField>
                  <FormField label="Country">
                    <input type="text" value={formData.temp_country || 'India'} onChange={(e) => handleChange('temp_country', e.target.value)} className={selectClass} />
                  </FormField>
                  <FormField label="Pincode">
                    <input type="text" value={formData.temp_pincode || ''} onChange={(e) => handleChange('temp_pincode', e.target.value)} className={selectClass} maxLength="6" />
                  </FormField>
                  <FormField label="Landmark">
                    <input type="text" value={formData.temp_landmark || ''} onChange={(e) => handleChange('temp_landmark', e.target.value)} className={selectClass} />
                  </FormField>
                </>
              )}

              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2 mt-4"><i className="fas fa-phone text-purple-600 mr-2"></i>Contact Details</h4>
              <FormField label="Mobile Number" required hint="10 digits">
                <input type="tel" value={formData.mobile || ''} onChange={(e) => handleChange('mobile', e.target.value.replace(/\D/g, '').slice(0, 10))} className={inputClass(formErrors.mobile)} maxLength="10" />
              </FormField>
              <FormField label="WhatsApp Number">
                <input type="tel" value={formData.whatsapp || ''} onChange={(e) => handleChange('whatsapp', e.target.value)} className={selectClass} maxLength="10" />
              </FormField>
              <FormField label="Landline">
                <input type="tel" value={formData.landline || ''} onChange={(e) => handleChange('landline', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Email">
                <input type="email" value={formData.email || ''} onChange={(e) => handleChange('email', e.target.value)} className={inputClass(formErrors.email)} />
              </FormField>
            </div>
          )}

          {/* ========== 6. AMENITIES ========== */}
          {!lookupLoading && activeSection === 'amenities' && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2"><i className="fas fa-building text-blue-600 mr-2"></i>Hostel</h4>
              <FormField label="Hostel Availing">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.hostel === true} onChange={(e) => handleChange('hostel', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Availing</span>
                </label>
              </FormField>
              <FormField label="Hostel">
                <select value={formData.hostel_id || ''} onChange={(e) => handleChange('hostel_id', e.target.value)} className={selectClass}>
                  <option value="">Select</option>
                  {lookupData.hostels.map(h => <option key={h.id} value={h.id}>{h.name}</option>)}
                </select>
              </FormField>
              <FormField label="Room ID">
                <input type="text" value={formData.room_id || ''} onChange={(e) => handleChange('room_id', e.target.value)} className={selectClass} />
              </FormField>

              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2 mt-4"><i className="fas fa-utensils text-orange-600 mr-2"></i>Canteen</h4>
              <FormField label="Canteen">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.canteen === true} onChange={(e) => handleChange('canteen', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Availing</span>
                </label>
              </FormField>
              <FormField label="Breakfast">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.breakfast === true} onChange={(e) => handleChange('breakfast', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Yes</span>
                </label>
              </FormField>
              <FormField label="Lunch">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.lunch === true} onChange={(e) => handleChange('lunch', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Yes</span>
                </label>
              </FormField>
              <FormField label="Dinner">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.dinner === true} onChange={(e) => handleChange('dinner', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Yes</span>
                </label>
              </FormField>

              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2 mt-4"><i className="fas fa-bus text-green-600 mr-2"></i>Transport</h4>
              <FormField label="Transport Availing">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.transport === true} onChange={(e) => handleChange('transport', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Availing</span>
                </label>
              </FormField>
              <FormField label="Bus Route">
                <input type="text" value={formData.bus_route || ''} onChange={(e) => handleChange('bus_route', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Bus Fare">
                <input type="number" value={formData.bus_fare || ''} onChange={(e) => handleChange('bus_fare', e.target.value)} className={selectClass} min="0" step="0.01" />
              </FormField>
            </div>
          )}

          {/* ========== 7. EXPERIENCE ========== */}
          {!lookupLoading && activeSection === 'experience' && (
            <div>
              <h4 className="text-lg font-semibold text-gray-800 border-b pb-2 mb-4"><i className="fas fa-briefcase text-blue-600 mr-2"></i>Previous Work Experience</h4>
              <p className="text-sm text-gray-500 mb-4">Add previous employment records.</p>
              {(formData.experience_records || []).map((rec, idx) => (
                <div key={idx} className="grid grid-cols-1 md:grid-cols-6 gap-3 mb-4 p-4 bg-gray-50 rounded-lg border relative">
                  <button type="button" onClick={() => { const updated = [...(formData.experience_records || [])]; updated.splice(idx, 1); handleChange('experience_records', updated); }} className="absolute top-2 right-2 text-red-500 hover:text-red-700" title="Remove">
                    <i className="fas fa-times-circle"></i>
                  </button>
                  <FormField label="Company">
                    <input type="text" value={rec.company || ''} onChange={(e) => { const updated = [...(formData.experience_records || [])]; updated[idx] = { ...rec, company: e.target.value }; handleChange('experience_records', updated); }} className={selectClass} />
                  </FormField>
                  <FormField label="Year From">
                    <input type="text" value={rec.year_from || ''} onChange={(e) => { const updated = [...(formData.experience_records || [])]; updated[idx] = { ...rec, year_from: e.target.value }; handleChange('experience_records', updated); }} className={selectClass} maxLength="4" placeholder="2018" />
                  </FormField>
                  <FormField label="Year To">
                    <input type="text" value={rec.year_to || ''} onChange={(e) => { const updated = [...(formData.experience_records || [])]; updated[idx] = { ...rec, year_to: e.target.value }; handleChange('experience_records', updated); }} className={selectClass} maxLength="4" placeholder="2022" />
                  </FormField>
                  <FormField label="Exp Years">
                    <input type="number" value={rec.exp_years || ''} onChange={(e) => { const updated = [...(formData.experience_records || [])]; updated[idx] = { ...rec, exp_years: e.target.value }; handleChange('experience_records', updated); }} className={selectClass} min="0" step="0.5" />
                  </FormField>
                  <FormField label="Designation">
                    <input type="text" value={rec.designation || ''} onChange={(e) => { const updated = [...(formData.experience_records || [])]; updated[idx] = { ...rec, designation: e.target.value }; handleChange('experience_records', updated); }} className={selectClass} />
                  </FormField>
                  <FormField label="Last Salary">
                    <input type="number" value={rec.last_salary || ''} onChange={(e) => { const updated = [...(formData.experience_records || [])]; updated[idx] = { ...rec, last_salary: e.target.value }; handleChange('experience_records', updated); }} className={selectClass} min="0" />
                  </FormField>
                </div>
              ))}
              <button type="button" onClick={() => handleChange('experience_records', [...(formData.experience_records || []), { company: '', year_from: '', year_to: '', exp_years: '', designation: '', last_salary: '' }])} className="px-4 py-2 bg-blue-50 text-blue-600 border border-blue-200 rounded-lg hover:bg-blue-100">
                <i className="fas fa-plus mr-2"></i>Add Experience Record
              </button>
              {(formData.experience_records || []).length === 0 && <p className="text-gray-400 text-sm mt-2 italic">No experience records added yet.</p>}
            </div>
          )}

          {/* ========== 8. QUALIFICATION ========== */}
          {!lookupLoading && activeSection === 'qualification' && (
            <div>
              <h4 className="text-lg font-semibold text-gray-800 border-b pb-2 mb-4"><i className="fas fa-graduation-cap text-blue-600 mr-2"></i>Education / Qualification</h4>
              <p className="text-sm text-gray-500 mb-4">Add qualifications, certifications, and educational history.</p>
              {(formData.education_records || []).map((rec, idx) => (
                <div key={idx} className="grid grid-cols-1 md:grid-cols-6 gap-3 mb-4 p-4 bg-gray-50 rounded-lg border relative">
                  <button type="button" onClick={() => { const updated = [...(formData.education_records || [])]; updated.splice(idx, 1); handleChange('education_records', updated); }} className="absolute top-2 right-2 text-red-500 hover:text-red-700" title="Remove">
                    <i className="fas fa-times-circle"></i>
                  </button>
                  <FormField label="Qualification">
                    <select value={rec.qualification_id || ''} onChange={(e) => { const updated = [...(formData.education_records || [])]; updated[idx] = { ...rec, qualification_id: e.target.value }; handleChange('education_records', updated); }} className={selectClass}>
                      <option value="">Select</option>
                      {lookupData.qualifications.map(q => <option key={q.id} value={q.id}>{q.name}</option>)}
                    </select>
                  </FormField>
                  <FormField label="Branch/Specialization">
                    <select value={rec.branch_id || ''} onChange={(e) => { const updated = [...(formData.education_records || [])]; updated[idx] = { ...rec, branch_id: e.target.value }; handleChange('education_records', updated); }} className={selectClass}>
                      <option value="">Select</option>
                      {lookupData.qualBranches.map(b => <option key={b.id} value={b.id}>{b.name}</option>)}
                    </select>
                  </FormField>
                  <FormField label="College/School" hint="Type the name (suggestions shown)">
                    <input type="text" list="college-options" value={rec.college_name ?? (lookupData.colleges.find(c => String(c.id) === String(rec.college_id))?.name || '')} onChange={(e) => { const updated = [...(formData.education_records || [])]; updated[idx] = { ...rec, college_name: e.target.value, college_id: '' }; handleChange('education_records', updated); }} className={selectClass} maxLength="200" placeholder="Type college / school name" />
                  </FormField>
                  <FormField label="University/Board" hint="Type the name (suggestions shown)">
                    <input type="text" list="university-options" value={rec.university_name ?? (lookupData.universities.find(u => String(u.id) === String(rec.university_id))?.name || '')} onChange={(e) => { const updated = [...(formData.education_records || [])]; updated[idx] = { ...rec, university_name: e.target.value, university_id: '' }; handleChange('education_records', updated); }} className={selectClass} maxLength="200" placeholder="Type university / board name" />
                  </FormField>
                  <FormField label="Year">
                    <input type="text" value={rec.year_of_completion || ''} onChange={(e) => { const updated = [...(formData.education_records || [])]; updated[idx] = { ...rec, year_of_completion: e.target.value }; handleChange('education_records', updated); }} className={selectClass} maxLength="4" placeholder="2020" />
                  </FormField>
                  <FormField label="Percentage">
                    <input type="number" value={rec.percentage || ''} onChange={(e) => { const updated = [...(formData.education_records || [])]; updated[idx] = { ...rec, percentage: e.target.value }; handleChange('education_records', updated); }} className={selectClass} min="0" max="100" step="0.1" />
                  </FormField>
                </div>
              ))}
              <datalist id="college-options">{lookupData.colleges.map(c => <option key={c.id} value={c.name} />)}</datalist>
              <datalist id="university-options">{lookupData.universities.map(u => <option key={u.id} value={u.name} />)}</datalist>
              <button type="button" onClick={() => handleChange('education_records', [...(formData.education_records || []), { qualification_id: '', branch_id: '', college_id: '', college_name: '', university_id: '', university_name: '', year_of_completion: '', percentage: '' }])} className="px-4 py-2 bg-blue-50 text-blue-600 border border-blue-200 rounded-lg hover:bg-blue-100">
                <i className="fas fa-plus mr-2"></i>Add Education Record
              </button>
              {(formData.education_records || []).length === 0 && <p className="text-gray-400 text-sm mt-2 italic">No education records added yet.</p>}
            </div>
          )}

          {/* ========== 9. LANGUAGES ========== */}
          {!lookupLoading && activeSection === 'languages' && (
            <div>
              <h4 className="text-lg font-semibold text-gray-800 border-b pb-2 mb-4"><i className="fas fa-language text-blue-600 mr-2"></i>Language Skills</h4>
              <p className="text-sm text-gray-500 mb-4">Add languages the employee can read, write, or speak.</p>
              {(formData.language_records || []).map((rec, idx) => (
                <div key={idx} className="grid grid-cols-1 md:grid-cols-4 gap-3 mb-4 p-4 bg-gray-50 rounded-lg border relative">
                  <button type="button" onClick={() => { const updated = [...(formData.language_records || [])]; updated.splice(idx, 1); handleChange('language_records', updated); }} className="absolute top-2 right-2 text-red-500 hover:text-red-700" title="Remove">
                    <i className="fas fa-times-circle"></i>
                  </button>
                  <FormField label="Language">
                    <select value={rec.language_id || ''} onChange={(e) => { const updated = [...(formData.language_records || [])]; updated[idx] = { ...rec, language_id: e.target.value }; handleChange('language_records', updated); }} className={selectClass}>
                      <option value="">Select</option>
                      {lookupData.languages.map(l => <option key={l.id} value={l.id}>{l.name}</option>)}
                    </select>
                  </FormField>
                  <FormField label="Read">
                    <label className="flex items-center mt-2">
                      <input type="checkbox" checked={rec.read || false} onChange={(e) => { const updated = [...(formData.language_records || [])]; updated[idx] = { ...rec, read: e.target.checked }; handleChange('language_records', updated); }} className={checkboxClass} />
                      <span className="ml-2 text-sm">Yes</span>
                    </label>
                  </FormField>
                  <FormField label="Write">
                    <label className="flex items-center mt-2">
                      <input type="checkbox" checked={rec.write || false} onChange={(e) => { const updated = [...(formData.language_records || [])]; updated[idx] = { ...rec, write: e.target.checked }; handleChange('language_records', updated); }} className={checkboxClass} />
                      <span className="ml-2 text-sm">Yes</span>
                    </label>
                  </FormField>
                  <FormField label="Speak">
                    <label className="flex items-center mt-2">
                      <input type="checkbox" checked={rec.speak || false} onChange={(e) => { const updated = [...(formData.language_records || [])]; updated[idx] = { ...rec, speak: e.target.checked }; handleChange('language_records', updated); }} className={checkboxClass} />
                      <span className="ml-2 text-sm">Yes</span>
                    </label>
                  </FormField>
                </div>
              ))}
              <button type="button" onClick={() => handleChange('language_records', [...(formData.language_records || []), { language_id: '', read: false, write: false, speak: false }])} className="px-4 py-2 bg-blue-50 text-blue-600 border border-blue-200 rounded-lg hover:bg-blue-100">
                <i className="fas fa-plus mr-2"></i>Add Language
              </button>
              {(formData.language_records || []).length === 0 && <p className="text-gray-400 text-sm mt-2 italic">No language records added yet.</p>}
            </div>
          )}

          {/* ========== 10. RESIGN ========== */}
          {!lookupLoading && activeSection === 'resign' && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <h4 className="md:col-span-3 text-lg font-semibold text-gray-800 border-b pb-2"><i className="fas fa-sign-out-alt text-red-600 mr-2"></i>Resignation Details</h4>

              <FormField label="Form No.">
                <input type="text" value={formData.resign_form_no || ''} onChange={(e) => handleChange('resign_form_no', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Date of Inform">
                <input type="date" value={formData.resign_date_of_inform || ''} onChange={(e) => handleChange('resign_date_of_inform', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Notice Period Days">
                <input type="number" value={formData.resign_notice_days || ''} onChange={(e) => handleChange('resign_notice_days', e.target.value)} className={selectClass} min="0" />
              </FormField>

              <FormField label="Resignation Date">
                <input type="date" value={formData.resign_date_of_left || ''} onChange={(e) => handleChange('resign_date_of_left', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Last Working Day">
                <input type="date" value={formData.resign_date_of_leaving || ''} onChange={(e) => handleChange('resign_date_of_leaving', e.target.value)} className={selectClass} />
              </FormField>
              <FormField label="Remark" fullWidth>
                <textarea value={formData.resign_remark || ''} onChange={(e) => handleChange('resign_remark', e.target.value)} className={selectClass} rows="3" placeholder="Reason or notes..."></textarea>
              </FormField>

              <FormField label="F&amp;F Settlement Eligible">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.resign_ff_eligible === true} onChange={(e) => handleChange('resign_ff_eligible', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Yes</span>
                </label>
              </FormField>
              <FormField label="Uniform Returned">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.resign_uniform_debit === true} onChange={(e) => handleChange('resign_uniform_debit', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Yes</span>
                </label>
              </FormField>
              <FormField label="Other Debit &#8377;">
                <input type="number" value={formData.resign_other_debit || ''} onChange={(e) => handleChange('resign_other_debit', e.target.value)} className={selectClass} min="0" step="0.01" />
              </FormField>
              <FormField label="Refund &#8377;">
                <input type="number" value={formData.resign_refund || ''} onChange={(e) => handleChange('resign_refund', e.target.value)} className={selectClass} min="0" step="0.01" />
              </FormField>
            </div>
          )}

          {/* ========== 11. UPDATE LOG ========== */}
          {!lookupLoading && activeSection === 'updatelog' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <h4 className="md:col-span-2 text-lg font-semibold text-gray-800 border-b pb-2"><i className="fas fa-history text-blue-600 mr-2"></i>Lock / Confirm Status</h4>

              <FormField label="Profile Locked">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.lock_status === true} onChange={(e) => handleChange('lock_status', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Locked</span>
                </label>
              </FormField>
              <FormField label="Profile Confirmed">
                <label className="flex items-center">
                  <input type="checkbox" checked={formData.confirm_status === true} onChange={(e) => handleChange('confirm_status', e.target.checked)} className={checkboxClass} />
                  <span className="ml-2">Confirmed</span>
                </label>
              </FormField>

              {formData.created_at && (
                <FormField label="Created At">
                  <input type="text" value={formData.created_at || ''} className={selectClass} readOnly disabled />
                </FormField>
              )}
              {formData.updated_at && (
                <FormField label="Updated At">
                  <input type="text" value={formData.updated_at || ''} className={selectClass} readOnly disabled />
                </FormField>
              )}
            </div>
          )}

          {/* ========== 12. SYSTEM / LOGIN ========== */}
          {!lookupLoading && activeSection === 'system' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <h4 className="md:col-span-2 text-lg font-semibold text-gray-800 border-b pb-2"><i className="fas fa-cog text-blue-600 mr-2"></i>System Access &amp; Login</h4>
              {!isEdit && (
                <>
                  <FormField label="Username" hint={`Optional — defaults to emp${formData.employee_id || '<ID>'}`}>
                    <input type="text" value={formData.username || ''} onChange={(e) => handleChange('username', e.target.value)} className={inputClass(formErrors.username)} />
                  </FormField>
                  <FormField label="Password" hint={`Optional — defaults to Ves@${formData.employee_id || '<ID>'}`}>
                    <input type="password" value={formData.password || ''} onChange={(e) => handleChange('password', e.target.value)} className={inputClass(formErrors.password)} minLength="6" />
                  </FormField>
                </>
              )}
              <FormField label="Role" required>
                <select value={formData.role || 'Employee'} onChange={(e) => handleChange('role', e.target.value)} className={selectClass}>
                  <option value="Employee">Employee</option>
                  <option value="HR">HR</option>
                  <option value="Admin">Admin</option>
                </select>
              </FormField>
              <FormField label="Leave Balance">
                <input type="number" value={formData.leave_balance || 12} onChange={(e) => handleChange('leave_balance', e.target.value)} className={selectClass} min="0" />
              </FormField>
              <FormField label="Remarks" fullWidth>
                <textarea value={formData.remarks || ''} onChange={(e) => handleChange('remarks', e.target.value)} className={selectClass} rows="3" placeholder="Any additional notes..."></textarea>
              </FormField>
            </div>
          )}
        </form>

        {/* Footer */}
        <div className="px-6 py-4 bg-gray-50 border-t flex items-center justify-between flex-shrink-0">
          <button type="button" onClick={() => { const i = sections.findIndex(s => s.id === activeSection); if (i > 0) { setActiveSection(sections[i - 1].id); setTimeout(() => formContentRef.current?.scrollTo(0, 0), 0); } }} disabled={sections.findIndex(s => s.id === activeSection) === 0} className="px-4 py-2 border border-gray-300 rounded-md text-gray-700 hover:bg-gray-50 disabled:opacity-50">
            <i className="fas fa-arrow-left mr-2"></i>Previous
          </button>
          <div className="flex gap-3">
            <button type="button" onClick={onClose} className="px-4 py-2 border border-gray-300 rounded-md text-gray-700 hover:bg-gray-50">Cancel</button>
            {sections.findIndex(s => s.id === activeSection) === sections.length - 1 ? (
              <button type="submit" onClick={onSubmit} disabled={submitLoading} className="px-6 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700 disabled:opacity-50">
                {submitLoading ? <><i className="fas fa-spinner fa-spin mr-2"></i>{isEdit ? 'Updating...' : 'Creating...'}</> : <><i className="fas fa-save mr-2"></i>{isEdit ? 'Update Employee' : 'Create Employee'}</>}
              </button>
            ) : (
              <button type="button" onClick={() => { const i = sections.findIndex(s => s.id === activeSection); if (i < sections.length - 1) { setActiveSection(sections[i + 1].id); setTimeout(() => formContentRef.current?.scrollTo(0, 0), 0); } }} className="px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700">
                Next<i className="fas fa-arrow-right ml-2"></i>
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export const ViewEmployeeModal = ({ show, employee, onClose }) => {
  if (!show || !employee) return null;
  return (
    <div className="fixed inset-0 bg-gray-600 bg-opacity-50 overflow-y-auto h-full w-full z-[100] flex items-center justify-center p-4">
      <div className="relative bg-white rounded-lg shadow-xl max-w-3xl w-full">
        <div className="bg-gradient-to-r from-blue-600 to-purple-600 px-6 py-4 flex items-center justify-between">
          <h3 className="text-xl font-semibold text-white"><i className="fas fa-user mr-2"></i>Employee Details</h3>
          <button onClick={onClose} className="text-white hover:text-gray-200"><i className="fas fa-times text-xl"></i></button>
        </div>
        <div className="p-6 grid grid-cols-2 gap-4">
          <div><label className="text-sm text-gray-500">Employee ID</label><p className="font-medium">{employee.employee_id}</p></div>
          <div><label className="text-sm text-gray-500">Full Name</label><p className="font-medium">{employee.full_name}</p></div>
          <div><label className="text-sm text-gray-500">Email</label><p>{employee.email}</p></div>
          <div><label className="text-sm text-gray-500">Department</label><p>{employee.department || 'N/A'}</p></div>
          <div><label className="text-sm text-gray-500">Designation</label><p>{employee.position || 'N/A'}</p></div>
          <div><label className="text-sm text-gray-500">Status</label><span className={`px-2 py-1 text-xs rounded-full ${employee.is_active ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'}`}>{employee.is_active ? 'Active' : 'Inactive'}</span></div>
          <div><label className="text-sm text-gray-500">Mobile</label><p>{employee.mobile || 'N/A'}</p></div>
          <div><label className="text-sm text-gray-500">Date of Joining</label><p>{employee.hire_date || 'N/A'}</p></div>
          <div><label className="text-sm text-gray-500">Branch</label><p>{employee.branch || 'N/A'}</p></div>
          <div><label className="text-sm text-gray-500">Division</label><p>{employee.division || 'N/A'}</p></div>
        </div>
        <div className="px-6 py-4 bg-gray-50 border-t flex justify-end">
          <button onClick={onClose} className="px-4 py-2 bg-gray-600 text-white rounded-md hover:bg-gray-700">Close</button>
        </div>
      </div>
    </div>
  );
};
