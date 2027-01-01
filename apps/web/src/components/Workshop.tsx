// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Atelier de code (ADR-0100) : résultat exécuté, origine de chaque information, palette que l'on change en
// direct, exemples consultés. Le code s'exécute dans un cadre fermé (origine opaque, aucun réseau) ; il ne parle
// à l'aperçu que par des messages dont seuls quelques champs, du texte et des nombres, sont lus.
import { useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { API } from "../api";
import type { CodeDefect, Example, LivrableSummary, Origin } from "../chat";
import { colorsIn, encodeChanges, fromHex, palette, rgbKey, rgbText, toHex, type Changes, type Rgb } from "../colors";
import { isAndroidApp } from "../android";
import { isDesktop } from "../desktop";
import { t } from "../i18n";
import { copyText } from "../markdown";
import { IconAlert, IconAnchor, IconCheck, IconGlobe, IconPen, IconRefresh } from "./icons";
import type { Touched, Trial } from "./SiteStudio";

const w = t.assistant.workshop;
const p = t.assistant.preview;

export type CodeFile = { nom: string; langage: string; contenu: string };
export type Picked = { sources: number[]; unsure: boolean; text: string };

/** Message du code exécuté, ramené à ce que l'aperçu accepte ; ``null`` pour tout le reste. */
export function readMessage(data: unknown):
  | { kind: "ready" }
  | { kind: "error"; defect: CodeDefect }
  | { kind: "element"; picked: Picked }
  | { kind: "touched"; touched: Touched }
  | null {
  if (!data || typeof data !== "object") return null;
  const d = data as Record<string, unknown>;
  const said = (v: unknown, max: number) => (typeof v === "string" ? v.slice(0, max) : "");
  if (d.ragoria === "pret") return { kind: "ready" };
  if (d.ragoria === "erreur" && said(d.message, 300)) {
    const line = typeof d.ligne === "number" && d.ligne > 0 ? Math.floor(d.ligne) : undefined;
    return { kind: "error", defect: { fichier: said(d.fichier, 80), message: said(d.message, 300), ...(line ? { ligne: line } : {}) } };
  }
  if (d.ragoria === "photo") return /^[\w-]{1,80}$/.test(said(d.photo, 80)) ? { kind: "touched", touched: { photo: said(d.photo, 80) } } : null;
  if (d.ragoria === "texte") return said(d.texte, 1200) ? { kind: "touched", touched: { text: said(d.texte, 1200) } } : null;
  if (d.ragoria === "element")
    return {
      kind: "element",
      picked: {
        sources: Array.isArray(d.sources) ? d.sources.filter((n): n is number => typeof n === "number").slice(0, 12) : [],
        unsure: d.averifier === true,
        text: said(d.texte, 200),
      },
    };
  return null;
}

const DESKTOP = 1280;

/** Largeur disponible pour le cadre : la vue « Ordinateur » est réduite pour y tenir entière. */
function useWidth(box: RefObject<HTMLDivElement | null>): number {
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    watch.observe(el);
    return () => watch.disconnect();
  }, [box]);
  return width;
}

