import React, { useState, useEffect, useCallback } from 'react';
import apiClient from '../utils/apiClient';

// Category-wise salary reports (HR doc 29-05-2026): 5 categories, OT for all but Management.
const SALARY_REPORTS = [
  { id: 'management_salary', label: 'Management Salary', icon: 'fa-user-tie' },
  { id: 'naps_salary', label: 'NAPS Trainee Salary', icon: 'fa-user-graduate' },
  { id: 'naps_ot', label: 'NAPS Trainee OT', icon: 'fa-clock' },
  { id: 'staff_salary', label: 'Staff Salary', icon: 'fa-id-badge' },
  { id: 'staff_ot', label: 'Staff OT', icon: 'fa-user-clock' },
  { id: 'trainee_salary', label: 'Trainee Salary', icon: 'fa-graduation-cap' },
  { id: 'trainee_ot', label: 'Trainee OT', icon: 'fa-stopwatch' },
  { id: 'workmen_salary', label: 'Workmen Salary', icon: 'fa-hard-hat' },
  { id: 'workmen_ot', label: 'Workmen OT', icon: 'fa-business-time' },
];

const OFFROLL_REPORTS = [];

const STATUTORY_REPORTS = [
  { id: 'pf_ecr', label: 'PF ECR', icon: 'fa-file-contract' },
  { id: 'esi_contribution', label: 'ESI Contribution', icon: 'fa-hospital' },
  { id: 'pf_abstract', label: 'PF Abstract', icon: 'fa-chart-pie' },
  { id: 'esi_abstract', label: 'ESI Abstract', icon: 'fa-chart-bar' },
  { id: 'att_incentive', label: 'Att Incentive', icon: 'fa-gift' },
];

const ALL_REPORTS = [...SALARY_REPORTS, ...OFFROLL_REPORTS, ...STATUTORY_REPORTS];
const STATUTORY_IDS = STATUTORY_REPORTS.map(r => r.id);

const MONTH_NAMES = [
  '', 'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December'
];

