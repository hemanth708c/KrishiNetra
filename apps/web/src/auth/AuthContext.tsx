import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { apiClient, readStoredToken, writeStoredToken } from "../api/client";
import type { CurrentUserResponse, LoginRequest, RegistrationRequest } from "../api/types";

export interface AuthContextValue {
  user: CurrentUserResponse | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (payload: LoginRequest) => Promise<void>;
  register: (payload: RegistrationRequest) => Promise<string>;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<CurrentUserResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(() => readStoredToken() !== null);

  const logout = useCallback(() => {
    writeStoredToken(null);
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    const token = readStoredToken();
    if (!token) {
      setUser(null);
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    try {
      const current = await apiClient.getCurrentUser();
      setUser(current);
    } catch {
      writeStoredToken(null);
      setUser(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    apiClient.setUnauthorizedListener(logout);
    void refreshUser();
    return () => {
      apiClient.setUnauthorizedListener(null);
    };
  }, [logout, refreshUser]);

  const login = useCallback(
    async (payload: LoginRequest) => {
      const response = await apiClient.login(payload);
      writeStoredToken(response.access_token);
      const current = await apiClient.getCurrentUser();
      setUser(current);
    },
    [],
  );

  const register = useCallback(async (payload: RegistrationRequest): Promise<string> => {
    const res = await apiClient.register(payload);
    return res.message;
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading,
      isAuthenticated: user !== null,
      login,
      register,
      logout,
      refreshUser,
    }),
    [user, isLoading, login, register, logout, refreshUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider.");
  }
  return ctx;
}
