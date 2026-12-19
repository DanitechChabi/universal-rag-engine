import { PageLoader } from "./components/Loaders";
import { useEffect, useState, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router";
import { AUDIT, CAN_ASK, DOC_ADMIN, ORG_ADMIN, useAuth } from "./auth";
import { Layout } from "./components/Layout";
import { t } from "./i18n";
import { Settings } from "./pages/Settings";
import { Admin } from "./pages/Admin";
import { Agents } from "./pages/Agents";
import { Assistant } from "./pages/Assistant";
import { Audit } from "./pages/Audit";
import { Dashboard } from "./pages/Dashboard";
import { Documents } from "./pages/Documents";
import { Login } from "./pages/Login";
import { MyDocuments } from "./pages/MyDocuments";
import { Share } from "./pages/Share";
import { Renaming } from "./pages/Renaming";
import { Sources } from "./pages/Sources";
import { Tasks } from "./pages/Tasks";

/** Ouverture animée jouée en entier une fois par session du navigateur, puis plus jamais attendue. */
function useIntro(): boolean {
  const [done, setDone] = useState(() => {
    try {
      return sessionStorage.getItem("ragoria-intro") === "1" || matchMedia("(prefers-reduced-motion: reduce)").matches;
    } catch {
      return true;
    }
  });
  useEffect(() => {
    if (done) return;
    const id = window.setTimeout(() => {
      try {
        sessionStorage.setItem("ragoria-intro", "1");
      } catch {
        /* stockage indisponible : l'ouverture rejouera, sans conséquence */
      }
      setDone(true);
    }, 3500);
    return () => window.clearTimeout(id);
  }, [done]);
  return done;
}

function RequireAuth({ children }: { children: ReactNode }) {
  const { me, loading } = useAuth();
  const location = useLocation();
  const intro = useIntro();
  if (loading || !intro) return <PageLoader />;
  if (!me) return <Navigate to="/connexion" replace state={{ from: location.pathname + location.search }} />;
  return children;
}

function Home() {
  // Un auditeur (sans droit de poser des questions) arrive sur le journal d'audit.
  const { can } = useAuth();
  return can(...CAN_ASK) ? <Assistant /> : can(...AUDIT) ? <Navigate to="/journal" replace /> : <Assistant />;
}

/** Ancienne adresse : redirige en gardant les paramètres et l'ancre (liens et favoris existants). */
function KeepSearch({ to }: { to: string }) {
  const { search, hash } = useLocation();
  return <Navigate to={`${to}${search}${hash}`} replace />;
}

function RequireRole({ roles, children }: { roles: string[]; children: ReactNode }) {
  const { can } = useAuth();
  return can(...roles) ? children : <div className="center">{t.errors.forbidden}</div>;
}

export function App() {
  return (
    // Navigations appliquées tout de suite : en transition, « Nouvelle conversation » pouvait
    // passer après une question tapée aussitôt et l'effacer (aucun Suspense ici à ménager).
    <BrowserRouter useTransitions={false}>
      <Routes>
        <Route path="/connexion" element={<Login />} />
        <Route
          element={
            <RequireAuth>
              <Layout />
            </RequireAuth>
          }
        >
          <Route index element={<Home />} />
          <Route path="agents" element={<RequireRole roles={CAN_ASK}><Agents /></RequireRole>} />
          <Route path="taches" element={<RequireRole roles={CAN_ASK}><Tasks /></RequireRole>} />
          <Route path="journal" element={<RequireRole roles={AUDIT}><Audit /></RequireRole>} />
          <Route path="tableau-de-bord" element={<RequireRole roles={DOC_ADMIN}><Dashboard /></RequireRole>} />
          <Route path="administration" element={<RequireRole roles={ORG_ADMIN}><Admin /></RequireRole>} />
          <Route path="connecteurs" element={<RequireRole roles={DOC_ADMIN}><Sources /></RequireRole>} />
          <Route path="sources" element={<KeepSearch to="/connecteurs" />} />
          <Route path="documents" element={<RequireRole roles={DOC_ADMIN}><Documents /></RequireRole>} />
          <Route path="renommage" element={<RequireRole roles={DOC_ADMIN}><Renaming /></RequireRole>} />
          <Route path="parametres" element={<Settings />} />
          <Route path="mon-compte" element={<KeepSearch to="/parametres" />} />
          <Route path="mes-documents" element={<RequireRole roles={CAN_ASK}><MyDocuments /></RequireRole>} />
          <Route path="partager" element={<RequireRole roles={CAN_ASK}><Share /></RequireRole>} />
          <Route path="*" element={<div className="center">{t.errors.notFound}</div>} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
