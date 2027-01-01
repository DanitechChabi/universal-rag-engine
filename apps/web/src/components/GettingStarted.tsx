// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// « Bien démarrer » : les premiers pas, cochés d'après l'état réel (documents, lecture, questions,
// collègues). Sur l'accueil de l'assistant ; disparaît une fois tout fait, ou quand on la masque.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { api } from "../api";
import { DOC_ADMIN, ORG_ADMIN, useAuth } from "../auth";
import { t } from "../i18n";
import { IconCheck, IconX } from "./icons";
import { myDocumentsQuery } from "../pages/MyDocuments";

const g = t.gettingStarted;

type Dash = {
  documents: { by_status: Record<string, number>; total: number; library?: number };
  jobs: { queued: number; running: number };
};

type Step = { id: string; title: string; hint: string; done: boolean; to?: string; action?: string };

function hiddenKey(userId: string) {
  return `ragoria.bien-demarrer.${userId}`;
}

function readHidden(userId: string): boolean {
  try {
    return localStorage.getItem(hiddenKey(userId)) === "1";
  } catch {
    return false;
  }
}

export function GettingStarted({ onAsk }: { onAsk: () => void }) {
  const { me, can } = useAuth();
  const docAdmin = can(...DOC_ADMIN);
  const orgAdmin = can(...ORG_ADMIN);
  const [hidden, setHidden] = useState(() => (me ? readHidden(me.user_id) : true));
  const enabled = !!me && !hidden;

  const dash = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<Dash>("/admin/dashboard"),
    enabled: enabled && docAdmin,
    staleTime: 30_000,
  });
  const mine = useQuery({ ...myDocumentsQuery, enabled: enabled && !docAdmin, staleTime: 30_000 });
  const conversations = useQuery({
    queryKey: ["conversations", ""],
    queryFn: () => api<{ items: unknown[] }>("/conversations"),
    enabled,
  });
  const users = useQuery({
    queryKey: ["users"],
    queryFn: () => api<{ items: unknown[] }>("/users"),
    enabled: enabled && orgAdmin,
    staleTime: 30_000,
  });

  if (!enabled) return null;
  const loading =
    conversations.isLoading || (docAdmin && dash.isLoading) || (!docAdmin && mine.isLoading) || (orgAdmin && users.isLoading);
  if (loading) return null;

  const steps: Step[] = [];
  if (docAdmin && dash.data) {
    const d = dash.data;
    const indexed = (d.documents.by_status.indexed ?? 0) + (d.documents.by_status.indexed_with_warning ?? 0);
    const reading = d.jobs.queued + d.jobs.running > 0;
    steps.push({
      id: "documents",
      title: g.addDocuments,
      hint: g.addDocumentsHint,
      done: d.documents.total > (d.documents.library ?? 0), // la bibliothèque publique n'est pas à elle
      to: me?.demo ? undefined : "/connecteurs",
      action: g.addDocumentsAction,
    });
    steps.push({
      id: "lecture",
      title: g.reading,
      hint: reading ? g.readingNow : g.readingHint,
      done: indexed > 0 && !reading,
      to: "/documents",
      action: g.readingAction,
    });
  } else if (mine.data?.enabled) {
    const ready = mine.data.items.some((i) => i.status === "indexed" || i.status === "indexed_with_warning");
    steps.push({
      id: "mes-documents",
      title: g.addMine,
      hint: g.addMineHint,
      done: ready,
      to: "/mes-documents",
      action: g.addMineAction,
    });
  }
  steps.push({
    id: "question",
    title: g.ask,
    hint: g.askHint,
    done: (conversations.data?.items.length ?? 0) > 0,
    action: g.askAction,
  });
  if (orgAdmin && users.data && !me?.demo) {
    steps.push({
      id: "collegue",
      title: g.invite,
      hint: g.inviteHint,
      done: users.data.items.length > 1,
      to: "/administration?onglet=utilisateurs",
      action: g.inviteAction,
    });
  }

  // Une seule étape, « posez une question » : l'accueil la montre déjà, avec un document ouvert et la zone de saisie.
  const done = steps.filter((s) => s.done).length;
  if (done === steps.length || steps.length < 2) return null;
  const next = steps.find((s) => !s.done)?.id;

  function hide() {
    try {
      if (me) localStorage.setItem(hiddenKey(me.user_id), "1");
    } catch {
      // stockage indisponible : masquée pour cette visite seulement
    }
    setHidden(true);
  }

  return (
    <section className="getting-started" aria-labelledby="gs-title">
      <header className="gs-head">
        <div>
          <h2 id="gs-title">{g.title}</h2>
          <p className="gs-progress">{g.progress(done, steps.length)}</p>
        </div>
        <button type="button" className="icon-btn" aria-label={g.hide} title={g.hide} onClick={hide}>
          <IconX />
        </button>
      </header>
      <div
        className="gs-bar"
        role="progressbar"
        aria-label={g.title}
        aria-valuemin={0}
        aria-valuemax={steps.length}
        aria-valuenow={done}
      >
        <span style={{ transform: `scaleX(${done / steps.length})` }} />
      </div>
      <ol className="gs-steps">
        {steps.map((s, i) => (
          <li key={s.id} className={`gs-step ${s.done ? "is-done" : ""} ${s.id === next ? "is-next" : ""}`}>
            <span className="gs-mark" aria-hidden>
              {s.done ? <IconCheck /> : i + 1}
            </span>
            <span className="gs-text">
              <span className="gs-title">
                {s.title}
                {s.done && <span className="visually-hidden"> — {g.doneLabel}</span>}
              </span>
              {!s.done && <span className="gs-hint">{s.hint}</span>}
            </span>
            {!s.done && s.id === next && s.action &&
              (s.to ? (
                <Link className="btn btn-primary small gs-action" to={s.to}>
                  {s.action}
                </Link>
              ) : (
                <button type="button" className="btn btn-primary small gs-action" onClick={onAsk}>
                  {s.action}
                </button>
              ))}
          </li>
        ))}
      </ol>
    </section>
  );
}
