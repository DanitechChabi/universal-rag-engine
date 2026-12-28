// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Unauthenticated } from "./api";
import { App } from "./App";
import { AuthProvider } from "./auth";
import "@fontsource-variable/inter";
import "./styles.css";
import { setupPwa } from "./pwa";
import { applyTheme, readTheme, syncStatusBar } from "./theme";
import { guardVisit, VISITE } from "./visite";

// Serveur ouvert en http sur le réseau interne : le navigateur retire randomUUID, et aucune question ne partirait.
if (!crypto.randomUUID) {
  crypto.randomUUID = () => {
    const b = crypto.getRandomValues(new Uint8Array(16));
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    const h = Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
    return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
  };
}
applyTheme(readTheme());
window.matchMedia?.("(prefers-color-scheme: dark)").addEventListener?.("change", syncStatusBar);
setupPwa();
if (VISITE) guardVisit();

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: (count, error) => !(error instanceof Unauthenticated) && count < 2, staleTime: 10_000 },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </QueryClientProvider>
  </StrictMode>,
);
