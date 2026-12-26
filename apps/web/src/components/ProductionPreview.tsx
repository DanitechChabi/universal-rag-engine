// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Aperçu d'une production dans l'application (ADR-0087) : le classeur, les diapositives, la page web, le code
// ou le texte rédigé, vus sans téléchargement, avec les droits d'accès du moment. Le serveur envoie des
// données (jamais de HTML), sauf la page web, affichée dans un cadre isolé (origine opaque, sans réseau).
// Touche propre à Ragoria : toucher une cellule, une diapositive ou un renvoi montre l'extrait du document
// d'où vient l'information, comme le commentaire de la cellule dans le fichier Excel.
import { useEffect, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { API, ApiError, api } from "../api";
import type { CodeDefect, Example, Origin } from "../chat";
import { encodeChanges, recolor, type Changes } from "../colors";
import { t } from "../i18n";
import { copyText } from "../markdown";
import { CodeText } from "./CodeText";
import { Panel, usePanelClose } from "./Panel";
import { ShareLink } from "./ShareLink";
import { SiteForm } from "./SiteForm";
import { SiteEditor, SiteLook, SiteReview, useSiteEdits, type SiteCheck, type SitePhoto, type SiteView } from "./SiteStudio";
import { IconCheck, IconCopy, IconDownload, IconEdit, IconShare } from "./icons";
import { MODE_ICONS, productionFiles, type Production } from "./modes";
import { Doubts, Examples, OriginLine, Palette, RunFrame, type Picked } from "./Workshop";

type Source = { rang: number; document: string; reference: string; extrait: string };
type Cell = { texte: string; nombre: boolean; sources: number[] };
type Sheet = { nom: string; entetes: string[]; lignes: Cell[][]; total: (string | null)[] | null };
type Slide = { titre: string; puces: { niveau: number; texte: string }[]; tableau: string[][] | null; sources: number[] };
type Block =
  | { type: "titre"; niveau: number; texte: string; sources: number[] }
  | { type: "paragraphe"; niveau: number; texte: string; sources: number[] }
  | { type: "liste"; elements: { texte: string; sources: number[] }[] }
  | { type: "tableau"; lignes: string[][] }
  | { type: "code"; texte: string };
export type Preview = {
  vue: "classeur" | "diapositives" | "page" | "code" | "document";
  titre: string;
  sources: Source[];
  tracabilite: [string, string][];
  feuilles?: Sheet[];
  remarques?: string[];
  couverture?: { titre: string; sous_titre: string };
  diapositives?: Slide[];
  fichiers?: { nom: string; langage: string; contenu: string }[];
  explications?: string[];
  avertissement?: string;
  executable?: boolean;
  // Site codé (ADR-0100) : la page est faite de fichiers, et chaque information connaît son origine.
  codee?: boolean;
  origine?: Origin | null;
  a_verifier?: string[];
  a_completer?: string[];
  // Photos et contrôle avant ouverture ; « site » : la description d'un site sur mesure (ADR-0111).
  photos?: SitePhoto[];
  controle?: SiteCheck;
  site?: SiteView;
  exemples?: Example[];
  defauts?: CodeDefect[];
  blocs?: Block[];
};

const p = t.assistant.preview;
const f = t.assistant.files;
const w = t.assistant.workshop;
const st = t.assistant.site;

const columnName = (i: number) => {
  let s = "";
  for (let n = i + 1; n > 0; n = Math.floor((n - 1) / 26)) s = String.fromCharCode(65 + ((n - 1) % 26)) + s;
  return s;
};

/** Gras et champs à compléter ([[…]]) ; tout le reste est du texte (React l'échappe). */
export function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|\[\[[^[\]]+\]\])/).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) return <strong key={i}>{part.slice(2, -2)}</strong>;
    if (part.startsWith("[[") && part.endsWith("]]")) {
      return (
        <mark key={i} className="pv-field" title={p.toComplete}>
          {part.slice(2, -2)}
        </mark>
      );
    }
    return part;
  });
}

