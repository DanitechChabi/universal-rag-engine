// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Application installable (ADR-0048) : service worker et invitation à installer.
import { useEffect, useState } from "react";
import { androidBridge, isAndroidApp } from "./android";
import { isDesktop } from "./desktop";

type InstallEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> };

const DISMISS_KEY = "ragoria-installation";
let deferred: InstallEvent | null = null;
const listeners = new Set<() => void>();
const notify = () => listeners.forEach((l) => l());

export function standalone(): boolean {
  return (
    window.matchMedia?.("(display-mode: standalone)").matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true
  );
}

export function isIos(): boolean {
  const ua = navigator.userAgent;
  return /iphone|ipad|ipod/i.test(ua) || (/macintosh/i.test(ua) && navigator.maxTouchPoints > 1);
}

/** Enregistre le service worker (production, navigateur seulement) et retient l'invitation d'Android. */
export function setupPwa(): void {
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault(); // l'invitation est proposée par Ragoria, au bon moment
    deferred = e as InstallEvent;
    notify();
  });
  window.addEventListener("appinstalled", () => {
    deferred = null;
    remember("installee");
    notify();
  });
  if (!import.meta.env.PROD || isDesktop() || !("serviceWorker" in navigator)) return;
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {
      // sans service worker, l'application fonctionne comme un site
    });
  });
}

function dismissed(): boolean {
  try {
    return localStorage.getItem(DISMISS_KEY) !== null;
  } catch {
    return false;
  }
}

function remember(value: string): void {
  try {
    localStorage.setItem(DISMISS_KEY, value);
  } catch {
    // préférence non retenue
  }
}

export type InstallOffer = { kind: "android" | "ios"; install: () => Promise<void>; dismiss: () => void } | null;

/** Invitation à installer : Android (bouton) ou iPhone (explication), jamais si déjà installée ou refusée. */
export function useInstallOffer(): InstallOffer {
  const [, setTick] = useState(0);
  const [closed, setClosed] = useState(dismissed);
  useEffect(() => {
    const l = () => setTick((n) => n + 1);
    listeners.add(l);
    return () => void listeners.delete(l);
  }, []);
  // Téléphones et tablettes seulement : sur ordinateur, l'application de bureau est proposée.
  const touch = window.matchMedia?.("(pointer: coarse)").matches ?? false;
  if (closed || isDesktop() || isAndroidApp() || standalone() || !touch) return null;
  const dismiss = () => {
    remember("refusee");
    setClosed(true);
  };
  if (deferred) {
    const event = deferred;
    return {
      kind: "android",
      install: async () => {
        await event.prompt();
        const { outcome } = await event.userChoice;
        deferred = null;
        if (outcome === "accepted") remember("installee");
        setClosed(true);
      },
      dismiss,
    };
  }
  if (isIos()) return { kind: "ios", install: async () => {}, dismiss };
  return null;
}

/** Téléphones et tablettes : une feuille de partage du système existe (ADR-0048). */
export function canShare(): boolean {
  return isAndroidApp() || ("share" in navigator && (window.matchMedia?.("(pointer: coarse)").matches ?? false));
}

/** Feuille de partage du téléphone (courriel, messagerie…) ; faux si elle n'existe pas. */
export async function shareText(title: string, text: string): Promise<"shared" | "cancelled" | "unsupported"> {
  const bridge = androidBridge(); // application Android : feuille de partage du téléphone
  if (bridge) return bridge.share(title, text) ? "shared" : "unsupported";
  if (!navigator.share) return "unsupported";
  try {
    await navigator.share({ title, text });
    return "shared";
  } catch (e) {
    return e instanceof DOMException && e.name === "AbortError" ? "cancelled" : "unsupported";
  }
}