const SalaryReports = () => {
  const [activeReport, setActiveReport] = useState('management_salary');
  const [year, setYear] = useState(new Date().getFullYear());
  const [month, setMonth] = useState(new Date().getMonth() + 1);
  const [data, setData] = useState([]);
  const [columns, setColumns] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [totalRecords, setTotalRecords] = useState(0);
  const [availablePeriods, setAvailablePeriods] = useState([]);
  const [showOffroll, setShowOffroll] = useState(false);

  // Fetch available periods on mount
  useEffect(() => {
    const fetchPeriods = async () => {
      try {
        const res = await apiClient.get('/api/salary-reports/available-periods');
        setAvailablePeriods(res.data.periods || []);
      } catch (e) {
        console.error('Failed to fetch periods:', e);
      }
    };
    fetchPeriods();
  }, []);

  // Fetch report data - route to correct API based on report type
  const isStatutory = STATUTORY_IDS.includes(activeReport);
  const fetchReport = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const endpoint = STATUTORY_IDS.includes(activeReport)
        ? '/api/statutory-reports'
        : '/api/salary-reports';
      const res = await apiClient.get(endpoint, {
        params: { report_type: activeReport, year, month }
      });
      setColumns(res.data.columns || []);
      setData(res.data.data || []);
      setTotalRecords(res.data.total_records || 0);
    } catch (e) {
      const msg = e.response?.data?.error || e.message || 'Failed to fetch report';
      setError(msg);
      setData([]);
      setColumns([]);
    } finally {
      setLoading(false);
    }
  }, [activeReport, year, month]);

  // Auto-fetch when filters change
  useEffect(() => {
    fetchReport();
  }, [fetchReport]);

  // CSV export
  const exportCSV = () => {
    if (!data.length || !columns.length) return;

    const reportLabel = ALL_REPORTS.find(r => r.id === activeReport)?.label || activeReport;
    const csvRows = [columns.join(',')];

    data.forEach(row => {
      const vals = columns.map(col => {
        const v = row[col];
        const str = v === null || v === undefined ? '' : String(v);
        // Escape commas and quotes
        return str.includes(',') || str.includes('"') ? `"${str.replace(/"/g, '""')}"` : str;
      });
      csvRows.push(vals.join(','));
    });

    const blob = new Blob([csvRows.join('\n')], { type: 'text/csv' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${reportLabel.replace(/\s+/g, '_')}_${MONTH_NAMES[month]}_${year}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  };

  // Format numeric values with Indian locale
  const formatValue = (val, colName) => {
    if (val === null || val === undefined || val === '') return '-';
    if (typeof val === 'number') {
      const moneyKeys = ['Salary', 'Pay', 'Earn', 'BA', 'HRA', 'OA', 'WA', 'Ded', 'EPF', 'ESI', 'Ptax', 'TDS', 'Adv', 'Canteen', 'Uniform', 'Room', 'LWF', 'Allowance', 'HBA', 'HHRA', 'HOA', 'HWA', 'OTPay', 'Wages', 'Contribution', 'Remitted', 'Diff', 'PF', 'EDLI', 'VPF', 'Admin', 'Gross'];
      const isMoney = moneyKeys.some(k => colName.includes(k));
      if (isMoney) {
        return val === 0 ? '-' : new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(val);
      }
      return val === 0 ? '-' : val;
    }
    return val;
  };

  // Compute available years
  const years = [...new Set(availablePeriods.map(p => p.year))].sort((a, b) => b - a);
  if (!years.includes(year)) years.unshift(year);

  return (
    <div>
      {/* Header */}
      <div
        className="rounded-lg p-6 mb-6 text-white"
        style={{ background: 'linear-gradient(135deg, #4169E1 0%, #6366F1 50%, #8B5CF6 100%)' }}
      >
        <div className="flex justify-between items-center flex-wrap gap-4">
          <div>
            <h2 className="text-2xl font-bold mb-1">
              <i className={`fas ${isStatutory ? 'fa-landmark' : 'fa-file-invoice-dollar'} mr-3`}></i>
              {isStatutory ? 'Statutory Reports' : 'Salary Reports'}
            </h2>
            <p className="text-blue-100">
              Deeproots {isStatutory ? 'statutory' : 'salary'} data &mdash; {MONTH_NAMES[month]} {year}
            </p>
          </div>
          <div className="flex gap-2">
            <button
              onClick={fetchReport}
              disabled={loading}
              className="px-4 py-2 bg-white/20 rounded-lg hover:bg-white/30 transition font-medium disabled:opacity-50"
            >
              <i className={`fas fa-sync-alt mr-2 ${loading ? 'animate-spin' : ''}`}></i>
              Refresh
            </button>
            <button
              onClick={exportCSV}
              disabled={!data.length}
              className="px-4 py-2 bg-white/20 rounded-lg hover:bg-white/30 transition font-medium disabled:opacity-50"
            >
              <i className="fas fa-download mr-2"></i>Export CSV
            </button>
          </div>
        </div>
      </div>

      {/* Filters */}
      <div className="bg-white rounded-lg shadow-md p-4 mb-6">
        <div className="flex flex-wrap gap-4 items-end">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Year</label>
            <select
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
              className="px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            >
              {years.map(y => (
                <option key={y} value={y}>{y}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Month</label>
            <select
              value={month}
              onChange={(e) => setMonth(Number(e.target.value))}
              className="px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            >
              {MONTH_NAMES.slice(1).map((m, i) => (
                <option key={i + 1} value={i + 1}>{m}</option>
              ))}
            </select>
          </div>
          <div className="text-sm text-gray-500 self-end pb-2">
            <i className="fas fa-info-circle mr-1"></i>
            {totalRecords} records found
            <span
              onDoubleClick={() => setShowOffroll(prev => !prev)}
              className="inline-block w-3 h-3 ml-2 cursor-default select-none"
              title=""
              style={{ opacity: 0.15 }}
            >&#9679;</span>
          </div>
        </div>
      </div>

      {/* Report Type Sub-tabs */}
      <div className="bg-white rounded-t-lg shadow-md border-b">
        <div className="flex overflow-x-auto">
          {SALARY_REPORTS.map(report => (
            <button
              key={report.id}
              onClick={() => setActiveReport(report.id)}
              className={`px-4 py-3 text-sm font-medium whitespace-nowrap border-b-2 transition-all ${
                activeReport === report.id
                  ? 'border-indigo-600 text-indigo-600 bg-indigo-50'
                  : 'border-transparent text-gray-500 hover:text-gray-700 hover:bg-gray-50'
              }`}
            >
              <i className={`fas ${report.icon} mr-2`}></i>
              {report.label}
            </button>
          ))}
          {/* Off Roll tabs - hidden by default, toggle with hidden button */}
          {showOffroll && OFFROLL_REPORTS.map(report => (
            <button
              key={report.id}
              onClick={() => setActiveReport(report.id)}
              className={`px-4 py-3 text-sm font-medium whitespace-nowrap border-b-2 transition-all ${
                activeReport === report.id
                  ? 'border-rose-600 text-rose-600 bg-rose-50'
                  : 'border-transparent text-gray-500 hover:text-gray-700 hover:bg-gray-50'
              }`}
            >
              <i className={`fas ${report.icon} mr-2`}></i>
              {report.label}
            </button>
          ))}
          {/* Separator */}
          <div className="flex items-center px-2">
            <div className="w-px h-6 bg-gray-300"></div>
          </div>
          {STATUTORY_REPORTS.map(report => (
            <button
              key={report.id}
              onClick={() => setActiveReport(report.id)}
              className={`px-4 py-3 text-sm font-medium whitespace-nowrap border-b-2 transition-all ${
                activeReport === report.id
                  ? 'border-emerald-600 text-emerald-600 bg-emerald-50'
                  : 'border-transparent text-gray-500 hover:text-gray-700 hover:bg-gray-50'
              }`}
            >
              <i className={`fas ${report.icon} mr-2`}></i>
              {report.label}
            </button>
          ))}
        </div>
      </div>

      {/* Data Table */}
      <div className="bg-white rounded-b-lg shadow-md">
        {loading ? (
          <div className="flex items-center justify-center py-20">
            <div className="text-center">
              <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-indigo-600 mx-auto mb-4"></div>
              <p className="text-gray-500">Loading salary report...</p>
            </div>
          </div>
        ) : error ? (
          <div className="flex items-center justify-center py-20">
            <div className="text-center">
              <i className="fas fa-exclamation-triangle text-4xl text-red-400 mb-4"></i>
              <p className="text-red-600 font-medium">{error}</p>
              <button
                onClick={fetchReport}
                className="mt-4 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition"
              >
                <i className="fas fa-redo mr-2"></i>Try Again
              </button>
            </div>
          </div>
        ) : data.length === 0 ? (
          <div className="flex items-center justify-center py-20">
            <div className="text-center">
              <i className="fas fa-folder-open text-4xl text-gray-300 mb-4"></i>
              <p className="text-gray-500">No salary data for {MONTH_NAMES[month]} {year}</p>
              <p className="text-gray-400 text-sm mt-1">Try selecting a different month or year</p>
            </div>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-gray-200">
              <thead>
                <tr className="bg-gray-50">
                  {columns.map((col, i) => (
                    <th
                      key={i}
                      className="px-3 py-3 text-left text-xs font-semibold text-gray-600 uppercase tracking-wider whitespace-nowrap sticky top-0 bg-gray-50 border-b-2 border-gray-200"
                    >
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="bg-white divide-y divide-gray-100">
                {data.map((row, rowIdx) => (
                  <tr
                    key={rowIdx}
                    className={`hover:bg-indigo-50/30 transition-colors ${
                      rowIdx % 2 === 0 ? 'bg-white' : 'bg-gray-50/50'
                    }`}
                  >
                    {columns.map((col, colIdx) => (
                      <td
                        key={colIdx}
                        className={`px-3 py-2 text-sm whitespace-nowrap ${
                          col === 'EmpName' || col === 'Category' || col === 'Department' || col === 'Member Name' || col === 'IP Name'
                            ? 'text-gray-900 font-medium'
                            : typeof row[col] === 'number'
                              ? 'text-right text-gray-700 tabular-nums'
                              : 'text-gray-700'
                        } ${col === 'Net Pay' ? 'font-bold text-green-700' : ''}`}
                      >
                        {formatValue(row[col], col)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
              {/* Totals row for numeric columns */}
              {data.length > 0 && (
                <tfoot>
                  <tr className="bg-indigo-50 font-bold border-t-2 border-indigo-200">
                    {columns.map((col, i) => {
                      if (col === 'SNo') return <td key={i} className="px-3 py-3 text-sm"></td>;
                      if (col === 'EmpName' || col === 'Member Name' || col === 'IP Name') return <td key={i} className="px-3 py-3 text-sm text-indigo-700">TOTAL</td>;
                      if (col === 'EmpNo' || col === 'Emp No' || col === 'Member Id' || col === 'UAN' || col === 'IP Number' || col === 'Department') {
                        return <td key={i} className="px-3 py-3 text-sm"></td>;
                      }
                      if (col === 'Category') {
                        return <td key={i} className="px-3 py-3 text-sm text-indigo-700">TOTAL</td>;
                      }
                      // Sum numeric columns
                      const total = data.reduce((sum, row) => {
                        const v = row[col];
                        return sum + (typeof v === 'number' ? v : 0);
                      }, 0);
                      return (
                        <td key={i} className="px-3 py-3 text-sm text-right text-indigo-700 tabular-nums">
                          {total === 0 ? '-' : new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(total)}
                        </td>
                      );
                    })}
                  </tr>
                </tfoot>
              )}
            </table>
          </div>
        )}
      </div>
    </div>
  );
};

export default SalaryReports;
