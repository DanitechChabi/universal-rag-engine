// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Retoucher un site sur son aperçu (ADR-0111) : toucher une photo ou un texte le change aussitôt sous les yeux ;
// « Enregistrer » envoie les retouches, que Ragoria applique sans IA. Et le contrôle avant ouverture.
import { useEffect, useMemo, useRef, useState } from "react";
import { t } from "../i18n";
import { MAX_MESSAGE, NO_EDITS, adjustMessage, countEdits, photoData, photoUrl, type SiteDraft, type SiteEdits } from "../site";
import { plainSpaces } from "../typography";
import { ColorChoice, StyleChoice, useSiteOptions } from "./SiteForm";
import { PhotoPicker } from "./SitePhotos";
import { IconAlert, IconCheck, IconCircleCheck, IconSuggest, IconX } from "./icons";

const s = t.assistant.site;

export type SitePhoto = { id: string; alt: string; a_vous: boolean };
export type SiteView = { style: string | null; couleur: string; description: SiteDraft; textes: string[] };
export type CheckPoint = {
  id: string; groupe: string; titre: string; etat: "bon" | "a_voir" | "a_faire"; detail: string;
  action: "completer" | "verifier" | "photos" | "retoucher" | "demander" | null; elements: string[]; demande: string | null;
};
export type SiteCheck = { points: CheckPoint[]; bons: number; a_voir: number; a_faire: number };
type Ask = (question: string) => void;
/** Ce que la page touchée vient de dire : une photo, ou un texte. */
export type Touched = { photo: string } | { text: string };
/** Retouches montrées dans l'aperçu : les photos y arrivent en toutes lettres, son cadre n'a pas de réseau. */
export type Trial = { photos: Record<string, string>; textes: [string, string][] };

const flat = (x: string) => x.replace(/\s+/g, " ").trim();

/** État des retouches d'un aperçu : ce qui est touché, ce qui est changé, ce que la page doit montrer. */
export function useSiteEdits(messageId: string, texts: string[]) {
  const [active, setActive] = useState(false);
  const [edits, setEdits] = useState<SiteEdits>(NO_EDITS);
  const [images, setImages] = useState<Record<string, string>>({});
  const [touched, setTouched] = useState<Touched | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setActive(false);
    setEdits(NO_EDITS);
    setTouched(null);
  }, [messageId]);
  const trial = useMemo<Trial>(
    () => ({
      photos: Object.fromEntries(Object.entries(edits.photos).flatMap(([a, b]) => (images[b] ? [[a, images[b]!]] : []))),
      textes: Object.entries(edits.texts),
    }),
    [edits, images],
  );
  return {
    active, edits, trial, touched, error,
    setActive: (on: boolean) => {
      setActive(on);
      setTouched(null);
    },
    /** Texte de la page → phrase du site telle qu'elle est enregistrée ; « » si elle ne se change pas ici. */
    known: (text: string) => texts.find((x) => flat(x) === flat(text)) ?? "",
    touch: setTouched,
    async swap(from: string, to: string) {
      setTouched(null);
      setError(null);
      const photos = { ...edits.photos };
      if (from === to) delete photos[from];
      else photos[from] = to;
      setEdits((e) => ({ ...e, photos }));
      if (from !== to && !images[to]) {
        try {
          const data = await photoData(to, 1400);
          setImages((all) => ({ ...all, [to]: data }));
        } catch {
          setError(s.photoFailed);
          setEdits((e) => ({ ...e, photos: Object.fromEntries(Object.entries(e.photos).filter(([a]) => a !== from)) }));
        }
      }
    },
    write(from: string, to: string) {
      setEdits((e) => {
        const next = { ...e.texts };
        if (flat(to) === flat(from) || !flat(to)) delete next[from];
        else next[from] = flat(to);
        return { ...e, texts: next };
      });
      setTouched(null);
    },
    look: (next: Pick<SiteEdits, "style" | "color">) => setEdits((e) => ({ ...e, ...next })),
    clear: () => {
      setEdits(NO_EDITS);
      setTouched(null);
    },
  };
}
export type SiteEditing = ReturnType<typeof useSiteEdits>;

