// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// « Vos documents » (ADR-0106) : dès l'ouverture du compte, la personne voit sur quoi elle peut interroger Ragoria.
// Un document s'ouvre sur des questions prêtes, avec la page où se trouve la réponse ; à la première visite, il est déjà
// ouvert (ADR-0129). Rien n'est listé qui ne soit réellement lisible par elle : le serveur applique les mêmes droits que la
// recherche.
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useDeferredValue, useId, useState } from "react";
import { Link } from "react-router";
import { API, api, ApiError, del, post } from "../api";
import { DOC_ADMIN, useAuth } from "../auth";
import { openHref } from "../chat";
import { t } from "../i18n";
import type { DocQuestion, SuggestedDoc } from "../suggestions";
import { drawable } from "../pageProof";
import { french } from "../typography";
import { IconChevron, IconGlobe, IconOpen, IconPaper, IconRight, IconSearch, IconUpload } from "./icons";
import { PageReader } from "./PageProof";

const r = t.readable;
const SHORT = 6; // assez pour situer, sans repousser le reste de l'accueil
const SEARCH_FROM = 10;

export type ReadableDoc = {
  id: string;
  title: string;
  extension: string | null;
  pages: number | null;
  date: string | null;
  questions: DocQuestion[];
  year?: string;
  theme?: string | null;
  publisher?: string;
  licence?: string;
  source?: string;
};
export type ReadableSpace = { id: string; name: string; kind: string; library: boolean; total: number; documents: ReadableDoc[] };
export type Readable = {
  total: number;
  reading: number;
  preparing: { state: string; ready: number; documents: number } | null;
  spaces: ReadableSpace[];
};
type LibraryState = { available: boolean; documents: number; size_bytes: number; state: string; ready: number };

/** Une seule bibliothèque se range par thème ; plusieurs espaces, par espace. */
export function groups(spaces: ReadableSpace[]): { name: string; documents: ReadableDoc[] }[] {
  if (spaces.length !== 1 || !spaces[0]!.library) return spaces.map((s) => ({ name: s.name, documents: s.documents }));
  const by = new Map<string, ReadableDoc[]>();
  for (const d of spaces[0]!.documents) by.set(d.theme ?? r.other, [...(by.get(d.theme ?? r.other) ?? []), d]);
  return [...by].map(([name, documents]) => ({ name, documents }));
}

/** Sans choix, quelques documents de chaque groupe à tour de rôle : on voit d'emblée la variété. */
export function mixed(all: { documents: ReadableDoc[] }[], n: number): ReadableDoc[] {
  const out: ReadableDoc[] = [];
  const longest = Math.max(0, ...all.map((g) => g.documents.length));
  for (let i = 0; i < longest && out.length < n; i++) for (const g of all) if (g.documents[i] && out.length < n) out.push(g.documents[i]!);
  return out;
}

const day = (iso: string) =>
  new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" }).replace(/^1(?=\s)/, "1er");

