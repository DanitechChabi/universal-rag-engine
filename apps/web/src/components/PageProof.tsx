// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La vraie page du document, la phrase surlignée (ADR-0133). Sous une source, une fenêtre sur la page, à l'endroit de la
// preuve ; au toucher, la page en grand, puis les pages voisines. Le serveur n'envoie que l'image de la page demandée :
// rien à télécharger, et le même écran dans tous les navigateurs, sous Windows et sur Android. Une page scannée s'affiche
// d'abord, puis Ragoria la relit pour y trouver la phrase.
import { keepPreviousData, useQueries, useQuery } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type MouseEvent } from "react";
import { API, api } from "../api";
import { openHref, type Citation } from "../chat";
import { t } from "../i18n";
import { fitZoom, pagesToTry, placesOnPage, textSpan, type PageView, type PageWord, type Place } from "../pageProof";
import { IconFile, IconHere, IconLeft, IconOpen, IconRight, IconZoomIn, IconZoomOut } from "./icons";
import { Panel, usePanelClose } from "./Panel";

const p = t.pageProof;
const NOWHERE: Place[] = [];
const NOTHING: string[][] = [];

const once = { staleTime: 300_000, gcTime: 300_000, retry: false }; // rouvrir la même preuve ne redemande rien
const pageQuery = (documentId: string, number: number) => ({
  ...once,
  queryKey: ["page", documentId, number],
  queryFn: ({ signal }: { signal: AbortSignal }) => api<PageView>(`/documents/${documentId}/pages/${number}`, { signal }),
});
const wordsQuery = (documentId: string, number: number) => ({
  ...once,
  queryKey: ["page-words", documentId, number],
  queryFn: ({ signal }: { signal: AbortSignal }) => api<{ words: PageWord[] }>(`/documents/${documentId}/pages/${number}/words`, { signal }),
});
/** Une page scannée : le fichier n'y met aucun mot. */
const scanned = (view?: PageView) => !!view && view.words.length === 0;

