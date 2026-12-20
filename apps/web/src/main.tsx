import "./apercu-mock";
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
import { startDaylight } from "./daylight";
import { installSpotlight } from "./spotlight";

applyTheme(readTheme());
window.matchMedia?.("(prefers-color-scheme: dark)").addEventListener?.("change", syncStatusBar);
setupPwa();
startDaylight();
installSpotlight();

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