/** Résultat du code, comme un artefact (ADR-0088), doublé côté serveur par la CSP `sandbox allow-scripts`. */
export function RunFrame({
  conversationId,
  messageId,
  files = [],
  changes = {},
  site = false,
  sourced = site,
  retouch,
  onPick,
  onAsk,
}: {
  conversationId: string;
  messageId: string;
  files?: CodeFile[];
  changes?: Changes;
  /** Site codé : origine des informations et vue d'écran. */
  site?: boolean;
  /** Des informations viennent de documents : leur origine se montre sur la page. */
  sourced?: boolean;
  /** Retouches (ADR-0111) : toucher une photo ou un texte de la page pour le changer. */
  retouch?: { active: boolean; texts: string[]; trial: Trial; hint: string; onToggle: (on: boolean) => void; onTouch: (x: Touched) => void };
  onPick?: (picked: Picked | null) => void;
  onAsk?: (question: string) => void;
}) {
  const frame = useRef<HTMLIFrameElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const width = useWidth(box);
  const [run, setRun] = useState(0);
  const [origin, setOrigin] = useState(false);
  const [wide, setWide] = useState<boolean | null>(null);
  const [errors, setErrors] = useState<CodeDefect[]>([]);
  const code = encodeChanges(changes);
  // Des couleurs écrites dans le JavaScript ne se changent pas sur une page déjà lancée : elle est relancée.
  const live = useMemo(() => !files.some((f) => /\.m?js$/i.test(f.nom) && colorsIn(f.contenu, true).length > 0), [files]);
  const [painted, setPainted] = useState("");
  useEffect(() => {
    if (live) return;
    const wait = window.setTimeout(() => setPainted(code), 400);
    return () => window.clearTimeout(wait);
  }, [live, code]);

  const state = useRef({ origin, changes, live, retouch });
  state.current = { origin, changes, live, retouch };
  const send = (message: object) => frame.current?.contentWindow?.postMessage(message, "*");
  const tell = () => {
    send({ ragoria: "origine", actif: state.current.origin });
    if (state.current.live) send({ ragoria: "couleurs", valeurs: state.current.changes });
    const now = state.current.retouch;
    if (now) {
      send({ ragoria: "retouche", actif: now.active, textes: now.texts });
      send({ ragoria: "essai", ...now.trial });
    }
  };
  useEffect(tell, [origin, code, live, retouch?.active, retouch?.trial]);
  useEffect(() => {
    function hear(e: MessageEvent) {
      if (!frame.current || e.source !== frame.current.contentWindow) return;
      const message = readMessage(e.data);
      if (message?.kind === "ready") tell();
      if (message?.kind === "element") onPick?.(message.picked);
      if (message?.kind === "touched") retouch?.onTouch(message.touched);
      if (message?.kind === "error")
        setErrors((all) => (all.length >= 3 || all.some((x) => x.message === message.defect.message) ? all : [...all, message.defect]));
    }
    window.addEventListener("message", hear);
    return () => window.removeEventListener("message", hear);
  });

  const src = `${API}/conversations/${conversationId}/messages/${messageId}/execution${painted ? `?couleurs=${encodeURIComponent(painted)}` : ""}`;
  const full = `${API}/conversations/${conversationId}/messages/${messageId}/execution${code ? `?couleurs=${encodeURIComponent(code)}` : ""}`;
  const desktop = site && (wide ?? width >= 700);
  const scale = desktop && width > 0 ? Math.min(1, width / DESKTOP) : 1;
  return (
    <div ref={box} className="pv-run">
      <div className="pv-run-bar">
        {retouch && (
          <button
            type="button"
            className="pv-toggle"
            aria-pressed={retouch.active}
            onClick={() => {
              setOrigin(false);
              retouch.onToggle(!retouch.active);
            }}
          >
            <IconPen /> {t.assistant.site.retouch}
          </button>
        )}
        {site && sourced && (
          <button
            type="button"
            className="pv-toggle"
            aria-pressed={origin}
            aria-label={w.origin}
            onClick={() => {
              setOrigin(!origin);
              retouch?.onToggle(false);
              onPick?.(null);
            }}
          >
            <IconAnchor />
            <span className="pv-long">{w.origin}</span>
            <span className="pv-short">{w.originShort}</span>
          </button>
        )}
        {site && (
          <div className="pv-switch pv-screens" role="radiogroup" aria-label={w.viewer}>
            {([false, true] as const).map((v) => (
              <button key={String(v)} type="button" role="radio" aria-checked={desktop === v} onClick={() => setWide(v)}>
                {v ? w.desktop : w.phone}
              </button>
            ))}
          </div>
        )}
        <span className="pv-run-actions">
          <button
            type="button"
            className="btn btn-ghost small"
            onClick={() => {
              setErrors([]);
              setRun((n) => n + 1);
            }}
          >
            <IconRefresh /> <span>{p.rerun}</span>
          </button>
          {/* Dans les applications, un nouvel onglet s'ouvrirait dans le navigateur, sans la session. */}
          {!isDesktop() && !isAndroidApp() && (
            <a className="btn btn-ghost small" href={full} target="_blank" rel="noopener noreferrer">
              {w.full}
            </a>
          )}
        </span>
      </div>
      {/* Au-dessus du résultat : dessous, une page qui ne marche pas semblerait en ordre. */}
      {errors.map((e) => (
        <Defect key={e.message} defect={e} title={w.error} onAsk={onAsk} />
      ))}
      {origin && <p className="pv-hint">{w.originHint}</p>}
      {retouch?.active && <p className="pv-hint">{retouch.hint}</p>}
      <div className={`pv-stage ${site && !desktop ? "is-phone" : ""}`} style={desktop && scale < 1 ? { aspectRatio: "16 / 11" } : undefined}>
        <iframe
          key={`${run}-${painted}`}
          ref={frame}
          className="pv-frame"
          src={src}
          sandbox="allow-scripts"
          title={site ? p.pageTitle : p.runTitle}
          referrerPolicy="no-referrer"
          style={desktop && scale < 1 ? { width: DESKTOP, height: `${100 / scale}%`, transform: `scale(${scale})` } : undefined}
        />
      </div>
      <p className="pv-hint">{p.sandbox}</p>
    </div>
  );
}