/** Extraits des documents cités, sous ce qui a été touché. */
export function SourcePeek({ ranks, sources, onClose }: { ranks: number[]; sources: Source[]; onClose: () => void }) {
  const shown = sources.filter((s) => ranks.includes(s.rang));
  if (!shown.length) return null;
  return (
    <div className="pv-peek" role="region" aria-label={p.origin}>
      <div className="pv-peek-head">
        <strong>{p.origin}</strong>
        <button type="button" className="link-btn" onClick={onClose}>
          {p.hide}
        </button>
      </div>
      {shown.map((s) => (
        <figure key={s.rang}>
          <figcaption>
            <span className="pv-rank">{s.rang}</span> {s.reference}
          </figcaption>
          {s.extrait && <blockquote>« {s.extrait} »</blockquote>}
        </figure>
      ))}
    </div>
  );
}

function Refs({ ranks, onPick }: { ranks: number[]; onPick: (r: number[]) => void }) {
  if (!ranks.length) return null;
  return (
    <button type="button" className="pv-refs" onClick={() => onPick(ranks)} aria-label={p.showOrigin(ranks.join(", "))}>
      {ranks.map((r) => (
        <sup key={r}>{r}</sup>
      ))}
    </button>
  );
}

export function Workbook({ data, peek }: { data: Preview; peek: (r: number[]) => void }) {
  const sheets = data.feuilles ?? [];
  const [current, setCurrent] = useState(0);
  const [picked, setPicked] = useState<string | null>(null);
  const sheet = sheets[current];
  if (!sheet) return null;
  return (
    <div className="pv-workbook">
      <p className="pv-hint">{p.sheetHint}</p>
      <div className="pv-grid-wrap">
        <table className="pv-grid">
          <thead>
            <tr>
              <th className="pv-corner" aria-hidden />
              {sheet.entetes.map((_, i) => (
                <th key={i} className="pv-col" aria-hidden>
                  {columnName(i)}
                </th>
              ))}
            </tr>
            <tr>
              <th className="pv-row" aria-hidden>
                1
              </th>
              {sheet.entetes.map((h, i) => (
                <th key={i} scope="col" className="pv-head">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sheet.lignes.map((row, r) => (
              <tr key={r}>
                <th className="pv-row" scope="row">
                  {r + 2}
                </th>
                {row.map((cell, c) => {
                  const id = `${r}:${c}`;
                  const sourced = cell.sources.length > 0;
                  return (
                    <td key={c} className={`${cell.nombre ? "pv-num" : ""} ${sourced ? "pv-sourced" : ""} ${picked === id ? "is-picked" : ""}`}>
                      {sourced ? (
                        <button
                          type="button"
                          onClick={() => {
                            setPicked(id);
                            peek(cell.sources);
                          }}
                          title={p.showOrigin(cell.sources.join(", "))}
                        >
                          {cell.texte}
                        </button>
                      ) : (
                        cell.texte
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
            {sheet.total && (
              <tr className="pv-total">
                <th className="pv-row" scope="row">
                  {sheet.lignes.length + 2}
                </th>
                {sheet.total.map((v, i) => (
                  <td key={i} className={v ? "pv-num" : ""}>
                    {v ?? (i === sheet.total!.findIndex((x) => x === null) ? p.total : "")}
                  </td>
                ))}
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {sheets.length > 1 && (
        <div className="pv-tabs" role="tablist" aria-label={p.sheets}>
          {sheets.map((s, i) => (
            <button key={s.nom} type="button" role="tab" aria-selected={i === current} onClick={() => setCurrent(i)}>
              {s.nom}
            </button>
          ))}
        </div>
      )}
      {sheet.total && <p className="pv-hint">{p.totalNote}</p>}
      {data.remarques?.map((r, i) => (
        <p key={i} className="pv-note">
          {r}
        </p>
      ))}
    </div>
  );
}

export function Slides({ data, peek }: { data: Preview; peek: (r: number[]) => void }) {
  const sources = new Map(data.sources.map((s) => [s.rang, s]));
  return (
    <div className="pv-slides">
      {data.couverture && (
        <section className="pv-slide pv-cover" aria-label={p.slide(1)}>
          <div className="pv-cover-bar" aria-hidden />
          <h3>{data.couverture.titre}</h3>
          <p>{data.couverture.sous_titre}</p>
          <small>{p.coverNote}</small>
        </section>
      )}
      {(data.diapositives ?? []).map((s, i) => (
        <section key={i} className="pv-slide" aria-label={p.slide(i + 2)}>
          <h3>{s.titre}</h3>
          <div className="pv-rule" aria-hidden />
          {s.tableau && (
            <table className="pv-slide-table">
              <thead>
                <tr>
                  {s.tableau[0].map((h, k) => (
                    <th key={k}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {s.tableau.slice(1).map((row, r) => (
                  <tr key={r}>
                    {row.map((c, k) => (
                      <td key={k}>{c}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {s.puces.length > 0 && (
            <ul className={s.puces.length > 5 || s.tableau ? "is-dense" : ""}>
              {s.puces.map((b, k) => (
                <li key={k} className={b.niveau ? "is-sub" : ""}>
                  {inline(b.texte)}
                </li>
              ))}
            </ul>
          )}
          {s.sources.length > 0 && (
            <button type="button" className="pv-slide-foot" onClick={() => peek(s.sources)}>
              {p.slideSources}{" "}
              {s.sources
                .map((r) => sources.get(r))
                .filter(Boolean)
                .map((x) => `[${x!.rang}] ${x!.document}`)
                .join(" · ")}
            </button>
          )}
          <span className="pv-slide-num" aria-hidden>
            {i + 2}
          </span>
        </section>
      ))}
    </div>
  );
}

export function Page({ conversationId, messageId }: { conversationId: string; messageId: string }) {
  const [review, setReview] = useState(false);
  const src = `${API}/conversations/${conversationId}/messages/${messageId}/fichier?format=${review ? "html-relecture" : "html"}&apercu=1`;
  return (
    <div className="pv-page">
      <div className="pv-switch" role="radiogroup" aria-label={p.pageVersion}>
        <button type="button" role="radio" aria-checked={!review} onClick={() => setReview(false)}>
          {f.labels.html}
        </button>
        <button type="button" role="radio" aria-checked={review} onClick={() => setReview(true)}>
          {f.labels["html-relecture"]}
        </button>
      </div>
      <p className="pv-hint">{review ? f.hints["html-relecture"] : f.hints.html}</p>
      {/* sandbox vide : aucun script, aucun formulaire, origine opaque (doublé par la CSP du serveur). */}
      <iframe key={src} className="pv-frame" src={src} sandbox="" title={p.pageTitle} referrerPolicy="no-referrer" />
    </div>
  );
}

/** Code qu'un navigateur sait exécuter dans une réponse (HTML, SVG, CSS, JavaScript) : « Voir le résultat ». */
export const RUNNABLE_CODE = /```(?:html?|svg|css|javascript|js|mjs)\b/i;

type Ask = (question: string) => void;

export function Code({
  data,
  conversationId,
  messageId,
  changes = {},
  onChange,
  onAsk,
}: {
  data: Preview;
  conversationId?: string;
  messageId?: string;
  changes?: Changes;
  onChange?: (next: Changes) => void;
  onAsk?: Ask;
}) {
  const files = data.fichiers ?? [];
  const runnable = !!data.executable && !!conversationId && !!messageId;
  const [tab, setTab] = useState<"resultat" | "code">(runnable ? "resultat" : "code");
  return (
    <div className="pv-code">
      {runnable && <Tabs tab={tab} onPick={setTab} />}
      {runnable && tab === "resultat" && (
        <RunFrame conversationId={conversationId!} messageId={messageId!} files={files} changes={changes} onAsk={onAsk} />
      )}
      {tab === "code" && (
        <>
          <p className="pv-warning" role="note">
            {data.avertissement}
          </p>
          {data.explications?.map((e, i) => (
            <p key={i} className="pv-note">
              {inline(e)}
            </p>
          ))}
          <CodeFiles files={files} changes={changes} />
        </>
      )}
      <Palette files={files} changes={changes} onChange={runnable ? onChange : undefined} />
      {data.exemples && <Examples items={data.exemples} />}
    </div>
  );
}

/** Site codé à partir des documents (ADR-0100) : le résultat, l'origine de chaque information, le code. */
export function Site({
  data,
  conversationId,
  messageId,
  changes,
  onChange,
  peek,
  onAsk,
}: {
  data: Preview;
  conversationId: string;
  messageId: string;
  changes: Changes;
  onChange: (next: Changes) => void;
  peek: (r: number[]) => void;
  onAsk?: Ask;
}) {
  const [tab, setTab] = useState<Tab>("resultat");
  const [unsure, setUnsure] = useState<string | null>(null);
  const files = data.fichiers ?? [];
  const texts = data.site?.textes ?? [];
  const photos = data.photos ?? [];
  const editing = useSiteEdits(messageId, texts);
  const editable = !!onAsk && (texts.length > 0 || photos.length > 0);
  const sourced = !data.site || data.sources.length > 0;
  const subject = [data.site?.description.activity, data.site?.description.offers].filter(Boolean).join(" ") || data.titre;
  function pick(x: Picked | null) {
    peek(x?.sources ?? []);
    setUnsure(x?.unsure ? x.text : null);
  }
  return (
    <div className="pv-code">
      <div className="pv-head-row">
        <Tabs tab={tab} onPick={setTab} check={data.controle} />
        {sourced && data.origine && <OriginLine origin={data.origine} />}
      </div>
      {tab === "resultat" && (
        <RunFrame
          conversationId={conversationId}
          messageId={messageId}
          files={files}
          changes={changes}
          site
          sourced={sourced}
          retouch={
            editable
              ? {
                  active: editing.active,
                  texts,
                  trial: editing.trial,
                  hint: texts.length ? st.retouchHint : st.retouchPhotos,
                  onToggle: editing.setActive,
                  onTouch: editing.touch,
                }
              : undefined
          }
          onPick={pick}
          onAsk={onAsk}
        />
      )}
      {tab === "resultat" && onAsk && <SiteEditor editing={editing} photos={photos} subject={subject} onAsk={onAsk} />}
      {tab === "code" && <CodeFiles files={files} changes={changes} />}
      {tab === "controle" && data.controle && (
        <SiteReview
          check={data.controle}
          photos={photos.length}
          onAsk={onAsk}
          onRetouch={
            editable
              ? () => {
                  setTab("resultat");
                  editing.setActive(true);
                }
              : undefined
          }
        />
      )}
      {unsure && (
        <div className="pv-peek" role="region" aria-label={w.unsure}>
          <div className="pv-peek-head">
            <strong>{w.unsure}</strong>
            <button type="button" className="link-btn" onClick={() => setUnsure(null)}>
              {p.hide}
            </button>
          </div>
          <p>{w.unsureText(unsure)}</p>
        </div>
      )}
      {tab === "resultat" && !data.controle && <Doubts doubts={data.a_verifier ?? []} blanks={data.a_completer ?? []} onAsk={onAsk} />}
      {tab !== "controle" && (data.site ? onAsk && <SiteLook site={data.site} editing={editing} /> : <Palette files={files} changes={changes} onChange={onChange} />)}
      {data.exemples && <Examples items={data.exemples} />}
    </div>
  );
}

type Tab = "resultat" | "code" | "controle";

function Tabs<T extends Tab>({ tab, onPick, check }: { tab: T; onPick: (tab: T) => void; check?: SiteCheck }) {
  return (
    <div className="pv-switch" role="tablist" aria-label={p.codeView}>
      <button type="button" role="tab" aria-selected={tab === "resultat"} onClick={() => onPick("resultat" as T)}>
        {p.result}
      </button>
      {check && (
        <button type="button" role="tab" aria-selected={tab === "controle"} onClick={() => onPick("controle" as T)} title={st.checkTitle}>
          {st.check}
          {check.a_faire > 0 && <span className="pv-count" aria-label={st.checkCount(check.a_faire)}>{check.a_faire}</span>}
        </button>
      )}
      <button type="button" role="tab" aria-selected={tab === "code"} onClick={() => onPick("code" as T)}>
        {p.code}
      </button>
    </div>
  );
}

/** Fichiers du code, en couleurs, avec les teintes choisies dans la palette. */
function CodeFiles({ files, changes }: { files: NonNullable<Preview["fichiers"]>; changes: Changes }) {
  const [current, setCurrent] = useState(0);
  const [copied, setCopied] = useState(false);
  const file = files[current];
  const text = file ? recolor(file.contenu, changes).replace(/\n$/, "") : "";
  return (
    <>
      {files.length > 1 && (
        <div className="pv-tabs" role="tablist" aria-label={p.files}>
          {files.map((x, i) => (
            <button key={x.nom} type="button" role="tab" aria-selected={i === current} onClick={() => setCurrent(i)}>
              {x.nom}
            </button>
          ))}
        </div>
      )}
      {file && (
        <figure className="pv-code-file">
          <figcaption>
            <span>{file.nom}</span>
            <button
              type="button"
              className="btn btn-ghost small"
              onClick={() =>
                void copyText(text).then((ok) => {
                  setCopied(ok);
                  if (ok) window.setTimeout(() => setCopied(false), 1600);
                })
              }
            >
              {copied ? <IconCheck /> : <IconCopy />} {copied ? p.copied : p.copy}
            </button>
          </figcaption>
          <pre>
            <code>
              <CodeText text={text} name={file.nom} lang={file.langage} numbered />
            </code>
          </pre>
        </figure>
      )}
    </>
  );
}

export function Document({ data, peek }: { data: Preview; peek: (r: number[]) => void }) {
  return (
    <article className="pv-doc">
      {(data.blocs ?? []).map((b, i) => {
        switch (b.type) {
          case "titre":
            return b.niveau <= 1 ? <h3 key={i}>{inline(b.texte)}</h3> : <h4 key={i}>{inline(b.texte)}</h4>;
          case "paragraphe":
            return (
              <p key={i}>
                {inline(b.texte)} <Refs ranks={b.sources} onPick={peek} />
              </p>
            );
          case "liste":
            return (
              <ul key={i}>
                {b.elements.map((e, k) => (
                  <li key={k}>
                    {inline(e.texte)} <Refs ranks={e.sources} onPick={peek} />
                  </li>
                ))}
              </ul>
            );
          case "tableau":
            return (
              <table key={i}>
                <tbody>
                  {b.lignes.map((row, r) => (
                    <tr key={r}>{row.map((c, k) => (r === 0 ? <th key={k}>{c}</th> : <td key={k}>{c}</td>))}</tr>
                  ))}
                </tbody>
              </table>
            );
          case "code":
            return <pre key={i}>{b.texte}</pre>;
        }
      })}
    </article>
  );
}

export function ProductionPreview({
  conversationId,
  messageId,
  livrable,
  vue,
  onClose,
  onAsk,
}: {
  conversationId: string;
  messageId: string;
  livrable: Production;
  vue?: Preview["vue"];
  onClose: () => void;
  /** Demande une correction dans la conversation : l'aperçu se ferme, la réponse s'écrit. */
  onAsk?: Ask;
}) {
  const { closing, requestClose } = usePanelClose(onClose);
  const [peeked, setPeeked] = useState<number[] | null>(null);
  const [changes, setChanges] = useState<Changes>({});
  const [sharing, setSharing] = useState(false);
  const [describing, setDescribing] = useState(false);
  const query = useQuery({
    queryKey: ["apercu", conversationId, messageId, vue ?? ""],
    queryFn: () => api<Preview>(`/conversations/${conversationId}/messages/${messageId}/apercu${vue ? `?vue=${vue}` : ""}`),
    staleTime: 0,
    gcTime: 0,
    retry: false,
  });
  useEffect(() => {
    setPeeked(null);
    setChanges({});
  }, [messageId]);
  const data = query.data;
  const colors = encodeChanges(changes);
  const askAndClose = onAsk
    ? (question: string) => {
        onClose();
        onAsk(question);
      }
    : undefined;
  const error = query.error instanceof ApiError && query.error.status === 409 ? p.masked : query.error ? p.failed : null;
  return (
    <Panel
      label={p.label}
      className="preview-panel"
      icon={<span className="panel-kind">{MODE_ICONS[livrable]}</span>}
      title={data?.titre ?? t.assistant.modes[livrable].label}
      subtitle={data?.site && !data.sources.length ? st.notOnline : p.subtitle}
      closing={closing}
      onRequestClose={() => requestClose(true)}
      foot={
        <div className="agent-editor-actions">
          {(data?.vue === "page" || data?.executable) && (
            <button type="button" className="btn small btn-ghost" onClick={() => setSharing(true)} title={t.partage.hint}>
              <IconShare /> {t.partage.button}
            </button>
          )}
          {data?.site && askAndClose && (
            <button type="button" className="btn small btn-ghost" onClick={() => setDescribing(true)}>
              <IconEdit /> {st.openForm}
            </button>
          )}
          {productionFiles(livrable, !!data?.codee, !!data?.site).map(({ format, label }, i) => (
            <a
              key={format}
              className={`btn small ${i === 0 ? "btn-primary" : "btn-ghost"}`}
              href={`${API}/conversations/${conversationId}/messages/${messageId}/fichier?format=${format}${colors ? `&couleurs=${encodeURIComponent(colors)}` : ""}`}
              download
              title={f.hints[label]}
            >
              <IconDownload /> {f.labels[label]}
            </a>
          ))}
        </div>
      }
    >
      {query.isPending && (
        <p className="muted" role="status">
          {p.loading}
        </p>
      )}
      {error && (
        <div className="alert alert-warn small" role="alert">
          {error}
        </div>
      )}
      {data && (
        <div className="pv">
          {data.vue === "classeur" && <Workbook data={data} peek={setPeeked} />}
          {data.vue === "diapositives" && <Slides data={data} peek={setPeeked} />}
          {data.vue === "page" &&
            (data.codee ? (
              <Site
                data={data}
                conversationId={conversationId}
                messageId={messageId}
                changes={changes}
                onChange={setChanges}
                peek={setPeeked}
                onAsk={askAndClose}
              />
            ) : (
              <Page conversationId={conversationId} messageId={messageId} />
            ))}
          {data.vue === "code" && (
            <Code
              data={data}
              conversationId={conversationId}
              messageId={messageId}
              changes={changes}
              onChange={setChanges}
              onAsk={askAndClose}
            />
          )}
          {data.vue === "document" && <Document data={data} peek={setPeeked} />}
          {peeked && <SourcePeek ranks={peeked} sources={data.sources} onClose={() => setPeeked(null)} />}
          {!(data.site && !data.sources.length) && <details className="pv-trace">
            <summary>{p.trace}</summary>
            <dl>
              {data.tracabilite.map(([k, v]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
          </details>}
        </div>
      )}
      {describing && data?.site && askAndClose && (
        <SiteForm initial={data.site.description} onSend={askAndClose} onClose={() => setDescribing(false)} />
      )}
      {sharing && <ShareLink conversationId={conversationId} messageId={messageId} colors={colors} onClose={() => setSharing(false)} />}
    </Panel>
  );
}
