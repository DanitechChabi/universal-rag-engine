// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, ApiError, post, SESSION_EXPIRED, type Me } from "./api";

type AuthState = {
  me: Me | null;
  loading: boolean;
  login: (login: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  can: (...roles: string[]) => boolean;
};

const AuthContext = createContext<AuthState | null>(null);

/** Lien d'accès de la démonstration (ADR-0082) : identifiant à préremplir, et lien déjà utilisé ou expiré. */
export const ENTRY_LOGIN = "urag-entree-identifiant";
export const ENTRY_FAILED = "urag-entree-echec";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  // Une connexion ou une déconnexion plus récente l'emporte sur la vérification de session lancée à
  // l'ouverture de la page (sinon une réponse tardive peut écraser la session qui vient d'être ouverte).
  const generation = useRef(0);
  useEffect(() => {
    const started = generation.current;
    // Lien d'accès de la démonstration (ADR-0082) : « #entree=<ticket> », retiré de l'adresse aussitôt
    // (il ne sert qu'une fois) puis échangé contre une session ; l'identifiant suit pour préremplir la
    // connexion si le lien a déjà servi.
    const hash = new URLSearchParams(window.location.hash.slice(1));
    const ticket = hash.get("entree");
    if (ticket) {
      const known = hash.get("identifiant");
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
      if (known) sessionStorage.setItem(ENTRY_LOGIN, known);
    }
    const enter = ticket
      ? post("/auth/entry", { ticket }).then(
          () => sessionStorage.removeItem(ENTRY_LOGIN),
          () => sessionStorage.setItem(ENTRY_FAILED, "1"),
        )
      : Promise.resolve();
    void enter
      .then(() => api<Me>("/auth/me"))
      .then((value) => generation.current === started && setMe(value))
      .catch(() => generation.current === started && setMe(null))
      .finally(() => setLoading(false));
  }, []);

  // Session expirée pendant l'utilisation : retour à la connexion (RequireAuth garde la page demandée).
  useEffect(() => {
    const expired = () => {
      generation.current += 1;
      setMe(null);
    };
    window.addEventListener(SESSION_EXPIRED, expired);
    return () => window.removeEventListener(SESSION_EXPIRED, expired);
  }, []);

  const login = useCallback(async (login: string, password: string) => {
    await post("/auth/login", { login, password });
    const value = await api<Me>("/auth/me");
    generation.current += 1;
    setMe(value);
    setLoading(false);
  }, []);

  const logout = useCallback(async () => {
    try {
      await post("/auth/logout");
    } catch (e) {
      if (!(e instanceof ApiError)) throw e;
    }
    generation.current += 1;
    setMe(null);
  }, []);

  const can = useCallback((...roles: string[]) => !!me && me.roles.some((r) => roles.includes(r)), [me]);

  return <AuthContext.Provider value={{ me, loading, login, logout, can }}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("AuthProvider manquant");
  return ctx;
}

// Rôles, comme côté API (services/api/src/urag_api/deps.py).
export const CAN_ASK = ["user", "doc_admin", "org_admin"];
export const DOC_ADMIN = ["doc_admin", "org_admin"];
export const ORG_ADMIN = ["org_admin"];
export const AUDIT = ["auditor", "org_admin"];
