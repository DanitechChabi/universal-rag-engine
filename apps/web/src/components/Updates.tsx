// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Les mises à jour (ADR-0141) : une version plus récente s'annonce avec ce qu'elle apporte, et ce qui a changé se lit
// une fois, à la première ouverture. L'installateur est téléchargé par le navigateur de la personne, qui l'ouvre elle-même.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { api, ApiError, post, put } from "../api";
import { useAuth } from "../auth";
import { isDesktop } from "../desktop";
import { t } from "../i18n";
import { VISITE } from "../visite";
import { IconCheck, IconDownload } from "./icons";

const u = t.updates;
export type Updates = {
  version: string;
  nouveautes: string[];
  store: boolean;
  suivie: boolean;
  prevenir: boolean;
  verifie: string | null;
  suivante: { version: string; taille: number; nouveautes: string[]; lien: string } | null;
};
const KEY = ["mises-a-jour"];
const SEEN = "ragoria.version-vue";
const LATER = "ragoria.version-plus-tard";
const WEEK = 7 * 86_400_000;

function kept(key: string): string {
  try {
    return localStorage.getItem(key) ?? "";
  } catch {
    return "";
  }
}
function keep(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* stockage indisponible : l'annonce reviendra à la prochaine ouverture */
  }
}
/** « Plus tard » : sept jours de calme, pour cette version seulement. */
export function postponed(version: string, now = Date.now()): boolean {
  const [which, at] = kept(LATER).split("|");
  return which === version && now - Number(at) < WEEK;
}

const useUpdates = (enabled: boolean) =>
  useQuery({ queryKey: KEY, queryFn: () => api<Updates>("/mises-a-jour"), enabled, staleTime: 3_600_000, refetchInterval: 6 * 3_600_000, retry: false });

const megabytes = (bytes: number) => Math.round(bytes / 1e6).toLocaleString("fr-FR");

const SHOWN = 3;

/** Les trois premières d'abord : six phrases cachaient la question sur un téléphone. */
function Points({ items }: { items: string[] }) {
  const [all, setAll] = useState(false);
  const rest = items.length - SHOWN;
  if (!items.length) return null;
  return (
    <>
      <ul className="update-points">
        {(all || rest < 2 ? items : items.slice(0, SHOWN)).map((x) => (
          <li key={x}>{x}</li>
        ))}
      </ul>
      {rest >= 2 && (
        <button type="button" className="link-btn update-more" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? u.fewer : u.more(rest)}
        </button>
      )}
    </>
  );
}

/** En haut de l'écran : la version qui attend, sinon ce que la dernière mise à jour a changé. */
export function UpdateNote() {
  const { me } = useAuth();
  const q = useUpdates(!!me && !me.demo && !VISITE);
  const [hidden, setHidden] = useState(false);
  const [taken, setTaken] = useState(false);
  const d = q.data;
  if (!d || hidden) return null;
  const next = isDesktop() ? d.suivante : null;
  if (next && (taken || !postponed(next.version))) {
    return (
      <aside className="team-note" aria-label={u.ready(next.version)}>
        <p className="update-title">{u.ready(next.version)}</p>
        {taken ? (
          <ol className="update-steps">
            {u.steps.map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ol>
        ) : (
          <>
            <p>{u.kept}</p>
            <Points items={next.nouveautes} />
          </>
        )}
        <div className="team-note-actions">
          <a className={`btn small ${taken ? "" : "btn-primary"}`} href={next.lien} target="_blank" rel="noreferrer" onClick={() => setTaken(true)}>
            <IconDownload /> {taken ? u.again : u.download(megabytes(next.taille))}
          </a>
          <button
            type="button"
            className="btn btn-ghost small"
            onClick={() => {
              keep(LATER, `${next.version}|${Date.now()}`);
              setHidden(true);
            }}
          >
            {taken ? t.common.close : u.later}
          </button>
        </div>
      </aside>
    );
  }
  if (!d.nouveautes.length || kept(SEEN) === d.version) return null;
  return (
    <aside className="team-note" aria-label={u.updated(d.version)}>
      <p className="update-title">{u.updated(d.version)}</p>
      <Points items={d.nouveautes} />
      <div className="team-note-actions">
        <button
          type="button"
          className="btn small"
          onClick={() => {
            keep(SEEN, d.version);
            setHidden(true);
          }}
        >
          <IconCheck /> {u.understood}
        </button>
      </div>
    </aside>
  );
}

/** Paramètres, « La fenêtre Ragoria » : la version, chercher la suivante, être prévenu ou non. */
export function UpdateSettings() {
  const qc = useQueryClient();
  const q = useUpdates(true);
  const [said, setSaid] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const look = useMutation({
    mutationFn: () => post<Updates>("/mises-a-jour/verifier"),
    onMutate: () => setSaid(null),
    onSuccess: (x) => {
      qc.setQueryData(KEY, x);
      if (!x.suivante) setSaid({ tone: "ok", text: u.latest });
    },
    onError: (e: Error) => setSaid({ tone: "error", text: e instanceof ApiError ? e.message : t.errors.generic }),
  });
  const choose = useMutation({ mutationFn: (prevenir: boolean) => put<Updates>("/mises-a-jour", { prevenir }), onSuccess: (x) => qc.setQueryData(KEY, x) });
  const d = q.data;
  // « Rechercher des mises à jour », dans le menu près de l'horloge : la recherche part toute seule.
  const [params] = useSearchParams();
  const asked = params.get("mise-a-jour");
  const answered = useRef("");
  const { mutate } = look;
  useEffect(() => {
    if (!asked || !d?.suivie || answered.current === asked) return;
    answered.current = asked;
    mutate();
  }, [asked, d?.suivie, mutate]);
  if (!d) return null;
  if (!d.suivie) return d.store ? <p className="small muted update-line">{u.store(d.version)}</p> : null;
  return (
    <div className="update-settings">
      <p className="update-line">
        <strong>{u.version(d.version)}</strong>
        {d.suivante ? (
          <a className="btn small btn-primary" href={d.suivante.lien} target="_blank" rel="noreferrer">
            <IconDownload /> {u.get(d.suivante.version)}
          </a>
        ) : (
          <button type="button" className="btn small" disabled={look.isPending} onClick={() => look.mutate()}>
            {look.isPending ? u.looking : u.look}
          </button>
        )}
      </p>
      {said && (
        <p className={`small ${said.tone === "error" ? "text-danger" : "muted"}`} role="status">
          {said.text}
        </p>
      )}
      <ul className="pc-options" aria-label={u.warnTitle}>
        <li>
          <label>
            <span className="pc-option-text">
              <strong>{u.warnTitle}</strong>
              <span className="small muted">{u.warnHint}</span>
            </span>
            <input type="checkbox" role="switch" checked={d.prevenir} disabled={choose.isPending} onChange={(e) => choose.mutate(e.target.checked)} />
          </label>
        </li>
      </ul>
    </div>
  );
}
