"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  fetchCurrentUser,
  logoutAccount,
  setMemoryCsrfToken,
} from "@/lib/api";
import type { UserPublic } from "@/types/auth";

type AuthContextValue = {
  user: UserPublic | null;
  loading: boolean;
  isInsideProvider: boolean;
  sessionExpired: boolean;
  setAuthenticatedUser: (user: UserPublic | null) => void;
  refreshUser: () => Promise<UserPublic | null>;
  logout: () => Promise<void>;
  clearSessionExpired: () => void;
  hasPermission: (permission: string) => boolean;
  hasRole: (role: string) => boolean;
};

const defaultContextValue: AuthContextValue = {
  user: null,
  loading: false,
  isInsideProvider: false,
  sessionExpired: false,
  setAuthenticatedUser: () => {},
  refreshUser: async () => null,
  logout: async () => {},
  clearSessionExpired: () => {},
  hasPermission: () => false,
  hasRole: () => false,
};

const AuthContext = createContext<AuthContextValue>(defaultContextValue);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserPublic | null>(null);
  const [loading, setLoading] = useState(true);
  const [sessionExpired, setSessionExpired] = useState(false);

  const refreshUser = useCallback(async (): Promise<UserPublic | null> => {
    try {
      const me = await fetchCurrentUser();
      setUser(me);
      setSessionExpired(false);
      return me;
    } catch {
      setUser(null);
      return null;
    }
  }, []);

  useEffect(() => {
    let active = true;
    fetchCurrentUser()
      .then((me) => {
        if (active) {
          setUser(me);
          setSessionExpired(false);
        }
      })
      .catch(() => {
        if (active) {
          setUser(null);
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    function handleExpired() {
      if (!active) return;
      setUser(null);
      setMemoryCsrfToken(null);
      setSessionExpired(true);
    }
    window.addEventListener("terratrace:auth-expired", handleExpired);
    return () => {
      active = false;
      window.removeEventListener("terratrace:auth-expired", handleExpired);
    };
  }, []);

  const logout = useCallback(async () => {
    try {
      await logoutAccount();
    } finally {
      setUser(null);
      setSessionExpired(false);
    }
  }, []);

  const setAuthenticatedUser = useCallback((nextUser: UserPublic | null) => {
    setUser(nextUser);
    if (nextUser) {
      setSessionExpired(false);
    }
  }, []);

  const clearSessionExpired = useCallback(() => {
    setSessionExpired(false);
  }, []);

  const hasPermission = useCallback(
    (permission: string) => {
      if (!user) return false;
      return (
        user.roles.includes("administrator") ||
        user.permissions.includes(permission)
      );
    },
    [user],
  );

  const hasRole = useCallback(
    (role: string) => {
      if (!user) return false;
      return user.roles.includes(role) || user.role === role;
    },
    [user],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      loading,
      isInsideProvider: true,
      sessionExpired,
      setAuthenticatedUser,
      refreshUser,
      logout,
      clearSessionExpired,
      hasPermission,
      hasRole,
    }),
    [
      user,
      loading,
      sessionExpired,
      setAuthenticatedUser,
      refreshUser,
      logout,
      clearSessionExpired,
      hasPermission,
      hasRole,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  return useContext(AuthContext);
}