function Defect({ defect: d, title, onAsk }: { defect: CodeDefect; title?: string; onAsk?: (question: string) => void }) {
  return (
    <div className="pv-defect" role="alert">
      <IconAlert />
      <p>
        {title && <strong>{title}</strong>} {d.fichier && <code>{d.fichier}{d.ligne ? `, ${w.line(d.ligne)}` : ""}</code>} {d.message}
      </p>
      {onAsk && (
        <button type="button" className="btn small" onClick={() => onAsk(w.fixDefect({ ...d, fichier: d.fichier || "la page" }))}>
          {w.fix}
        </button>
      )}
    </div>
  );
}

/** Palette du code : la valeur RGB de chaque couleur, à copier ; et, si le code s'exécute, à changer en direct. */
export function Palette({ files, changes, onChange }: { files: CodeFile[]; changes: Changes; onChange?: (next: Changes) => void }) {
  const colors = useMemo(() => palette(files), [files]);
  const [copied, setCopied] = useState<string | null>(null);
  if (!colors.length) return null;
  const now = (key: string, rgb: Rgb) => changes[key] ?? rgb;
  const changed = Object.keys(changes).length > 0;
  return (
    <details className="pv-palette" open>
      <summary>
        {w.palette}
        <span className="pv-palette-strip" aria-hidden>
          {colors.slice(0, 8).map((c) => (
            <span key={c.key} className="swatch" style={{ backgroundColor: rgbText(now(c.key, c.rgb)) }} />
          ))}
        </span>
      </summary>
      <p className="pv-hint">{onChange ? w.paletteHint : w.paletteOnly}</p>
      <ul>
        {colors.map((c) => {
          const current = now(c.key, c.rgb);
          const value = rgbText(current);
          return (
            <li key={c.key} className={changes[c.key] ? "is-changed" : ""}>
              {onChange ? (
                <input
                  type="color"
                  value={toHex(current)}
                  aria-label={w.change(c.name ?? rgbText(c.rgb))}
                  onChange={(e) => {
                    const { [c.key]: _, ...rest } = changes;
                    const next = fromHex(e.target.value);
                    onChange(rgbKey(next) === c.key ? rest : { ...rest, [c.key]: next });
                  }}
                />
              ) : (
                <span className="swatch" style={{ backgroundColor: value }} aria-hidden />
              )}
              <span className="pv-color">
                {c.name && <span className="pv-color-name">{c.name.replace(/^--/, "")}</span>}
                <button
                  type="button"
                  aria-label={w.copyColor(value)}
                  onClick={() =>
                    void copyText(value).then((ok) => {
                      if (!ok) return;
                      setCopied(c.key);
                      window.setTimeout(() => setCopied(null), 1600);
                    })
                  }
                >
                  {copied === c.key ? w.copied : value}
                </button>
              </span>
            </li>
          );
        })}
      </ul>
      {onChange && changed && (
        <button type="button" className="btn btn-ghost small" onClick={() => onChange({})}>
          {w.reset}
        </button>
      )}
    </details>
  );
}