/** « Économiser les données » est activé sur le téléphone : la page attend d'être demandée. */
const sparing = () => !!(navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData;

/** La page et ses traits de surligneur. */
function Sheet({ view, places, style, label }: { view: PageView; places: Place[]; style?: CSSProperties; label: string }) {
  return (
    <span className="pp-sheet" style={{ aspectRatio: `${view.width} / ${view.height}`, ...style }}>
      <img src={view.image} alt={label} width={view.width} height={view.height} draggable={false} />
      {places.map((m, i) => (
        <i key={i} style={{ left: `${m.left}%`, top: `${m.top}%`, width: `${m.width}%`, height: `${m.height}%`, "--i": i } as CSSProperties} />
      ))}
    </span>
  );
}

/** Sous une source : la page, ouverte à l'endroit de la preuve. */
export function PageProof({ citation, passages }: { citation: Citation; passages: string[][] }) {
  const [asked, setAsked] = useState(() => !sparing());
  const [tried, setTried] = useState(1); // un passage à cheval sur deux pages : sa phrase est peut-être sur l'autre
  const [open, setOpen] = useState(false);
  const title = citation.title ?? "";
  const excerpt = citation.excerpt ?? "";
  const pages = useMemo(() => pagesToTry(citation.pages, excerpt), [citation.pages, excerpt]);
  const first = pages[0] ?? 1;
  const trying = pages.slice(0, tried);
  const seen = useQueries({ queries: trying.map((n) => ({ ...pageQuery(citation.document_id, n), enabled: asked })) });
  const read = useQueries({
    queries: trying.map((n, i) => ({ ...wordsQuery(citation.document_id, n), enabled: passages.length > 0 && scanned(seen[i]!.data) })),
  });
  const views = seen.map((q, i) => (q.data && scanned(q.data) ? { ...q.data, words: read[i]!.data?.words ?? [] } : q.data));
  const found = views.map((v) => (v ? placesOnPage(v.words, passages, excerpt) : NOWHERE));
  const at = Math.max(0, found.findIndex((places) => places.length > 0));
  const view = views[at];
  const places = found[at] ?? NOWHERE;
  const reading = read.some((q) => q.isLoading);
  const missing = passages.length > 0 && places.length === 0;
  const last = views[views.length - 1];
  const next = missing && !!last?.words.length && tried < pages.length; // sans mots, rien à comparer : inutile d'aller plus loin
  useEffect(() => {
    if (next) setTried(tried + 1);
  }, [next, tried]);
  // La phrase n'est pas sur la première page : on attend l'autre, pour ne pas montrer l'une puis l'autre.
  const turning = missing && !!views[0]?.words.length && !scanned(seen[0]!.data) && (next || !!seen[seen.length - 1]?.isLoading);

  if (!asked)
    return (
      <button type="button" className="btn btn-ghost small" onClick={() => setAsked(true)}>
        <IconFile /> {p.show(first)}
      </button>
    );
  if (!view || turning) {
    if (!pages.length || seen[0]?.isError) return null; // l'extrait et « Ouvrir le document » restent
    return (
      <div className="page-proof" role="status">
        <p className="pp-here">{p.loading(trying[trying.length - 1] ?? first)}</p>
        <span className="pp-window pp-wait" aria-hidden="true" />
      </div>
    );
  }
  const span = textSpan(view.words);
  const zoom = fitZoom(view, span, 340);
  // Le texte tient en largeur ? On part de sa marge. Sinon, on part de la phrase surlignée.
  const from = zoom * (span[1] - span[0]) <= 101 || !places.length ? span[0] : Math.min(...places.map((m) => m.left));
  const left = Math.max(0, Math.min(from - 3, 100 - 100 / zoom));
  const top = places[0]?.top ?? 0;
  return (
    <figure className="page-proof">
      <figcaption className="pp-here">
        {places.length > 0 && <IconHere />}
        {places.length > 0 ? p.here(view.page) : p.page(view.page)}
        {passages.length > 0 && places.length === 0 && scanned(seen[at]!.data) && <small role="status">{reading ? p.searching : p.scanned}</small>}
      </figcaption>
      <button type="button" className="pp-window" onClick={() => setOpen(true)} aria-label={p.enlarge(view.page, title)}>
        <Sheet
          view={view}
          places={places}
          label=""
          style={{
            width: `${zoom * 100}%`,
            transform: `translate(${-left}%, clamp(var(--pp-h) - 100%, var(--pp-h) * .36 - ${top}%, 0px))`,
          }}
        />
        <span className="pp-zoom" aria-hidden="true">
          <IconZoomIn />
        </span>
      </button>
      {open && <PageReader documentId={citation.document_id} title={title} start={view.page} passages={passages} excerpt={excerpt} onClose={() => setOpen(false)} />}
    </figure>
  );
}

/** La page en grand, et le reste du document page à page. */
export function PageReader({
  documentId,
  title,
  start = 1,
  passages: proof = NOTHING,
  excerpt = "",
  onClose,
}: {
  documentId: string;
  title: string;
  start?: number;
  passages?: string[][];
  excerpt?: string;
  onClose: () => void;
}) {
  const { closing, requestClose } = usePanelClose(onClose);
  const [number, setNumber] = useState(start);
  const narrow = useMemo(() => window.matchMedia?.("(max-width: 640px)").matches ?? false, []);
  // 0 : la page entière. Sur un téléphone elle est trop petite pour être lue : elle s'ouvre à la largeur du texte.
  const [level, setLevel] = useState(narrow ? 1 : 0);
  // La preuve est sur la page d'arrivée ; les voisines se lisent, sans surlignage ni relecture d'un scan.
  const passages = number === start ? proof : NOTHING;
  const query = useQuery({ ...pageQuery(documentId, number), placeholderData: keepPreviousData });
  const read = useQuery({ ...wordsQuery(documentId, number), enabled: passages.length > 0 && !query.isPlaceholderData && scanned(query.data) });
  const view = useMemo(() => (query.data && scanned(query.data) ? { ...query.data, words: read.data?.words ?? [] } : query.data), [query.data, read.data]);
  const places = useMemo(
    () => (view && view.page === number ? placesOnPage(view.words, passages, excerpt) : NOWHERE),
    [view, number, passages, excerpt],
  );
  // Ce qu'il faut avoir sous les yeux : la phrase surlignée, sinon le texte de la page sans ses marges.
  const [from, to] = useMemo(
    () =>
      places.length
        ? [Math.min(...places.map((m) => m.left)), Math.max(...places.map((m) => m.left + m.width))]
        : textSpan(view?.words ?? []),
    [places, view],
  );
  const readable = narrow && view ? Math.max(1.25, fitZoom(view, [from, to], window.innerWidth)) : 1.9;
  const zooms = narrow ? [1, readable, readable * 1.7] : [1, readable];
  const zoom = zooms[level]!;
  const box = useRef<HTMLDivElement>(null);
  const aim = useRef<{ x: number; y: number } | null>(null); // le point touché reste sous le doigt
  const moved = useRef(0); // page que la personne a déjà fait défiler : on ne la déplace plus sous ses yeux

  useLayoutEffect(() => {
    const area = box.current;
    const sheet = area?.querySelector<HTMLElement>(".pp-sheet");
    if (!area || !sheet || !view || view.page !== number) return;
    const point = aim.current;
    aim.current = null;
    if (!point && moved.current === number) return;
    const x = sheet.offsetLeft + (point?.x ?? from / 100) * sheet.offsetWidth;
    const y = sheet.offsetTop + (point?.y ?? (places[0]?.top ?? 0) / 100) * sheet.offsetHeight;
    area.scrollTo({ left: x - (point ? area.clientWidth / 2 : 12), top: y - area.clientHeight * (point ? 0.5 : 0.3) });
  }, [view, number, places, from, zoom]);

  const total = view?.pages ?? 0;
  const go = (n: number) => n >= 1 && (!total || n <= total) && setNumber(n);
  const keys = useRef(go);
  useEffect(() => {
    keys.current = (n) => go(n);
  });
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (zoom > 1 || (e.key !== "ArrowLeft" && e.key !== "ArrowRight")) return; // page agrandie : les flèches la déplacent
      e.preventDefault();
      keys.current(number + (e.key === "ArrowLeft" ? -1 : 1));
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [number, zoom]);

  function zoomAt(e: MouseEvent<HTMLElement>) {
    const r = e.currentTarget.getBoundingClientRect();
    aim.current = { x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height };
    setLevel(level + 1 < zooms.length ? level + 1 : narrow ? 1 : 0);
  }

  return (
    <Panel
      title={title}
      label={p.reading(title)}
      className="page-reader"
      closing={closing}
      onRequestClose={() => requestClose()}
      foot={
        <div className="agent-editor-actions">
          <div className="pr-pages">
            <button type="button" className="icon-btn" onClick={() => go(number - 1)} disabled={number <= 1} aria-label={p.previous} title={p.previous}>
              <IconLeft />
            </button>
            <span aria-live="polite">{p.of(number, total)}</span>
            <button type="button" className="icon-btn" onClick={() => go(number + 1)} disabled={!total || number >= total} aria-label={p.next} title={p.next}>
              <IconRight />
            </button>
          </div>
          <span className="spacer" />
          <button
            type="button"
            className="btn btn-ghost small"
            onClick={() => {
              moved.current = 0;
              setLevel(level ? 0 : 1);
            }}
          >
            {level ? <IconZoomOut /> : <IconZoomIn />} {level ? p.fit : p.zoom}
          </button>
          <a className="btn btn-ghost small" href={openHref(API, documentId, `page ${number}`)} target="_blank" rel="noopener noreferrer">
            <IconOpen /> {t.assistant.open}
          </a>
        </div>
      }
    >
      <div
        className={`pr-area ${query.isPlaceholderData ? "is-turning" : ""}`}
        ref={box}
        tabIndex={0}
        onWheel={() => (moved.current = number)}
        onTouchMove={() => (moved.current = number)}
      >
        {query.isError ? (
          <p className="pr-failed">{p.failed}</p>
        ) : view ? (
          <div className={`pr-sheet ${level + 1 < zooms.length ? "" : "is-most"}`} style={zoom > 1 ? { width: `${zoom * 100}%` } : undefined} onClick={zoomAt}>
            <Sheet view={view} places={places} label={p.alt(view.page, title)} />
          </div>
        ) : (
          <p className="pr-failed" role="status">
            {p.loading(number)}
          </p>
        )}
      </div>
    </Panel>
  );
}
