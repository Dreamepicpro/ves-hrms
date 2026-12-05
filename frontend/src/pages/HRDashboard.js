import React, { useState, useEffect } from 'react';
import { useAuth } from '../contexts/AuthContext';
import EmployeeManagement from '../components/EmployeeManagement';
import ShiftAllocation from '../components/ShiftAllocation';
import AttendanceRegularisation from '../components/AttendanceRegularisation';
import SalaryReports from '../components/SalaryReports';
import BonusModule from '../components/BonusModule';
import AppraisalModule from '../components/AppraisalModule';
import FFSettlement from '../components/FFSettlement';
import ShiftAttendance from '../components/ShiftAttendance';
import DeductionsManager from '../components/DeductionsManager';
import ELEntitlement from '../components/ELEntitlement';
import DailyMealEntry from '../components/DailyMealEntry';
import ExitTracking from '../components/ExitTracking';
import apiClient from '../utils/apiClient';
import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer, Legend, BarChart, Bar, XAxis, YAxis, CartesianGrid } from 'recharts';

const HRDashboard = () => {
  const { user, logout } = useAuth();
  const [activeTab, setActiveTab] = useState('overview');
  const [sessionLocked, setSessionLocked] = useState(false); // Lock UI when session revoked
  const [showLogoutConfirm, setShowLogoutConfirm] = useState(false); // Logout confirmation modal
  const [employees, setEmployees] = useState([]);
  const [attendanceData, setAttendanceData] = useState([]);
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [stats, setStats] = useState({
    totalEmployees: 0,
    presentToday: 0,
    onLeave: 0,
    pendingApprovals: 0
  });

  // Leave Management States
  const [pendingLeaves, setPendingLeaves] = useState([]);
  const [leaveFilter, setLeaveFilter] = useState('Pending');
  const [processingLeave, setProcessingLeave] = useState(null);
  const [rejectModal, setRejectModal] = useState({ show: false, leaveId: null, reason: '' });
  const [approveModal, setApproveModal] = useState({ show: false, leaveId: null, message: '' });
  const [leaveHistoryData, setLeaveHistoryData] = useState([]);

  // Employee Management States
  const [showCreateEmployee, setShowCreateEmployee] = useState(false);
  const [createEmployeeLoading, setCreateEmployeeLoading] = useState(false);
  const [resendingCredentials, setResendingCredentials] = useState(null);
  const [newEmployee, setNewEmployee] = useState({
    employee_id: '',
    full_name: '',
    email: '',
    role: 'Employee',
    department: '',
    designation: '',
    employee_category: 'S001',
    shift: 'General',
    hire_date: new Date().toISOString().split('T')[0]
  });

  // System Settings States
  const [settings, setSettings] = useState({});
  const [settingsLoading, setSettingsLoading] = useState(false);
  const [savingSettings, setSavingSettings] = useState(false);
  const [testingEmail, setTestingEmail] = useState(false);
  const [testEmailAddress, setTestEmailAddress] = useState('');

  // Enhanced Employee Management States
  const [employeeList, setEmployeeList] = useState([]);
  const [employeeListLoading, setEmployeeListLoading] = useState(false);
  const [editEmployeeModal, setEditEmployeeModal] = useState({ show: false, employee: null });
  const [deleteConfirmModal, setDeleteConfirmModal] = useState({ show: false, employee: null });
  const [employeeActionLoading, setEmployeeActionLoading] = useState(null);

  // Attendance Management States
  const [hrAttendance, setHrAttendance] = useState([]);
  const [hrAttendanceLoading, setHrAttendanceLoading] = useState(false);
  const [attendanceSummary, setAttendanceSummary] = useState({ total: 0, present: 0, absent: 0, late: 0, ot_employees: 0, total_ot_hours: 0, total_active_employees: 0 });
  const [attendanceFilters, setAttendanceFilters] = useState({
    date_from: new Date().toISOString().split('T')[0],
    date_to: new Date().toISOString().split('T')[0],
    department: 'all',
    division: 'all',
    search: ''
  });
  const [filterOptions, setFilterOptions] = useState({ departments: [] });
  const [attendanceView, setAttendanceView] = useState('table'); // 'table' or 'chart'
  const [companyAttSubTab, setCompanyAttSubTab] = useState('punch'); // 'punch' or 'shift'
  const [employeeHistoryModal, setEmployeeHistoryModal] = useState({ show: false, employee: null, records: [], summary: null, shift: null, loading: false });
  const [editAttendanceModal, setEditAttendanceModal] = useState({ show: false, record: null });
  const [addAttendanceModal, setAddAttendanceModal] = useState({ show: false });
  const [attendanceFormData, setAttendanceFormData] = useState({
    employee_id: '',
    date: new Date().toISOString().split('T')[0],
    clock_in: '',
    clock_out: '',
    status: 'Present',
    notes: ''
  });

  // Reports States
  const [reportType, setReportType] = useState('attendance');
  const [reportData, setReportData] = useState(null);
  const [reportLoading, setReportLoading] = useState(false);
  const [reportFilters, setReportFilters] = useState({
    date_from: new Date(Date.now() - 30 * 24 * 60 * 60 * 1000).toISOString().split('T')[0],
    date_to: new Date().toISOString().split('T')[0],
    department: 'all'
  });

  // Payroll Management States
  const [payrollMonth, setPayrollMonth] = useState(new Date().toISOString().slice(0, 7));
  const [payrollData, setPayrollData] = useState([]);
  const [payrollSummary, setPayrollSummary] = useState(null);
  const [payrollLoading, setPayrollLoading] = useState(false);
  const [payrollSearch, setPayrollSearch] = useState('');  // Search filter for employee ID/name

  // Punch Records States
  const [punchRecords, setPunchRecords] = useState([]);
  const [loadingPunchRecords, setLoadingPunchRecords] = useState(false);
  const [punchSummary, setPunchSummary] = useState(null);
  const [punchFilters, setPunchFilters] = useState({
    employee_id: '',
    date_from: '',
    date_to: '',
    department: 'all'
  });
  const [processingPayroll, setProcessingPayroll] = useState(false);
  const [salaryConfigs, setSalaryConfigs] = useState([]);
  const [editSalaryModal, setEditSalaryModal] = useState({ show: false, employee: null });
  const [payslipModal, setPayslipModal] = useState({ show: false, data: null });
  const [payslipLoading, setPayslipLoading] = useState(false);

  // Document Review States
  const [documents, setDocuments] = useState([]);
  const [documentsLoading, setDocumentsLoading] = useState(false);
  const [reviewModal, setReviewModal] = useState({ show: false, document: null });
  const [approvalAction, setApprovalAction] = useState({ processing: false, documentId: null });

  // Canteen / Meal Reports States
  const [canteenRecords, setCanteenRecords] = useState([]);
  const [canteenSummary, setCanteenSummary] = useState({ total: 0, approved: 0, rejected: 0, breakfast: 0, lunch: 0, dinner: 0, total_amount: 0, ot_meals: 0 });
  const [canteenLoading, setCanteenLoading] = useState(false);
  const [canteenFilters, setCanteenFilters] = useState({
    date_from: new Date().toISOString().split('T')[0],
    date_to: new Date().toISOString().split('T')[0],
    shift: 'all',
    category: 'all',
    employee_id: ''
  });

  useEffect(() => {
    loadHRData();
    fetchPendingLeaves();
    fetchLookupData();
    fetchPunchRecords();
    fetchPunchSummary();
    // Auto-fetch today's attendance for overview stats
    fetchHrAttendance();
  }, []);

  // Listen for session revoked event to lock UI
  useEffect(() => {
    let sessionCheckInterval = null;
    let isHeartbeatStopped = false;

    const handleSessionRevoked = () => {
      setSessionLocked(true);
    };

    // Listen for storage changes (force logout from another tab)
    const handleStorageChange = (e) => {
      // Detect when THIS user's token changes (another tab force logged in as same user)
      const myTokenKey = `ves_token_${user?.username}`;
      if (user?.username && e.key === myTokenKey) {
        // MY token changed - another tab force logged in as ME
        setSessionLocked(true);

        // Show dialog and redirect WITHOUT calling API logout
        setTimeout(() => {
          window.confirm(
            '🔒 Session Revoked\n\n' +
            'You have been logged in from another device/tab.\n' +
            'Your session here has been terminated.\n\n' +
            'Click OK to return to the login page.'
          );
          // Don't call logout() API - just redirect
          window.location.href = '/login';
        }, 100);
      }
    };

    // Listen for beforeLogout event to stop heartbeat immediately
    const handleBeforeLogout = () => {
      isHeartbeatStopped = true;
      if (sessionCheckInterval) {
        clearInterval(sessionCheckInterval);
        sessionCheckInterval = null;
      }
    };

    // Periodic session validation (every 15 seconds) - detects force logout from other browsers
    sessionCheckInterval = setInterval(async () => {
      if (isHeartbeatStopped) return;

      try {
        // Use MY username from AuthContext state (not shared localStorage)
        if (!user?.username || sessionLocked) return;

        const tokenKey = `ves_token_${user.username}`;
        const token = localStorage.getItem(tokenKey);

        // Stop heartbeat if no token (user logged out)
        if (!token) {
          isHeartbeatStopped = true;
          if (sessionCheckInterval) {
            clearInterval(sessionCheckInterval);
            sessionCheckInterval = null;
          }
          return;
        }

        // Use role-specific endpoint for heartbeat check (user already available from AuthContext)
        let heartbeatEndpoint;
        if (user.role === 'HR' || user.role === 'Admin' || user.role === 'MD') {
          heartbeatEndpoint = '/api/hr/dashboard/stats';
        } else {
          // For employees, use employee-accessible endpoint
          heartbeatEndpoint = '/api/punch-records/summary';
        }

        // Use apiClient to trigger interceptors and revoked token detection
        await apiClient.get(heartbeatEndpoint);
      } catch (error) {
        // Silently catch - 403/401 will be handled by interceptor if it's a revoked session
      }
    }, 15000); // Check every 15 seconds (reduced from 3 to avoid rate limits)

    window.addEventListener('sessionRevoked', handleSessionRevoked);
    window.addEventListener('storage', handleStorageChange);
    window.addEventListener('beforeLogout', handleBeforeLogout);

    return () => {
      window.removeEventListener('sessionRevoked', handleSessionRevoked);
      window.removeEventListener('storage', handleStorageChange);
      window.removeEventListener('beforeLogout', handleBeforeLogout);
      if (sessionCheckInterval) {
        clearInterval(sessionCheckInterval);
      }
    };
  }, [logout, sessionLocked]);

  // Fetch documents when Document Review tab is active
  useEffect(() => {
    if (activeTab === 'document-review') {
      fetchDocuments();
    }
  }, [activeTab]);

  // Fetch canteen data when Meal Reports tab is active
  useEffect(() => {
    if (activeTab === 'meal-reports') {
      fetchCanteenData();
    }
  }, [activeTab, canteenFilters]);

  // Fetch Lookup Data for dropdowns
  const fetchLookupData = async () => {
    try {
      // Use apiClient - token already in Authorization header from AuthContext
      const [deptData, desigData, divData, bloodData] = await Promise.all([
        apiClient.get('/api/hr/master/departments'),
        apiClient.get('/api/hr/master/designations'),
        apiClient.get('/api/hr/master/divisions'),
        apiClient.get('/api/hr/lookup/blood-groups')
      ]);

      if (deptData && desigData && divData && bloodData) {

        setFilterOptions({
          departments: deptData.data?.departments || [],
          designations: desigData.data?.designations || [],
          divisions: divData.data?.divisions || [],
          bloodGroups: bloodData.data?.blood_groups || [],
          shifts: ['Morning', 'Evening', 'Night', 'General'],
          statuses: ['Active', 'Inactive', 'On Leave']
        });
      }
    } catch (error) {
      console.error('Error fetching lookup data:', error);
    }
  };

  const loadHRData = async () => {
    try {
      // Fetch real data from API
      const [statsResponse, employeesResponse] = await Promise.all([
        apiClient.get('/api/hr/dashboard/stats'),
        apiClient.get('/api/hr/employees/search?status=active&page=1&per_page=10')
      ]);

      if (statsResponse?.data) {
        setStats(prev => ({
          ...prev,
          totalEmployees: statsResponse.data.total_employees || 0,
          activeEmployees: statsResponse.data.active_employees || 0,
        }));
      }

      if (employeesResponse?.data) {
        const realEmployees = (employeesResponse.data.employees || []).map(emp => ({
          id: emp.id,
          name: emp.full_name,
          empId: emp.employee_id,
          role: emp.role || 'Employee',
          department: emp.department || 'N/A',
          status: emp.is_active ? 'Active' : 'Inactive',
          lastLogin: 'N/A'
        }));
        setEmployees(realEmployees);
      }

      // Clear mock attendance - will be populated by fetchHrAttendance
      setAttendanceData([]);
      setLoading(false);
    } catch (error) {
      console.error('Error loading HR data:', error);
      setLoading(false);
    }
  };

  // Fetch Leave Requests
  const fetchPendingLeaves = async (status = 'Pending') => {
    try {
      // Use apiClient - token already in Authorization header from AuthContext
      const response = await apiClient.get(`/api/hr/leaves?status=${status}`);

      if (response?.data) {
        setPendingLeaves(response.data.leaves || []);
        // Update stats
        if (status === 'Pending') {
          setStats(prev => ({ ...prev, pendingApprovals: response.data.leaves?.length || 0 }));
        }
      }
    } catch (error) {
      console.error('Error fetching leaves:', error);
    }
  };

  // Approve Leave
  const handleApproveLeave = async (leaveId) => {
    setProcessingLeave(leaveId);
    try {
      // Use apiClient - token already in Authorization header from AuthContext
      await apiClient.put(`/api/hr/leaves/${leaveId}/approve`, {
        message: approveModal.message || ''
      });

      alert('Leave request approved successfully');
      setApproveModal({ show: false, leaveId: null, message: '' });
      fetchPendingLeaves(leaveFilter);
    } catch (error) {
      console.error('Approve error:', error);
      alert('Failed to approve leave request');
    } finally {
      setProcessingLeave(null);
    }
  };

  // Reject Leave
  const handleRejectLeave = async () => {
    if (!rejectModal.reason.trim()) {
      alert('Please provide a reason for rejection');
      return;
    }

    setProcessingLeave(rejectModal.leaveId);
    try {
      // Use apiClient - token already in Authorization header from AuthContext
      await apiClient.put(`/api/hr/leaves/${rejectModal.leaveId}/reject`, {
        reason: rejectModal.reason
      });

      alert('Leave request rejected');
      setRejectModal({ show: false, leaveId: null, reason: '' });
      fetchPendingLeaves(leaveFilter);
    } catch (error) {
      console.error('Reject error:', error);
      alert('Failed to reject leave request');
    } finally {
      setProcessingLeave(null);
    }
  };

  // Fetch Leave History (HR view)
  const fetchLeaveHistoryData = async () => {
    try {
      const response = await apiClient.get('/api/hr/leaves/history');
      if (response?.data) {
        setLeaveHistoryData(response.data.history || []);
      }
    } catch (error) {
      console.error('Error fetching leave history:', error);
    }
  };

  // Fetch Documents for Review
  const fetchDocuments = async () => {
    setDocumentsLoading(true);
    try {
      const response = await apiClient.get('/api/hr/documents');
      if (response?.data) {
        setDocuments(response.data.documents || []);
      }
    } catch (error) {
      console.error('Error fetching documents:', error);
      alert('Failed to load documents');
    } finally {
      setDocumentsLoading(false);
    }
  };

  // Fetch Canteen Data for Meal Reports
  const fetchCanteenData = async () => {
    setCanteenLoading(true);
    try {
      const params = new URLSearchParams();
      if (canteenFilters.date_from) params.append('date_from', canteenFilters.date_from);
      if (canteenFilters.date_to) params.append('date_to', canteenFilters.date_to);
      if (canteenFilters.employee_id) params.append('employee_id', canteenFilters.employee_id);

      const response = await apiClient.get(`/api/canteen/history?${params.toString()}`);
      setCanteenRecords(response.data.records || []);
      setCanteenSummary(response.data.summary || { total: 0, approved: 0, rejected: 0, breakfast: 0, lunch: 0, dinner: 0, total_amount: 0, ot_meals: 0 });
    } catch (error) {
      console.error('Error fetching canteen data:', error);
      setCanteenRecords([]);
      setCanteenSummary({ total: 0, approved: 0, rejected: 0, breakfast: 0, lunch: 0, dinner: 0, total_amount: 0, ot_meals: 0 });
    } finally {
      setCanteenLoading(false);
    }
  };

  // Export Canteen Report to CSV
  const handleExportCanteenReport = () => {
    if (canteenRecords.length === 0) {
      alert('No data to export');
      return;
    }

    const csv = [
      ['Date', 'Time', 'Employee ID', 'Employee Name', 'Shift', 'Meal Type', 'Amount', 'OT Meal', 'Status', 'Rejection Reason'].join(','),
      ...canteenRecords.map(r => [
        r.date,
        r.time,
        r.employee_id,
        `"${r.full_name}"`,
        r.shift,
        r.meal_type,
        r.amount || 0,
        r.is_ot_meal ? 'Yes' : 'No',
        r.status,
        r.rejection_reason || ''
      ].join(','))
    ].join('\\n');

    const blob = new Blob([csv], { type: 'text/csv' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `Meal_Report_${canteenFilters.date_from}_to_${canteenFilters.date_to}.csv`;
    a.click();
    window.URL.revokeObjectURL(url);
  };

  // Open Review Modal
  const handleReviewDocument = (document) => {
    setReviewModal({ show: true, document });
  };

  // Approve/Reject Document
  const handleApproveReject = async (documentId, status, notes) => {
    if (!window.confirm(`Are you sure you want to ${status.toLowerCase()} this document?`)) return;

    setApprovalAction({ processing: true, documentId });
    try {
      const response = await apiClient.put(`/api/hr/documents/${documentId}/approve`, {
        status,
        notes
      });

      if (response?.data) {
        alert(response.data.message || `Document ${status.toLowerCase()} successfully`);
        setReviewModal({ show: false, document: null });
        fetchDocuments(); // Refresh list
      }
    } catch (error) {
      console.error('Error approving document:', error);
      alert('Failed to update document status');
    } finally {
      setApprovalAction({ processing: false, documentId: null });
    }
  };

  // Create New Employee
  const handleCreateEmployee = async (e) => {
    e.preventDefault();

    if (!newEmployee.employee_id || !newEmployee.full_name || !newEmployee.email) {
      alert('Please fill all required fields');
      return;
    }

    setCreateEmployeeLoading(true);
    try {
      // Use apiClient - token already in Authorization header from AuthContext
      const response = await apiClient.post('/api/hr/employees', newEmployee);

      if (response?.data) {
        alert(`Employee created successfully!\n${response.data.email_sent ? 'Credentials sent to: ' + response.data.employee.email : 'Note: Email sending failed - ' + response.data.note}`);
        setShowCreateEmployee(false);
        setNewEmployee({
          employee_id: '',
          full_name: '',
          email: '',
          role: 'Employee',
          department: '',
          designation: '',
          employee_category: 'S001',
          shift: 'General',
          hire_date: new Date().toISOString().split('T')[0]
        });
        loadHRData(); // Refresh employee list
      }
    } catch (error) {
      console.error('Create employee error:', error);
      alert('Failed to create employee');
    } finally {
      setCreateEmployeeLoading(false);
    }
  };

  // Resend Credentials
  const handleResendCredentials = async (employeeId) => {
    if (!window.confirm('This will reset the employee\'s password and send new credentials via email. Continue?')) return;

    setResendingCredentials(employeeId);
    try {
      // Use apiClient - token already in Authorization header from AuthContext
      const response = await apiClient.post('/api/resend-credentials', {
        employee_id: employeeId
      });

      if (response?.data) {
        alert(response.data.message);
      }
    } catch (error) {
      console.error('Resend credentials error:', error);
      alert('Failed to resend credentials');
    } finally {
      setResendingCredentials(null);
    }
  };

  // Fetch System Settings
  const fetchSettings = async () => {
    setSettingsLoading(true);
    try {
      // Use apiClient - token already in Authorization header from AuthContext
      const response = await apiClient.get('/api/admin/settings');

      if (response?.data) {
        // Convert settings object to flat key-value for form
        const flatSettings = {};
        Object.keys(response.data.settings).forEach(key => {
          flatSettings[key] = response.data.settings[key].value || '';
        });
        setSettings(flatSettings);
      }
    } catch (error) {
      console.error('Fetch settings error:', error);
    } finally {
      setSettingsLoading(false);
    }
  };

  // Save System Settings
  const handleSaveSettings = async () => {
    setSavingSettings(true);
    try {
      // Use apiClient - token already in Authorization header from AuthContext
      await apiClient.put('/api/admin/settings', { settings });

      alert('Settings saved successfully!');
    } catch (error) {
      console.error('Save settings error:', error);
      alert('Failed to save settings');
    } finally {
      setSavingSettings(false);
    }
  };

  // Test Email Settings
  const handleTestEmail = async () => {
    if (!testEmailAddress) {
      alert('Please enter a test email address');
      return;
    }

    setTestingEmail(true);
    try {
      // Use apiClient - token already in Authorization header from AuthContext
      const response = await apiClient.post('/api/admin/settings/test-email', {
        email: testEmailAddress
      });

      if (response?.data) {
        alert(response.data.message);
      }
    } catch (error) {
      console.error('Test email error:', error);
      alert('Failed to send test email');
    } finally {
      setTestingEmail(false);
    }
  };

  // ============== ENHANCED EMPLOYEE MANAGEMENT FUNCTIONS ==============

  // Fetch Employees from API
  const fetchEmployeeList = async () => {
    setEmployeeListLoading(true);
    try {
      const response = await apiClient.get('/api/hr/employees');

      if (response?.data) {
        setEmployeeList(response.data.employees || []);
        setStats(prev => ({ ...prev, totalEmployees: response.data.employees?.length || 0 }));
      }
    } catch (error) {
      console.error('Fetch employees error:', error);
    } finally {
      setEmployeeListLoading(false);
    }
  };

  // Update Employee Status (Activate/Deactivate/Block)
  const handleUpdateEmployeeStatus = async (employeeId, newStatus) => {
    const action = newStatus === 'Active' ? 'activate' : (newStatus === 'Inactive' ? 'deactivate' : 'block');
    if (!window.confirm(`Are you sure you want to ${action} this employee?`)) return;

    setEmployeeActionLoading(employeeId);
    try {
      // Use apiClient - token already in Authorization header from AuthContext
      const response = await apiClient.put(`/api/hr/employees/${employeeId}/status`, {
        status: newStatus
      });

      if (response?.data) {
        alert(response.data.message);
        fetchEmployeeList();
      }
    } catch (error) {
      console.error('Update status error:', error);
      alert(`Failed to ${action} employee`);
    } finally {
      setEmployeeActionLoading(null);
    }
  };

  // Delete Employee
  const handleDeleteEmployee = async () => {
    if (!deleteConfirmModal.employee) return;

    const employeeId = deleteConfirmModal.employee.employee_id;
    setEmployeeActionLoading(employeeId);

    try {
      // Use apiClient - token already in Authorization header from AuthContext
      const response = await apiClient.delete(`/api/hr/employees/${employeeId}`);

      if (response?.data) {
        alert(response.data.message);
        setDeleteConfirmModal({ show: false, employee: null });
        fetchEmployeeList();
      }
    } catch (error) {
      console.error('Delete employee error:', error);
      alert('Failed to delete employee');
    } finally {
      setEmployeeActionLoading(null);
    }
  };

  // Update Employee Details
  const handleUpdateEmployee = async (e) => {
    e.preventDefault();
    if (!editEmployeeModal.employee) return;

    const employeeId = editEmployeeModal.employee.employee_id;
    setEmployeeActionLoading(employeeId);

    try {
      // Use apiClient - token already in Authorization header from AuthContext
      const response = await apiClient.put(`/api/hr/employees/${employeeId}`, editEmployeeModal.employee);

      if (response?.data) {
        alert(response.data.message);
        setEditEmployeeModal({ show: false, employee: null });
        fetchEmployeeList();
      }
    } catch (error) {
      console.error('Update employee error:', error);
      alert('Failed to update employee');
    } finally {
      setEmployeeActionLoading(null);
    }
  };

  // ============== ATTENDANCE MANAGEMENT FUNCTIONS ==============

  // Fetch HR Attendance Records (Deeproots-style paired IN/OUT with OT)
  const fetchHrAttendance = async () => {
    setHrAttendanceLoading(true);
    try {
      const params = new URLSearchParams();
      if (attendanceFilters.date_from) params.append('date_from', attendanceFilters.date_from);
      if (attendanceFilters.date_to) params.append('date_to', attendanceFilters.date_to);
      if (attendanceFilters.department !== 'all') params.append('department', attendanceFilters.department);
      if (attendanceFilters.division !== 'all') params.append('division', attendanceFilters.division);
      if (attendanceFilters.search) params.append('search', attendanceFilters.search);

      const response = await apiClient.get(`/api/hr/attendance?${params.toString()}`);

      if (response?.data) {
        setHrAttendance(response.data.attendance || []);
        const summary = response.data.summary || { total: 0, present: 0, absent: 0, late: 0, ot_employees: 0, total_ot_hours: 0, total_active_employees: 0 };
        setAttendanceSummary(summary);
        // Update overview present count from real attendance data
        setStats(prev => ({ ...prev, presentToday: summary.present || 0 }));
        setFilterOptions(prev => ({ ...prev, ...(response.data.filters || { departments: [] }) }));
      }
    } catch (error) {
      console.error('Fetch HR attendance error:', error);
    } finally {
      setHrAttendanceLoading(false);
    }
  };

  // Fetch employee punch history for drill-down
  const fetchEmployeeHistory = async (employeeId, employeeName) => {
    setEmployeeHistoryModal(prev => ({ ...prev, show: true, employee: { employee_id: employeeId, full_name: employeeName }, loading: true, records: [], summary: null }));
    try {
      const response = await apiClient.get(`/api/hr/attendance/employee-history?employee_id=${employeeId}&months=3`);
      if (response?.data) {
        setEmployeeHistoryModal(prev => ({
          ...prev,
          records: response.data.records || [],
          summary: response.data.summary || null,
          shift: response.data.shift || null,
          employee: response.data.employee || prev.employee,
          loading: false
        }));
      }
    } catch (error) {
      console.error('Fetch employee history error:', error);
      setEmployeeHistoryModal(prev => ({ ...prev, loading: false }));
      alert('Failed to load employee history');
    }
  };

  // Download employee history as CSV
  const downloadEmployeeHistoryCSV = () => {
    const { employee, records, summary, shift } = employeeHistoryModal;
    if (!records.length) return;

    const deptName = typeof employee.department === 'object' ? (employee.department?.dept_name || 'N/A') : (employee.department || 'N/A');
    let csv = `Employee Punch History Report\n`;
    csv += `Employee: ${employee.full_name} (${employee.employee_id})\n`;
    csv += `Department: ${deptName}\n`;
    csv += `Shift: ${shift?.shift_name || 'N/A'} (${shift?.shift_from || ''} - ${shift?.shift_to || ''})\n`;
    csv += `Report Period: Last 3 Months\n`;
    csv += `Generated: ${new Date().toLocaleString()}\n\n`;
    csv += `Summary\n`;
    csv += `Present Days,${summary?.present || 0}\n`;
    csv += `Absent Days,${summary?.absent || 0}\n`;
    csv += `Late Days,${summary?.late || 0}\n`;
    csv += `Total Hours,${summary?.total_hours || 0}\n`;
    csv += `Total OT Hours,${summary?.total_ot || 0}\n`;
    csv += `Avg Hours/Day,${summary?.avg_hours || 0}\n\n`;
    csv += `Date,Day,Status,Clock In,Clock Out,Hours Worked,OT Hours,Punches\n`;
    records.forEach(r => {
      csv += `${r.date},${r.day},${r.status},${r.clock_in || '-'},${r.clock_out || '-'},${r.hours_worked},${r.ot_hours},${r.punch_count}\n`;
    });

    const blob = new Blob([csv], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${employee.employee_id}_${employee.full_name.replace(/\s/g, '_')}_attendance.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // Download full company attendance as CSV
  const downloadCompanyAttendanceCSV = () => {
    if (!hrAttendance.length) return;
    let csv = `Company Attendance Report\n`;
    csv += `Date Range: ${attendanceFilters.date_from} to ${attendanceFilters.date_to}\n`;
    csv += `Generated: ${new Date().toLocaleString()}\n\n`;
    csv += `Emp ID,Name,Department,Date,Status,Clock In,Clock Out,Hours Worked,OT Hours,Shift\n`;
    hrAttendance.forEach(r => {
      const deptName = typeof r.department === 'object' ? (r.department?.dept_name || '') : (r.department || '');
      csv += `${r.employee_id},"${r.full_name}","${deptName}",${r.date},${r.status},${r.clock_in || '-'},${r.clock_out || '-'},${r.hours_worked || 0},${r.ot_hours || 0},${r.shift_name || ''}\n`;
    });
    const blob = new Blob([csv], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `company_attendance_${attendanceFilters.date_from}_to_${attendanceFilters.date_to}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // Modify Attendance Record
  const handleModifyAttendance = async (e) => {
    e.preventDefault();
    if (!editAttendanceModal.record) return;

    try {
      const response = await apiClient.put(`/api/hr/attendance/${editAttendanceModal.record.id}`, attendanceFormData);

      if (response?.data) {
        alert(response.data.message);
        setEditAttendanceModal({ show: false, record: null });
        fetchHrAttendance();
      }
    } catch (error) {
      console.error('Modify attendance error:', error);
      alert('Failed to update attendance');
    }
  };

  // Add Attendance Record
  const handleAddAttendance = async (e) => {
    e.preventDefault();

    if (!attendanceFormData.employee_id || !attendanceFormData.date) {
      alert('Employee ID and Date are required');
      return;
    }

    try {
      const response = await apiClient.post('/api/hr/attendance', attendanceFormData);

      if (response?.data) {
        alert(response.data.message);
        setAddAttendanceModal({ show: false });
        setAttendanceFormData({
          employee_id: '',
          date: new Date().toISOString().split('T')[0],
          clock_in: '',
          clock_out: '',
          status: 'Present',
          notes: ''
        });
        fetchHrAttendance();
      }
    } catch (error) {
      console.error('Add attendance error:', error);
      alert('Failed to add attendance');
    }
  };

  // ============== REPORTS FUNCTIONS ==============

  // Fetch Reports
  const fetchReport = async (type = 'attendance') => {
    setReportLoading(true);
    try {
      const params = new URLSearchParams({
        date_from: reportFilters.date_from,
        date_to: reportFilters.date_to
      });
      if (reportFilters.department !== 'all') params.append('department', reportFilters.department);

      const endpoint = type === 'attendance' ? '/api/hr/reports/attendance' : '/api/hr/reports/leaves';
      const response = await apiClient.get(`${endpoint}?${params.toString()}`);

      if (response?.data) {
        setReportData(response.data);
      }
    } catch (error) {
      console.error('Fetch report error:', error);
    } finally {
      setReportLoading(false);
    }
  };

  // Fetch punch records
  const fetchPunchRecords = async () => {
    setLoadingPunchRecords(true);
    try {
      const params = new URLSearchParams();
      if (punchFilters.employee_id) params.append('employee_id', punchFilters.employee_id);
      if (punchFilters.date_from) params.append('date_from', punchFilters.date_from);
      if (punchFilters.date_to) params.append('date_to', punchFilters.date_to);
      if (punchFilters.department !== 'all') params.append('department', punchFilters.department);

      const response = await apiClient.get(`/api/punch-records?${params.toString()}`);

      if (response?.data) {
        setPunchRecords(response.data.records || []);
      }
    } catch (error) {
      console.error('Error fetching punch records:', error);
    } finally {
      setLoadingPunchRecords(false);
    }
  };

  // Fetch punch summary
  const fetchPunchSummary = async () => {
    try {
      const response = await apiClient.get('/api/punch-records/summary');

      if (response?.data) {
        setPunchSummary(response.data.summary);
      }
    } catch (error) {
      console.error('Error fetching punch summary:', error);
    }
  };

  // Export Report as CSV
  const handleExportCSV = async (type) => {
    try {
      const params = new URLSearchParams({
        date_from: reportFilters.date_from,
        date_to: reportFilters.date_to,
        format: 'csv'
      });
      if (reportFilters.department !== 'all') params.append('department', reportFilters.department);

      const endpoint = type === 'attendance' ? '/api/hr/reports/attendance' : '/api/hr/reports/leaves';
      const response = await apiClient.get(`${endpoint}?${params.toString()}`);

      if (response.ok) {
        const blob = await response.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${type}_report_${reportFilters.date_from}_to_${reportFilters.date_to}.csv`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.URL.revokeObjectURL(url);
      } else {
        alert('Failed to export report');
      }
    } catch (error) {
      console.error('Export error:', error);
      alert('Failed to export report');
    }
  };

  // ============== PAYROLL MANAGEMENT FUNCTIONS ==============

  // Fetch Payroll Data with optional search filter
  const fetchPayrollData = async (month = payrollMonth, search = payrollSearch) => {
    setPayrollLoading(true);
    try {
      let url = `/api/hr/payroll?month=${month}`;
      if (search && search.trim()) {
        url += `&search=${encodeURIComponent(search.trim())}`;
      }
      const response = await apiClient.get(url);

      if (response?.data) {
        setPayrollData(response.data.payroll || []);
        setPayrollSummary(response.data.summary || null);
      }
    } catch (error) {
      console.error('Fetch payroll error:', error);
    } finally {
      setPayrollLoading(false);
    }
  };

  // Sync Punch Data and Calculate OT (Deeproots Method)
  const handleSyncPunchData = async (month = payrollMonth) => {
    if (!window.confirm(`Sync punch data from biometric device for ${month}?\n\nThis will:\n- Download punch in/out records\n- Calculate hours worked\n- Calculate OT based on shift timings\n- Update attendance table`)) {
      return;
    }

    setPayrollLoading(true);
    try {
      console.log('🔄 Syncing punch data for:', month);

      const response = await apiClient.post('/api/hr/punch-sync', { month: month });

      if (response?.data) {
        const results = response.data.results;
        alert(
          `✅ Punch Data Sync Completed!\n\n` +
          `📅 Days Processed: ${results.days_processed || 0}\n` +
          `✅ Records Synced: ${results.processed || 0}\n` +
          `⚡ OT Calculated: ${results.ot_calculated || 0}\n` +
          `❌ Errors: ${results.errors || 0}`
        );

        // Refresh payroll data after sync
        fetchPayrollData(month, payrollSearch);
      }
    } catch (error) {
      console.error('❌ Punch sync error:', error);
      alert('Failed to sync punch data: ' + (error.response?.data?.error || error.message));
    } finally {
      setPayrollLoading(false);
    }
  };


  // Fetch Salary Configurations
  const fetchSalaryConfigs = async () => {
    try {
      const response = await apiClient.get('/api/hr/payroll/salary-config');

      if (response?.data) {
        setSalaryConfigs(response.data.employees || []);
      }
    } catch (error) {
      console.error('Fetch salary configs error:', error);
    }
  };

  // Update Salary Configuration
  const handleUpdateSalary = async (e) => {
    e.preventDefault();
    if (!editSalaryModal.employee) return;

    try {
      const response = await apiClient.put(`/api/hr/payroll/salary-config/${editSalaryModal.employee.employee_id}`, { basic_salary: editSalaryModal.employee.basic_salary });

      if (response?.data) {
        alert(response.data.message);
        setEditSalaryModal({ show: false, employee: null });
        fetchSalaryConfigs();
      }
    } catch (error) {
      console.error('Update salary error:', error);
      alert('Failed to update salary');
    }
  };

  // Process/Calculate Payroll
  const handleProcessPayroll = async () => {
    if (!window.confirm(`Are you sure you want to process payroll for ${payrollMonth}? This will calculate salaries based on attendance and leaves.`)) return;

    setProcessingPayroll(true);
    try {
      const response = await apiClient.post('/api/hr/payroll/calculate', { month: payrollMonth });

      if (response?.data) {
        alert(data.message);
        fetchPayrollData(payrollMonth);
      } else {
        alert(data.error || 'Failed to process payroll');
      }
    } catch (error) {
      console.error('Process payroll error:', error);
      alert('Failed to process payroll');
    } finally {
      setProcessingPayroll(false);
    }
  };

  // View Payslip
  const handleViewPayslip = async (employeeId) => {
    setPayslipLoading(true);
    try {
      const response = await apiClient.get(`/api/hr/payroll/payslip/${employeeId}?month=${payrollMonth}`);

      if (response?.data) {
        setPayslipModal({ show: true, data: response.data });
      } else {
        alert('Failed to load payslip');
      }
    } catch (error) {
      console.error('View payslip error:', error);
      alert(error?.response?.data?.error || 'Failed to load payslip');
    } finally {
      setPayslipLoading(false);
    }
  };

  // Download Payslip as PDF
  const handleDownloadPayslip = () => {
    if (!payslipModal.data) return;

    const payslip = payslipModal.data;
    const content = `
================================================================================
                              ${payslip.company_name}
                                   PAYSLIP
================================================================================
Month: ${payslip.month}                              Generated: ${payslip.generated_on}
--------------------------------------------------------------------------------
EMPLOYEE DETAILS
--------------------------------------------------------------------------------
Employee ID    : ${payslip.employee.employee_id}
Name           : ${payslip.employee.name}
Department     : ${payslip.employee.department || 'N/A'}
Designation    : ${payslip.employee.designation || 'N/A'}
Date of Joining: ${payslip.employee.date_of_joining || 'N/A'}

--------------------------------------------------------------------------------
ATTENDANCE SUMMARY
--------------------------------------------------------------------------------
Working Days   : ${payslip.attendance.working_days || 26}
Days Worked    : ${payslip.attendance.days_worked}
Leave Days     : ${payslip.attendance.leave_days}

--------------------------------------------------------------------------------
EARNINGS                                    DEDUCTIONS
--------------------------------------------------------------------------------
Basic Salary   : ₹${payslip.earnings.basic_salary.toLocaleString()}      PF             : ₹${payslip.deductions.provident_fund.toLocaleString()}
HRA            : ₹${payslip.earnings.hra.toLocaleString()}      Professional Tax: ₹${payslip.deductions.professional_tax.toLocaleString()}
Conveyance     : ₹${payslip.earnings.conveyance_allowance.toLocaleString()}      LOP Deduction  : ₹${payslip.deductions.lop_deduction?.toLocaleString() || '0'}
Medical        : ₹${payslip.earnings.medical_allowance.toLocaleString()}
Overtime       : ₹${payslip.earnings.overtime_pay.toLocaleString()}
--------------------------------------------------------------------------------
Total Earnings : ₹${payslip.earnings.total_earnings.toLocaleString()}      Total Deductions: ₹${payslip.deductions.total_deductions.toLocaleString()}

================================================================================
                         NET PAY: ₹${payslip.net_pay.toLocaleString()}
================================================================================
This is a computer-generated payslip and does not require a signature.
    `;

    const blob = new Blob([content], { type: 'text/plain' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `Payslip_${payslip.employee.employee_id}_${payslip.month}.txt`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-blue-50">
        <div className="animate-spin rounded-full h-32 w-32 border-b-2 border-blue-600"></div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-50">
      {/* Session Locked Overlay */}
      {sessionLocked && (
        <div
          className="fixed inset-0 bg-black bg-opacity-50 z-50 flex items-center justify-center"
          style={{ pointerEvents: 'all' }}
        >
          <div className="bg-white p-6 rounded-lg shadow-xl max-w-md text-center">
            <div className="text-6xl mb-4">🔒</div>
            <h2 className="text-2xl font-bold text-gray-900 mb-2">Session Locked</h2>
            <p className="text-gray-600 mb-4">
              You have been logged in from another device.
              <br />
              This session is being terminated.
            </p>
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-500 mx-auto"></div>
          </div>
        </div>
      )}

      {/* Header */}
      <div className="bg-white shadow-sm border-b sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center py-4">
            <div className="flex items-center">
              <img src="/Client_logo.png" alt="Company Logo" className="h-8 w-8 rounded-full mr-3 object-contain" />
              <h1 className="text-2xl font-bold text-gray-900">People App - HR Portal</h1>
            </div>
            <div className="flex items-center space-x-4">
              <button
                onClick={() => setShowLogoutConfirm(true)}
                className="bg-gray-100 hover:bg-gray-200 text-gray-700 px-3 py-2 rounded-md text-sm font-medium transition-colors"
              >
                <i className="fas fa-sign-out-alt mr-1"></i>
                Logout
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Tab Navigation - Blue Branch */}
      <div className="bg-white border-b sticky top-[64px] z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <nav className="flex space-x-8 overflow-x-auto">
            {[
              { id: 'overview', name: 'Overview', icon: 'fas fa-chart-line' },
              { id: 'employee-master', name: 'Employee Master', icon: 'fas fa-users-cog' },
              { id: 'company-attendance', name: 'Company Attendance', icon: 'fas fa-calendar-check' },
              { id: 'reports', name: 'Reports', icon: 'fas fa-file-export' },
              { id: 'payroll-management', name: 'Payroll Management', icon: 'fas fa-money-bill-wave' },
              { id: 'document-review', name: 'Document Review', icon: 'fas fa-file-alt' },
              { id: 'leave-approvals', name: 'Leave Approvals', icon: 'fas fa-check-circle' },
              { id: 'meal-reports', name: 'Meal Reports', icon: 'fas fa-utensils' },
              { id: 'designations', name: 'Manage Designations', icon: 'fas fa-user-tie' },
              { id: 'exit-tracking', name: 'Exit Tracking', icon: 'fas fa-door-open' },
              { id: 'shift-allocation', name: 'Shift Allocation', icon: 'fas fa-business-time' },
              { id: 'attendance-regularisation', name: 'Attendance Regularisation', icon: 'fas fa-user-clock' },
              { id: 'salary-reports', name: 'Salary Reports', icon: 'fas fa-file-invoice-dollar' },
              { id: 'bonus-module', name: 'Bonus Module', icon: 'fas fa-gift' },
              { id: 'appraisal-module', name: 'Appraisal Module', icon: 'fas fa-star' },
              { id: 'fnf-settlement', name: 'F&F Settlement', icon: 'fas fa-handshake' },
              { id: 'settings', name: 'Settings', icon: 'fas fa-cog' },
            ].map((tab) => (
              <button
                key={tab.id}
                onClick={() => {
                  // Prevent tab switching if session is locked
                  if (sessionLocked) return;

                  setActiveTab(tab.id);
                  if (tab.id === 'settings') fetchSettings();
                  if (tab.id === 'employee-mgmt') fetchEmployeeList();
                  if (tab.id === 'company-attendance') fetchHrAttendance();
                  if (tab.id === 'reports') fetchReport(reportType);
                  if (tab.id === 'payroll-management') { fetchPayrollData(); fetchSalaryConfigs(); }
                }}
                className={`py-4 px-1 border-b-2 font-medium text-sm whitespace-nowrap ${activeTab === tab.id
                  ? 'text-blue-600 border-blue-500'
                  : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                  } ${sessionLocked ? 'opacity-50 cursor-not-allowed' : ''}`}
                style={activeTab === tab.id ? { color: '#4169E1', borderColor: '#4169E1' } : {}}
                disabled={sessionLocked}
              >
                <i className={`${tab.icon} mr-2`}></i>
                {tab.name}
              </button>
            ))}
          </nav>
        </div>
      </div>

      {/* Main Content */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {activeTab === 'overview' && (
          <div>
            {/* Welcome Banner */}
            <div className="rounded-lg p-6 mb-8 text-white" style={{ background: 'linear-gradient(135deg, #4169E1 0%, #1E90FF 100%)' }}>
              <h2 className="text-3xl font-bold mb-2">HR Command Center 💼</h2>
              <p className="text-blue-100">Complete oversight and administration - the power to manage, monitor, and enhance your organization</p>
            </div>

            {/* Enhanced Stats Cards */}
            <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
              <div className="bg-white rounded-lg shadow-md p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-gray-600">Total Employees</p>
                    <p className="text-2xl font-bold text-gray-900">{stats.totalEmployees}</p>
                    <p className="text-sm" style={{ color: '#4169E1' }}>Active Staff</p>
                  </div>
                  <div className="h-12 w-12 rounded-lg flex items-center justify-center" style={{ backgroundColor: 'rgba(65, 105, 225, 0.1)' }}>
                    <i className="fas fa-users text-xl" style={{ color: '#4169E1' }}></i>
                  </div>
                </div>
              </div>

              <div className="bg-white rounded-lg shadow-md p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-gray-600">Present Today</p>
                    <p className="text-2xl font-bold text-gray-900">{stats.presentToday}</p>
                    <p className="text-sm text-green-600">
                      {stats.totalEmployees > 0
                        ? `Attendance: ${Math.round((stats.presentToday / stats.totalEmployees) * 100)}%`
                        : 'Loading...'}
                    </p>
                  </div>
                  <div className="h-12 w-12 bg-green-100 rounded-lg flex items-center justify-center">
                    <i className="fas fa-calendar-check text-green-600 text-xl"></i>
                  </div>
                </div>
              </div>

              <div className="bg-white rounded-lg shadow-md p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-gray-600">Pending Approvals</p>
                    <p className="text-2xl font-bold text-gray-900">{stats.pendingApprovals}</p>
                    <p className="text-sm text-red-600">Needs Action</p>
                  </div>
                  <div className="h-12 w-12 bg-red-100 rounded-lg flex items-center justify-center">
                    <i className="fas fa-exclamation-circle text-red-600 text-xl"></i>
                  </div>
                </div>
              </div>

              <div className="bg-white rounded-lg shadow-md p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-gray-600">Active Employees</p>
                    <p className="text-2xl font-bold text-gray-900">{stats.activeEmployees || stats.totalEmployees}</p>
                    <p className="text-sm text-purple-600">Currently Active</p>
                  </div>
                  <div className="h-12 w-12 bg-purple-100 rounded-lg flex items-center justify-center">
                    <i className="fas fa-user-check text-purple-600 text-xl"></i>
                  </div>
                </div>
              </div>
            </div>

            {/* Quick HR Actions */}
            <div className="bg-white rounded-lg shadow-md p-6">
              <h3 className="text-lg font-medium text-gray-900 mb-4">Quick HR Actions</h3>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <button
                  onClick={() => setActiveTab('leave-approvals')}
                  className="p-4 text-center rounded-lg border-2 transition-all hover:shadow-md"
                  style={{ borderColor: '#4169E1', color: '#4169E1' }}
                >
                  <i className="fas fa-check-circle text-2xl mb-2"></i>
                  <p className="text-sm font-medium">Approve Leaves</p>
                </button>
                <button
                  onClick={() => setActiveTab('payroll-management')}
                  className="bg-green-50 hover:bg-green-100 border border-green-200 rounded-lg p-4 text-center transition-colors"
                >
                  <i className="fas fa-money-bill text-green-600 text-2xl mb-2"></i>
                  <p className="text-sm font-medium text-gray-900">Manage Payroll</p>
                </button>
                <button
                  onClick={() => setActiveTab('employee-database')}
                  className="bg-purple-50 hover:bg-purple-100 border border-purple-200 rounded-lg p-4 text-center transition-colors"
                >
                  <i className="fas fa-database text-purple-600 text-2xl mb-2"></i>
                  <p className="text-sm font-medium text-gray-900">Employee DB</p>
                </button>
                <button
                  onClick={() => setActiveTab('company-attendance')}
                  className="bg-orange-50 hover:bg-orange-100 border border-orange-200 rounded-lg p-4 text-center transition-colors"
                >
                  <i className="fas fa-chart-bar text-orange-600 text-2xl mb-2"></i>
                  <p className="text-sm font-medium text-gray-900">Attendance Trends</p>
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Employee Master Tab - Full Featured Management */}
        {activeTab === 'employee-master' && (
          <EmployeeManagement />
        )}



        {activeTab === 'company-attendance' && (
          <div>
            {/* Header */}
            <div className="bg-gradient-to-r from-orange-600 to-red-600 rounded-lg p-6 mb-6 text-white">
              <div className="flex justify-between items-center">
                <div>
                  <h2 className="text-2xl font-bold mb-1">Company Attendance</h2>
                  <p className="text-orange-100">Real-time punch data from biometric device with OT tracking</p>
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={() => setAttendanceView(attendanceView === 'table' ? 'chart' : 'table')}
                    className="px-4 py-2 bg-white/20 rounded-lg hover:bg-white/30 transition"
                  >
                    <i className={`fas ${attendanceView === 'table' ? 'fa-chart-pie' : 'fa-table'} mr-2`}></i>
                    {attendanceView === 'table' ? 'Charts' : 'Table'}
                  </button>
                  <button
                    onClick={downloadCompanyAttendanceCSV}
                    disabled={!hrAttendance.length}
                    className="px-4 py-2 bg-white/20 rounded-lg hover:bg-white/30 transition disabled:opacity-50"
                  >
                    <i className="fas fa-download mr-2"></i>Export CSV
                  </button>
                </div>
              </div>
            </div>

            {/* Sub-tabs: Punch Attendance vs Shift-wise (Req 5) */}
            <div className="flex gap-2 mb-4 border-b">
              <button
                onClick={() => setCompanyAttSubTab('punch')}
                className={`px-4 py-2 text-sm font-medium border-b-2 ${companyAttSubTab === 'punch' ? 'border-orange-600 text-orange-600' : 'border-transparent text-gray-500 hover:text-gray-700'}`}
              >
                <i className="fas fa-fingerprint mr-2"></i>Punch Attendance
              </button>
              <button
                onClick={() => setCompanyAttSubTab('shift')}
                className={`px-4 py-2 text-sm font-medium border-b-2 ${companyAttSubTab === 'shift' ? 'border-orange-600 text-orange-600' : 'border-transparent text-gray-500 hover:text-gray-700'}`}
              >
                <i className="fas fa-business-time mr-2"></i>Shift-wise
              </button>
              <button
                onClick={() => setCompanyAttSubTab('deductions')}
                className={`px-4 py-2 text-sm font-medium border-b-2 ${companyAttSubTab === 'deductions' ? 'border-orange-600 text-orange-600' : 'border-transparent text-gray-500 hover:text-gray-700'}`}
              >
                <i className="fas fa-minus-circle mr-2"></i>Deductions
              </button>
              <button
                onClick={() => setCompanyAttSubTab('el')}
                className={`px-4 py-2 text-sm font-medium border-b-2 ${companyAttSubTab === 'el' ? 'border-orange-600 text-orange-600' : 'border-transparent text-gray-500 hover:text-gray-700'}`}
              >
                <i className="fas fa-umbrella-beach mr-2"></i>Earned Leave (EL)
              </button>
            </div>

            {companyAttSubTab === 'shift' ? (
              <ShiftAttendance />
            ) : companyAttSubTab === 'deductions' ? (
              <DeductionsManager />
            ) : companyAttSubTab === 'el' ? (
              <ELEntitlement />
            ) : (
            <>
            {/* Search & Filters */}
            <div className="bg-white rounded-lg shadow-md p-4 mb-6">
              <div className="flex flex-wrap gap-4 items-end">
                <div className="flex-1 min-w-[250px]">
                  <label className="block text-sm font-medium text-gray-700 mb-1">Search Employee (ID or Name)</label>
                  <div className="relative">
                    <input
                      type="text"
                      value={attendanceFilters.search}
                      onChange={(e) => setAttendanceFilters({ ...attendanceFilters, search: e.target.value })}
                      onKeyDown={(e) => e.key === 'Enter' && fetchHrAttendance()}
                      placeholder="Enter Employee ID or Name..."
                      className="w-full pl-10 pr-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-orange-500 focus:border-orange-500"
                    />
                    <i className="fas fa-search absolute left-3 top-3 text-gray-400"></i>
                  </div>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">From Date</label>
                  <input
                    type="date"
                    value={attendanceFilters.date_from}
                    onChange={(e) => setAttendanceFilters({ ...attendanceFilters, date_from: e.target.value })}
                    className="px-3 py-2 border border-gray-300 rounded-lg"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">To Date</label>
                  <input
                    type="date"
                    value={attendanceFilters.date_to}
                    onChange={(e) => setAttendanceFilters({ ...attendanceFilters, date_to: e.target.value })}
                    className="px-3 py-2 border border-gray-300 rounded-lg"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Department</label>
                  <select
                    value={attendanceFilters.department}
                    onChange={(e) => setAttendanceFilters({ ...attendanceFilters, department: e.target.value })}
                    className="px-3 py-2 border border-gray-300 rounded-lg"
                  >
                    <option value="all">All Departments</option>
                    {filterOptions.departments?.map(dept => {
                      const deptName = typeof dept === 'object' ? (dept?.department_name || dept?.dept_name || String(dept)) : String(dept);
                      return <option key={deptName} value={deptName}>{deptName}</option>;
                    })}
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Division</label>
                  <select
                    value={attendanceFilters.division}
                    onChange={(e) => setAttendanceFilters({ ...attendanceFilters, division: e.target.value })}
                    className="px-3 py-2 border border-gray-300 rounded-lg"
                  >
                    <option value="all">All Divisions</option>
                    {filterOptions.divisions?.map(div => {
                      const divName = typeof div === 'object' ? (div?.division_name || String(div)) : String(div);
                      return <option key={divName} value={divName}>{divName}</option>;
                    })}
                  </select>
                </div>
                <button
                  onClick={fetchHrAttendance}
                  className="px-6 py-2 bg-orange-600 text-white rounded-lg hover:bg-orange-700 font-medium"
                >
                  <i className="fas fa-search mr-2"></i>Search
                </button>
              </div>
            </div>

            {/* Summary Cards */}
            <div className="grid grid-cols-2 lg:grid-cols-6 gap-4 mb-6">
              <div className="bg-white rounded-lg shadow-md p-4 border-l-4 border-blue-500">
                <p className="text-xs text-gray-500 uppercase font-medium">Total Employees</p>
                <p className="text-2xl font-bold text-blue-600">{attendanceSummary.total_active_employees || 0}</p>
              </div>
              <div className="bg-white rounded-lg shadow-md p-4 border-l-4 border-green-500">
                <p className="text-xs text-gray-500 uppercase font-medium">Present</p>
                <p className="text-2xl font-bold text-green-600">{attendanceSummary.present || 0}</p>
              </div>
              <div className="bg-white rounded-lg shadow-md p-4 border-l-4 border-red-500">
                <p className="text-xs text-gray-500 uppercase font-medium">Absent</p>
                <p className="text-2xl font-bold text-red-600">{attendanceSummary.absent || 0}</p>
              </div>
              <div className="bg-white rounded-lg shadow-md p-4 border-l-4 border-orange-500">
                <p className="text-xs text-gray-500 uppercase font-medium">Late</p>
                <p className="text-2xl font-bold text-orange-600">{attendanceSummary.late || 0}</p>
              </div>
              <div className="bg-white rounded-lg shadow-md p-4 border-l-4 border-purple-500">
                <p className="text-xs text-gray-500 uppercase font-medium">OT Employees</p>
                <p className="text-2xl font-bold text-purple-600">{attendanceSummary.ot_employees || 0}</p>
              </div>
              <div className="bg-white rounded-lg shadow-md p-4 border-l-4 border-indigo-500">
                <p className="text-xs text-gray-500 uppercase font-medium">Total OT Hours</p>
                <p className="text-2xl font-bold text-indigo-600">{attendanceSummary.total_ot_hours || 0}h</p>
              </div>
            </div>

            {/* Charts View */}
            {attendanceView === 'chart' && hrAttendance.length > 0 && (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
                {/* Attendance Pie Chart */}
                <div className="bg-white rounded-lg shadow-md p-6">
                  <h3 className="text-lg font-semibold text-gray-900 mb-4">
                    <i className="fas fa-chart-pie text-orange-500 mr-2"></i>Attendance Distribution
                  </h3>
                  <ResponsiveContainer width="100%" height={300}>
                    <PieChart>
                      <Pie
                        data={[
                          { name: 'Present', value: attendanceSummary.present || 0 },
                          { name: 'Absent', value: attendanceSummary.absent || 0 },
                          { name: 'Late', value: attendanceSummary.late || 0 }
                        ].filter(d => d.value > 0)}
                        cx="50%"
                        cy="50%"
                        innerRadius={60}
                        outerRadius={100}
                        paddingAngle={3}
                        dataKey="value"
                        label={({ name, value, percent }) => `${name}: ${value} (${(percent * 100).toFixed(0)}%)`}
                      >
                        <Cell fill="#22c55e" />
                        <Cell fill="#ef4444" />
                        <Cell fill="#f97316" />
                      </Pie>
                      <Tooltip />
                      <Legend />
                    </PieChart>
                  </ResponsiveContainer>
                </div>

                {/* OT Distribution Chart */}
                <div className="bg-white rounded-lg shadow-md p-6">
                  <h3 className="text-lg font-semibold text-gray-900 mb-4">
                    <i className="fas fa-clock text-purple-500 mr-2"></i>Top OT Employees
                  </h3>
                  <ResponsiveContainer width="100%" height={300}>
                    <BarChart
                      data={(() => {
                        const otData = hrAttendance
                          .filter(a => a.ot_hours > 0)
                          .reduce((acc, a) => {
                            const existing = acc.find(x => x.employee_id === a.employee_id);
                            if (existing) { existing.ot_hours += a.ot_hours; }
                            else { acc.push({ name: a.full_name?.split(' ')[0] || a.employee_id, employee_id: a.employee_id, ot_hours: a.ot_hours }); }
                            return acc;
                          }, [])
                          .sort((a, b) => b.ot_hours - a.ot_hours)
                          .slice(0, 10);
                        return otData;
                      })()}
                      layout="vertical"
                      margin={{ left: 60, right: 20, top: 5, bottom: 5 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis type="number" unit="h" />
                      <YAxis type="category" dataKey="name" width={55} tick={{ fontSize: 12 }} />
                      <Tooltip formatter={(value) => [`${value}h`, 'OT Hours']} />
                      <Bar dataKey="ot_hours" fill="#8b5cf6" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                  {hrAttendance.filter(a => a.ot_hours > 0).length === 0 && (
                    <p className="text-center text-gray-400 mt-4">No OT data for selected period</p>
                  )}
                </div>

                {/* Department-wise Summary */}
                <div className="bg-white rounded-lg shadow-md p-6 lg:col-span-2">
                  <h3 className="text-lg font-semibold text-gray-900 mb-4">
                    <i className="fas fa-building text-blue-500 mr-2"></i>Department-wise Attendance
                  </h3>
                  <ResponsiveContainer width="100%" height={280}>
                    <BarChart
                      data={(() => {
                        const deptMap = {};
                        hrAttendance.forEach(a => {
                          const dept = a.department || 'Unknown';
                          if (!deptMap[dept]) deptMap[dept] = { name: dept, Present: 0, Absent: 0, Late: 0, OT: 0 };
                          if (a.status === 'Present') deptMap[dept].Present++;
                          else if (a.status === 'Late') { deptMap[dept].Late++; deptMap[dept].Present++; }
                          else if (a.status === 'Absent') deptMap[dept].Absent++;
                          if (a.ot_hours > 0) deptMap[dept].OT += a.ot_hours;
                        });
                        return Object.values(deptMap).sort((a, b) => (b.Present + b.Late) - (a.Present + a.Late));
                      })()}
                      margin={{ left: 10, right: 10, top: 5, bottom: 5 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                      <YAxis />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="Present" fill="#22c55e" stackId="a" />
                      <Bar dataKey="Late" fill="#f97316" stackId="a" />
                      <Bar dataKey="Absent" fill="#ef4444" stackId="a" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}

            {/* Table View */}
            <div className="bg-white rounded-lg shadow-md">
              <div className="px-6 py-4 border-b border-gray-200 flex justify-between items-center">
                <h3 className="text-lg font-medium text-gray-900">
                  <i className="fas fa-table mr-2 text-gray-600"></i>
                  Attendance Records
                </h3>
                <div className="flex items-center gap-3">
                  <span className="text-sm text-gray-500">
                    {hrAttendance.filter(a => a.status !== 'Absent').length} present / {hrAttendance.filter(a => a.status === 'Absent').length} absent
                  </span>
                </div>
              </div>

              {hrAttendanceLoading ? (
                <div className="p-8 text-center">
                  <i className="fas fa-spinner fa-spin text-4xl text-orange-600"></i>
                  <p className="text-gray-500 mt-2">Loading attendance from device...</p>
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-gray-200">
                    <thead className="bg-gray-50">
                      <tr>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Emp ID</th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Employee Name</th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Department</th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Date</th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Shift</th>
                        <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase">Status</th>
                        <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase">Punch In</th>
                        <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase">Punch Out</th>
                        <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase">Hours</th>
                        <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase">OT</th>
                        <th className="px-4 py-3 text-center text-xs font-medium text-gray-500 uppercase">History</th>
                      </tr>
                    </thead>
                    <tbody className="bg-white divide-y divide-gray-200">
                      {hrAttendance.map((record, idx) => (
                        <tr key={`${record.employee_id}-${record.date}-${idx}`} className={`hover:bg-gray-50 ${record.status === 'Absent' ? 'bg-red-50' : record.is_late ? 'bg-orange-50' : ''}`}>
                          <td className="px-4 py-3 text-sm font-mono text-gray-900">{record.employee_id}</td>
                          <td className="px-4 py-3">
                            <button
                              onClick={() => fetchEmployeeHistory(record.employee_id, record.full_name)}
                              className="text-sm font-medium text-blue-600 hover:text-blue-800 hover:underline text-left"
                              title="Click to view full history & download report"
                            >
                              {record.full_name}
                            </button>
                          </td>
                          <td className="px-4 py-3 text-sm text-gray-500">
                            {typeof record.department === 'object' ? (record.department?.dept_name || '-') : (record.department || '-')}
                          </td>
                          <td className="px-4 py-3 text-sm text-gray-900">{record.date}</td>
                          <td className="px-4 py-3 text-xs text-gray-500">{record.shift_name || '-'}</td>
                          <td className="px-4 py-3 text-center">
                            <span className={`px-2 py-1 text-xs font-semibold rounded-full ${record.status === 'Present' ? 'bg-green-100 text-green-800' :
                              record.status === 'Late' ? 'bg-orange-100 text-orange-800' :
                                record.status === 'Absent' ? 'bg-red-100 text-red-800' :
                                  'bg-gray-100 text-gray-800'
                              }`}>
                              {record.status}
                            </span>
                          </td>
                          <td className="px-4 py-3 text-sm text-center font-mono text-green-700">{record.clock_in || '-'}</td>
                          <td className="px-4 py-3 text-sm text-center font-mono text-red-700">{record.clock_out || '-'}</td>
                          <td className="px-4 py-3 text-sm text-center font-semibold">{record.hours_worked ? `${record.hours_worked}h` : '-'}</td>
                          <td className="px-4 py-3 text-center">
                            {record.ot_hours > 0 ? (
                              <span className="px-2 py-1 text-xs font-bold bg-purple-100 text-purple-800 rounded-full">{record.ot_hours}h</span>
                            ) : '-'}
                          </td>
                          <td className="px-4 py-3 text-center">
                            {record.status !== 'Absent' && (
                              <button
                                onClick={() => fetchEmployeeHistory(record.employee_id, record.full_name)}
                                className="text-blue-500 hover:text-blue-700"
                                title="View full history"
                              >
                                <i className="fas fa-history"></i>
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                      {hrAttendance.length === 0 && !hrAttendanceLoading && (
                        <tr>
                          <td colSpan="11" className="px-6 py-12 text-center text-gray-500">
                            <i className="fas fa-calendar-times text-5xl mb-3 text-gray-300"></i>
                            <p className="text-lg font-medium">No attendance records found</p>
                            <p className="text-sm mt-1">Select a date range and click Search to load data from the biometric device</p>
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* Employee History Modal - Full Drill-Down */}
            {employeeHistoryModal.show && (
              <div className="fixed inset-0 bg-black bg-opacity-60 flex items-center justify-center z-50">
                <div className="bg-white rounded-xl shadow-2xl w-full max-w-5xl mx-4 max-h-[90vh] flex flex-col">
                  {/* Modal Header */}
                  <div className="px-6 py-4 border-b border-gray-200 flex justify-between items-center bg-gradient-to-r from-blue-600 to-indigo-600 text-white rounded-t-xl">
                    <div>
                      <h3 className="text-lg font-bold">
                        <i className="fas fa-user-clock mr-2"></i>
                        {employeeHistoryModal.employee?.full_name} ({employeeHistoryModal.employee?.employee_id})
                      </h3>
                      <p className="text-blue-100 text-sm">
                        {employeeHistoryModal.employee?.department || 'N/A'} | Shift: {employeeHistoryModal.shift?.shift_name || 'Loading...'} ({employeeHistoryModal.shift?.shift_from} - {employeeHistoryModal.shift?.shift_to})
                      </p>
                    </div>
                    <div className="flex gap-2">
                      <button
                        onClick={downloadEmployeeHistoryCSV}
                        disabled={!employeeHistoryModal.records.length}
                        className="px-3 py-2 bg-white/20 rounded-lg hover:bg-white/30 text-sm disabled:opacity-50"
                      >
                        <i className="fas fa-download mr-1"></i>Download CSV
                      </button>
                      <button
                        onClick={() => setEmployeeHistoryModal({ show: false, employee: null, records: [], summary: null, shift: null, loading: false })}
                        className="px-3 py-2 bg-white/20 rounded-lg hover:bg-white/30"
                      >
                        <i className="fas fa-times"></i>
                      </button>
                    </div>
                  </div>

                  {employeeHistoryModal.loading ? (
                    <div className="p-12 text-center">
                      <i className="fas fa-spinner fa-spin text-4xl text-blue-600"></i>
                      <p className="text-gray-500 mt-3">Loading employee history...</p>
                    </div>
                  ) : (
                    <div className="flex-1 overflow-y-auto p-6">
                      {/* Employee Summary Cards + Pie */}
                      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
                        <div className="bg-green-50 rounded-lg p-4 border border-green-200">
                          <p className="text-xs text-green-600 font-medium uppercase">Present Days</p>
                          <p className="text-3xl font-bold text-green-700">{employeeHistoryModal.summary?.present || 0}</p>
                        </div>
                        <div className="bg-red-50 rounded-lg p-4 border border-red-200">
                          <p className="text-xs text-red-600 font-medium uppercase">Absent Days</p>
                          <p className="text-3xl font-bold text-red-700">{employeeHistoryModal.summary?.absent || 0}</p>
                        </div>
                        <div className="bg-purple-50 rounded-lg p-4 border border-purple-200">
                          <p className="text-xs text-purple-600 font-medium uppercase">Total OT Hours</p>
                          <p className="text-3xl font-bold text-purple-700">{employeeHistoryModal.summary?.total_ot || 0}h</p>
                        </div>
                        <div className="bg-blue-50 rounded-lg p-4 border border-blue-200">
                          <p className="text-xs text-blue-600 font-medium uppercase">Avg Hours/Day</p>
                          <p className="text-3xl font-bold text-blue-700">{employeeHistoryModal.summary?.avg_hours || 0}</p>
                        </div>
                      </div>

                      {/* Pie Chart + Stats */}
                      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
                        <div className="bg-white border rounded-lg p-4">
                          <h4 className="text-sm font-semibold text-gray-700 mb-3">Attendance Breakdown</h4>
                          <ResponsiveContainer width="100%" height={200}>
                            <PieChart>
                              <Pie
                                data={[
                                  { name: 'Present', value: (employeeHistoryModal.summary?.present || 0) - (employeeHistoryModal.summary?.late || 0) },
                                  { name: 'Late', value: employeeHistoryModal.summary?.late || 0 },
                                  { name: 'Absent', value: employeeHistoryModal.summary?.absent || 0 }
                                ].filter(d => d.value > 0)}
                                cx="50%"
                                cy="50%"
                                innerRadius={40}
                                outerRadius={70}
                                paddingAngle={3}
                                dataKey="value"
                              >
                                <Cell fill="#22c55e" />
                                <Cell fill="#f97316" />
                                <Cell fill="#ef4444" />
                              </Pie>
                              <Tooltip />
                              <Legend />
                            </PieChart>
                          </ResponsiveContainer>
                        </div>
                        <div className="bg-white border rounded-lg p-4 lg:col-span-2">
                          <h4 className="text-sm font-semibold text-gray-700 mb-3">Performance Summary (Last 3 Months)</h4>
                          <div className="grid grid-cols-2 gap-3">
                            <div className="flex justify-between py-2 border-b">
                              <span className="text-sm text-gray-500">Total Working Days</span>
                              <span className="font-semibold">{employeeHistoryModal.summary?.total_days || 0}</span>
                            </div>
                            <div className="flex justify-between py-2 border-b">
                              <span className="text-sm text-gray-500">Days Present</span>
                              <span className="font-semibold text-green-600">{employeeHistoryModal.summary?.present || 0}</span>
                            </div>
                            <div className="flex justify-between py-2 border-b">
                              <span className="text-sm text-gray-500">Days Absent</span>
                              <span className="font-semibold text-red-600">{employeeHistoryModal.summary?.absent || 0}</span>
                            </div>
                            <div className="flex justify-between py-2 border-b">
                              <span className="text-sm text-gray-500">Late Arrivals</span>
                              <span className="font-semibold text-orange-600">{employeeHistoryModal.summary?.late || 0}</span>
                            </div>
                            <div className="flex justify-between py-2 border-b">
                              <span className="text-sm text-gray-500">Total Hours Worked</span>
                              <span className="font-semibold">{employeeHistoryModal.summary?.total_hours || 0}h</span>
                            </div>
                            <div className="flex justify-between py-2 border-b">
                              <span className="text-sm text-gray-500">Total OT Hours</span>
                              <span className="font-semibold text-purple-600">{employeeHistoryModal.summary?.total_ot || 0}h</span>
                            </div>
                            <div className="flex justify-between py-2 border-b">
                              <span className="text-sm text-gray-500">Avg Hours/Day</span>
                              <span className="font-semibold">{employeeHistoryModal.summary?.avg_hours || 0}h</span>
                            </div>
                            <div className="flex justify-between py-2 border-b">
                              <span className="text-sm text-gray-500">Attendance Rate</span>
                              <span className="font-semibold text-blue-600">
                                {employeeHistoryModal.summary?.total_days > 0
                                  ? ((employeeHistoryModal.summary.present / employeeHistoryModal.summary.total_days) * 100).toFixed(1)
                                  : 0}%
                              </span>
                            </div>
                          </div>
                        </div>
                      </div>

                      {/* Punch History Table */}
                      <div className="border rounded-lg overflow-hidden">
                        <div className="bg-gray-50 px-4 py-3 border-b flex justify-between items-center">
                          <h4 className="font-semibold text-gray-800">
                            <i className="fas fa-list mr-2"></i>Daily Punch Records (Last 3 Months)
                          </h4>
                          <span className="text-sm text-gray-500">{employeeHistoryModal.records.length} days</span>
                        </div>
                        <div className="overflow-x-auto max-h-96">
                          <table className="min-w-full divide-y divide-gray-200">
                            <thead className="bg-gray-50 sticky top-0">
                              <tr>
                                <th className="px-4 py-2 text-left text-xs font-medium text-gray-500 uppercase">Date</th>
                                <th className="px-4 py-2 text-left text-xs font-medium text-gray-500 uppercase">Day</th>
                                <th className="px-4 py-2 text-center text-xs font-medium text-gray-500 uppercase">Status</th>
                                <th className="px-4 py-2 text-center text-xs font-medium text-gray-500 uppercase">Punch In</th>
                                <th className="px-4 py-2 text-center text-xs font-medium text-gray-500 uppercase">Punch Out</th>
                                <th className="px-4 py-2 text-center text-xs font-medium text-gray-500 uppercase">Hours</th>
                                <th className="px-4 py-2 text-center text-xs font-medium text-gray-500 uppercase">OT</th>
                                <th className="px-4 py-2 text-center text-xs font-medium text-gray-500 uppercase">Punches</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-gray-200">
                              {employeeHistoryModal.records.map((r, i) => (
                                <tr key={i} className={`${r.status === 'Absent' ? 'bg-red-50' : r.is_late ? 'bg-orange-50' : 'hover:bg-gray-50'}`}>
                                  <td className="px-4 py-2 text-sm text-gray-900">{r.date}</td>
                                  <td className="px-4 py-2 text-sm text-gray-500">{r.day}</td>
                                  <td className="px-4 py-2 text-center">
                                    <span className={`px-2 py-0.5 text-xs font-semibold rounded-full ${r.status === 'Present' ? 'bg-green-100 text-green-800' :
                                      r.status === 'Late' ? 'bg-orange-100 text-orange-800' :
                                        'bg-red-100 text-red-800'
                                      }`}>{r.status}</span>
                                  </td>
                                  <td className="px-4 py-2 text-sm text-center font-mono text-green-700">{r.clock_in || '-'}</td>
                                  <td className="px-4 py-2 text-sm text-center font-mono text-red-700">{r.clock_out || '-'}</td>
                                  <td className="px-4 py-2 text-sm text-center font-semibold">{r.hours_worked ? `${r.hours_worked}h` : '-'}</td>
                                  <td className="px-4 py-2 text-center">
                                    {r.ot_hours > 0 ? (
                                      <span className="text-xs font-bold text-purple-700">{r.ot_hours}h</span>
                                    ) : '-'}
                                  </td>
                                  <td className="px-4 py-2 text-sm text-center text-gray-500">{r.punch_count || 0}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )}
            </>
            )}
          </div>
        )}

        {activeTab === 'payroll-management' && (
          <div>
            {/* Header with Month Selector and Process Button */}
            <div className="flex flex-wrap justify-between items-center mb-6 gap-4">
              <div>
                <h2 className="text-2xl font-bold text-gray-900">Payroll Management</h2>
                <p className="text-gray-600">View salary data from eHR system. Sync punch data for accurate OT calculation.</p>
              </div>
              <div className="flex gap-3 items-center flex-wrap">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Select Month</label>
                  <input
                    type="month"
                    value={payrollMonth}
                    onChange={(e) => setPayrollMonth(e.target.value)}
                    className="px-3 py-2 border border-gray-300 rounded-md"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Search Employee</label>
                  <input
                    type="text"
                    value={payrollSearch}
                    onChange={(e) => setPayrollSearch(e.target.value)}
                    placeholder="ID or Name..."
                    className="px-3 py-2 border border-gray-300 rounded-md w-48"
                    onKeyDown={(e) => e.key === 'Enter' && fetchPayrollData(payrollMonth, payrollSearch)}
                  />
                </div>
                <button
                  onClick={() => fetchPayrollData(payrollMonth, payrollSearch)}
                  className="px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700 mt-6"
                >
                  <i className="fas fa-search mr-2"></i>Search
                </button>
                <button
                  onClick={() => { setPayrollSearch(''); fetchPayrollData(payrollMonth, ''); }}
                  className="px-4 py-2 bg-gray-100 text-gray-700 rounded-md hover:bg-gray-200 mt-6"
                >
                  <i className="fas fa-times mr-2"></i>Clear
                </button>
                <button
                  onClick={() => handleSyncPunchData(payrollMonth)}
                  className="px-4 py-2 bg-purple-600 text-white rounded-md hover:bg-purple-700 mt-6"
                  title="Sync punch data from biometric device and calculate OT"
                >
                  <i className="fas fa-sync-alt mr-2"></i>Sync Punch & OT
                </button>
              </div>
            </div>


            {/* Summary Cards */}
            {payrollSummary && (
              <div className="grid grid-cols-2 lg:grid-cols-6 gap-4 mb-6">
                <div className="bg-white rounded-lg shadow-md p-4">
                  <p className="text-sm text-gray-500">Employees</p>
                  <p className="text-2xl font-bold text-blue-600">{payrollSummary.total_employees}</p>
                </div>
                <div className="bg-white rounded-lg shadow-md p-4">
                  <p className="text-sm text-gray-500">Total Basic</p>
                  <p className="text-xl font-bold text-gray-700">₹{payrollSummary.total_basic?.toLocaleString()}</p>
                </div>
                <div className="bg-white rounded-lg shadow-md p-4">
                  <p className="text-sm text-gray-500">Allowances</p>
                  <p className="text-xl font-bold text-purple-600">₹{payrollSummary.total_allowances?.toLocaleString()}</p>
                </div>
                <div className="bg-white rounded-lg shadow-md p-4">
                  <p className="text-sm text-gray-500">Overtime</p>
                  <p className="text-xl font-bold text-orange-600">₹{payrollSummary.total_overtime?.toLocaleString()}</p>
                </div>
                <div className="bg-white rounded-lg shadow-md p-4">
                  <p className="text-sm text-gray-500">Deductions</p>
                  <p className="text-xl font-bold text-red-600">₹{payrollSummary.total_deductions?.toLocaleString()}</p>
                </div>
                <div className="bg-white rounded-lg shadow-md p-4">
                  <p className="text-sm text-gray-500">Net Payroll</p>
                  <p className="text-xl font-bold text-green-600">₹{payrollSummary.total_net_pay?.toLocaleString()}</p>
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {/* Payroll Table */}
              <div className="lg:col-span-2 bg-white rounded-lg shadow-md">
                <div className="px-6 py-4 border-b border-gray-200">
                  <h3 className="text-lg font-medium text-gray-900">
                    <i className="fas fa-file-invoice-dollar mr-2 text-blue-600"></i>
                    Payroll for {payrollMonth}
                  </h3>
                </div>

                {payrollLoading ? (
                  <div className="p-8 text-center">
                    <i className="fas fa-spinner fa-spin text-4xl text-blue-600"></i>
                    <p className="text-gray-500 mt-2">Loading payroll data...</p>
                  </div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="min-w-full divide-y divide-gray-200">
                      <thead className="bg-gray-50">
                        <tr>
                          <th className="px-3 py-3 text-left text-xs font-medium text-gray-500 uppercase">Employee</th>
                          <th className="px-3 py-3 text-left text-xs font-medium text-gray-500 uppercase">Dept/Position</th>
                          <th className="px-3 py-3 text-center text-xs font-medium text-gray-500 uppercase">Days</th>
                          <th className="px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">Gross</th>
                          <th className="px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">PF</th>
                          <th className="px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">ESI</th>
                          <th className="px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">PT</th>
                          <th className="px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">Total Ded.</th>
                          <th className="px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">Net Pay</th>
                          <th className="px-3 py-3 text-center text-xs font-medium text-gray-500 uppercase">Actions</th>
                        </tr>
                      </thead>
                      <tbody className="bg-white divide-y divide-gray-200">
                        {payrollData.map((record) => (
                          <tr key={record.id} className="hover:bg-gray-50">
                            <td className="px-3 py-3 whitespace-nowrap">
                              <div className="text-sm font-medium text-gray-900">{record.full_name}</div>
                              <div className="text-xs text-gray-500">ID: {record.employee_id}</div>
                            </td>
                            <td className="px-3 py-3 whitespace-nowrap">
                              <div className="text-sm text-gray-900">
                                {typeof record.department === 'object' ? (record.department?.dept_name || '-') : (record.department || '-')}
                              </div>
                              <div className="text-xs text-gray-500">{record.position || '-'}</div>
                            </td>
                            <td className="px-3 py-3 whitespace-nowrap text-center">
                              <div className="text-sm text-green-600 font-medium">{record.present_days || 0}</div>
                              <div className="text-xs text-red-500">LOP: {record.lop_days || 0}</div>
                            </td>
                            <td className="px-3 py-3 whitespace-nowrap text-sm text-right text-gray-900">₹{record.gross_salary?.toLocaleString()}</td>
                            <td className="px-3 py-3 whitespace-nowrap text-sm text-right text-orange-600">₹{record.pf_deduction?.toLocaleString()}</td>
                            <td className="px-3 py-3 whitespace-nowrap text-sm text-right text-orange-600">₹{record.esi_deduction?.toLocaleString()}</td>
                            <td className="px-3 py-3 whitespace-nowrap text-sm text-right text-orange-600">₹{record.professional_tax?.toLocaleString()}</td>
                            <td className="px-3 py-3 whitespace-nowrap text-sm text-right text-red-600 font-medium">₹{record.deductions?.toLocaleString()}</td>
                            <td className="px-3 py-3 whitespace-nowrap text-sm text-right font-bold text-green-600">₹{record.net_pay?.toLocaleString()}</td>
                            <td className="px-3 py-3 whitespace-nowrap text-center">
                              <button
                                onClick={() => handleViewPayslip(record.employee_id)}
                                className="text-blue-600 hover:text-blue-900 text-sm"
                                title="View Payslip"
                              >
                                <i className="fas fa-file-alt"></i>
                              </button>
                            </td>
                          </tr>
                        ))}
                        {payrollData.length === 0 && (
                          <tr>
                            <td colSpan="10" className="px-4 py-8 text-center text-gray-500">
                              <i className="fas fa-search text-4xl mb-2"></i>
                              <p>No payroll data for {payrollMonth}.</p>
                              <p className="text-sm">Try selecting a different month (e.g., December 2025).</p>
                            </td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                  </div>

                )}
              </div>

              {/* Salary Configuration */}
              <div className="bg-white rounded-lg shadow-md">
                <div className="px-6 py-4 border-b border-gray-200">
                  <h3 className="text-lg font-medium text-gray-900">
                    <i className="fas fa-cog mr-2 text-gray-600"></i>
                    Salary Configuration
                  </h3>
                  <p className="text-sm text-gray-500">Set base salary for employees</p>
                </div>
                <div className="overflow-y-auto max-h-96">
                  {salaryConfigs.map((emp) => (
                    <div key={emp.employee_id} className="px-4 py-3 border-b hover:bg-gray-50 flex justify-between items-center">
                      <div>
                        <p className="font-medium text-gray-900 text-sm">{emp.full_name}</p>
                        <p className="text-xs text-gray-500">{emp.department || 'No Dept'}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-medium text-green-600">
                          ₹{(emp.basic_salary || 0).toLocaleString()}
                        </span>
                        <button
                          onClick={() => setEditSalaryModal({ show: true, employee: { ...emp } })}
                          className="text-blue-600 hover:text-blue-900"
                          title="Edit Salary"
                        >
                          <i className="fas fa-edit text-sm"></i>
                        </button>
                      </div>
                    </div>
                  ))}
                  {salaryConfigs.length === 0 && (
                    <div className="p-4 text-center text-gray-500">
                      <p>No employees found</p>
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* Payroll Info Box */}
            <div className="mt-6 bg-blue-50 border border-blue-200 rounded-lg p-4">
              <h4 className="font-medium text-blue-900 mb-2">
                <i className="fas fa-info-circle mr-2"></i>Payroll & OT Calculation (Deeproots Method)
              </h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm text-blue-800">
                <div>
                  <p><strong>Shift-Based OT Calculation:</strong></p>
                  <ul className="list-disc list-inside ml-2">
                    <li>Each employee assigned specific shift (from Shift Master)</li>
                    <li>Shift defines: Hours, Start/End time, OT threshold</li>
                    <li>Hours worked = Punch Out - Punch In</li>
                    <li>OT Hours = Hours worked - Shift OT threshold</li>
                    <li>OT Rate: 1.5× hourly rate (2× for holidays)</li>
                  </ul>
                </div>
                <div>
                  <p><strong>Payroll Source:</strong></p>
                  <ul className="list-disc list-inside ml-2">
                    <li>Data from eHR ESalary table (existing payroll)</li>
                    <li>Includes: Basic, HRA, Allowances, OT Pay</li>
                    <li>Deductions: PF, ESI, Professional Tax, LOP</li>
                    <li>Click "Sync Punch & OT" to update attendance from device</li>
                    <li>Payroll calculated on 26-day month basis</li>
                  </ul>
                </div>
              </div>
            </div>

            {/* Edit Salary Modal */}
            {editSalaryModal.show && (
              <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
                <div className="bg-white rounded-xl shadow-2xl p-6 w-full max-w-md mx-4">
                  <div className="flex justify-between items-center mb-4">
                    <h3 className="text-lg font-semibold text-gray-900">
                      <i className="fas fa-rupee-sign text-green-600 mr-2"></i>
                      Edit Salary
                    </h3>
                    <button onClick={() => setEditSalaryModal({ show: false, employee: null })} className="text-gray-400 hover:text-gray-600">
                      <i className="fas fa-times"></i>
                    </button>
                  </div>

                  <form onSubmit={handleUpdateSalary}>
                    <div className="mb-4">
                      <p className="text-sm text-gray-600 mb-2">
                        <strong>Employee:</strong> {editSalaryModal.employee?.full_name}
                      </p>
                      <p className="text-sm text-gray-600">
                        <strong>Department:</strong> {editSalaryModal.employee?.department || 'N/A'}
                      </p>
                    </div>

                    <div className="mb-4">
                      <label className="block text-sm font-medium text-gray-700 mb-1">Basic Salary (₹)</label>
                      <input
                        type="number"
                        value={editSalaryModal.employee?.basic_salary || ''}
                        onChange={(e) => setEditSalaryModal({
                          ...editSalaryModal,
                          employee: { ...editSalaryModal.employee, basic_salary: parseFloat(e.target.value) || 0 }
                        })}
                        className="w-full px-3 py-2 border border-gray-300 rounded-md"
                        placeholder="e.g., 50000"
                        min="0"
                        step="100"
                      />
                    </div>

                    <div className="flex justify-end gap-3">
                      <button type="button" onClick={() => setEditSalaryModal({ show: false, employee: null })} className="px-4 py-2 border border-gray-300 rounded-md text-gray-700 hover:bg-gray-50">Cancel</button>
                      <button type="submit" className="px-4 py-2 bg-green-600 text-white rounded-md hover:bg-green-700">
                        <i className="fas fa-save mr-2"></i>Save
                      </button>
                    </div>
                  </form>
                </div>
              </div>
            )}

            {/* Payslip Modal */}
            {payslipModal.show && payslipModal.data && (
              <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 overflow-y-auto">
                <div className="bg-white rounded-xl shadow-2xl p-6 w-full max-w-2xl mx-4 my-8">
                  <div className="flex justify-between items-center mb-4">
                    <h3 className="text-lg font-semibold text-gray-900">
                      <i className="fas fa-file-invoice-dollar text-blue-600 mr-2"></i>
                      Payslip - {payslipModal.data.month}
                    </h3>
                    <div className="flex gap-2">
                      <button onClick={handleDownloadPayslip} className="text-green-600 hover:text-green-800" title="Download">
                        <i className="fas fa-download text-xl"></i>
                      </button>
                      <button onClick={() => setPayslipModal({ show: false, data: null })} className="text-gray-400 hover:text-gray-600">
                        <i className="fas fa-times text-xl"></i>
                      </button>
                    </div>
                  </div>

                  {/* Company Header */}
                  <div className="text-center border-b pb-4 mb-4">
                    <h2 className="text-xl font-bold text-gray-900">{payslipModal.data.company_name}</h2>
                    <p className="text-sm text-gray-600">Payslip for {payslipModal.data.month}</p>
                  </div>

                  {/* Employee Details */}
                  <div className="grid grid-cols-2 gap-4 mb-4 text-sm">
                    <div>
                      <p><strong>Employee ID:</strong> {payslipModal.data.employee.employee_id}</p>
                      <p><strong>Name:</strong> {payslipModal.data.employee.name}</p>
                    </div>
                    <div>
                      <p><strong>Department:</strong> {payslipModal.data.employee.department || 'N/A'}</p>
                      <p><strong>Designation:</strong> {payslipModal.data.employee.designation || 'N/A'}</p>
                    </div>
                  </div>

                  {/* Attendance Summary */}
                  <div className="bg-gray-50 rounded-lg p-3 mb-4">
                    <h4 className="font-medium text-gray-700 mb-2">Attendance Summary</h4>
                    <div className="grid grid-cols-3 gap-4 text-sm">
                      <div><strong>Working Days:</strong> {payslipModal.data.attendance.working_days}</div>
                      <div><strong>Days Worked:</strong> {payslipModal.data.attendance.days_worked}</div>
                      <div><strong>Leave Days:</strong> {payslipModal.data.attendance.leave_days}</div>
                    </div>
                  </div>

                  {/* Earnings & Deductions */}
                  <div className="grid grid-cols-2 gap-4 mb-4">
                    <div className="border rounded-lg p-3">
                      <h4 className="font-medium text-green-700 mb-2 border-b pb-1">Earnings</h4>
                      <div className="space-y-1 text-sm">
                        <div className="flex justify-between"><span>Basic Salary</span><span>₹{payslipModal.data.earnings.basic_salary?.toLocaleString()}</span></div>
                        <div className="flex justify-between"><span>HRA</span><span>₹{payslipModal.data.earnings.hra?.toLocaleString()}</span></div>
                        <div className="flex justify-between"><span>Conveyance</span><span>₹{payslipModal.data.earnings.conveyance_allowance?.toLocaleString()}</span></div>
                        <div className="flex justify-between"><span>Medical</span><span>₹{payslipModal.data.earnings.medical_allowance?.toLocaleString()}</span></div>
                        <div className="flex justify-between"><span>Overtime</span><span>₹{payslipModal.data.earnings.overtime_pay?.toLocaleString()}</span></div>
                        <div className="flex justify-between font-bold border-t pt-1 mt-1"><span>Total Earnings</span><span className="text-green-600">₹{payslipModal.data.earnings.total_earnings?.toLocaleString()}</span></div>
                      </div>
                    </div>
                    <div className="border rounded-lg p-3">
                      <h4 className="font-medium text-red-700 mb-2 border-b pb-1">Deductions</h4>
                      <div className="space-y-1 text-sm">
                        <div className="flex justify-between"><span>Provident Fund</span><span>₹{payslipModal.data.deductions.provident_fund?.toLocaleString()}</span></div>
                        <div className="flex justify-between"><span>Professional Tax</span><span>₹{payslipModal.data.deductions.professional_tax?.toLocaleString()}</span></div>
                        <div className="flex justify-between"><span>LOP Deduction</span><span>₹{payslipModal.data.deductions.lop_deduction?.toLocaleString()}</span></div>
                        <div className="flex justify-between font-bold border-t pt-1 mt-1"><span>Total Deductions</span><span className="text-red-600">₹{payslipModal.data.deductions.total_deductions?.toLocaleString()}</span></div>
                      </div>
                    </div>
                  </div>

                  {/* Net Pay */}
                  <div className="bg-green-50 rounded-lg p-4 text-center">
                    <p className="text-sm text-gray-600">Net Pay</p>
                    <p className="text-3xl font-bold text-green-600">₹{payslipModal.data.net_pay?.toLocaleString()}</p>
                  </div>

                  <p className="text-xs text-gray-400 text-center mt-4">This is a computer-generated payslip</p>
                </div>
              </div>
            )}
          </div>
        )}

        {activeTab === 'document-review' && (
          <div>
            <div className="mb-6">
              <h2 className="text-2xl font-bold text-gray-900 mb-2">Document Review Center</h2>
              <p className="text-gray-600">Review and manage employee submitted documents</p>
            </div>

            <div className="bg-white rounded-lg shadow-md">
              <div className="px-6 py-4 border-b border-gray-200">
                <div className="flex justify-between items-center">
                  <h3 className="text-lg font-medium text-gray-900">Document Reviews</h3>
                  <div className="flex items-center space-x-3">
                    <span className="bg-yellow-100 text-yellow-800 text-xs font-medium px-2.5 py-0.5 rounded-full">
                      {documents.filter(d => d.approval_status === 'Pending').length} Pending
                    </span>
                    <button
                      onClick={fetchDocuments}
                      className="text-blue-600 hover:text-blue-800 text-sm"
                    >
                      <i className="fas fa-sync-alt mr-1"></i>Refresh
                    </button>
                  </div>
                </div>
              </div>
              <div className="overflow-x-auto">
                {documentsLoading ? (
                  <div className="text-center py-12">
                    <i className="fas fa-spinner fa-spin text-4xl text-blue-500 mb-3"></i>
                    <p className="text-gray-600">Loading documents...</p>
                  </div>
                ) : documents.length === 0 ? (
                  <div className="text-center py-12">
                    <i className="fas fa-inbox text-4xl text-gray-300 mb-3"></i>
                    <p className="text-gray-600">No documents uploaded yet</p>
                  </div>
                ) : (
                  <table className="min-w-full divide-y divide-gray-200">
                    <thead className="bg-gray-50">
                      <tr>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Employee</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Document Type</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Document Name</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Uploaded</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Status</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="bg-white divide-y divide-gray-200">
                      {documents.map((doc) => (
                        <tr key={doc.id} className="hover:bg-gray-50">
                          <td className="px-6 py-4 whitespace-nowrap">
                            <div className="text-sm font-medium text-gray-900">{doc.employee_name}</div>
                            <div className="text-sm text-gray-500">{doc.employee_id}</div>
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{doc.document_type}</td>
                          <td className="px-6 py-4 text-sm text-gray-900">
                            <div className="max-w-xs truncate" title={doc.document_name}>
                              {doc.document_name}
                            </div>
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                            {doc.uploaded_at ? new Date(doc.uploaded_at).toLocaleDateString() : 'N/A'}
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap">
                            <span className={`px-2 inline-flex text-xs leading-5 font-semibold rounded-full ${doc.approval_status === 'Approved' ? 'bg-green-100 text-green-800' :
                              doc.approval_status === 'Rejected' ? 'bg-red-100 text-red-800' :
                                'bg-yellow-100 text-yellow-800'
                              }`}>
                              {doc.approval_status || 'Pending'}
                            </span>
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap text-sm font-medium space-x-2">
                            <button
                              onClick={() => handleReviewDocument(doc)}
                              className="text-blue-600 hover:text-blue-900"
                            >
                              Review
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </div>

            {/* Review Modal */}
            {reviewModal.show && reviewModal.document && (
              <div className="fixed inset-0 bg-gray-600 bg-opacity-50 overflow-y-auto h-full w-full z-50">
                <div className="relative top-20 mx-auto p-8 border w-full max-w-2xl shadow-lg rounded-lg bg-white">
                  <div className="flex justify-between items-center mb-6">
                    <h3 className="text-xl font-bold text-gray-900">Document Review</h3>
                    <button
                      onClick={() => setReviewModal({ show: false, document: null })}
                      className="text-gray-400 hover:text-gray-600"
                    >
                      <i className="fas fa-times text-2xl"></i>
                    </button>
                  </div>

                  <div className="space-y-4 mb-6">
                    <div className="bg-gray-50 p-4 rounded-lg">
                      <div className="grid grid-cols-2 gap-4">
                        <div>
                          <label className="text-sm font-medium text-gray-600">Employee Name</label>
                          <p className="text-sm font-semibold text-gray-900">{reviewModal.document.employee_name}</p>
                        </div>
                        <div>
                          <label className="text-sm font-medium text-gray-600">Employee ID</label>
                          <p className="text-sm font-semibold text-gray-900">{reviewModal.document.employee_id}</p>
                        </div>
                        <div>
                          <label className="text-sm font-medium text-gray-600">Document Type</label>
                          <p className="text-sm font-semibold text-gray-900">{reviewModal.document.document_type}</p>
                        </div>
                        <div>
                          <label className="text-sm font-medium text-gray-600">Uploaded Date</label>
                          <p className="text-sm font-semibold text-gray-900">
                            {reviewModal.document.uploaded_at ? new Date(reviewModal.document.uploaded_at).toLocaleString() : 'N/A'}
                          </p>
                        </div>
                        <div className="col-span-2">
                          <label className="text-sm font-medium text-gray-600">Document Name</label>
                          <p className="text-sm font-semibold text-gray-900">{reviewModal.document.document_name}</p>
                        </div>
                        <div className="col-span-2">
                          <label className="text-sm font-medium text-gray-600">File Path (Server Location)</label>
                          <div className="mt-1 bg-blue-50 border border-blue-200 rounded p-3">
                            <p className="text-sm font-mono text-blue-900 break-all">
                              {`D:\\HRApplicaiton\\GLA_HR_Applications\\uploads\\${reviewModal.document.file_path}`}
                            </p>
                          </div>
                          <p className="text-xs text-gray-500 mt-1">
                            <i className="fas fa-info-circle mr-1"></i>
                            Open this path on the server to view the document
                          </p>
                        </div>
                        {reviewModal.document.approval_status !== 'Pending' && (
                          <>
                            <div>
                              <label className="text-sm font-medium text-gray-600">Status</label>
                              <p className={`text-sm font-semibold ${reviewModal.document.approval_status === 'Approved' ? 'text-green-600' : 'text-red-600'
                                }`}>
                                {reviewModal.document.approval_status}
                              </p>
                            </div>
                            <div>
                              <label className="text-sm font-medium text-gray-600">Reviewed By</label>
                              <p className="text-sm font-semibold text-gray-900">{reviewModal.document.approved_by || 'N/A'}</p>
                            </div>
                            {reviewModal.document.notes && (
                              <div className="col-span-2">
                                <label className="text-sm font-medium text-gray-600">Comments</label>
                                <p className="text-sm text-gray-900">{reviewModal.document.notes}</p>
                              </div>
                            )}
                          </>
                        )}
                      </div>
                    </div>

                    {reviewModal.document.approval_status === 'Pending' && (
                      <div>
                        <label className="block text-sm font-medium text-gray-700 mb-2">
                          Comments (Optional)
                        </label>
                        <textarea
                          id="review-comments"
                          rows="3"
                          className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                          placeholder="Enter any comments or feedback..."
                        ></textarea>
                      </div>
                    )}
                  </div>

                  {reviewModal.document.approval_status === 'Pending' && (
                    <div className="flex justify-end space-x-3">
                      <button
                        onClick={() => {
                          const comments = document.getElementById('review-comments').value;
                          handleApproveReject(reviewModal.document.id, 'Rejected', comments);
                        }}
                        disabled={approvalAction.processing}
                        className="px-4 py-2 bg-red-600 text-white rounded-md hover:bg-red-700 disabled:opacity-50"
                      >
                        {approvalAction.processing && approvalAction.documentId === reviewModal.document.id ? (
                          <><i className="fas fa-spinner fa-spin mr-2"></i>Processing...</>
                        ) : (
                          <><i className="fas fa-times-circle mr-2"></i>Reject</>
                        )}
                      </button>
                      <button
                        onClick={() => {
                          const comments = document.getElementById('review-comments').value;
                          handleApproveReject(reviewModal.document.id, 'Approved', comments);
                        }}
                        disabled={approvalAction.processing}
                        className="px-4 py-2 bg-green-600 text-white rounded-md hover:bg-green-700 disabled:opacity-50"
                      >
                        {approvalAction.processing && approvalAction.documentId === reviewModal.document.id ? (
                          <><i className="fas fa-spinner fa-spin mr-2"></i>Processing...</>
                        ) : (
                          <><i className="fas fa-check-circle mr-2"></i>Approve</>
                        )}
                      </button>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        )}

        {activeTab === 'leave-approvals' && (
          <div>
            <div className="mb-6">
              <h2 className="text-2xl font-bold text-gray-900 mb-2">Leave Approval Center</h2>
              <p className="text-gray-600">Review and approve employee leave requests</p>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
              <div className="bg-white rounded-lg shadow-md p-6">
                <h3 className="text-lg font-medium text-gray-900 mb-4">Pending Approvals</h3>
                <div className="text-center">
                  <div className="text-3xl font-bold text-red-600">{stats.pendingApprovals}</div>
                  <p className="text-sm text-gray-600">Requests awaiting review</p>
                </div>
              </div>
              <div className="bg-white rounded-lg shadow-md p-6">
                <h3 className="text-lg font-medium text-gray-900 mb-4">Filter by Status</h3>
                <div className="flex flex-wrap gap-2">
                  {['Pending', 'Approved', 'Rejected', ''].map((status) => (
                    <button
                      key={status || 'All'}
                      onClick={() => {
                        setLeaveFilter(status);
                        fetchPendingLeaves(status);
                      }}
                      className={`px-3 py-1 rounded-full text-sm ${leaveFilter === status
                        ? 'text-white'
                        : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                        }`}
                      style={leaveFilter === status ? { backgroundColor: '#4169E1' } : {}}
                    >
                      {status || 'All'}
                    </button>
                  ))}
                </div>
              </div>
              <div className="bg-white rounded-lg shadow-md p-6">
                <h3 className="text-lg font-medium text-gray-900 mb-4">Leave Policy</h3>
                <div className="space-y-1 text-sm">
                  <div className="flex items-center"><span className="w-3 h-3 bg-purple-500 rounded-full mr-2"></span>EL - Earned Leave (12/year)</div>
                  <div className="flex items-center"><span className="w-3 h-3 bg-orange-500 rounded-full mr-2"></span>LOP - Loss of Pay</div>
                  <div className="text-xs text-gray-500 mt-2 pt-2 border-t">
                    <p>• Max 1 EL per month</p>
                    <p>• Half-day allowed</p>
                    <p>• Unused EL carries forward (expires 1 year)</p>
                  </div>
                </div>
              </div>
            </div>

            <div className="bg-white rounded-lg shadow-md">
              <div className="px-6 py-4 border-b border-gray-200 flex justify-between items-center">
                <h3 className="text-lg font-medium text-gray-900">Leave Requests ({pendingLeaves.length})</h3>
                <button
                  onClick={() => fetchPendingLeaves(leaveFilter)}
                  className="text-sm text-blue-600 hover:text-blue-800"
                >
                  <i className="fas fa-sync-alt mr-1"></i>Refresh
                </button>
              </div>
              <div className="overflow-x-auto">
                {pendingLeaves.length === 0 ? (
                  <div className="text-center py-12 text-gray-500">
                    <i className="fas fa-inbox text-4xl mb-3 text-gray-300"></i>
                    <p>No {leaveFilter.toLowerCase()} leave requests found</p>
                  </div>
                ) : (
                  <table className="min-w-full divide-y divide-gray-200">
                    <thead className="bg-gray-50">
                      <tr>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Employee</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Leave Type</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Duration</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Days</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Reason</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Status</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="bg-white divide-y divide-gray-200">
                      {pendingLeaves.map((leave) => (
                        <tr key={leave.id} className="hover:bg-gray-50">
                          <td className="px-6 py-4 whitespace-nowrap">
                            <div className="text-sm font-medium text-gray-900">{leave.employee_name}</div>
                            <div className="text-xs text-gray-500">{leave.department} • {leave.category}</div>
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap">
                            <span className={`px-2 py-1 text-xs rounded-full ${leave.leave_type === 'CL' ? 'bg-blue-100 text-blue-800' :
                              leave.leave_type === 'SL' ? 'bg-green-100 text-green-800' :
                                leave.leave_type === 'EL' ? 'bg-purple-100 text-purple-800' :
                                  leave.leave_type === 'LOP' ? 'bg-orange-100 text-orange-800' :
                                    'bg-gray-100 text-gray-800'
                              }`}>
                              {leave.leave_type_name || leave.leave_type}
                            </span>
                            {leave.is_half_day && (
                              <span className="ml-1 text-xs text-gray-500">½ {leave.half_day_session || ''}</span>
                            )}
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                            {leave.start_date}
                            {leave.start_date !== leave.end_date && <span> to {leave.end_date}</span>}
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                            {leave.days_requested}
                          </td>
                          <td className="px-6 py-4 text-sm text-gray-900 max-w-xs truncate" title={leave.reason}>
                            {leave.reason}
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap">
                            <span className={`px-2 inline-flex text-xs leading-5 font-semibold rounded-full ${leave.status === 'Approved' ? 'bg-green-100 text-green-800' :
                              leave.status === 'Pending' ? 'bg-yellow-100 text-yellow-800' :
                                leave.status === 'Rejected' ? 'bg-red-100 text-red-800' :
                                  'bg-gray-100 text-gray-800'
                              }`}>
                              {leave.status}
                            </span>
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap text-sm font-medium space-x-2">
                            {leave.status === 'Pending' ? (
                              <>
                                <button
                                  onClick={() => setApproveModal({ show: true, leaveId: leave.id, message: '' })}
                                  disabled={processingLeave === leave.id}
                                  className="text-white px-3 py-1 rounded text-xs transition-colors disabled:opacity-50"
                                  style={{ backgroundColor: '#4169E1' }}
                                >
                                  {processingLeave === leave.id ? '...' : 'Approve'}
                                </button>
                                <button
                                  onClick={() => setRejectModal({ show: true, leaveId: leave.id, reason: '' })}
                                  disabled={processingLeave === leave.id}
                                  className="bg-red-600 hover:bg-red-700 text-white px-3 py-1 rounded text-xs transition-colors disabled:opacity-50"
                                >
                                  Reject
                                </button>
                              </>
                            ) : (
                              <div>
                                <span className="text-gray-400 text-xs">Processed</span>
                                {leave.reviewer_comments && (
                                  <p className="text-xs text-gray-500 mt-1 max-w-xs truncate" title={leave.reviewer_comments}>
                                    <i className="fas fa-comment mr-1"></i>{leave.reviewer_comments}
                                  </p>
                                )}
                              </div>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </div>

            {/* Reject Modal */}
            {rejectModal.show && (
              <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
                <div className="bg-white rounded-lg shadow-xl p-6 w-full max-w-md">
                  <h3 className="text-lg font-medium text-gray-900 mb-4">Reject Leave Request</h3>
                  <p className="text-sm text-gray-600 mb-4">Please provide a reason for rejection:</p>
                  <textarea
                    value={rejectModal.reason}
                    onChange={(e) => setRejectModal({ ...rejectModal, reason: e.target.value })}
                    className="w-full border border-gray-300 rounded-md p-3 mb-4"
                    rows={3}
                    placeholder="Enter rejection reason..."
                  ></textarea>
                  <div className="flex justify-end space-x-3">
                    <button
                      onClick={() => setRejectModal({ show: false, leaveId: null, reason: '' })}
                      className="px-4 py-2 text-gray-600 hover:text-gray-800"
                    >
                      Cancel
                    </button>
                    <button
                      onClick={handleRejectLeave}
                      disabled={processingLeave !== null}
                      className="bg-red-600 hover:bg-red-700 text-white px-4 py-2 rounded disabled:opacity-50"
                    >
                      {processingLeave ? 'Processing...' : 'Confirm Reject'}
                    </button>
                  </div>
                </div>
              </div>
            )}

            {/* Approve Modal */}
            {approveModal.show && (
              <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
                <div className="bg-white rounded-lg shadow-xl p-6 w-full max-w-md">
                  <h3 className="text-lg font-medium text-gray-900 mb-4">Approve Leave Request</h3>
                  <p className="text-sm text-gray-600 mb-4">Add an optional message (visible to employee):</p>
                  <textarea
                    value={approveModal.message}
                    onChange={(e) => setApproveModal({ ...approveModal, message: e.target.value })}
                    className="w-full border border-gray-300 rounded-md p-3 mb-4"
                    rows={3}
                    placeholder="Optional message for the employee..."
                  ></textarea>
                  <div className="flex justify-end space-x-3">
                    <button
                      onClick={() => setApproveModal({ show: false, leaveId: null, message: '' })}
                      className="px-4 py-2 text-gray-600 hover:text-gray-800"
                    >
                      Cancel
                    </button>
                    <button
                      onClick={() => handleApproveLeave(approveModal.leaveId)}
                      disabled={processingLeave !== null}
                      className="text-white px-4 py-2 rounded disabled:opacity-50"
                      style={{ backgroundColor: '#4169E1' }}
                    >
                      {processingLeave ? 'Processing...' : 'Confirm Approve'}
                    </button>
                  </div>
                </div>
              </div>
            )}

            {/* Leave History Section */}
            <div className="mt-8 bg-white rounded-lg shadow-md">
              <div className="px-6 py-4 border-b border-gray-200 flex justify-between items-center">
                <div>
                  <h3 className="text-lg font-medium text-gray-900">Leave History & Audit Trail</h3>
                  <p className="text-sm text-gray-500">Complete record of all leave actions</p>
                </div>
                <button
                  onClick={fetchLeaveHistoryData}
                  className="text-sm text-blue-600 hover:text-blue-800"
                >
                  <i className="fas fa-sync-alt mr-1"></i>Load History
                </button>
              </div>
              <div className="overflow-x-auto">
                {leaveHistoryData.length === 0 ? (
                  <div className="text-center py-12 text-gray-500">
                    <i className="fas fa-history text-4xl mb-3 text-gray-300"></i>
                    <p>Click "Load History" to view leave audit trail</p>
                  </div>
                ) : (
                  <table className="min-w-full divide-y divide-gray-200">
                    <thead className="bg-gray-50">
                      <tr>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Employee</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Action</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Leave Type</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Days</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Balance Change</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Date</th>
                        <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Remarks</th>
                      </tr>
                    </thead>
                    <tbody className="bg-white divide-y divide-gray-200">
                      {leaveHistoryData.map((item) => (
                        <tr key={item.id} className="hover:bg-gray-50">
                          <td className="px-6 py-4 whitespace-nowrap">
                            <div className="text-sm font-medium text-gray-900">{item.employee_name}</div>
                            <div className="text-xs text-gray-500">{item.employee_id} • {item.department}</div>
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap">
                            <span className={`px-2 py-1 text-xs rounded-full ${item.action_type === 'APPROVED' ? 'bg-green-100 text-green-800' :
                              item.action_type === 'REJECTED' ? 'bg-red-100 text-red-800' :
                                item.action_type === 'CANCELLED' ? 'bg-gray-100 text-gray-800' :
                                  item.action_type === 'CF_EXPIRED' ? 'bg-amber-100 text-amber-800' :
                                    'bg-blue-100 text-blue-800'
                              }`}>
                              {item.action_type}
                            </span>
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                            {item.leave_type || '-'}
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                            {item.leave_days || '-'}
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-600">
                            {item.balance_before !== null && item.balance_after !== null
                              ? `${item.balance_before} → ${item.balance_after}`
                              : '-'}
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                            {item.action_date ? new Date(item.action_date).toLocaleString() : '-'}
                          </td>
                          <td className="px-6 py-4 text-sm text-gray-500 max-w-xs truncate" title={item.remarks}>
                            {item.remarks || '-'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </div>
          </div>
        )}

        {activeTab === 'meal-reports' && (
          <div>
            <div className="mb-6">
              <h2 className="text-2xl font-bold text-gray-900 mb-2">Daily Meal Reports 🍽️</h2>
              <p className="text-gray-600">Track meal token usage and generate daily meal reports by shift</p>
            </div>

            <DailyMealEntry />

            {/* Today's Meal Summary */}
            <div className="grid grid-cols-1 lg:grid-cols-4 gap-6 mb-8">
              <div className="bg-gradient-to-r from-orange-400 to-orange-500 rounded-lg shadow-md p-6 text-white">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm opacity-90">Breakfast</p>
                    <p className="text-3xl font-bold">{canteenSummary.breakfast}</p>
                    <p className="text-xs opacity-80">meals served today</p>
                  </div>
                  <div className="text-4xl opacity-80">🌅</div>
                </div>
              </div>
              <div className="bg-gradient-to-r from-yellow-400 to-yellow-500 rounded-lg shadow-md p-6 text-white">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm opacity-90">Lunch</p>
                    <p className="text-3xl font-bold">{canteenSummary.lunch}</p>
                    <p className="text-xs opacity-80">meals served today</p>
                  </div>
                  <div className="text-4xl opacity-80">☀️</div>
                </div>
              </div>
              <div className="bg-gradient-to-r from-indigo-400 to-indigo-500 rounded-lg shadow-md p-6 text-white">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm opacity-90">Dinner</p>
                    <p className="text-3xl font-bold">{canteenSummary.dinner}</p>
                    <p className="text-xs opacity-80">meals served today</p>
                  </div>
                  <div className="text-4xl opacity-80">🌙</div>
                </div>
              </div>
              <div className="bg-gradient-to-r from-green-400 to-green-500 rounded-lg shadow-md p-6 text-white">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm opacity-90">Total Approved</p>
                    <p className="text-3xl font-bold">{canteenSummary.approved}</p>
                    <p className="text-xs opacity-80">meals approved</p>
                  </div>
                  <div className="text-4xl opacity-80">📊</div>
                </div>
              </div>
            </div>

            {/* Cost & OT Summary Row */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
              <div className="bg-white rounded-lg shadow-md p-6 border-l-4 border-amber-500">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm text-gray-600">Total Meal Cost</p>
                    <p className="text-2xl font-bold text-amber-600">Rs. {canteenSummary.total_amount || 0}</p>
                    <p className="text-xs text-gray-500">payable amount (non-free meals)</p>
                  </div>
                  <div className="text-3xl opacity-50">💰</div>
                </div>
              </div>
              <div className="bg-white rounded-lg shadow-md p-6 border-l-4 border-purple-500">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm text-gray-600">OT Meals</p>
                    <p className="text-2xl font-bold text-purple-600">{canteenSummary.ot_meals || 0}</p>
                    <p className="text-xs text-gray-500">overtime meal count</p>
                  </div>
                  <div className="text-3xl opacity-50">⏰</div>
                </div>
              </div>
              <div className="bg-white rounded-lg shadow-md p-6 border-l-4 border-red-500">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm text-gray-600">Rejected</p>
                    <p className="text-2xl font-bold text-red-600">{canteenSummary.rejected || 0}</p>
                    <p className="text-xs text-gray-500">meals rejected</p>
                  </div>
                  <div className="text-3xl opacity-50">❌</div>
                </div>
              </div>
            </div>

            {/* Category-wise Breakdown */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-8">
              <div className="bg-white rounded-lg shadow-md p-6">
                <h3 className="text-lg font-medium text-gray-900 mb-4">Approved vs Rejected</h3>
                <div className="space-y-4">
                  <div>
                    <div className="flex justify-between text-sm mb-1">
                      <span className="text-gray-600">Approved Meals</span>
                      <span className="font-medium">{canteenSummary.approved}/{canteenSummary.total}</span>
                    </div>
                    <div className="w-full bg-gray-200 rounded-full h-2">
                      <div className="bg-green-600 h-2 rounded-full" style={{ width: `${canteenSummary.total > 0 ? (canteenSummary.approved / canteenSummary.total * 100) : 0}%` }}></div>
                    </div>
                  </div>
                  <div>
                    <div className="flex justify-between text-sm mb-1">
                      <span className="text-gray-600">Rejected Meals</span>
                      <span className="font-medium">{canteenSummary.rejected}/{canteenSummary.total}</span>
                    </div>
                    <div className="w-full bg-gray-200 rounded-full h-2">
                      <div className="bg-red-600 h-2 rounded-full" style={{ width: `${canteenSummary.total > 0 ? (canteenSummary.rejected / canteenSummary.total * 100) : 0}%` }}></div>
                    </div>
                  </div>
                </div>
                <div className="mt-4 pt-4 border-t">
                  <p className="text-xs text-gray-500">
                    <i className="fas fa-info-circle mr-1"></i>
                    Data from canteen verification system (real-time)
                  </p>
                </div>
              </div>

              <div className="bg-white rounded-lg shadow-md p-6">
                <h3 className="text-lg font-medium text-gray-900 mb-4">Meal Type Breakdown</h3>
                <div className="space-y-3">
                  <div className="flex items-center justify-between p-3 bg-orange-50 rounded-lg">
                    <div className="flex items-center">
                      <span className="text-2xl mr-3">🌅</span>
                      <span className="text-gray-700">Breakfast</span>
                    </div>
                    <span className="font-bold text-orange-600">{canteenSummary.breakfast}</span>
                  </div>
                  <div className="flex items-center justify-between p-3 bg-yellow-50 rounded-lg">
                    <div className="flex items-center">
                      <span className="text-2xl mr-3">☀️</span>
                      <span className="text-gray-700">Lunch</span>
                    </div>
                    <span className="font-bold text-yellow-600">{canteenSummary.lunch}</span>
                  </div>
                  <div className="flex items-center justify-between p-3 bg-indigo-50 rounded-lg">
                    <div className="flex items-center">
                      <span className="text-2xl mr-3">🌙</span>
                      <span className="text-gray-700">Dinner</span>
                    </div>
                    <span className="font-bold text-indigo-600">{canteenSummary.dinner}</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Daily Meal Records */}
            <div className="bg-white rounded-lg shadow-md">
              <div className="px-6 py-4 border-b border-gray-200">
                <div className="flex justify-between items-center mb-4">
                  <h3 className="text-lg font-medium text-gray-900">Meal Records</h3>
                  <button
                    onClick={handleExportCanteenReport}
                    disabled={canteenLoading || canteenRecords.length === 0}
                    className="text-white px-4 py-2 rounded-md transition-colors flex items-center disabled:opacity-50 disabled:cursor-not-allowed"
                    style={{ backgroundColor: '#4169E1' }}
                  >
                    <i className="fas fa-download mr-2"></i>
                    Export CSV
                  </button>
                </div>
                <div className="flex flex-wrap gap-3">
                  <input
                    type="date"
                    value={canteenFilters.date_from}
                    onChange={(e) => setCanteenFilters({ ...canteenFilters, date_from: e.target.value })}
                    className="px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                  <span className="flex items-center text-gray-500">to</span>
                  <input
                    type="date"
                    value={canteenFilters.date_to}
                    onChange={(e) => setCanteenFilters({ ...canteenFilters, date_to: e.target.value })}
                    className="px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                  <input
                    type="text"
                    value={canteenFilters.employee_id}
                    onChange={(e) => setCanteenFilters({ ...canteenFilters, employee_id: e.target.value })}
                    placeholder="Employee ID..."
                    className="px-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                  <button
                    onClick={fetchCanteenData}
                    className="px-4 py-2 bg-blue-600 text-white rounded-md text-sm hover:bg-blue-700"
                  >
                    <i className="fas fa-search mr-2"></i>Search
                  </button>
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-gray-200">
                  <thead className="bg-gray-50">
                    <tr>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Date</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Time</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Employee</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Shift</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Meal Type</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Amount</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Status</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Reason</th>
                    </tr>
                  </thead>
                  <tbody className="bg-white divide-y divide-gray-200">
                    {canteenLoading ? (
                      <tr>
                        <td colSpan="7" className="px-6 py-8 text-center text-gray-500">
                          <i className="fas fa-spinner fa-spin mr-2"></i>Loading meal records...
                        </td>
                      </tr>
                    ) : canteenRecords.length === 0 ? (
                      <tr>
                        <td colSpan="7" className="px-6 py-8 text-center text-gray-500">
                          No meal records found for the selected date range
                        </td>
                      </tr>
                    ) : (
                      canteenRecords.map((record, index) => (
                        <tr key={index} className="hover:bg-gray-50">
                          <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                            {record.date}
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                            {record.time}
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap">
                            <div className="text-sm font-medium text-gray-900">{record.full_name}</div>
                            <div className="text-xs text-gray-500">ID: {record.employee_id}</div>
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                            {record.shift || 'N/A'}
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap">
                            <span className={`inline-flex items-center text-sm ${record.meal_type === 'Breakfast' ? 'text-orange-600' :
                              record.meal_type === 'Lunch' ? 'text-yellow-600' : 'text-indigo-600'
                              }`}>
                              {record.meal_type === 'Breakfast' && '🌅'}
                              {record.meal_type === 'Lunch' && '☀️'}
                              {record.meal_type === 'Dinner' && '🌙'}
                              <span className="ml-1">{record.meal_type}</span>
                            </span>
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap">
                            <div className="flex items-center gap-1">
                              {record.amount > 0 ? (
                                <span className="px-2 py-1 text-xs font-semibold rounded-full bg-amber-100 text-amber-800">Rs.{record.amount}</span>
                              ) : (
                                <span className="px-2 py-1 text-xs font-semibold rounded-full bg-green-100 text-green-800">FREE</span>
                              )}
                              {record.is_ot_meal && (
                                <span className="px-2 py-1 text-xs font-semibold rounded-full bg-purple-100 text-purple-800">OT</span>
                              )}
                            </div>
                          </td>
                          <td className="px-6 py-4 whitespace-nowrap">
                            <span className={`px-2 inline-flex text-xs leading-5 font-semibold rounded-full ${record.status === 'Approved' ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'
                              }`}>
                              {record.status}
                            </span>
                          </td>
                          <td className="px-6 py-4 text-sm text-gray-500">
                            {record.rejection_reason || '-'}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
              <div className="px-6 py-4 border-t border-gray-200 bg-gray-50">
                <div className="flex justify-between items-center text-sm text-gray-600">
                  <span>Showing {canteenRecords.length} of {canteenSummary.total} records</span>
                  <span className="text-xs">
                    <i className="fas fa-sync-alt mr-1"></i>
                    Real-time data from canteen verification system
                  </span>
                </div>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'designations' && (
          <div>
            <div className="mb-6">
              <h2 className="text-2xl font-bold text-gray-900 mb-2">Designation Management</h2>
              <p className="text-gray-600">Manage job roles and organizational structure</p>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
              {/* Add New Designation */}
              <div className="bg-white rounded-lg shadow-md">
                <div className="px-6 py-4 border-b border-gray-200">
                  <h3 className="text-lg font-medium text-gray-900">Add New Designation</h3>
                </div>
                <div className="p-6">
                  <form className="space-y-4">
                    <div>
                      <label className="block text-sm font-medium text-gray-700">Designation Title</label>
                      <input type="text" className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500" placeholder="e.g., Senior Software Engineer" />
                    </div>
                    <div>
                      <label className="block text-sm font-medium text-gray-700">Department</label>
                      <select className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500">
                        <option>Engineering</option>
                        <option>HR</option>
                        <option>Admin</option>
                        <option>Finance</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-sm font-medium text-gray-700">Salary Range</label>
                      <div className="grid grid-cols-2 gap-2">
                        <input type="number" placeholder="Min" className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500" />
                        <input type="number" placeholder="Max" className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500" />
                      </div>
                    </div>
                    <div>
                      <label className="block text-sm font-medium text-gray-700">Job Description</label>
                      <textarea rows="3" className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500"></textarea>
                    </div>
                    <button
                      type="submit"
                      className="w-full text-white py-2 px-4 rounded-md transition-colors"
                      style={{ backgroundColor: '#4169E1' }}
                    >
                      Create Designation
                    </button>
                  </form>
                </div>
              </div>

              {/* Existing Designations */}
              <div className="bg-white rounded-lg shadow-md">
                <div className="px-6 py-4 border-b border-gray-200">
                  <h3 className="text-lg font-medium text-gray-900">Current Designations</h3>
                </div>
                <div className="p-6">
                  <div className="space-y-4 max-h-96 overflow-y-auto">
                    {[
                      { title: 'Software Engineer', dept: 'Engineering', employees: 8, salaryRange: '₹40k - ₹80k' },
                      { title: 'Senior Software Engineer', dept: 'Engineering', employees: 5, salaryRange: '₹80k - ₹1.2L' },
                      { title: 'HR Manager', dept: 'HR', employees: 1, salaryRange: '₹60k - ₹90k' },
                      { title: 'Admin Officer', dept: 'Admin', employees: 3, salaryRange: '₹30k - ₹50k' },
                      { title: 'Finance Executive', dept: 'Finance', employees: 2, salaryRange: '₹45k - ₹70k' }
                    ].map((designation, index) => (
                      <div key={index} className="border rounded-lg p-4 hover:bg-gray-50">
                        <div className="flex justify-between items-start">
                          <div>
                            <h4 className="font-medium text-gray-900">{designation.title}</h4>
                            <p className="text-sm text-gray-600">{designation.dept} • {designation.employees} employees</p>
                            <p className="text-sm text-green-600">{designation.salaryRange}</p>
                          </div>
                          <div className="flex space-x-2">
                            <button className="text-blue-600 hover:text-blue-800 text-sm">Edit</button>
                            <button className="text-red-600 hover:text-red-800 text-sm">Delete</button>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Reports Tab */}
        {activeTab === 'reports' && (
          <div>
            <div className="flex justify-between items-center mb-6">
              <div>
                <h2 className="text-2xl font-bold text-gray-900">Reports & Analytics</h2>
                <p className="text-gray-600">Generate and export attendance and leave reports</p>
              </div>
            </div>

            {/* Report Type Selector */}
            <div className="bg-white rounded-lg shadow-md p-4 mb-6">
              <div className="flex flex-wrap gap-4 items-end">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Report Type</label>
                  <select
                    value={reportType}
                    onChange={(e) => {
                      setReportType(e.target.value);
                      setReportData(null);
                    }}
                    className="px-3 py-2 border border-gray-300 rounded-md"
                  >
                    <option value="attendance">Attendance Report</option>
                    <option value="leaves">Leave Report</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">From Date</label>
                  <input
                    type="date"
                    value={reportFilters.date_from}
                    onChange={(e) => setReportFilters({ ...reportFilters, date_from: e.target.value })}
                    className="px-3 py-2 border border-gray-300 rounded-md"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">To Date</label>
                  <input
                    type="date"
                    value={reportFilters.date_to}
                    onChange={(e) => setReportFilters({ ...reportFilters, date_to: e.target.value })}
                    className="px-3 py-2 border border-gray-300 rounded-md"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Department</label>
                  <select
                    value={reportFilters.department}
                    onChange={(e) => setReportFilters({ ...reportFilters, department: e.target.value })}
                    className="px-3 py-2 border border-gray-300 rounded-md"
                  >
                    <option value="all">All Departments</option>
                    {filterOptions.departments?.map(dept => (
                      <option key={dept.id} value={dept.department_name || dept.dept_name}>{dept.department_name || dept.dept_name}</option>
                    ))}
                  </select>
                </div>
                <button
                  onClick={() => fetchReport(reportType)}
                  disabled={reportLoading}
                  className="px-4 py-2 bg-blue-600 text-white rounded-md hover:bg-blue-700 disabled:opacity-50"
                  style={{ backgroundColor: '#4169E1' }}
                >
                  {reportLoading ? (
                    <><i className="fas fa-spinner fa-spin mr-2"></i>Generating...</>
                  ) : (
                    <><i className="fas fa-chart-bar mr-2"></i>Generate Report</>
                  )}
                </button>
                <button
                  onClick={() => handleExportCSV(reportType)}
                  disabled={!reportData}
                  className="px-4 py-2 bg-green-600 text-white rounded-md hover:bg-green-700 disabled:opacity-50"
                >
                  <i className="fas fa-file-csv mr-2"></i>Export CSV
                </button>
              </div>
            </div>

            {/* Report Content */}
            {reportData && (
              <div className="bg-white rounded-lg shadow-md">
                {reportType === 'attendance' ? (
                  <>
                    {/* Attendance Report Summary */}
                    <div className="p-4 border-b bg-gray-50">
                      <h3 className="text-lg font-semibold text-gray-900 mb-2">Attendance Summary</h3>
                      <div className="grid grid-cols-4 gap-4">
                        <div className="bg-white p-3 rounded border">
                          <p className="text-sm text-gray-600">Total Employees</p>
                          <p className="text-2xl font-bold text-blue-600">{reportData.summary?.total_employees || 0}</p>
                        </div>
                        <div className="bg-white p-3 rounded border">
                          <p className="text-sm text-gray-600">Total Present</p>
                          <p className="text-2xl font-bold text-green-600">{reportData.summary?.total_present || 0}</p>
                        </div>
                        <div className="bg-white p-3 rounded border">
                          <p className="text-sm text-gray-600">Total Absent</p>
                          <p className="text-2xl font-bold text-red-600">{reportData.summary?.total_absent || 0}</p>
                        </div>
                        <div className="bg-white p-3 rounded border">
                          <p className="text-sm text-gray-600">Avg Hours/Day</p>
                          <p className="text-2xl font-bold text-purple-600">{reportData.summary?.avg_hours_all || 0}h</p>
                        </div>
                      </div>
                    </div>

                    {/* Attendance Report Table */}
                    <div className="overflow-x-auto">
                      <table className="min-w-full divide-y divide-gray-200">
                        <thead className="bg-gray-50">
                          <tr>
                            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Employee</th>
                            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Department</th>
                            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Present Days</th>
                            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Absent Days</th>
                            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Late Days</th>
                            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Avg Hours</th>
                            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Total Hours</th>
                          </tr>
                        </thead>
                        <tbody className="bg-white divide-y divide-gray-200">
                          {reportData.report?.map((row, idx) => (
                            <tr key={idx} className="hover:bg-gray-50">
                              <td className="px-6 py-4 whitespace-nowrap">
                                <div className="text-sm font-medium text-gray-900">{row.full_name}</div>
                                <div className="text-sm text-gray-500">{row.employee_id}</div>
                              </td>
                              <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">{row.department || '-'}</td>
                              <td className="px-6 py-4 whitespace-nowrap">
                                <span className="px-2 py-1 text-xs rounded-full bg-green-100 text-green-800">{row.present_days || 0}</span>
                              </td>
                              <td className="px-6 py-4 whitespace-nowrap">
                                <span className="px-2 py-1 text-xs rounded-full bg-red-100 text-red-800">{row.absent_days || 0}</span>
                              </td>
                              <td className="px-6 py-4 whitespace-nowrap">
                                <span className="px-2 py-1 text-xs rounded-full bg-orange-100 text-orange-800">{row.late_days || 0}</span>
                              </td>
                              <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{row.avg_hours || 0}h</td>
                              <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">{row.total_hours || 0}h</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                ) : (
                  <>
                    {/* Leave Report Summary */}
                    <div className="p-4 border-b bg-gray-50">
                      <h3 className="text-lg font-semibold text-gray-900 mb-2">Leave Summary by Type</h3>
                      <div className="grid grid-cols-2 lg:grid-cols-6 gap-4">
                        {reportData.summary_by_type?.map((item, idx) => (
                          <div key={idx} className="bg-white p-3 rounded border">
                            <p className="text-sm text-gray-600">{item.leave_type}</p>
                            <p className="text-xl font-bold text-blue-600">{item.count}</p>
                            <p className="text-xs text-gray-500">{item.total_days} days</p>
                          </div>
                        ))}
                      </div>
                    </div>

                    {/* Leave Report Table */}
                    <div className="overflow-x-auto">
                      <table className="min-w-full divide-y divide-gray-200">
                        <thead className="bg-gray-50">
                          <tr>
                            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Employee</th>
                            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Department</th>
                            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Leave Type</th>
                            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Duration</th>
                            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Days</th>
                            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Status</th>
                            <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Applied On</th>
                          </tr>
                        </thead>
                        <tbody className="bg-white divide-y divide-gray-200">
                          {reportData.leaves?.map((leave, idx) => (
                            <tr key={idx} className="hover:bg-gray-50">
                              <td className="px-6 py-4 whitespace-nowrap">
                                <div className="text-sm font-medium text-gray-900">{leave.full_name}</div>
                                <div className="text-sm text-gray-500">{leave.employee_id}</div>
                              </td>
                              <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">{leave.department || '-'}</td>
                              <td className="px-6 py-4 whitespace-nowrap">
                                <span className={`px-2 py-1 text-xs rounded-full ${leave.leave_type === 'Casual Leave' ? 'bg-blue-100 text-blue-800' :
                                  leave.leave_type === 'Sick Leave' ? 'bg-yellow-100 text-yellow-800' :
                                    leave.leave_type === 'Earned Leave' ? 'bg-green-100 text-green-800' :
                                      'bg-gray-100 text-gray-800'
                                  }`}>
                                  {leave.leave_type}
                                </span>
                              </td>
                              <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                                {leave.start_date} - {leave.end_date}
                              </td>
                              <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">{leave.total_days}</td>
                              <td className="px-6 py-4 whitespace-nowrap">
                                <span className={`px-2 py-1 text-xs rounded-full ${leave.status === 'Approved' ? 'bg-green-100 text-green-800' :
                                  leave.status === 'Rejected' ? 'bg-red-100 text-red-800' :
                                    'bg-yellow-100 text-yellow-800'
                                  }`}>
                                  {leave.status}
                                </span>
                              </td>
                              <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">{leave.applied_on}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                )}

                {/* Report Footer */}
                <div className="p-4 border-t bg-gray-50 text-sm text-gray-600">
                  <i className="fas fa-info-circle mr-2"></i>
                  Report Period: {reportFilters.date_from} to {reportFilters.date_to}
                  {reportType === 'attendance' ? ` | ${reportData.report?.length || 0} employees` : ` | ${reportData.total || 0} leave records`}
                </div>
              </div>
            )}

            {!reportData && !reportLoading && (
              <div className="bg-white rounded-lg shadow-md p-12 text-center">
                <i className="fas fa-chart-pie text-6xl text-gray-300 mb-4"></i>
                <h3 className="text-lg font-medium text-gray-700 mb-2">No Report Generated</h3>
                <p className="text-gray-500">Select report type, date range and click "Generate Report" to view data.</p>
              </div>
            )}
          </div>
        )}

        {activeTab === 'exit-tracking' && (
          <ExitTracking />
        )}

        {activeTab === 'employees' && (
          <div>
            <div className="bg-white rounded-lg shadow-md">
              <div className="px-6 py-4 border-b border-gray-200">
                <h3 className="text-lg font-medium text-gray-900">Employee Management</h3>
                <p className="text-sm text-gray-600">View and manage employee details, permissions, and access</p>
              </div>
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-gray-200">
                  <thead className="bg-gray-50">
                    <tr>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Employee</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">ID</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Department</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Status</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Last Login</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="bg-white divide-y divide-gray-200">
                    {employees.map((employee) => (
                      <tr key={employee.id} className="hover:bg-gray-50">
                        <td className="px-6 py-4 whitespace-nowrap">
                          <div className="flex items-center">
                            <div className="h-10 w-10 bg-blue-100 rounded-full flex items-center justify-center">
                              <span className="text-blue-600 font-medium text-sm">{employee.name.charAt(0)}</span>
                            </div>
                            <div className="ml-4">
                              <div className="text-sm font-medium text-gray-900">{employee.name}</div>
                              <div className="text-sm text-gray-500">{employee.role}</div>
                            </div>
                          </div>
                        </td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{employee.empId}</td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{employee.department}</td>
                        <td className="px-6 py-4 whitespace-nowrap">
                          <span className="px-2 inline-flex text-xs leading-5 font-semibold rounded-full bg-green-100 text-green-800">
                            {employee.status}
                          </span>
                        </td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">{employee.lastLogin}</td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm font-medium">
                          <button className="text-blue-600 hover:text-blue-900 mr-3">View</button>
                          <button className="text-green-600 hover:text-green-900 mr-3">Edit</button>
                          <button className="text-red-600 hover:text-red-900">Suspend</button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'attendance' && (
          <div>
            <div className="bg-white rounded-lg shadow-md">
              <div className="px-6 py-4 border-b border-gray-200">
                <h3 className="text-lg font-medium text-gray-900">Today's Attendance</h3>
                <p className="text-sm text-gray-600">Real-time attendance tracking and monitoring</p>
              </div>
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-gray-200">
                  <thead className="bg-gray-50">
                    <tr>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Employee</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Date</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Status</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Check In</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Check Out</th>
                      <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Hours</th>
                    </tr>
                  </thead>
                  <tbody className="bg-white divide-y divide-gray-200">
                    {attendanceData.map((record, index) => (
                      <tr key={index} className="hover:bg-gray-50">
                        <td className="px-6 py-4 whitespace-nowrap">
                          <div className="text-sm font-medium text-gray-900">{record.name}</div>
                          <div className="text-sm text-gray-500">ID: {record.empId}</div>
                        </td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{record.date}</td>
                        <td className="px-6 py-4 whitespace-nowrap">
                          <span className={`px-2 inline-flex text-xs leading-5 font-semibold rounded-full ${record.status === 'Present'
                            ? 'bg-green-100 text-green-800'
                            : 'bg-red-100 text-red-800'
                            }`}>
                            {record.status}
                          </span>
                        </td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{record.checkIn}</td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">{record.checkOut}</td>
                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                          {record.status === 'Present' ? '8.5h' : '-'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Punch In/Out Records Section */}
            <div className="bg-white rounded-lg shadow-md mt-8">
              <div className="px-6 py-4 border-b border-gray-200">
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="text-lg font-medium text-gray-900">Punch In/Out Records</h3>
                    <p className="text-sm text-gray-600">Device-tracked punch times from CheckInOut system</p>
                  </div>
                  {punchSummary && (
                    <div className="flex items-center space-x-6 text-sm">
                      <div className="text-center">
                        <p className="text-xs text-gray-500">Total Employees</p>
                        <p className="text-lg font-bold text-blue-600">{punchSummary.total_employees}</p>
                      </div>
                      <div className="text-center">
                        <p className="text-xs text-gray-500">Total Punches</p>
                        <p className="text-lg font-bold text-blue-600">{punchSummary.total_punch_records}</p>
                      </div>
                      <div className="text-center">
                        <p className="text-xs text-gray-500">Date Columns</p>
                        <p className="text-lg font-bold text-blue-600">{punchSummary.date_columns}</p>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              {/* Filters */}
              <div className="px-6 py-4 bg-gray-50 border-b border-gray-200">
                <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                  <div>
                    <label className="block text-xs font-medium text-gray-700 mb-1">Employee ID</label>
                    <input
                      type="text"
                      value={punchFilters.employee_id}
                      onChange={(e) => setPunchFilters({ ...punchFilters, employee_id: e.target.value })}
                      className="w-full px-3 py-2 text-sm border border-gray-300 rounded-md focus:ring-blue-500 focus:border-blue-500"
                      placeholder="e.g., 1001"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-gray-700 mb-1">Department</label>
                    <select
                      value={punchFilters.department}
                      onChange={(e) => setPunchFilters({ ...punchFilters, department: e.target.value })}
                      className="w-full px-3 py-2 text-sm border border-gray-300 rounded-md focus:ring-blue-500 focus:border-blue-500"
                    >
                      <option value="all">All Departments</option>
                      {filterOptions.departments?.map(dept => {
                        const deptName = typeof dept === 'object' ? (dept?.department_name || dept?.dept_name || String(dept)) : String(dept);
                        return <option key={deptName} value={deptName}>{deptName}</option>;
                      })}
                    </select>
                  </div>
                  <div className="flex items-end">
                    <button
                      onClick={fetchPunchRecords}
                      className="w-full px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500"
                    >
                      <i className="fas fa-search mr-2"></i>
                      Search
                    </button>
                  </div>
                  <div className="flex items-end">
                    <button
                      onClick={() => {
                        setPunchFilters({ employee_id: '', date_from: '', date_to: '', department: 'all' });
                        fetchPunchRecords();
                      }}
                      className="w-full px-4 py-2 bg-gray-500 text-white text-sm font-medium rounded-md hover:bg-gray-600 focus:outline-none focus:ring-2 focus:ring-gray-500"
                    >
                      <i className="fas fa-redo mr-2"></i>
                      Reset
                    </button>
                  </div>
                </div>
              </div>

              <div className="p-6">
                {loadingPunchRecords ? (
                  <div className="text-center py-8">
                    <i className="fas fa-spinner fa-spin text-3xl text-blue-500"></i>
                    <p className="mt-2 text-gray-600">Loading punch records...</p>
                  </div>
                ) : punchRecords.length === 0 ? (
                  <div className="text-center py-12">
                    <i className="fas fa-clock text-4xl text-gray-300 mb-4"></i>
                    <p className="text-gray-500">No punch records found</p>
                    <p className="text-sm text-gray-400 mt-1">Try adjusting your filters</p>
                  </div>
                ) : (
                  <>
                    <div className="overflow-x-auto">
                      <table className="min-w-full divide-y divide-gray-200">
                        <thead className="bg-gray-50">
                          <tr>
                            <th scope="col" className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                              Employee
                            </th>
                            <th scope="col" className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                              Department
                            </th>
                            <th scope="col" className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                              Category
                            </th>
                            <th scope="col" className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                              Date Column
                            </th>
                            <th scope="col" className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                              Punch Time
                            </th>
                          </tr>
                        </thead>
                        <tbody className="bg-white divide-y divide-gray-200">
                          {punchRecords.map((record, index) => (
                            <tr key={index} className="hover:bg-blue-50">
                              <td className="px-6 py-4 whitespace-nowrap">
                                <div className="text-sm font-medium text-gray-900">{record.employee_name}</div>
                                <div className="text-xs text-gray-500">ID: {record.employee_id}</div>
                              </td>
                              <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-600">
                                {typeof record.department === 'object' ? (record.department?.dept_name || '-') : (record.department || '-')}
                              </td>
                              <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-600">
                                {record.employee_category}
                              </td>
                              <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                                {record.column_name}
                              </td>
                              <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-blue-600">
                                {record.punch_time}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    <div className="mt-4 text-sm text-gray-600 text-center border-t border-gray-200 pt-4">
                      Showing {punchRecords.length} punch record{punchRecords.length !== 1 ? 's' : ''}
                    </div>
                  </>
                )}
              </div>
            </div>
          </div>
        )}

        {activeTab === 'approvals' && (
          <div>
            <div className="bg-white rounded-lg shadow-md">
              <div className="px-6 py-4 border-b border-gray-200">
                <h3 className="text-lg font-medium text-gray-900">Pending Approvals</h3>
                <p className="text-sm text-gray-600">Leave requests and permission approvals</p>
              </div>
              <div className="p-6">
                <div className="space-y-4">
                  {[
                    { employee: 'Ajith.B', type: 'Sick Leave', dates: 'Oct 28-29, 2025', reason: 'Medical appointment' },
                    { employee: 'Akhil.S', type: 'Vacation', dates: 'Nov 1-3, 2025', reason: 'Family function' },
                    { employee: 'Baby', type: 'Personal Leave', dates: 'Oct 30, 2025', reason: 'Personal work' },
                  ].map((approval, index) => (
                    <div key={index} className="border border-gray-200 rounded-lg p-4">
                      <div className="flex justify-between items-start">
                        <div>
                          <h4 className="font-medium text-gray-900">{approval.employee}</h4>
                          <p className="text-sm text-gray-600">{approval.type}: {approval.dates}</p>
                          <p className="text-sm text-gray-500 mt-1">{approval.reason}</p>
                        </div>
                        <div className="flex space-x-2">
                          <button className="bg-green-500 hover:bg-green-600 text-white px-3 py-1 rounded text-sm">
                            Approve
                          </button>
                          <button className="bg-red-500 hover:bg-red-600 text-white px-3 py-1 rounded text-sm">
                            Reject
                          </button>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Settings Tab */}
        {activeTab === 'settings' && (
          <div>
            <div className="mb-6">
              <h2 className="text-2xl font-bold text-gray-900">System Settings</h2>
              <p className="text-gray-600">Configure email and system preferences</p>
            </div>

            {settingsLoading ? (
              <div className="flex items-center justify-center py-12">
                <i className="fas fa-spinner fa-spin text-blue-600 text-2xl"></i>
              </div>
            ) : (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                {/* Email Configuration */}
                <div className="bg-white rounded-lg shadow-md p-6">
                  <h3 className="text-lg font-semibold text-gray-900 mb-4">
                    <i className="fas fa-envelope text-blue-600 mr-2"></i>
                    Email Configuration (SMTP)
                  </h3>
                  <p className="text-sm text-gray-500 mb-4">
                    Configure SMTP settings for sending employee credentials and notifications.
                  </p>

                  <div className="space-y-4">
                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-1">SMTP Server</label>
                      <input
                        type="text"
                        value={settings.smtp_server || ''}
                        onChange={(e) => setSettings({ ...settings, smtp_server: e.target.value })}
                        className="w-full px-3 py-2 border border-gray-300 rounded-md focus:ring-blue-500 focus:border-blue-500"
                        placeholder="smtp.gmail.com"
                      />
                    </div>

                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-1">SMTP Port</label>
                      <input
                        type="text"
                        value={settings.smtp_port || ''}
                        onChange={(e) => setSettings({ ...settings, smtp_port: e.target.value })}
                        className="w-full px-3 py-2 border border-gray-300 rounded-md focus:ring-blue-500 focus:border-blue-500"
                        placeholder="587"
                      />
                    </div>

                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-1">Email Address</label>
                      <input
                        type="email"
                        value={settings.smtp_email || ''}
                        onChange={(e) => setSettings({ ...settings, smtp_email: e.target.value })}
                        className="w-full px-3 py-2 border border-gray-300 rounded-md focus:ring-blue-500 focus:border-blue-500"
                        placeholder="your-email@gmail.com"
                      />
                      <p className="text-xs text-gray-500 mt-1">This email will be used to send notifications</p>
                    </div>

                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-1">
                        Email Password / App Password
                      </label>
                      <input
                        type="password"
                        value={settings.smtp_password || ''}
                        onChange={(e) => setSettings({ ...settings, smtp_password: e.target.value })}
                        className="w-full px-3 py-2 border border-gray-300 rounded-md focus:ring-blue-500 focus:border-blue-500"
                        placeholder="••••••••"
                      />
                      <p className="text-xs text-gray-500 mt-1">
                        For Gmail, use an <a href="https://support.google.com/accounts/answer/185833" target="_blank" rel="noopener noreferrer" className="text-blue-600 hover:underline">App Password</a>
                      </p>
                    </div>
                  </div>

                  {/* Gmail Setup Guide */}
                  <div className="mt-4 bg-blue-50 border border-blue-200 rounded-lg p-3">
                    <h4 className="text-sm font-medium text-blue-800 mb-2">
                      <i className="fas fa-info-circle mr-1"></i>
                      Gmail Setup Guide:
                    </h4>
                    <ol className="text-xs text-blue-700 space-y-1 list-decimal list-inside">
                      <li>Enable 2-Step Verification in your Google Account</li>
                      <li>Go to Google Account → Security → App Passwords</li>
                      <li>Generate a new App Password for "Mail"</li>
                      <li>Use that 16-character password above</li>
                    </ol>
                  </div>
                </div>

                {/* Company Settings */}
                <div className="bg-white rounded-lg shadow-md p-6">
                  <h3 className="text-lg font-semibold text-gray-900 mb-4">
                    <i className="fas fa-building text-blue-600 mr-2"></i>
                    Company Settings
                  </h3>

                  <div className="space-y-4">
                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-1">Company Name</label>
                      <input
                        type="text"
                        value={settings.company_name || ''}
                        onChange={(e) => setSettings({ ...settings, company_name: e.target.value })}
                        className="w-full px-3 py-2 border border-gray-300 rounded-md focus:ring-blue-500 focus:border-blue-500"
                        placeholder="VES Engineering Services"
                      />
                      <p className="text-xs text-gray-500 mt-1">Used in email templates and headers</p>
                    </div>

                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-1">Frontend URL</label>
                      <input
                        type="text"
                        value={settings.frontend_url || ''}
                        onChange={(e) => setSettings({ ...settings, frontend_url: e.target.value })}
                        className="w-full px-3 py-2 border border-gray-300 rounded-md focus:ring-blue-500 focus:border-blue-500"
                        placeholder="http://localhost:3000"
                      />
                      <p className="text-xs text-gray-500 mt-1">URL used in password reset emails</p>
                    </div>
                  </div>

                  {/* Test Email Section */}
                  <div className="mt-6 pt-4 border-t">
                    <h4 className="text-sm font-medium text-gray-900 mb-3">
                      <i className="fas fa-paper-plane mr-1"></i>
                      Test Email Configuration
                    </h4>
                    <div className="flex gap-2">
                      <input
                        type="email"
                        value={testEmailAddress}
                        onChange={(e) => setTestEmailAddress(e.target.value)}
                        className="flex-1 px-3 py-2 border border-gray-300 rounded-md focus:ring-blue-500 focus:border-blue-500"
                        placeholder="test@example.com"
                      />
                      <button
                        onClick={handleTestEmail}
                        disabled={testingEmail}
                        className="px-4 py-2 bg-green-600 text-white rounded-md hover:bg-green-700 disabled:opacity-50 whitespace-nowrap"
                      >
                        {testingEmail ? (
                          <><i className="fas fa-spinner fa-spin mr-1"></i>Sending...</>
                        ) : (
                          <><i className="fas fa-paper-plane mr-1"></i>Send Test</>
                        )}
                      </button>
                    </div>
                    <p className="text-xs text-gray-500 mt-2">
                      Save settings first, then send a test email to verify configuration
                    </p>
                  </div>
                </div>
              </div>
            )}

            {/* Save Button */}
            <div className="mt-6 flex justify-end">
              <button
                onClick={handleSaveSettings}
                disabled={savingSettings}
                className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
                style={{ backgroundColor: '#4169E1' }}
              >
                {savingSettings ? (
                  <><i className="fas fa-spinner fa-spin mr-2"></i>Saving...</>
                ) : (
                  <><i className="fas fa-save mr-2"></i>Save Settings</>
                )}
              </button>
            </div>
          </div>
        )}

        {/* Shift Allocation Tab */}
        {activeTab === 'attendance-regularisation' && (
          <AttendanceRegularisation />
        )}

        {activeTab === 'shift-allocation' && (
          <ShiftAllocation />
        )}

        {activeTab === 'salary-reports' && (
          <SalaryReports />
        )}

        {activeTab === 'bonus-module' && (
          <BonusModule />
        )}

        {activeTab === 'appraisal-module' && (
          <AppraisalModule />
        )}

        {activeTab === 'fnf-settlement' && (
          <FFSettlement />
        )}
      </div>

      {/* Logout Confirmation Modal */}
      {showLogoutConfirm && (
        <div className="fixed inset-0 bg-black bg-opacity-50 z-[100] flex items-center justify-center">\n          <div className="bg-white rounded-lg p-6 max-w-sm w-full mx-4 shadow-xl">
          <div className="text-center">
            <div className="mx-auto flex items-center justify-center h-12 w-12 rounded-full bg-red-100 mb-4">
              <i className="fas fa-sign-out-alt text-red-600 text-xl"></i>
            </div>
            <h3 className="text-lg font-medium text-gray-900 mb-2">Confirm Logout</h3>
            <p className="text-sm text-gray-500 mb-6">Are you sure you want to logout from the HR Portal?</p>
            <div className="flex justify-center space-x-3">
              <button
                onClick={() => setShowLogoutConfirm(false)}
                className="px-4 py-2 bg-gray-200 hover:bg-gray-300 text-gray-700 rounded-md text-sm font-medium transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={() => { setShowLogoutConfirm(false); logout(); }}
                className="px-4 py-2 bg-red-600 hover:bg-red-700 text-white rounded-md text-sm font-medium transition-colors"
              >
                Logout
              </button>
            </div>
          </div>
        </div>
        </div>
      )}
    </div>
  );
};

export default HRDashboard;
