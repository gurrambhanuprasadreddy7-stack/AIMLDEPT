import React, { createContext, useContext, useEffect, useState } from "react";
import { ApiError, apiRequest, clearTokens, getAccessToken, setTokens } from "../services/api";

export interface AuthUser {
  id: number;
  email: string;
  username?: string | null;
  full_name: string;
  role: "SUPER_ADMIN" | "HOD" | "FACULTY" | "STUDENT" | "PLACEMENT_COORDINATOR";
  must_change_password?: boolean;
  student_profile?: any;
  faculty_profile?: any;
}

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  login: (identifier: string, password: string) => Promise<AuthUser>;
  changePassword: (currentPassword: string, newPassword: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshProfile = async () => {
    if (!getAccessToken()) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await apiRequest<AuthUser>("/auth/me");
      setUser(me);
    } catch (error) {
      // A rejected/expired session is the only reason to discard credentials.
      // Keeping them through a network drop or a 5xx lets the user retry.
      if (error instanceof ApiError && [401, 403].includes(error.status)) {
        clearTokens();
        setUser(null);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshProfile();
  }, []);

  const login = async (identifier: string, password: string) => {
    // The backend accepts an email address or a student roll-number username
    // in the identifier field.
    const data = await apiRequest("/auth/login", {
      method: "POST",
      body: JSON.stringify({ identifier, password })
    });
    setTokens(data.access_token, data.refresh_token);
    const me = await apiRequest<AuthUser>("/auth/me");
    setUser(me);
    return me;
  };

  const changePassword = async (currentPassword: string, newPassword: string) => {
    // This endpoint is available while must_change_password is true and
    // returns a fresh token pair after the change.
    const data = await apiRequest("/auth/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword })
    });
    setTokens(data.access_token, data.refresh_token);
    await refreshProfile();
  };

  const logout = async () => {
    // Start revocation before clearing local credentials (apiRequest reads the
    // access token synchronously). The UI signs out immediately; the request
    // continues in the background so a slow server cannot trap the user.
    const revocation = apiRequest("/auth/logout", { method: "POST" }).catch(
      () => undefined
    );
    clearTokens();
    setUser(null);
    await revocation;
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, changePassword, logout, refreshProfile }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