/** Sous l'aperçu : photos de la page, texte en cours, et la barre qui enregistre. */
export function SiteEditor({ editing: e, photos, subject, onAsk }: { editing: SiteEditing; photos: SitePhoto[]; subject: string; onAsk: Ask }) {
  const photo = e.touched && "photo" in e.touched ? e.touched.photo : null;
  const text = e.touched && "text" in e.touched ? e.touched.text : null;
  const count = countEdits(e.edits);
  const message = count ? adjustMessage(e.edits) : "";
  const over = plainSpaces(message).length > MAX_MESSAGE;
  return (
    <>
      {e.active && photos.length > 0 && (
        <section className="site-strip" aria-label={s.photosOnPage}>
          <h3>{s.photosOnPage}</h3>
          <ul>
            {photos.map((x) => (
              <li key={x.id}>
                <button type="button" title={s.changePhoto(x.alt)} aria-label={s.changePhoto(x.alt)} className={e.edits.photos[x.id] ? "is-changed" : ""} onClick={() => e.touch({ photo: x.id })}>
                  <img src={photoUrl(e.edits.photos[x.id] ?? x.id, 240)} alt="" loading="lazy" />
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {e.error && <p className="field-error small" role="alert">{e.error}</p>}
      {(text !== null || count > 0) && (
        <div className="site-bar">
          {text !== null && <TextEdit key={text} editing={e} text={text} />}
          {count > 0 && text === null && (
            <div className="site-bar-row" role="status">
              <strong>{s.pending(count)}</strong>
              <button type="button" className="btn btn-ghost small" onClick={e.clear}>{s.cancel}</button>
              <button type="button" className="btn btn-primary small" disabled={over} onClick={() => onAsk(message)}>{s.save}</button>
              {over && <span className="field-error small">{s.tooMany}</span>}
            </div>
          )}
        </div>
      )}
      {photo && <PhotoPicker subject={subject} current={e.edits.photos[photo] ?? photo} onPick={(id) => void e.swap(photo, id)} onClose={() => e.touch(null)} />}
    </>
  );
}

function TextEdit({ editing: e, text }: { editing: SiteEditing; text: string }) {
  const saved = e.known(text);
  const [value, setValue] = useState(e.edits.texts[saved] ?? saved);
  const field = useRef<HTMLTextAreaElement>(null);
  useEffect(() => field.current?.focus({ preventScroll: true }), []);
  if (!saved) {
    return (
      <div className="site-bar-row">
        <span className="small">{s.textFixed}</span>
        <button type="button" className="icon-btn" aria-label={s.cancel} onClick={() => e.touch(null)}><IconX /></button>
      </div>
    );
  }
  return (
    <form
      className="site-text"
      onSubmit={(x) => {
        x.preventDefault();
        e.write(saved, value);
      }}
    >
      <label htmlFor="site-text">{s.text}</label>
      <textarea
        id="site-text"
        ref={field}
        className="input"
        rows={saved.length > 90 ? 4 : 2}
        maxLength={1200}
        value={value}
        onChange={(x) => setValue(x.target.value)}
        onKeyDown={(x) => {
          if (x.key === "Enter" && !x.shiftKey && !x.nativeEvent.isComposing) {
            x.preventDefault();
            e.write(saved, value);
          }
        }}
      />
      <div className="site-bar-row">
        <button type="button" className="btn btn-ghost small" onClick={() => e.write(saved, saved)}>{s.keep}</button>
        <button type="submit" className="btn btn-primary small">{s.apply}</button>
      </div>
    </form>
  );
}

/** Style et couleur d'un site décrit : appliqués aussitôt, textes et photos gardés. */
export function SiteLook({ site, editing: e }: { site: SiteView; editing: SiteEditing }) {
  const options = useSiteOptions();
  if (!options.data) return null;
  const now = options.data.styles.find((x) => x.id === site.style)?.nom ?? "";
  const style = e.edits.style ?? now;
  const color = e.edits.color ?? site.couleur;
  const known = options.data.couleurs.some((c) => c.nom === color || c.rgb === color);
  const own = options.data.styles.find((x) => x.nom === style)?.accent ?? "";
  return (
    <details className="pv-palette site-look">
      <summary>
        {s.look}
        <span className="pv-palette-strip" aria-hidden>
          <span className="swatch" style={{ backgroundColor: options.data.couleurs.find((c) => c.nom === color)?.rgb ?? (color || own) }} />
        </span>
      </summary>
      <p className="pv-hint">{s.lookHint}</p>
      <StyleChoice styles={options.data.styles} value={style} onPick={(x) => e.look({ style: x === now ? undefined : x })} />
      <ColorChoice
        colors={options.data.couleurs}
        value={color}
        custom={!known}
        onPick={(x) => e.look({ color: x === site.couleur ? undefined : x || (site.couleur ? own : undefined) })}
      />
    </details>
  );
}

/** Contrôle avant ouverture : ce qui manque d'abord, à remplir sur place ; puis les conseils ; puis ce qui est en ordre. */
export function SiteReview({ check, photos, onAsk, onRetouch }: { check: SiteCheck; photos: number; onAsk?: Ask; onRetouch?: () => void }) {
  const blanks = check.points.filter((p) => p.action === "completer" && p.elements.length > 0);
  const rest = check.points.filter((p) => p.etat !== "bon" && !blanks.includes(p));
  const todo = rest.filter((p) => p.etat === "a_faire");
  const look = rest.filter((p) => p.etat === "a_voir");
  const good = check.points.filter((p) => p.etat === "bon");
  const row = (p: CheckPoint) => <Point key={p.id} point={p} photos={photos} onAsk={onAsk} onRetouch={onRetouch} />;
  return (
    <div className="site-check">
      <p className={`site-check-sum ${check.a_faire ? "" : "is-good"}`}>
        {check.a_faire ? <IconAlert /> : <IconCircleCheck />}
        <strong>{check.a_faire ? s.checkCount(check.a_faire) : s.checkDone}</strong>
        {check.a_voir > 0 && <span className="muted">{s.checkLook(check.a_voir)}</span>}
      </p>
      {blanks.length > 0 && (
        <section>
          <h3>{s.toFill}</h3>
          {onAsk ? <Missing points={blanks} onAsk={onAsk} /> : <ul>{blanks.flatMap((p) => p.elements).map((x) => <li key={x}>{x}</li>)}</ul>}
        </section>
      )}
      {todo.length > 0 && <section><h3>{s.toFix}</h3><ul className="site-points">{todo.map(row)}</ul></section>}
      {look.length > 0 && <section><h3>{s.toSee}</h3><ul className="site-points">{look.map(row)}</ul></section>}
      {good.length > 0 && (
        <details className="site-good">
          <summary><IconCheck /> {s.good(good.length)}</summary>
          <ul className="site-points">{good.map(row)}</ul>
        </details>
      )}
    </div>
  );
}

function Point({ point: p, photos, onAsk, onRetouch }: { point: CheckPoint; photos: number; onAsk?: Ask; onRetouch?: () => void }) {
  const [value, setValue] = useState("");
  const open = p.demande?.endsWith(" : ") || p.demande?.endsWith("\u00a0: ") ? p.demande : null; // il manque la valeur
  return (
    <li className={`is-${p.etat}`}>
      <span className="site-point-ico" aria-hidden>{p.etat === "bon" ? <IconCheck /> : p.etat === "a_faire" ? <IconAlert /> : <IconSuggest />}</span>
      <div>
        <strong>{p.titre}</strong>
        {p.detail && <p>{p.detail}</p>}
        {p.etat !== "bon" && p.elements.length > 0 && <ul>{p.elements.map((x) => <li key={x}>{x}</li>)}</ul>}
        {onAsk && p.action === "verifier" && (
          <button type="button" className="btn small" onClick={() => onAsk(t.assistant.workshop.removeAsk)}>{t.assistant.workshop.remove}</button>
        )}
        {p.action === "retoucher" && onRetouch && <button type="button" className="btn small" onClick={onRetouch}>{s.retouch}</button>}
        {p.action === "photos" && (photos ? onRetouch && <button type="button" className="btn small" onClick={onRetouch}>{s.choose}</button>
          : onAsk && <button type="button" className="btn small" onClick={() => onAsk(s.addPicturesAsk)}>{s.addPictures}</button>)}
        {onAsk && p.action === "demander" && p.demande && (open ? (
          <form
            className="site-give"
            onSubmit={(e) => {
              e.preventDefault();
              if (value.trim()) onAsk(`${open}${value.trim()}`);
            }}
          >
            <input className="input" type={p.id === "courriel" ? "email" : p.id === "telephone" ? "tel" : "text"} aria-label={p.titre} value={value} maxLength={200} onChange={(e) => setValue(e.target.value)} />
            <button type="submit" className="btn small" disabled={!value.trim()}>{s.give}</button>
          </form>
        ) : (
          <button type="button" className="btn small" onClick={() => onAsk(p.demande!)}>{s.ask}</button>
        ))}
      </div>
    </li>
  );
}

/** Tout ce qui manque, dans un seul formulaire : la page le reprend mot pour mot. */
function Missing({ points, onAsk }: { points: CheckPoint[]; onAsk: Ask }) {
  const [values, setValues] = useState<Record<string, string>>({});
  const names = [...new Set(points.flatMap((p) => p.elements))];
  const rows = names.flatMap((n): [string, string][] => {
    const said = (values[n] ?? "").replace(/\s+/g, " ").trim();
    return said ? [[n, said]] : [];
  });
  return (
    <form
      className="pv-blanks"
      onSubmit={(e) => {
        e.preventDefault();
        if (rows.length) onAsk(t.assistant.workshop.fillAsk(rows));
      }}
    >
      <p className="pv-hint">{s.toFillHint}</p>
      {points.map((p) => (
        <fieldset key={p.id}>
          <legend>{p.titre}</legend>
          {p.detail && <p className="pv-hint">{p.detail}</p>}
          <div className="pv-blanks-grid">
            {p.elements.map((n) => (
              <label key={n}>
                <span>{n}</span>
                <input
                  className="input"
                  type={/mail|courriel/i.test(n) ? "email" : /t[ée]l[ée]?ph/i.test(n) ? "tel" : "text"}
                  value={values[n] ?? ""}
                  maxLength={300}
                  autoComplete="off"
                  placeholder={/adresse du site/i.test(n) ? s.examples.domain : undefined}
                  onChange={(e) => setValues((all) => ({ ...all, [n]: e.target.value }))}
                />
              </label>
            ))}
          </div>
        </fieldset>
      ))}
      <button type="submit" className="btn btn-primary small" disabled={!rows.length}>{t.assistant.workshop.fill}</button>
    </form>
  );
}