/** Ce que le site affirme sans document, et ce qu'il laisse à remplir. */
export function Doubts({ doubts, blanks, onAsk }: { doubts: string[]; blanks: string[]; onAsk?: (question: string) => void }) {
  if (!doubts.length && !blanks.length) return null;
  return (
    <div className="pv-doubts">
      {doubts.length > 0 && (
        <section>
          <h3>{w.doubts(doubts.length)}</h3>
          <p className="pv-hint">{w.doubtsHint}</p>
          <ul>
            {doubts.map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ul>
          {onAsk && (
            <button type="button" className="btn small" onClick={() => onAsk(w.removeAsk)}>
              {w.remove}
            </button>
          )}
        </section>
      )}
      {blanks.length > 0 && (
        <section>
          <h3>{w.blanks}</h3>
          {onAsk ? (
            <Blanks names={blanks} onAsk={onAsk} />
          ) : (
            <ul>
              {blanks.map((x) => (
                <li key={x}>{x}</li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}

/** Champs que les documents ne renseignent pas : la personne les écrit, la page les reprend tels quels. */
function Blanks({ names, onAsk }: { names: string[]; onAsk: (question: string) => void }) {
  const [values, setValues] = useState<Record<string, string>>({});
  const rows = names.flatMap((n): [string, string][] => {
    const said = (values[n] ?? "").replace(/\s+/g, " ").trim();
    return said ? [[n, said]] : [];
  });
  return (
    <form
      className="pv-blanks"
      onSubmit={(e) => {
        e.preventDefault();
        if (rows.length) onAsk(w.fillAsk(rows));
      }}
    >
      <p className="pv-hint">{w.blanksHint}</p>
      <div className="pv-blanks-grid">
        {names.map((n) => (
          <label key={n}>
            <span>{n}</span>
            <input
              className="input"
              type={/mail|courriel/i.test(n) ? "email" : /t[ée]l[ée]?ph|portable|mobile/i.test(n) ? "tel" : "text"}
              value={values[n] ?? ""}
              maxLength={300}
              autoComplete="off"
              onChange={(e) => setValues((all) => ({ ...all, [n]: e.target.value }))}
            />
          </label>
        ))}
      </div>
      <button type="submit" className="btn btn-primary small" disabled={!rows.length}>
        {w.fill}
      </button>
    </form>
  );
}

export const OriginLine = ({ origin }: { origin: Origin }) => (
  <p className="pv-origin-line">
    <IconAnchor /> {w.counts(origin)}
  </p>
);

export function Examples({ items }: { items: Example[] }) {
  if (!items.length) return null;
  return (
    <div className="ws-examples">
      <span className="grounding-label">
        <IconGlobe /> {w.examples}
      </span>
      {items.map((x) => (
        <a key={x.url} className="doc-chip doc-chip-web" href={x.url} target="_blank" rel="noopener noreferrer nofollow" referrerPolicy="no-referrer" title={x.titre}>
          <span>{x.site}</span>
          {x.repris && (
            <span className="ws-reused" title={w.reused}>
              <IconCheck />
              <span className="visually-hidden">{w.reused}</span>
            </span>
          )}
        </a>
      ))}
    </div>
  );
}

/** Sous une réponse de l'atelier : d'où viennent les informations, les exemples, et ce qui reste à corriger. */
export function WorkshopNotes({ made, onAsk }: { made: LivrableSummary; onAsk?: (question: string) => void }) {
  return (
    <>
      {made.origine && <OriginLine origin={made.origine} />}
      {made.sans_document && (
        <div className="msg-note" role="note">
          <IconAlert /> {w.noDocument}
        </div>
      )}
      {!!made.corriges && !made.defauts?.length && <p className="production-hint">{w.fixed(made.corriges)}</p>}
      {made.defauts?.slice(0, 3).map((d) => (
        <Defect key={`${d.fichier}-${d.ligne}-${d.message}`} defect={d} title={w.defects} onAsk={onAsk} />
      ))}
      {made.exemples && <Examples items={made.exemples} />}
      {made.sans_exemple ? (
        <p className="production-hint">{w.noExample(made.sans_exemple)}</p>
      ) : (
        !!made.requetes?.length && <p className="production-hint">{w.queries(made.requetes)}</p>
      )}
    </>
  );
}
