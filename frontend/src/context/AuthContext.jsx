import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import api, { authAPI } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);

  const loadNotifications = useCallback(async () => {
    const token = localStorage.getItem("civicledger_access_token");
    if (!token) {
      setNotifications([]);
      setUnreadCount(0);
      return;
    }
    try {
      const res = await authAPI.notifications();
      setNotifications(res.data.notifications || []);
      setUnreadCount(res.data.unread_count || 0);
    } catch {
      // Ignore transient notification error
    }
  }, []);

  const refreshUser = useCallback(async () => {
    const token = localStorage.getItem("civicledger_access_token");
    if (!token) {
      setLoading(false);
      return;
    }
    try {
      const res = await authAPI.me();
      setUser(res.data.user);
      await loadNotifications();
    } catch {
      localStorage.removeItem("civicledger_access_token");
      localStorage.removeItem("civicledger_refresh_token");
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, [loadNotifications]);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const login = async (email, password) => {
    const res = await authAPI.login({ email, password });
    localStorage.setItem("civicledger_access_token", res.data.access_token);
    localStorage.setItem("civicledger_refresh_token", res.data.refresh_token);
    setUser(res.data.user);
    await loadNotifications();
    return res.data.user;
  };

  const register = async (payload) => {
    const res = await authAPI.register(payload);
    localStorage.setItem("civicledger_access_token", res.data.access_token);
    localStorage.setItem("civicledger_refresh_token", res.data.refresh_token);
    setUser(res.data.user);
    await loadNotifications();
    return res.data.user;
  };

  const logout = () => {
    const token = localStorage.getItem("civicledger_access_token");
    localStorage.removeItem("civicledger_access_token");
    localStorage.removeItem("civicledger_refresh_token");
    setUser(null);
    setNotifications([]);
    setUnreadCount(0);
    if (token) {
      api
        .post("/v1/auth/logout", {}, { headers: { Authorization: `Bearer ${token}` } })
        .catch(() => {});
    }
  };

  const markNotificationRead = async (id) => {
    await authAPI.markRead(id);
    await loadNotifications();
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        notifications,
        unreadCount,
        login,
        register,
        logout,
        refreshUser,
        loadNotifications,
        markNotificationRead,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
