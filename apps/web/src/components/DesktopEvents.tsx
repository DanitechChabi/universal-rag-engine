// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La fenêtre Windows et la page (ADR-0095) : fichiers envoyés par l'Explorateur, raccourci clavier, rappel touché.
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router";
import { api, del, raw } from "../api";
import { ORG_ADMIN, useAuth } from "../auth";
import { DESKTOP_EVENTS, isDesktop, type Opened } from "../desktop";
import { deadlinesQuery } from "../papers";

export const QUESTION_FILES = 5; // au plus, comme les pièces jointes d'une question

/** Contenu des fichiers reçus ; ceux qui ont disparu entre-temps sont laissés de côté. */
export async function readOpened(files: Opened["files"]): Promise<File[]> {
  const out: File[] = [];
  for (const f of files) {
    try {
      const blob = await (await raw(`/desktop/opened/${f.id}`)).blob();
      out.push(new File([blob], f.name, { type: blob.type }));
    } catch {
      // déplacé ou supprimé depuis : rien à joindre
    }
  }
  return out;
}

export function DesktopEvents() {
  const { can } = useAuth();
  const on = isDesktop() && can(...ORG_ADMIN);
  const navigate = useNavigate();
  const location = useLocation();
  const here = useRef(location);
  here.current = location;
  const qc = useQueryClient();
  const busy = useRef(false);
  useEffect(() => {
    if (!on) return;
    /** Quelques fichiers : tout de suite sur la zone de question, déjà joints. Un dossier, ou beaucoup de
     *  fichiers : l'écran de réception demande d'abord. */
    async function opened() {
      if (busy.current) return;
      busy.current = true;
      try {
        const got = await api<Opened>("/desktop/opened");
        if (!got.files.length && !got.folders.length) return;
        if (got.folders.length || got.files.length > QUESTION_FILES) {
          navigate("/partager", { state: { at: Date.now() } });
          return;
        }
        const known = got.files.filter((f) => f.document_id).map((f) => ({ id: f.document_id!, name: f.name }));
        const attach = await readOpened(got.files.filter((f) => !f.document_id));
        await del("/desktop/opened").catch(() => undefined);
        if (known.length || attach.length) navigate("/", { state: { fresh: Date.now(), attach, documents: known } });
      } catch {
        // service en train de redémarrer : la fenêtre préviendra de nouveau
      } finally {
        busy.current = false;
      }
    }
    function question() {
      const asking = here.current.pathname === "/";
      navigate({ pathname: "/", search: asking ? here.current.search : "" }, { replace: asking, state: { focus: Date.now() } });
    }
    function deadlines() {
      void qc.invalidateQueries({ queryKey: deadlinesQuery.queryKey });
      navigate("/mes-documents");
    }
    /** « Rechercher des mises à jour », dans le menu près de l'horloge (ADR-0141). */
    function updates() {
      navigate(`/parametres?reglage=fenetre&mise-a-jour=${Date.now()}`);
    }
    void opened();
    const all: [string, () => void][] = [
      [DESKTOP_EVENTS.opened, () => void opened()],
      [DESKTOP_EVENTS.question, question],
      [DESKTOP_EVENTS.deadlines, deadlines],
      [DESKTOP_EVENTS.updates, updates],
    ];
    for (const [name, run] of all) window.addEventListener(name, run);
    return () => {
      for (const [name, run] of all) window.removeEventListener(name, run);
    };
  }, [on]);
  return null;
}