/** « 61 pages · République du Bénin · 1998 », ou la date du fichier pour ses propres documents. */
export function facts(d: ReadableDoc): string {
  const publisher = d.publisher?.split(/ ?[,(]/)[0]; // le service exact est rappelé une fois le document ouvert
  return [d.pages ? r.pages(d.pages) : null, publisher, d.year ?? (d.date ? r.dated(day(d.date)) : null)].filter(Boolean).join(" · ");
}

/** Deux questions au moins : les siennes (ADR-0148), et s'il en manque, celles qui valent pour tout document. */
export function ready(own: DocQuestion[]): DocQuestion[] {
  const any = r.anyQuestions.map((text) => ({ text, place: null }));
  return own.length > 1 ? own : [...own, ...any].slice(0, 2);
}

export function Questions({ title, items, onAsk, className }: { title: string; items: DocQuestion[]; onAsk: (question: string) => void; className: string }) {
  return (
    <ul className={className} aria-label={r.questionsOn(title)}>
      {items.map((q) => (
        <li key={q.text}>
          <button type="button" onClick={() => onAsk(q.text)}>
            <span>{french(q.text)}</span>
            {q.place && <em>{r.answerAt(q.place)}</em>}
            <IconRight />
          </button>
        </li>
      ))}
    </ul>
  );
}

export type Handlers = {
  /** Poser cette question sur ce seul document. */
  onAsk: (question: string, doc: SuggestedDoc, task?: string) => void;
  /** Joindre le document à la question que la personne va écrire. */
  onJoin: (doc: SuggestedDoc) => void;
};

function Row({ doc, open, onToggle, onAsk, onJoin }: { doc: ReadableDoc; open: boolean; onToggle: () => void } & Handlers) {
  const id = useId();
  const [reading, setReading] = useState(false);
  const it = { id: doc.id, name: doc.title };
  return (
    <li className={open ? "is-open" : ""}>
      <button type="button" className="rd-row" aria-expanded={open} aria-controls={id} onClick={onToggle}>
        <span className="doc-ext">{doc.extension?.replace(".", "") || r.file}</span>
        <span className="rd-text">
          <strong>{doc.title}</strong>
          <span>{facts(doc)}</span>
        </span>
        <IconChevron />
      </button>
      {open && (
        <div id={id} className="rd-open">
          <Questions className="rd-questions" title={doc.title} items={ready(doc.questions)} onAsk={(q) => onAsk(q, it)} />
          <div className="rd-actions">
            <button type="button" className="btn btn-primary" onClick={() => onJoin(it)}>
              {r.ownQuestion}
            </button>
            <button type="button" className="btn" onClick={() => onAsk(r.summaryQuestion, it, "synthese")}>
              {r.summary}
            </button>
            {drawable(doc.extension) ? (
              <button type="button" className="btn" onClick={() => setReading(true)}>
                <IconPaper /> {r.read}
              </button>
            ) : (
              <a className="btn" href={openHref(API, doc.id, null)} target="_blank" rel="noreferrer">
                <IconOpen /> {r.read}
              </a>
            )}
          </div>
          {reading && <PageReader documentId={doc.id} title={doc.title} onClose={() => setReading(false)} />}
          {doc.source && (
            <p className="rd-origin">
              {doc.publisher}. {doc.licence}.{" "}
              <a href={doc.source} target="_blank" rel="noreferrer">
                {r.source}
              </a>
            </p>
          )}
        </div>
      )}
    </li>
  );
}

/** Bibliothèque publique : l'essayer quand on n'a encore rien, la suivre pendant qu'elle arrive, la retirer d'un geste. */
function LibraryOffer({ library, refresh, quiet }: { library: LibraryState; refresh: () => void; quiet?: boolean }) {
  const [sure, setSure] = useState(false);
  const act = useMutation({
    mutationFn: async (remove: boolean) => {
      if (remove) await del("/library");
      else await post("/library", {});
    },
    onSettled: () => {
      setSure(false);
      refresh();
    },
  });
  const failed = act.isError && (
    <p className="alert alert-error small" role="alert">
      {act.error instanceof ApiError ? act.error.message : t.assistant.actionFailed}
    </p>
  );
  const size = Math.round(library.size_bytes / 1e6);
  if (library.state === "absente")
    return (
      <div className="rd-offer">
        <button type="button" className="btn" disabled={act.isPending} onClick={() => act.mutate(false)}>
          <IconGlobe /> {r.tryLibrary}
        </button>
        <p>{r.tryLibraryHint(library.documents, size)}</p>
        {failed}
      </div>
    );
  if (library.state === "echec" || library.state === "reseau")
    return (
      <div className="rd-offer">
        <p>{library.state === "echec" ? r.libraryFailed : r.libraryOffline}</p>
        <button type="button" className="btn" disabled={act.isPending} onClick={() => act.mutate(false)}>
          {r.retry}
        </button>
        {failed}
      </div>
    );
  if (library.state !== "prete" || !quiet) return null;
  return (
    <div className="rd-offer">
      {sure ? (
        <>
          <p>{r.removeSure}</p>
          <button type="button" className="btn danger" disabled={act.isPending} onClick={() => act.mutate(true)}>
            {r.removeYes}
          </button>
          <button type="button" className="btn" onClick={() => setSure(false)}>
            {r.removeNo}
          </button>
        </>
      ) : (
        <button type="button" className="link-btn" onClick={() => setSure(true)}>
          {r.remove}
        </button>
      )}
      {failed}
    </div>
  );
}

export function ReadableDocuments({ place, onAsk, onJoin }: { place: "accueil" | "mes-documents" } & Handlers) {
  const { me, can } = useAuth();
  const qc = useQueryClient();
  const title = useId();
  const [typed, setTyped] = useState("");
  const q = useDeferredValue(typed.trim());
  const [group, setGroup] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const [open, setOpen] = useState<string | null | undefined>(undefined); // undefined : la personne n'a encore rien touché
  const manages = can(...DOC_ADMIN) && !me?.demo;
  const waiting = (d?: Readable) => !!d && (d.reading > 0 || !!d.preparing);

  const docs = useQuery({
    queryKey: ["readable", q],
    queryFn: () => api<Readable>(`/me/readable${q ? `?q=${encodeURIComponent(q)}` : ""}`),
    placeholderData: keepPreviousData,
    staleTime: 15_000,
    refetchInterval: (x) => (waiting(x.state.data) ? 5_000 : false),
  });
  const data = docs.data;
  const library = useQuery({
    queryKey: ["library"],
    queryFn: () => api<LibraryState>("/library"),
    enabled: manages && !!data && (place === "mes-documents" || data.total === 0 || !!data.preparing),
    refetchInterval: (x) => (["telechargement", "reseau", "lecture"].includes(x.state.data?.state ?? "") ? 5_000 : false),
  });
  // Première visite : aucune conversation. Même clé que la colonne des conversations, donc aucune demande de plus.
  const past = useQuery({ queryKey: ["conversations", ""], queryFn: () => api<{ items: unknown[] }>("/conversations"), enabled: place === "accueil" });
  const first = place === "accueil" && past.data?.items.length === 0;
  if (!me || !data) return null; // rien à annoncer avant de savoir ; un échec ne barre pas l'accueil

  const refresh = () => {
    for (const key of ["readable", "library", "sources", "dashboard", "documents"]) void qc.invalidateQueries({ queryKey: [key] });
  };
  const offer = manages && library.data?.available ? library.data : null;
  const preparing = data.preparing && r.preparing(data.preparing.ready, data.preparing.documents, data.preparing.state);
  const progress = data.preparing && (
    <div className="rd-progress" role="progressbar" aria-label={r.preparingLabel} aria-valuemin={0} aria-valuemax={data.preparing.documents} aria-valuenow={data.preparing.ready}>
      <span style={{ transform: `scaleX(${Math.max(0.03, data.preparing.ready / data.preparing.documents)})` }} />
    </div>
  );

  if (data.total === 0) {
    if (place === "mes-documents" && !offer && !data.preparing) return null; // l'écran parle déjà du dépôt
    return (
      <section className="readable is-empty" aria-labelledby={title}>
        <h2 id={title}>{preparing || data.reading > 0 ? r.soon : r.none}</h2>
        <p aria-live="polite">{preparing || (data.reading > 0 ? r.reading(data.reading) : manages ? r.noneAdmin : r.noneUser)}</p>
        {progress}
        <div className="rd-start">
          {place === "accueil" && !data.preparing && data.reading === 0 && (
            <Link className="btn btn-primary" to="/mes-documents">
              <IconUpload /> {r.add}
            </Link>
          )}
          {offer && <LibraryOffer library={offer} refresh={refresh} />}
        </div>
      </section>
    );
  }

  const found = groups(data.spaces);
  const chosen = found.find((g) => g.name === group) ?? null;
  const pool = chosen ? chosen.documents : all || q ? found.flatMap((g) => g.documents) : mixed(found, SHORT);
  const shown = all || q ? pool : pool.slice(0, SHORT);
  const reachable = chosen ? chosen.documents.length : found.reduce((n, g) => n + g.documents.length, 0);
  const more = !q && !all && reachable > shown.length;
  const beyond = !q && all && !chosen && data.total > reachable;
  // Une liste fermée ne dit pas quoi faire : le premier document qui a ses questions s'ouvre de lui-même.
  const opened = open === undefined ? (first ? (shown.find((d) => d.questions.length > 0) ?? shown[0])?.id : null) : open;
  return (
    <section className="readable" aria-labelledby={title}>
      <header className="rd-head">
        <h2 id={title}>{place === "accueil" ? r.title : r.titleAll}</h2>
        <p aria-live="polite">
          {r.count(data.total)}
          {first && opened && ` ${r.firstStep}`}
          {!preparing && data.reading > 0 && ` ${r.reading(data.reading)}`}
        </p>
      </header>
      {preparing && <p className="small">{preparing}</p>}
      {progress}
      {found.length > 1 && !q && (
        <div className="rd-groups" role="group" aria-label={r.filter}>
          <button type="button" aria-pressed={!chosen} onClick={() => setGroup(null)}>
            {r.allGroups}
          </button>
          {found.map((g) => (
            <button key={g.name} type="button" aria-pressed={chosen?.name === g.name} onClick={() => setGroup(g.name)}>
              {g.name}
            </button>
          ))}
        </div>
      )}
      {(all || q) && data.total >= SEARCH_FROM && (
        <label className="rd-search">
          <IconSearch />
          <input type="search" value={typed} placeholder={r.search} aria-label={r.search} maxLength={100} onChange={(e) => setTyped(e.target.value)} />
        </label>
      )}
      {shown.length > 0 ? (
        <ul className="rd-list">
          {shown.map((d) => (
            <Row key={d.id} doc={d} open={opened === d.id} onToggle={() => setOpen(opened === d.id ? null : d.id)} onAsk={onAsk} onJoin={onJoin} />
          ))}
        </ul>
      ) : (
        <p className="rd-nothing">{r.nothing(q)}</p>
      )}
      {beyond && <p className="small muted">{r.beyond(data.total - reachable)}</p>}
      {more && (
        <button type="button" className="rd-more" onClick={() => setAll(true)}>
          {r.seeAll(reachable)}
        </button>
      )}
      {all && !q && (
        <button type="button" className="rd-more" onClick={() => setAll(false)}>
          {r.seeLess}
        </button>
      )}
      {place === "mes-documents" && offer && <LibraryOffer library={offer} refresh={refresh} quiet />}
    </section>
  );
}
