import React from "react";
import { Navigate } from "react-router-dom";
import { AuthUser, useAuth } from "../hooks/useAuth";

export const ProtectedRoute: React.FC<{
  allowedRoles: AuthUser["role"][];
  loginPath?: string;
  children: React.ReactNode;
}> = ({ allowedRoles, loginPath = "/login", children }) => {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-bggray text-navy font-heading">
        Verifying session...
      </div>
    );
  }
  if (!user) return <Navigate to={loginPath} replace />;
  if (!allowedRoles.includes(user.role)) return <Navigate to="/" replace />;
  return <>{children}</>;
};
