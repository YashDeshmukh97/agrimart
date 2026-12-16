import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  AuthUser,
  getCurrentUser,
  LoginPayload,
  loginUser,
  logoutUser,
  RegisterPayload,
  registerUser,
} from '../api/auth';
import {
  ApiError,
  clearStoredTokens,
  getStoredAccessToken,
  getStoredRefreshToken,
  registerAuthFailureListener,
  setStoredTokens,
} from '../api/client';
import { useLanguage } from './LanguageContext';

interface AuthContextValue {
  user: AuthUser | null;
  isAuthenticated: boolean;
  isBootstrapping: boolean;
  login: (payload: LoginPayload) => Promise<AuthUser>;
  register: (payload: RegisterPayload) => Promise<AuthUser>;
  logout: () => Promise<void>;
  reloadUser: () => Promise<AuthUser | null>;
  setAuthenticatedUser: (user: AuthUser) => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { setLanguage } = useLanguage();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [isBootstrapping, setIsBootstrapping] = useState<boolean>(true);

  const applyUser = useCallback(
    (nextUser: AuthUser | null) => {
      setUser(nextUser);
      if (nextUser?.preferred_language) {
        setLanguage(nextUser.preferred_language);
      }
    },
    [setLanguage]
  );

  useEffect(() => {
    registerAuthFailureListener(() => {
      setUser(null);
    });
    return () => registerAuthFailureListener(null);
  }, []);

  const reloadUser = useCallback(async (): Promise<AuthUser | null> => {
    const hasToken = Boolean(getStoredAccessToken() || getStoredRefreshToken());
    if (!hasToken) {
      setUser(null);
      return null;
    }

    try {
      const current = await getCurrentUser();
      applyUser(current);
      return current;
    } catch (err) {
      // Only wipe tokens when authentication is definitively rejected; preserve tokens on transient network/5xx errors
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        clearStoredTokens();
        setUser(null);
      }
      return null;
    }
  }, [applyUser]);

  useEffect(() => {
    let active = true;
    (async () => {
      await reloadUser();
      if (active) {
        setIsBootstrapping(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [reloadUser]);

  const login = useCallback(
    async (payload: LoginPayload): Promise<AuthUser> => {
      const response = await loginUser(payload);
      setStoredTokens(response.access_token, response.refresh_token);
      applyUser(response.user);
      return response.user;
    },
    [applyUser]
  );

  const register = useCallback(
    async (payload: RegisterPayload): Promise<AuthUser> => {
      const response = await registerUser(payload);
      setStoredTokens(response.access_token, response.refresh_token);
      applyUser(response.user);
      return response.user;
    },
    [applyUser]
  );

  const logout = useCallback(async (): Promise<void> => {
    const refreshToken = getStoredRefreshToken();
    const accessToken = getStoredAccessToken();
    try {
      if (refreshToken && accessToken) {
        await logoutUser(refreshToken);
      }
    } catch {
      // Even if network/token fails during logout, always clear local credentials
    } finally {
      clearStoredTokens();
      setUser(null);
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated: Boolean(user),
        isBootstrapping,
        login,
        register,
        logout,
        reloadUser,
        setAuthenticatedUser: applyUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
