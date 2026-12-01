import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';

import type { TokenResponse, User } from '../types/api';

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: User | null;
  setSession: (t: TokenResponse) => void;
  logout: () => void;
}

// La sessione sopravvive alla chiusura del browser (RF-07): i token sono in localStorage.
export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      accessToken: null,
      refreshToken: null,
      user: null,
      setSession: (t) => set({ accessToken: t.access_token, refreshToken: t.refresh_token, user: t.user }),
      logout: () => set({ accessToken: null, refreshToken: null, user: null }),
    }),
    { name: 'piattaforma-ai-auth', storage: createJSONStorage(() => localStorage) },
  ),
);
