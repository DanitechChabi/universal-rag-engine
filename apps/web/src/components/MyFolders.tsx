// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// « Où sont vos papiers ? » (ADR-0095) : Ragoria regarde lui-même dans les dossiers habituels de l'ordinateur et
// propose, plutôt que de demander un chemin. Rien n'est lu tant que la personne n'a pas choisi.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, ApiError, post } from "../api";
import { ORG_ADMIN, useAuth } from "../auth";
import { desktop, isDesktop, type PcFolder } from "../desktop";
import { t } from "../i18n";
import { ConnectorLogo } from "./Connectors";
import { IconCheck, IconDesktop, IconDocuments, IconDownload, IconFolder, IconX } from "./icons";

const f = t.folders;
const HIDDEN_KEY = "ragoria.dossiers-plus-tard";

export const foldersQuery = {
  queryKey: ["pc-folders"],
  queryFn: () => api<{ items: PcFolder[] }>("/desktop/folders"),
  staleTime: 60_000,
  retry: false,
};

function readHidden(): boolean {
  try {
    return localStorage.getItem(HIDDEN_KEY) === "1";
  } catch {
    return false;
  }
}

const nf = new Intl.NumberFormat("fr-FR");

/** Épaisseur de la pile dessinée : de 1 à 6 feuilles, une de plus à chaque fois que le nombre est multiplié par 4. */
export const sheets = (count: number) => Math.max(1, Math.min(6, 1 + Math.floor(Math.log(Math.max(1, count)) / Math.log(4))));

/** « 214 papiers, surtout des PDF, le dernier hier » : ce qui aide à reconnaître un dossier. */
export function describe(d: Pick<PcFolder, "count" | "complete" | "kinds" | "newest">, now = Date.now()): string {
  const [top, share] = Object.entries(d.kinds).sort((a, b) => b[1]! - a[1]!)[0] ?? [];
  const bits = [d.complete ? f.count(nf.format(d.count), d.count) : f.countMore(nf.format(d.count))];
  if (top && d.count > 1) bits.push(share === d.count ? f.only[top]! : share! * 2 > d.count ? f.mostly[top]! : f.mixed);
  if (d.newest) bits.push(f.newest(Math.floor((now - d.newest * 1000) / 86_400_000)));
  return bits.join(" · ");
}

function FolderIcon({ kind }: { kind: PcFolder["kind"] }) {
  if (kind === "onedrive") return <ConnectorLogo kind="microsoft365" size="sm" />;
  if (kind === "googledrive") return <ConnectorLogo kind="google_drive" size="sm" />;
  if (kind === "nextcloud") return <ConnectorLogo kind="webdav" size="sm" />;
  return kind === "documents" ? <IconDocuments /> : kind === "telechargements" ? <IconDownload /> : kind === "bureau" ? <IconDesktop /> : <IconFolder />;
}

/** La pile de papiers du dossier : on voit d'un coup d'œil où il y en a le plus. */
function Pile({ count }: { count: number }) {
  return (
    <span className="pile" aria-hidden>
      {Array.from({ length: sheets(count) }, (_, i) => (
        <span key={i} style={{ transform: `translate(${[0, 1.5, -1, 1, -0.5, 0.5][i]}px, ${-3.5 * i}px) skewX(-34deg)` }} />
      ))}
    </span>
  );
}

/** Vrai tant qu'aucun dossier de cet ordinateur n'est lu et que la question n'a pas été remise à plus tard. */
export function useFirstFolders(): { show: boolean } {
  const { can } = useAuth();
  const wanted = isDesktop() && can(...ORG_ADMIN);
  const folders = useQuery({ ...foldersQuery, enabled: wanted });
  const sources = useQuery({ queryKey: ["sources"], queryFn: () => api<{ items: { library?: boolean }[] }>("/sources"), enabled: wanted });
  const items = folders.data?.items;
  return { show: wanted && !!items?.length && !items.some((x) => x.added) && sources.data?.items.every((s) => s.library) === true && !readHidden() };
}

export function MyFolders({ place }: { place: "accueil" | "connecteurs" }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const wanted = isDesktop() && can(...ORG_ADMIN);
  const folders = useQuery({ ...foldersQuery, enabled: wanted });
  const items = (folders.data?.items ?? []).filter((x) => !x.added);
  const [off, setOff] = useState<string[]>([]);
  const [hidden, setHidden] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reading, setReading] = useState<number | null>(null);
  const first = place === "accueil";
  // Au premier lancement tout est coché ; ensuite, sur la page des connecteurs, rien ne l'est.
  const chosen = items.filter((x) => (first ? !off.includes(x.path) : off.includes(x.path)));

  const add = useMutation({
    mutationFn: (paths: string[]) => post<{ added: string[]; already: string[] }>("/desktop/folders", { paths }),
    onSuccess: (r) => {
      setError(null);
      setReading(r.added.length + r.already.length);
      setOff([]);
      for (const key of ["pc-folders", "sources", "dashboard", "indexing"]) void qc.invalidateQueries({ queryKey: [key] });
    },
    onError: (e: Error) => setError(e instanceof ApiError ? e.message : t.errors.generic),
  });

  if (!wanted || hidden) return null;
  if (reading !== null) {
    return (
      <section className="folders-card is-reading" role="status">
        <span className="folders-tick" aria-hidden>
          <IconCheck />
        </span>
        <div>
          <strong>{f.started(reading)}</strong>
          <p>{f.startedHint}</p>
        </div>
      </section>
    );
  }
  if (!items.length) return null;

  async function pick() {
    const path = await desktop.pickFolder().catch(() => null);
    if (path) add.mutate([path]);
  }
  function later() {
    try {
      localStorage.setItem(HIDDEN_KEY, "1");
    } catch {
      // non retenu : la question reviendra à la prochaine ouverture
    }
    setHidden(true);
  }

  return (
    <section className="folders-card" aria-labelledby="folders-title">
      <header className="folders-head">
        <div>
          <h2 id="folders-title">{first ? f.title : f.moreTitle}</h2>
          <p>{first ? f.intro : f.moreIntro}</p>
        </div>
        {first && (
          <button type="button" className="icon-btn" aria-label={f.later} title={f.later} onClick={later}>
            <IconX />
          </button>
        )}
      </header>
      <ul className="folders-list">
        {items.map((x) => {
          const on = chosen.includes(x);
          return (
            <li key={x.path}>
              <label className={`folder-row ${on ? "is-on" : ""}`} title={x.path}>
                <span className="folder-ico" aria-hidden>
                  <FolderIcon kind={x.kind} />
                </span>
                <span className="folder-text">
                  <strong>{f.kinds[x.kind] ?? x.name}</strong>
                  <span>{describe(x)}</span>
                  {x.cloud > 0 && <span className="folder-cloud">{f.cloud(nf.format(x.cloud), x.cloud)}</span>}
                </span>
                <Pile count={x.count} />
                <input
                  type="checkbox"
                  checked={on}
                  disabled={add.isPending}
                  onChange={() => setOff((all) => (all.includes(x.path) ? all.filter((p) => p !== x.path) : [...all, x.path]))}
                />
              </label>
            </li>
          );
        })}
      </ul>
      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}
      <footer className="folders-foot">
        <button className="btn btn-primary" type="button" disabled={!chosen.length || add.isPending} onClick={() => add.mutate(chosen.map((x) => x.path))}>
          {add.isPending ? f.adding : f.add(chosen.length)}
        </button>
        <button className="btn btn-ghost" type="button" disabled={add.isPending} onClick={() => void pick()}>
          {f.other}
        </button>
        <p>{f.promise}</p>
      </footer>
    </section>
  );
}
