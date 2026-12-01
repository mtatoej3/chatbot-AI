import { useCallback } from 'react';

import { login as apiLogin } from '../api/auth';
import { useAuthStore } from '../store/auth';

export function useAuth() {
  const user = useAuthStore((s) => s.user);
  const accessToken = useAuthStore((s) => s.accessToken);
  const setSession = useAuthStore((s) => s.setSession);
  const logout = useAuthStore((s) => s.logout);

  const login = useCallback(
    async (email: string, password: string) => {
      const tokens = await apiLogin(email, password);
      setSession(tokens);
      return tokens.user;
    },
    [setSession],
  );

  return {
    user,
    isAuthenticated: Boolean(accessToken && user),
    isAdmin: user?.role === 'admin',
    login,
    logout,
  };
}
