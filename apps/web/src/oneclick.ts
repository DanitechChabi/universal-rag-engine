// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Relier un service en un clic (ADR-0096) : on touche, on donne son accord chez le fournisseur, on revient.
// Dans un navigateur, la page part et revient d'elle-même. Dans la fenêtre de bureau et l'application Android,
// l'accord se donne dans le navigateur de l'appareil, et l'écran attend ici.
import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { androidBridge, isAndroidApp } from "./android";
import { api, ApiError, post } from "./api";
import { isDesktop } from "./desktop";
import { t } from "./i18n";

export const PERSONAL = ["outlook", "gmail", "onedrive", "google_drive", "dropbox", "sharepoint"] as const;
export type PersonalService = (typeof PERSONAL)[number];
/** Carte du catalogue des connecteurs → service relié pour toute l'organisation. */
export const FOR_ALL: Record<string, string> = { notion: "notion", slack: "slack", google_drive: "google_workspace" };

type Offer = { id: string; available: boolean; own?: boolean };
export type Services = { personal: Offer[]; organisation: Offer[]; reason: "eteint" | "injoignable" | "https" | null };

/** L'application Android sait-elle reprendre l'accord donné dans Chrome ? (versions récentes seulement) */
export const canComeBack = () => !isAndroidApp() || androidBridge()?.canLink?.() === true;

export const useServices = (enabled = true) =>
  useQuery({ queryKey: ["one-click-services"], queryFn: () => api<Services>("/connexion/services"), enabled, staleTime: 60_000, retry: false });

export function useOneClick() {
  const navigate = useNavigate();
  const [pending, setPending] = useState<{ service: string; etat: string | null } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const elsewhere = isDesktop() || isAndroidApp(); // l'accord se donne hors de cette fenêtre

  const start = useCallback(async (service: string) => {
    setError(null);
    setPending({ service, etat: null });
    try {
      const { url, etat } = await post<{ url: string; etat: string | null }>(`/connexion/${service}`);
      setPending({ service, etat });
      window.location.href = url; // bureau et Android : la fenêtre ouvre elle-même le navigateur
    } catch (e) {
      setPending(null);
      setError(e instanceof ApiError ? e.message : t.errors.generic);
    }
  }, []);
  const cancel = useCallback(() => setPending(null), []);

  // Retour en arrière depuis la page du fournisseur : la page ressort de la mémoire du navigateur telle quelle.
  useEffect(() => {
    const back = (e: PageTransitionEvent) => e.persisted && setPending(null);
    window.addEventListener("pageshow", back);
    return () => window.removeEventListener("pageshow", back);
  }, []);

  // Bureau : l'accord donné dans le navigateur arrive ici, et la fenêtre avance toute seule.
  const etat = isDesktop() ? pending?.etat : null;
  useEffect(() => {
    if (!etat) return;
    let timer = 0;
    let stopped = false;
    const ask = async () => {
      try {
        const r = await api<{ state: "waiting" | "done" | "expired"; to?: string }>(`/connexion/suivi?etat=${encodeURIComponent(etat)}`);
        if (stopped) return;
        if (r.state !== "waiting") {
          setPending(null);
          if (r.state === "done" && r.to) navigate(r.to, { replace: true });
          else setError(t.accounts.oneClick.results.expired(""));
          return;
        }
      } catch {
        if (stopped) return; // coupure passagère : on continue d'attendre
      }
      timer = window.setTimeout(ask, 1500);
    };
    timer = window.setTimeout(ask, 1500);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [etat, navigate]);

  return { start, cancel, pending: pending?.service ?? null, waiting: pending !== null && elsewhere, error, clearError: () => setError(null) };
}
