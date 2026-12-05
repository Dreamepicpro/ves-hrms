// VES HRMS Authentication Context
// Bulletproof JWT auth with role-based access control

import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { toast } from 'react-toastify';
import apiClient from '../utils/apiClient';

const AuthContext = createContext();

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [isAuthenticated, setIsAuthenticated] = useState(false);

  // Initialize auth state from localStorage on app load
  useEffect(() => {
    initializeAuth();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Helper to get user-specific localStorage key
  const getUserStorageKey = (username, key) => {
    return username ? `ves_${key}_${username}` : `ves_${key}`;
  };

  // Helper to decode JWT token without verification (for extracting username)
  const decodeToken = (token) => {
    try {
      const base64Url = token.split('.')[1];
      const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/');
      const jsonPayload = decodeURIComponent(atob(base64).split('').map(function (c) {
        return '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2);
      }).join(''));
      return JSON.parse(jsonPayload);
    } catch (error) {
      return null;
    }
  };

  const initializeAuth = async () => {
    try {
      // Clear all old non-user-specific tokens on app launch
      localStorage.removeItem('ves_token');
      localStorage.removeItem('ves_user');
      localStorage.removeItem('ves_refresh_token');
      localStorage.removeItem('ves_token_expiry');

      // Reset API client auth header
      delete apiClient.defaults.headers.common['Authorization'];

      // Start fresh - no auto-login
      setUser(null);
      setIsAuthenticated(false);

    } catch (error) {
      console.error('Auth initialization error:', error);
      await logout();
    } finally {
      setLoading(false);
    }
  };

  const login = async (credentials) => {
    try {
      setLoading(true);

      // Clear any previous session revocation lock
      localStorage.removeItem('_session_revoking');

      const response = await apiClient.post('/api/login', {
        username: credentials.empId.trim(),
        password: credentials.password,
        force_login: credentials.force_login || false
      });

      const { token, refresh_token, expires_in, user: userData } = response.data;

      // Decode token to get session_id
      const decodedToken = decodeToken(token);
      const sessionId = decodedToken?.session_id;

      // Store with user-specific keys
      const tokenKey = getUserStorageKey(userData.username, 'token');
      const refreshKey = getUserStorageKey(userData.username, 'refresh_token');
      const expiryKey = getUserStorageKey(userData.username, 'token_expiry');
      const userKey = getUserStorageKey(userData.username, 'user');
      const sessionKey = getUserStorageKey(userData.username, 'session_id');
      const currentUserKey = 'ves_current_user';

      localStorage.setItem(tokenKey, token);
      if (refresh_token) {
        localStorage.setItem(refreshKey, refresh_token);
      }
      // Store token expiry time for proactive refresh
      if (expires_in) {
        const expiryTime = Date.now() + (expires_in * 1000);
        localStorage.setItem(expiryKey, expiryTime.toString());
      }
      if (sessionId) {
        localStorage.setItem(sessionKey, sessionId);
      }
      localStorage.setItem(userKey, JSON.stringify(userData));

      // Store current logged-in username in apiClient instance (NOT in shared localStorage!)
      // This prevents cross-tab conflicts - each tab's apiClient knows its own username
      apiClient._currentUsername = userData.username;

      // Set API client auth header
      apiClient.defaults.headers.common['Authorization'] = `Bearer ${token}`;

      // Update state
      setUser(userData);
      setIsAuthenticated(true);

      // Success - no toast needed

      // Trigger role-based tour after login
      setTimeout(() => {
        triggerRoleTour(userData.role);
      }, 1000);

      return { success: true, user: userData };

    } catch (error) {
      const errorMessage = error.response?.data?.error || 'Login failed. Please try again.';
      const alreadyLoggedIn = error.response?.data?.already_logged_in || false;

      if (alreadyLoggedIn) {
        // Don't show error toast for this case - let Login component handle it
        return {
          success: false,
          already_logged_in: true,
          error: errorMessage
        };
      }

      toast.error(errorMessage);

      return {
        success: false,
        error: errorMessage
      };
    } finally {
      setLoading(false);
    }
  };

  // Employee Direct Login (no password) - for employee dashboard access only
  const loginEmployee = async (employeeId) => {
    try {
      setLoading(true);

      const response = await apiClient.post('/api/employee-login', {
        employee_id: employeeId
      });

      const { token, expires_in, user: userData } = response.data;

      // Decode token to get session_id
      const decodedToken = decodeToken(token);
      const sessionId = decodedToken?.session_id;

      // Store with user-specific keys
      const tokenKey = getUserStorageKey(userData.username, 'token');
      const expiryKey = getUserStorageKey(userData.username, 'token_expiry');
      const userKey = getUserStorageKey(userData.username, 'user');
      const sessionKey = getUserStorageKey(userData.username, 'session_id');

      localStorage.setItem(tokenKey, token);
      if (expires_in) {
        const expiryTime = Date.now() + (expires_in * 1000);
        localStorage.setItem(expiryKey, expiryTime.toString());
      }
      if (sessionId) {
        localStorage.setItem(sessionKey, sessionId);
      }
      localStorage.setItem(userKey, JSON.stringify(userData));

      apiClient._currentUsername = userData.username;
      apiClient.defaults.headers.common['Authorization'] = `Bearer ${token}`;

      setUser(userData);
      setIsAuthenticated(true);

      // Success - no toast needed
      return { success: true, user: userData };

    } catch (error) {
      const errorMessage = error.response?.data?.error || 'Employee not found';
      toast.error(errorMessage);
      return { success: false, error: errorMessage };
    } finally {
      setLoading(false);
    }
  };

  const logout = async () => {

    try {
      // Dispatch event BEFORE logout API call to stop all heartbeats immediately
      window.dispatchEvent(new CustomEvent('beforeLogout'));

      // Small delay to ensure heartbeat intervals are cleared
      await new Promise(resolve => setTimeout(resolve, 100));

      // Call logout endpoint to blacklist token
      if (isAuthenticated) {
        await apiClient.post('/api/logout');
      }
    } catch (error) {
      console.error('Logout API error:', error);
      // Continue with logout even if API call fails
    } finally {
      // Get current user before clearing
      const currentUsername = localStorage.getItem('ves_current_user');

      if (currentUsername) {
        // Clear user-specific storage
        localStorage.removeItem(getUserStorageKey(currentUsername, 'token'));
        localStorage.removeItem(getUserStorageKey(currentUsername, 'refresh_token'));
        localStorage.removeItem(getUserStorageKey(currentUsername, 'token_expiry'));
        localStorage.removeItem(getUserStorageKey(currentUsername, 'user'));
        localStorage.removeItem(getUserStorageKey(currentUsername, 'session_id'));
      }

      // Clear current user from localStorage (still used in some places)
      localStorage.removeItem('ves_current_user');

      // Clear current user from apiClient instance (most important!)
      apiClient._currentUsername = null;

      // Also clear any old non-user-specific keys (backward compatibility)
      localStorage.removeItem('ves_token');
      localStorage.removeItem('ves_refresh_token');
      localStorage.removeItem('ves_token_expiry');
      localStorage.removeItem('ves_user');

      // Clear API client auth header
      delete apiClient.defaults.headers.common['Authorization'];

      // Reset state
      setUser(null);
      setIsAuthenticated(false);

      toast.success('Logged out successfully');
    }
  };

  // Validate current session - check if token belongs to current user
  const validateSession = useCallback(() => {
    const currentUsername = localStorage.getItem('ves_current_user');
    if (!currentUsername || !user) return true;

    // Check if stored username matches current user
    if (currentUsername !== user.username) {
      // Session conflict detected - another user logged in
      toast.error('Session conflict detected. Please login again.');
      logout();
      return false;
    }

    // Check if token exists for current user
    const tokenKey = getUserStorageKey(currentUsername, 'token');
    const token = localStorage.getItem(tokenKey);
    if (!token) {
      toast.error('Session expired. Please login again.');
      logout();
      return false;
    }

    return true;
  }, [user]);

  // Periodically validate session (every 30 seconds)
  useEffect(() => {
    if (!isAuthenticated || !user) return;

    const intervalId = setInterval(() => {
      validateSession();
    }, 30000); // Check every 30 seconds

    return () => clearInterval(intervalId);
  }, [isAuthenticated, user, validateSession]);

  const triggerRoleTour = (role) => {
    // Store tour trigger flag for Joyride component
    const tourKey = `ves_tour_${role.toLowerCase()}_completed`;
    const tourCompleted = localStorage.getItem(tourKey);

    if (!tourCompleted) {
      // Dispatch custom event for tour component to listen
      window.dispatchEvent(new CustomEvent('startRoleTour', {
        detail: { role }
      }));
    }
  };

  const hasRole = (requiredRoles) => {
    if (!user || !requiredRoles) return false;

    // Convert single role to array
    const roles = Array.isArray(requiredRoles) ? requiredRoles : [requiredRoles];

    return roles.includes(user.role);
  };

  const hasPermission = (permission) => {
    if (!user) return false;

    // Define role-based permissions
    const rolePermissions = {
      'Employee': [
        'view_own_attendance',
        'submit_leave_request',
        'upload_documents',
        'view_own_payroll',
        'submit_custom_request'
      ],
      'HR': [
        'view_all_attendance',
        'approve_leave_requests',
        'view_all_employees',
        'manage_holidays',
        'view_reports',
        'approve_documents'
      ],
      'Admin': [
        'manage_users',
        'view_audit_logs',
        'system_settings',
        'manage_payroll',
        'data_export',
        'user_management'
      ],
      'MD': [
        'all_permissions' // MD has access to everything
      ]
    };

    const userPermissions = rolePermissions[user.role] || [];

    // MD has all permissions
    if (user.role === 'MD' || userPermissions.includes('all_permissions')) {
      return true;
    }

    return userPermissions.includes(permission);
  };

  const updateUserProfile = (updatedData) => {
    const updatedUser = { ...user, ...updatedData };
    setUser(updatedUser);
    localStorage.setItem('ves_user', JSON.stringify(updatedUser));
  };

  const value = {
    user,
    loading,
    isAuthenticated,
    login,
    loginEmployee,
    logout,

    hasRole,
    hasPermission,
    updateUserProfile,
    validateSession,
    getUserStorageKey,

    // Computed properties
    isEmployee: user?.role === 'Employee',
    isHR: user?.role === 'HR',
    isAdmin: user?.role === 'Admin',
    isMD: user?.role === 'MD',

    // Helper for checking multiple roles
    isHROrAbove: user && ['HR', 'Admin', 'MD'].includes(user.role),
    isAdminOrAbove: user && ['Admin', 'MD'].includes(user.role),
  };

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
};

export default AuthContext;

/*
TODO: Security Enhancements
- Implement token refresh mechanism
- Add session timeout warnings
- Implement 2FA support
- Add device fingerprinting
- Implement rate limiting on failed attempts
- Add password strength validation
- Implement account lockout after failed attempts
- Add login attempt monitoring and alerts
- Implement secure logout on browser close
- Add remember me functionality with separate token
*/