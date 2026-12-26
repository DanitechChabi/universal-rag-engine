// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { DeadEnd } from "./components/DeadEnd";
import { useEffect, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router";
import { AUDIT, CAN_ASK, DOC_ADMIN, ORG_ADMIN, useAuth } from "./auth";
import { Layout } from "./components/Layout";
import { closeOpening } from "./opening";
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
import { VISIT_BASE, VISITE } from "./visite";

/** L'écran est prêt dès que la session est connue : l'ouverture se lève (ADR-0112). */
function useOpening() {
  const { loading } = useAuth();
  useEffect(() => {
    if (!loading) void closeOpening();
  }, [loading]);
}

function RequireAuth({ children }: { children: ReactNode }) {
  const { me, loading } = useAuth();
  const location = useLocation();
  if (loading) return null; // l'ouverture couvre la page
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
  return can(...roles) ? children : <DeadEnd forbidden />;
}

export function App() {
  useOpening();
  return (
    // Navigations appliquées tout de suite : en transition, « Nouvelle conversation » pouvait
    // passer après une question tapée aussitôt et l'effacer (aucun Suspense ici à ménager).
    <BrowserRouter useTransitions={false} basename={VISITE ? VISIT_BASE : undefined}>
      <Routes>
        <Route path="/connexion" element={<Login />} />
        <Route
          element={
            <RequireAuth>
              <Layout />
            </RequireAuth>
          }
        >
          <Route index element={VISITE ? <Navigate to="/tableau-de-bord" replace /> : <Home />} />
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
          <Route path="*" element={<DeadEnd />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
