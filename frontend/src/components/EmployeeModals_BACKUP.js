import React, { useState } from 'react';

// FormField component moved OUTSIDE to prevent re-renders losing focus
const FormField = ({ label, required, children, fullWidth, hint }) => (
  <div className={fullWidth ? 'md:col-span-2' : ''}>
    <label className="block text-sm font-medium text-gray-700 mb-1">
      {label} {required && <span className="text-red-500">*</span>}
    </label>
    {children}
    {hint && <p className="mt-1 text-xs text-gray-500">{hint}</p>}
  </div>
);

export const AddEditEmployeeModal = ({
  show,
  isEdit,
  formData,
  setFormData,
  formErrors,
  masterData,
  onSubmit,
  onClose,
  submitLoading
}) => {
  const [activeSection, setActiveSection] = useState('personal');


  if (!show) return null;

  const categoryOptions = [
    { value: 'S001', label: 'S001 - Staff' },
    { value: 'W001', label: 'W001 - Worker' },
    { value: 'M001', label: 'M001 - Migrant Worker' },
    { value: 'T001', label: 'T001 - Trainee' }
  ];

  const shiftOptions = [
    { value: '', label: 'None (General Shift)' },
    { value: '1', label: 'Shift 1 (08:00 - 16:00)' },
    { value: '2', label: 'Shift 2 (16:00 - 00:00)' },
    { value: '3', label: 'Shift 3 (00:00 - 08:00)' }
  ];

  const genderOptions = [
    { value: 'M', label: 'Male' },
    { value: 'F', label: 'Female' },
    { value: 'O', label: 'Other' }
  ];

  const salutationOptions = [
    { value: 'Mr', label: 'Mr.' },
    { value: 'Ms', label: 'Ms.' },
    { value: 'Mrs', label: 'Mrs.' },
    { value: 'Dr', label: 'Dr.' }
  ];

  const relationOptions = [
    { value: 'SPOUSE', label: 'Spouse' },
    { value: 'PARENT', label: 'Parent' },
    { value: 'SIBLING', label: 'Sibling' },
    { value: 'CHILD', label: 'Child' },
    { value: 'OTHER', label: 'Other' }
  ];

  const sections = [
    { id: 'personal', label: 'Personal Info', icon: 'fa-user' },
    { id: 'employment', label: 'Employment', icon: 'fa-briefcase' },
    { id: 'payroll', label: 'Payroll & Salary', icon: 'fa-money-bill-wave' },
    { id: 'system', label: 'System Access', icon: 'fa-cog' }
  ];

  const handleChange = (field, value) => {
    setFormData(prev => ({ ...prev, [field]: value }));
  };

  const inputClass = (error) => `w-full px-3 py-2 border rounded-lg focus:ring-2 focus:ring-blue-500 ${error ? 'border-red-500' : 'border-gray-300'}`;
  const selectClass = "w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500";


  return (
    <div className="fixed inset-0 bg-gray-600 bg-opacity-50 overflow-y-auto h-full w-full z-50 flex items-center justify-center p-4">
      <div className="relative bg-white rounded-lg shadow-xl max-w-5xl w-full max-h-[90vh] overflow-hidden flex flex-col">
        {/* Header */}
        <div className="bg-gradient-to-r from-blue-600 to-purple-600 px-6 py-4 flex items-center justify-between">
          <h3 className="text-xl font-semibold text-white">
            <i className={`fas ${isEdit ? 'fa-edit' : 'fa-user-plus'} mr-2`}></i>
            {isEdit ? 'Edit Employee' : 'Add New Employee'}
          </h3>
          <button onClick={onClose} className="text-white hover:text-gray-200">
            <i className="fas fa-times text-xl"></i>
          </button>
        </div>

        {/* Section Tabs */}
        <div className="border-b border-gray-200 bg-gray-50 px-6">
          <nav className="flex space-x-4 overflow-x-auto" aria-label="Sections">
            {sections.map(section => (
              <button
                key={section.id}
                type="button"
                onClick={() => setActiveSection(section.id)}
                className={`py-3 px-4 text-sm font-medium border-b-2 whitespace-nowrap transition ${activeSection === section.id
                  ? 'border-blue-600 text-blue-600'
                  : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                  }`}
              >
                <i className={`fas ${section.icon} mr-2`}></i>
                {section.label}
              </button>
            ))}
          </nav>
        </div>

        {/* Form Content */}
        <form onSubmit={onSubmit} className="flex-1 overflow-y-auto px-6 py-4">

          {/* Personal Information Section */}
          {activeSection === 'personal' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <h4 className="md:col-span-2 text-lg font-semibold text-gray-800 border-b pb-2 mb-2">
                <i className="fas fa-user text-blue-600 mr-2"></i>Personal Information
              </h4>

              <FormField label="Employee ID">
                <input
                  type="text"
                  value={formData.employee_id || 'Auto-generated'}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg bg-gray-100 text-gray-600"
                  disabled
                />
              </FormField>

              <FormField label="Salutation">
                <select
                  value={formData.salutation || 'Mr'}
                  onChange={(e) => handleChange('salutation', e.target.value)}
                  className={selectClass}
                >
                  {salutationOptions.map(opt => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>
              </FormField>

              <FormField label="Full Name" required>
                <input
                  type="text"
                  value={formData.full_name || ''}
                  onChange={(e) => handleChange('full_name', e.target.value)}
                  className={inputClass(formErrors.full_name)}
                  placeholder="Enter full name"
                  required
                />
                {formErrors.full_name && <p className="mt-1 text-sm text-red-600">{formErrors.full_name}</p>}
              </FormField>

              <FormField label="Gender">
                <div className="flex gap-4 py-2">
                  {genderOptions.map(opt => (
                    <label key={opt.value} className="flex items-center cursor-pointer">
                      <input
                        type="radio"
                        name="gender"
                        value={opt.value}
                        checked={formData.gender === opt.value}
                        onChange={(e) => handleChange('gender', e.target.value)}
                        className="mr-2 text-blue-600"
                      />
                      {opt.label}
                    </label>
                  ))}
                </div>
              </FormField>

              <FormField label="Date of Birth">
                <input
                  type="date"
                  value={formData.date_of_birth || ''}
                  onChange={(e) => handleChange('date_of_birth', e.target.value)}
                  className={selectClass}
                />
              </FormField>

              <FormField label="Blood Group">
                <select
                  value={formData.blood_group || ''}
                  onChange={(e) => handleChange('blood_group', e.target.value)}
                  className={selectClass}
                >
                  <option value="">Select Blood Group</option>
                  {(masterData.bloodGroups || []).map(bg => (
                    <option key={bg.id} value={bg.blood_group}>{bg.blood_group}</option>
                  ))}
                </select>
              </FormField>

              <FormField label="Phone">
                <input
                  type="tel"
                  value={formData.phone || ''}
                  onChange={(e) => handleChange('phone', e.target.value)}
                  className={selectClass}
                  placeholder="+91 9876543210"
                />
              </FormField>

              <FormField label="Email" required>
                <input
                  type="email"
                  value={formData.email || ''}
                  onChange={(e) => handleChange('email', e.target.value)}
                  className={inputClass(formErrors.email)}
                  placeholder="employee@company.com"
                  required
                />
                {formErrors.email && <p className="mt-1 text-sm text-red-600">{formErrors.email}</p>}
              </FormField>

              <FormField label="Address" fullWidth>
                <textarea
                  value={formData.address || ''}
                  onChange={(e) => handleChange('address', e.target.value)}
                  className={selectClass}
                  rows="2"
                  placeholder="Full address with city, state, pincode"
                />
              </FormField>

              <FormField label="Emergency Contact Name">
                <input
                  type="text"
                  value={formData.emergency_contact || ''}
                  onChange={(e) => handleChange('emergency_contact', e.target.value)}
                  className={selectClass}
                  placeholder="Emergency contact person"
                />
              </FormField>

              <FormField label="Relation Type">
                <select
                  value={formData.relation_type || ''}
                  onChange={(e) => handleChange('relation_type', e.target.value)}
                  className={selectClass}
                >
                  <option value="">Select Relation</option>
                  {relationOptions.map(opt => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>
              </FormField>
            </div>
          )}

          {/* Employment Details Section */}
          {activeSection === 'employment' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <h4 className="md:col-span-2 text-lg font-semibold text-gray-800 border-b pb-2 mb-2">
                <i className="fas fa-briefcase text-blue-600 mr-2"></i>Employment Details
              </h4>

              <FormField label="Branch">
                <select
                  value={formData.branch || ''}
                  onChange={(e) => handleChange('branch', e.target.value)}
                  className={selectClass}
                >
                  <option value="">Select Branch</option>
                  {(masterData.branches || []).map(b => (
                    <option key={b.id} value={b.name}>{b.name}</option>
                  ))}
                </select>
              </FormField>

              <FormField label="Division">
                <select
                  value={formData.division || ''}
                  onChange={(e) => handleChange('division', e.target.value)}
                  className={selectClass}
                >
                  <option value="">Select Division</option>
                  {(masterData.divisions || []).map(d => (
                    <option key={d.id} value={d.division_name}>{d.division_name}</option>
                  ))}
                </select>
              </FormField>

              <FormField label="Department">
                <select
                  value={formData.department || ''}
                  onChange={(e) => handleChange('department', e.target.value)}
                  className={selectClass}
                >
                  <option value="">Select Department</option>
                  {(masterData.departments || []).map(dept => (
                    <option key={dept.id} value={dept.dept_name}>{dept.dept_name}</option>
                  ))}
                </select>
              </FormField>

              <FormField label="Designation">
                <select
                  value={formData.position || ''}
                  onChange={(e) => handleChange('position', e.target.value)}
                  className={selectClass}
                >
                  <option value="">Select Designation</option>
                  {(masterData.designations || []).map(desig => (
                    <option key={desig.id} value={desig.designation_name}>{desig.designation_name}</option>
                  ))}
                </select>
              </FormField>

              <FormField label="Employee Category" required>
                <select
                  value={formData.employee_category || 'S001'}
                  onChange={(e) => handleChange('employee_category', e.target.value)}
                  className={selectClass}
                >
                  {categoryOptions.map(opt => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>
              </FormField>

              <FormField label="Date of Joining" required>
                <input
                  type="date"
                  value={formData.hire_date || new Date().toISOString().split('T')[0]}
                  onChange={(e) => handleChange('hire_date', e.target.value)}
                  className={selectClass}
                  required
                />
              </FormField>

              <FormField label="Shift">
                <select
                  value={formData.shift || ''}
                  onChange={(e) => handleChange('shift', e.target.value)}
                  className={selectClass}
                >
                  {shiftOptions.map(opt => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>
              </FormField>

              <FormField label="Reporting To">
                <select
                  value={formData.reporting_to || ''}
                  onChange={(e) => handleChange('reporting_to', e.target.value)}
                  className={selectClass}
                >
                  <option value="">Select Manager</option>
                  {/* This would be populated from employee list */}
                </select>
              </FormField>

              <FormField label="Leave Balance">
                <input
                  type="number"
                  value={formData.leave_balance || 12}
                  onChange={(e) => handleChange('leave_balance', parseInt(e.target.value) || 0)}
                  className={selectClass}
                  min="0"
                />
              </FormField>

              <FormField label="Probation Period (Days)">
                <input
                  type="number"
                  value={formData.probation_days || 90}
                  onChange={(e) => handleChange('probation_days', parseInt(e.target.value) || 0)}
                  className={selectClass}
                  min="0"
                />
              </FormField>
            </div>
          )}

          {/* Payroll & Salary Section */}
          {activeSection === 'payroll' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <h4 className="md:col-span-2 text-lg font-semibold text-gray-800 border-b pb-2 mb-2">
                <i className="fas fa-money-bill-wave text-green-600 mr-2"></i>Salary Details
              </h4>

              <FormField label="Basic Salary (Per Day)" hint="Day salary used for payroll calculations">
                <div className="relative">
                  <span className="absolute left-3 top-2 text-gray-500">₹</span>
                  <input
                    type="number"
                    value={formData.day_salary || ''}
                    onChange={(e) => handleChange('day_salary', parseFloat(e.target.value) || 0)}
                    className="w-full pl-8 pr-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                    placeholder="0.00"
                    step="0.01"
                    min="0"
                  />
                </div>
              </FormField>

              <FormField label="Monthly Gross Salary" hint="Calculated: Day Salary × 26">
                <div className="relative">
                  <span className="absolute left-3 top-2 text-gray-500">₹</span>
                  <input
                    type="number"
                    value={formData.salary || (formData.day_salary * 26) || ''}
                    onChange={(e) => handleChange('salary', parseFloat(e.target.value) || 0)}
                    className="w-full pl-8 pr-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500"
                    placeholder="0.00"
                    step="0.01"
                    min="0"
                  />
                </div>
              </FormField>

              <h4 className="md:col-span-2 text-md font-semibold text-gray-700 border-b pb-2 mt-4">
                <i className="fas fa-rupee-sign text-blue-600 mr-2"></i>Salary Components (Earnings)
              </h4>

              <FormField label="Basic & DA">
                <div className="relative">
                  <span className="absolute left-3 top-2 text-gray-500">₹</span>
                  <input
                    type="number"
                    value={formData.basic_da || ''}
                    onChange={(e) => handleChange('basic_da', parseFloat(e.target.value) || 0)}
                    className="w-full pl-8 pr-3 py-2 border border-gray-300 rounded-lg"
                    placeholder="0.00"
                    step="0.01"
                  />
                </div>
              </FormField>

              <FormField label="HRA (House Rent Allowance)">
                <div className="relative">
                  <span className="absolute left-3 top-2 text-gray-500">₹</span>
                  <input
                    type="number"
                    value={formData.hra || ''}
                    onChange={(e) => handleChange('hra', parseFloat(e.target.value) || 0)}
                    className="w-full pl-8 pr-3 py-2 border border-gray-300 rounded-lg"
                    placeholder="0.00"
                    step="0.01"
                  />
                </div>
              </FormField>

              <FormField label="Conveyance Allowance">
                <div className="relative">
                  <span className="absolute left-3 top-2 text-gray-500">₹</span>
                  <input
                    type="number"
                    value={formData.conveyance || ''}
                    onChange={(e) => handleChange('conveyance', parseFloat(e.target.value) || 0)}
                    className="w-full pl-8 pr-3 py-2 border border-gray-300 rounded-lg"
                    placeholder="0.00"
                    step="0.01"
                  />
                </div>
              </FormField>

              <FormField label="Special Allowance">
                <div className="relative">
                  <span className="absolute left-3 top-2 text-gray-500">₹</span>
                  <input
                    type="number"
                    value={formData.special_allowance || ''}
                    onChange={(e) => handleChange('special_allowance', parseFloat(e.target.value) || 0)}
                    className="w-full pl-8 pr-3 py-2 border border-gray-300 rounded-lg"
                    placeholder="0.00"
                    step="0.01"
                  />
                </div>
              </FormField>

              <FormField label="Medical Allowance">
                <div className="relative">
                  <span className="absolute left-3 top-2 text-gray-500">₹</span>
                  <input
                    type="number"
                    value={formData.medical || ''}
                    onChange={(e) => handleChange('medical', parseFloat(e.target.value) || 0)}
                    className="w-full pl-8 pr-3 py-2 border border-gray-300 rounded-lg"
                    placeholder="0.00"
                    step="0.01"
                  />
                </div>
              </FormField>

              <FormField label="Other Allowance">
                <div className="relative">
                  <span className="absolute left-3 top-2 text-gray-500">₹</span>
                  <input
                    type="number"
                    value={formData.other_allowance || ''}
                    onChange={(e) => handleChange('other_allowance', parseFloat(e.target.value) || 0)}
                    className="w-full pl-8 pr-3 py-2 border border-gray-300 rounded-lg"
                    placeholder="0.00"
                    step="0.01"
                  />
                </div>
              </FormField>

              <h4 className="md:col-span-2 text-md font-semibold text-gray-700 border-b pb-2 mt-4">
                <i className="fas fa-file-invoice text-red-600 mr-2"></i>Statutory Deductions
              </h4>

              <FormField label="PF Applicable">
                <div className="flex items-center gap-4 py-2">
                  <label className="relative inline-flex items-center cursor-pointer">
                    <input
                      type="checkbox"
                      checked={formData.pf_applicable !== false}
                      onChange={(e) => handleChange('pf_applicable', e.target.checked)}
                      className="sr-only peer"
                    />
                    <div className="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-blue-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-blue-600"></div>
                    <span className="ml-3 text-sm font-medium text-gray-700">
                      {formData.pf_applicable !== false ? 'Yes - PF will be deducted' : 'No - No PF deduction'}
                    </span>
                  </label>
                </div>
              </FormField>

              <FormField label="ESI Applicable">
                <div className="flex items-center gap-4 py-2">
                  <label className="relative inline-flex items-center cursor-pointer">
                    <input
                      type="checkbox"
                      checked={formData.esi_applicable !== false}
                      onChange={(e) => handleChange('esi_applicable', e.target.checked)}
                      className="sr-only peer"
                    />
                    <div className="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-blue-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-blue-600"></div>
                    <span className="ml-3 text-sm font-medium text-gray-700">
                      {formData.esi_applicable !== false ? 'Yes - ESI will be deducted' : 'No - No ESI deduction'}
                    </span>
                  </label>
                </div>
              </FormField>

              <FormField label="Professional Tax Applicable">
                <div className="flex items-center gap-4 py-2">
                  <label className="relative inline-flex items-center cursor-pointer">
                    <input
                      type="checkbox"
                      checked={formData.pt_applicable !== false}
                      onChange={(e) => handleChange('pt_applicable', e.target.checked)}
                      className="sr-only peer"
                    />
                    <div className="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-blue-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-blue-600"></div>
                    <span className="ml-3 text-sm font-medium text-gray-700">
                      {formData.pt_applicable !== false ? 'Yes - PT will be deducted' : 'No - No PT deduction'}
                    </span>
                  </label>
                </div>
              </FormField>

              <FormField label="TDS Applicable">
                <div className="flex items-center gap-4 py-2">
                  <label className="relative inline-flex items-center cursor-pointer">
                    <input
                      type="checkbox"
                      checked={formData.tds_applicable === true}
                      onChange={(e) => handleChange('tds_applicable', e.target.checked)}
                      className="sr-only peer"
                    />
                    <div className="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-blue-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-blue-600"></div>
                    <span className="ml-3 text-sm font-medium text-gray-700">
                      {formData.tds_applicable === true ? 'Yes - TDS will be deducted' : 'No - No TDS deduction'}
                    </span>
                  </label>
                </div>
              </FormField>

              <h4 className="md:col-span-2 text-md font-semibold text-gray-700 border-b pb-2 mt-4">
                <i className="fas fa-landmark text-purple-600 mr-2"></i>Bank & Payment Details
              </h4>

              <FormField label="Bank Name">
                <input
                  type="text"
                  value={formData.bank_name || ''}
                  onChange={(e) => handleChange('bank_name', e.target.value)}
                  className={selectClass}
                  placeholder="Enter bank name"
                />
              </FormField>

              <FormField label="Account Number">
                <input
                  type="text"
                  value={formData.account_number || ''}
                  onChange={(e) => handleChange('account_number', e.target.value)}
                  className={selectClass}
                  placeholder="Enter account number"
                />
              </FormField>

              <FormField label="IFSC Code">
                <input
                  type="text"
                  value={formData.ifsc_code || ''}
                  onChange={(e) => handleChange('ifsc_code', e.target.value.toUpperCase())}
                  className={selectClass}
                  placeholder="e.g., SBIN0001234"
                />
              </FormField>

              <FormField label="PAN Number" hint="10-character alphanumeric">
                <input
                  type="text"
                  value={formData.pan_number || ''}
                  onChange={(e) => handleChange('pan_number', e.target.value.toUpperCase())}
                  className={selectClass}
                  placeholder="e.g., ABCDE1234F"
                  maxLength="10"
                />
              </FormField>

              <FormField label="Aadhaar Number" hint="12-digit unique ID">
                <input
                  type="text"
                  value={formData.aadhaar_number || ''}
                  onChange={(e) => {
                    const value = e.target.value.replace(/\D/g, '').slice(0, 12);
                    handleChange('aadhaar_number', value);
                  }}
                  className={selectClass}
                  placeholder="Enter 12-digit Aadhaar"
                  maxLength="12"
                />
              </FormField>

              <FormField label="UAN (Universal Account Number)" hint="For PF account">
                <input
                  type="text"
                  value={formData.uan_number || ''}
                  onChange={(e) => handleChange('uan_number', e.target.value)}
                  className={selectClass}
                  placeholder="UAN Number"
                />
              </FormField>

              <FormField label="PF Number">
                <input
                  type="text"
                  value={formData.pf_number || ''}
                  onChange={(e) => handleChange('pf_number', e.target.value)}
                  className={selectClass}
                  placeholder="PF Number"
                />
              </FormField>


              <FormField label="ESI Number">
                <input
                  type="text"
                  value={formData.esi_number || ''}
                  onChange={(e) => handleChange('esi_number', e.target.value)}
                  className={selectClass}
                  placeholder="ESI Number"
                />
              </FormField>

              <FormField label="Cost Center">
                <input
                  type="text"
                  value={formData.cost_center || ''}
                  onChange={(e) => handleChange('cost_center', e.target.value)}
                  className={selectClass}
                  placeholder="Cost center for accounting"
                />
              </FormField>

              <FormField label="Payment Mode">
                <select
                  value={formData.payment_mode || 'bank'}
                  onChange={(e) => handleChange('payment_mode', e.target.value)}
                  className={selectClass}
                >
                  <option value="bank">Bank Transfer</option>
                  <option value="cash">Cash</option>
                  <option value="cheque">Cheque</option>
                </select>
              </FormField>
            </div>
          )}

          {/* System Access Section */}
          {activeSection === 'system' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <h4 className="md:col-span-2 text-lg font-semibold text-gray-800 border-b pb-2 mb-2">
                <i className="fas fa-cog text-blue-600 mr-2"></i>System Access & Login
              </h4>

              {!isEdit && (
                <>
                  <FormField label="Username" required hint="Used for employee login">
                    <input
                      type="text"
                      value={formData.username || ''}
                      onChange={(e) => handleChange('username', e.target.value)}
                      className={inputClass(formErrors.username)}
                      placeholder="Enter username"
                      required
                    />
                    {formErrors.username && <p className="mt-1 text-sm text-red-600">{formErrors.username}</p>}
                  </FormField>

                  <FormField label="Password" required hint="Minimum 6 characters">
                    <input
                      type="password"
                      value={formData.password || ''}
                      onChange={(e) => handleChange('password', e.target.value)}
                      className={inputClass(formErrors.password)}
                      placeholder="Create password"
                      minLength="6"
                      required
                    />
                    {formErrors.password && <p className="mt-1 text-sm text-red-600">{formErrors.password}</p>}
                  </FormField>
                </>
              )}

              <FormField label="Account Status">
                <div className="flex items-center gap-4 py-2">
                  <label className="relative inline-flex items-center cursor-pointer">
                    <input
                      type="checkbox"
                      checked={formData.is_active !== false}
                      onChange={(e) => handleChange('is_active', e.target.checked)}
                      className="sr-only peer"
                    />
                    <div className="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-green-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-green-600"></div>
                    <span className="ml-3 text-sm font-medium text-gray-700">
                      {formData.is_active !== false ? 'Active' : 'Inactive'}
                    </span>
                  </label>
                </div>
              </FormField>

              <FormField label="Role">
                <select
                  value={formData.role || 'Employee'}
                  onChange={(e) => handleChange('role', e.target.value)}
                  className={selectClass}
                >
                  <option value="Employee">Employee</option>
                  <option value="HR">HR</option>
                  <option value="Admin">Admin</option>
                </select>
              </FormField>

              {!isEdit && (
                <div className="md:col-span-2 mt-4 p-4 bg-amber-50 border border-amber-200 rounded-lg">
                  <p className="text-sm text-amber-800">
                    <i className="fas fa-exclamation-triangle mr-2"></i>
                    <strong>Important:</strong> After creating the employee, credentials will be displayed.
                    Please save them and provide to the employee manually.
                  </p>
                </div>
              )}
            </div>
          )}
        </form>

        {/* Footer */}
        <div className="border-t border-gray-200 px-6 py-4 bg-gray-50 flex justify-between items-center">
          <div className="text-sm text-gray-500">
            {activeSection === 'personal' && 'Step 1 of 4 - Personal Information'}
            {activeSection === 'employment' && 'Step 2 of 4 - Employment Details'}
            {activeSection === 'payroll' && 'Step 3 of 4 - Payroll & Salary'}
            {activeSection === 'system' && 'Step 4 of 4 - System Access'}
          </div>
          <div className="flex gap-3">
            <button
              type="button"
              onClick={onClose}
              className="px-6 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
            >
              Cancel
            </button>

            {/* Previous Button - Show on all steps except first */}
            {activeSection !== 'personal' && (
              <button
                type="button"
                onClick={() => {
                  if (activeSection === 'employment') setActiveSection('personal');
                  else if (activeSection === 'payroll') setActiveSection('employment');
                  else if (activeSection === 'system') setActiveSection('payroll');
                }}
                className="px-6 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50 flex items-center gap-2"
              >
                <i className="fas fa-arrow-left"></i> Previous
              </button>
            )}

            {/* Next Button - Show on all steps except last */}
            {activeSection !== 'system' && (
              <button
                type="button"
                onClick={() => {
                  if (activeSection === 'personal') setActiveSection('employment');
                  else if (activeSection === 'employment') setActiveSection('payroll');
                  else if (activeSection === 'payroll') setActiveSection('system');
                }}
                className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 flex items-center gap-2"
              >
                Next <i className="fas fa-arrow-right"></i>
              </button>
            )}

            {/* Create/Update Button - Show only on last step */}
            {activeSection === 'system' && (
              <button
                type="button"
                onClick={onSubmit}
                disabled={submitLoading}
                className="px-6 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-50 flex items-center gap-2"
              >
                {submitLoading ? (
                  <><i className="fas fa-spinner fa-spin"></i> Saving...</>
                ) : (
                  <><i className="fas fa-check"></i> {isEdit ? 'Update' : 'Create'} Employee</>
                )}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export const ViewEmployeeModal = ({ show, employee, onClose }) => {
  const [generatingCredentials, setGeneratingCredentials] = useState(false);
  const [credentials, setCredentials] = useState(null);

  if (!show || !employee) return null;

  const hasCredentials = employee.username && employee.password_hash;

  const handleGenerateCredentials = async () => {
    if (!window.confirm(`Generate login credentials for ${employee.full_name}?`)) {
      return;
    }

    setGeneratingCredentials(true);
    try {
      const token = localStorage.getItem('ves_token');
      const response = await fetch(`http://localhost:5000/api/hr/employees/${employee.employee_id}/credentials`, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({})
      });

      if (response.ok) {
        const data = await response.json();
        setCredentials(data);
        employee.username = data.username;
        employee.password_hash = 'generated';
        alert('Credentials generated successfully!');
      } else {
        const error = await response.json();
        alert(`Failed to generate credentials: ${error.error || 'Unknown error'}`);
      }
    } catch (error) {
      console.error('Error generating credentials:', error);
      alert('Failed to generate credentials. Please try again.');
    } finally {
      setGeneratingCredentials(false);
    }
  };

  const InfoRow = ({ label, value }) => (
    <div className="py-2 border-b border-gray-100">
      <dt className="text-xs font-medium text-gray-500">{label}</dt>
      <dd className="text-sm text-gray-900 mt-0.5">{value || '-'}</dd>
    </div>
  );

  return (
    <div className="fixed inset-0 bg-gray-600 bg-opacity-50 overflow-y-auto h-full w-full z-50 flex items-center justify-center p-4">
      <div className="relative bg-white rounded-lg shadow-xl max-w-4xl w-full max-h-[90vh] overflow-y-auto">
        <div className="sticky top-0 bg-gradient-to-r from-blue-600 to-purple-600 px-6 py-4 flex items-center justify-between">
          <h3 className="text-xl font-semibold text-white">
            <i className="fas fa-user mr-2"></i>Employee Details
          </h3>
          <button onClick={onClose} className="text-white hover:text-gray-200">
            <i className="fas fa-times text-xl"></i>
          </button>
        </div>

        <div className="px-6 py-4">
          {/* Header with Avatar */}
          <div className="flex items-center mb-6 pb-6 border-b border-gray-200">
            <div className="flex-shrink-0 h-20 w-20 rounded-full bg-gradient-to-br from-blue-500 to-purple-600 flex items-center justify-center">
              <span className="text-3xl font-bold text-white">
                {employee.full_name?.charAt(0) || '?'}
              </span>
            </div>
            <div className="ml-6">
              <h4 className="text-2xl font-bold text-gray-900">{employee.full_name}</h4>
              <p className="text-sm text-gray-500 mt-1">{employee.position || 'No designation'} | {employee.department || 'No department'}</p>
              <span className={`mt-2 inline-flex px-3 py-1 text-xs font-semibold rounded-full ${employee.is_active ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'}`}>
                {employee.is_active ? 'Active' : 'Inactive'}
              </span>
            </div>
          </div>

          {/* Info Grid */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {/* Personal */}
            <div className="bg-gray-50 rounded-lg p-4">
              <h5 className="text-sm font-semibold text-gray-700 mb-3 flex items-center">
                <i className="fas fa-user text-blue-600 mr-2"></i>Personal
              </h5>
              <InfoRow label="Employee ID" value={employee.employee_id} />
              <InfoRow label="Email" value={employee.email} />
              <InfoRow label="Phone" value={employee.phone} />
              <InfoRow label="DOB" value={employee.date_of_birth} />
              <InfoRow label="Blood Group" value={employee.blood_group} />
            </div>

            {/* Employment */}
            <div className="bg-gray-50 rounded-lg p-4">
              <h5 className="text-sm font-semibold text-gray-700 mb-3 flex items-center">
                <i className="fas fa-briefcase text-blue-600 mr-2"></i>Employment
              </h5>
              <InfoRow label="Category" value={employee.employee_category} />
              <InfoRow label="Shift" value={employee.shift ? `Shift ${employee.shift}` : 'General'} />
              <InfoRow label="Hire Date" value={employee.hire_date} />
              <InfoRow label="Leave Balance" value={`${employee.leave_balance || 0} days`} />
              <InfoRow label="Branch" value={employee.branch} />
            </div>

            {/* Payroll */}
            <div className="bg-gray-50 rounded-lg p-4">
              <h5 className="text-sm font-semibold text-gray-700 mb-3 flex items-center">
                <i className="fas fa-money-bill-wave text-green-600 mr-2"></i>Payroll
              </h5>
              <InfoRow label="Salary" value={employee.salary ? `₹${employee.salary.toLocaleString()}` : '-'} />
              <InfoRow label="PF" value={employee.pf_applicable !== false ? 'Applicable' : 'Not Applicable'} />
              <InfoRow label="ESI" value={employee.esi_applicable !== false ? 'Applicable' : 'Not Applicable'} />
              <InfoRow label="Bank" value={employee.bank_name} />
              <InfoRow label="Account" value={employee.account_number ? `****${employee.account_number.slice(-4)}` : '-'} />
            </div>
          </div>

          {/* Credentials Section */}
          <div className="mt-6 border-t border-gray-200 pt-6">
            <h4 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
              <i className="fas fa-key text-blue-600"></i>
              Login Credentials
            </h4>

            {hasCredentials || credentials ? (
              <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-xs font-medium text-blue-700 mb-1">Username</p>
                    <p className="text-sm font-mono font-semibold text-blue-900 select-all">
                      {credentials?.username || employee.username}
                    </p>
                  </div>
                  <button
                    onClick={() => {
                      navigator.clipboard.writeText(credentials?.username || employee.username);
                      alert('Username copied!');
                    }}
                    className="px-3 py-1 text-xs bg-blue-600 text-white rounded hover:bg-blue-700"
                  >
                    Copy
                  </button>
                </div>
              </div>
            ) : (
              <div className="bg-gray-50 border border-gray-300 rounded-lg p-4">
                <p className="text-sm text-gray-600 mb-3">
                  No login credentials generated yet.
                </p>
                <button
                  onClick={handleGenerateCredentials}
                  disabled={generatingCredentials}
                  className="px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-50 flex items-center gap-2"
                >
                  {generatingCredentials ? (
                    <><i className="fas fa-spinner fa-spin"></i> Generating...</>
                  ) : (
                    <><i className="fas fa-plus"></i> Generate Credentials</>
                  )}
                </button>
              </div>
            )}
          </div>

          <div className="mt-6 flex justify-end border-t border-gray-200 pt-4">
            <button
              onClick={onClose}
              className="px-6 py-2 bg-gray-600 text-white rounded-lg hover:bg-gray-700"
            >
              Close
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
