import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { authApi, setUnauthorizedHandler, tokenStore } from "../services/api";
import type { Organization, TokenResponse, User } from "../services/types";

interface AuthState {
  user: User | null;
  organization: Organization | null;
  loading: boolean;
  signIn: (response: TokenResponse) => void;
  signOut: () => Promise<void>;
  setOrganization: (org: Organization) => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [organization, setOrganization] = useState<Organization | null>(null);
  const [loading, setLoading] = useState(true);

  const clear = useCallback(() => {
    tokenStore.clear();
    setUser(null);
    setOrganization(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(clear);
    if (!tokenStore.get()) {
      setLoading(false);
      return;
    }
    authApi
      .me()
      .then((me) => {
        setUser(me.user);
        setOrganization(me.organization);
      })
      .catch(clear)
      .finally(() => setLoading(false));
  }, [clear]);

  const value = useMemo<AuthState>(
    () => ({
      user,
      organization,
      loading,
      signIn: (r) => {
        tokenStore.set(r.access_token);
        setUser(r.user);
        setOrganization(r.organization);
      },
      signOut: async () => {
        try {
          await authApi.logout(); // revokes the token server-side
        } finally {
          clear();
        }
      },
      setOrganization,
    }),
    [user, organization, loading, clear],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
