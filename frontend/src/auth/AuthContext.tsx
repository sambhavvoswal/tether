import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { get, post, refreshSession, setAccessToken, setSessionLostHandler } from "../api/client";
import type { Me, TokenResponse } from "../api/types";
import { useI18n } from "../i18n";

interface AuthValue {
  me: Me | null;
  loading: boolean;
  /** Store tokens from a login/register response and load the profile. */
  signIn: (res: TokenResponse) => Promise<Me>;
  signOut: (everywhere?: boolean) => Promise<void>;
  reload: () => Promise<Me | null>;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const { setLang } = useI18n();

  const reload = useCallback(async () => {
    try {
      const data = await get<Me>("/me");
      setMe(data);
      setLang(data.language);
      return data;
    } catch {
      setMe(null);
      return null;
    }
  }, [setLang]);

  useEffect(() => {
    setSessionLostHandler(() => setMe(null));
    (async () => {
      if (await refreshSession()) await reload();
      setLoading(false);
    })();
  }, [reload]);

  const signIn = useCallback(
    async (res: TokenResponse) => {
      setAccessToken(res.access_token);
      const data = await reload();
      if (!data) throw new Error("Could not load your profile");
      return data;
    },
    [reload],
  );

  const signOut = useCallback(async (everywhere = false) => {
    try {
      await post(everywhere ? "/auth/logout-all" : "/auth/logout");
    } catch {
      /* already signed out */
    }
    setAccessToken(null);
    setMe(null);
  }, []);

  const value = useMemo(() => ({ me, loading, signIn, signOut, reload }), [me, loading, signIn, signOut, reload]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

export function homePathFor(me: Me): string {
  switch (me.role) {
    case "client":
      return me.client_profile?.onboarding_completed_at ? "/client" : "/client/welcome";
    case "therapist":
      return "/therapist";
    case "guardian":
      return "/guardian";
    case "clinic_admin":
      return "/clinic";
    case "platform_admin":
      return "/admin";
  }
}
