// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// « Créer un site » (ADR-0111) : trois étapes courtes, avec les mots de la personne. Le formulaire écrit un message
// lisible ; Ragoria n'ajoute aucun fait qui n'y soit pas.
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { t } from "../i18n";
import {
  MAX_MESSAGE, ownPhotos, photoUrl, siteChange, siteMessage, writePhotos, type SiteDraft, type SiteField, type SiteOptions,
} from "../site";
import { plainSpaces, typeset } from "../typography";
import { Panel, usePanelClose } from "./Panel";
import { AddImages, useLibrary, useOwnImages } from "./SitePhotos";
import { IconCheck, IconImages, IconLeft, IconRight, IconWebPage, IconX } from "./icons";

const s = t.assistant.site;
const KEPT = "ragoria.site";
const LEGAL = ["legal_form", "registration", "publisher", "host"] as const;

/** Saisie gardée dans l'onglet : un appel, un retour arrière ne la perdent pas. */
function kept(): SiteDraft {
  try {
    const read = JSON.parse(sessionStorage.getItem(KEPT) ?? "{}") as unknown;
    return read && typeof read === "object" ? (read as SiteDraft) : {};
  } catch {
    return {};
  }
}
function keep(draft: SiteDraft | null) {
  try {
    if (draft) sessionStorage.setItem(KEPT, JSON.stringify(draft));
    else sessionStorage.removeItem(KEPT);
  } catch {
    // navigation privée : la saisie n'est pas gardée, rien d'autre ne change
  }
}

/** Une prestation par ligne, comme à la première saisie. */
const unfolded = (d: SiteDraft): SiteDraft => ({
  ...d,
  ...(d.offers ? { offers: d.offers.replace(/\s*;\s*/g, "\n") } : {}),
  ...(d.links ? { links: d.links.replace(/\s*;\s*/g, "\n") } : {}),
});

export const useSiteOptions = (enabled = true) =>
  useQuery({ queryKey: ["site-options"], queryFn: () => api<SiteOptions>("/sites/options"), enabled, staleTime: Infinity });

export function SiteForm({ initial, onSend, onClose }: { initial?: SiteDraft; onSend: (message: string) => void; onClose: () => void }) {
  const { closing, requestClose } = usePanelClose(onClose);
  const [draft, setDraft] = useState<SiteDraft>(() => (initial ? unfolded(initial) : kept()));
  const [step, setStep] = useState(0);
  const [tried, setTried] = useState(false);
  const top = useRef<HTMLDivElement>(null);
  const editing = !!initial;
  useEffect(() => {
    if (!editing) keep(draft);
  }, [editing, draft]);
  useEffect(() => {
    const body = top.current?.closest(".agent-editor-body");
    if (body) body.scrollTop = 0;
  }, [step]);

  const set = (key: SiteField, value: string) => setDraft((d) => ({ ...d, [key]: value }));
  const missing = !draft.name?.trim() || !draft.activity?.trim();
  const full = useMemo(() => {
    // Le fuseau de l'appareil : « Ouvert en ce moment » est juste, d'où que l'on visite le site.
    const zone = draft.timezone ?? (draft.hours?.trim() ? Intl.DateTimeFormat().resolvedOptions().timeZone : "");
    return { ...draft, ...(zone ? { timezone: zone } : {}) };
  }, [draft]);
  const message = editing ? siteChange(initial, { ...full, timezone: initial.timezone ?? full.timezone }) : siteMessage(full);
  const over = Math.max(0, plainSpaces(message ?? "").length - MAX_MESSAGE);
  const rewrites = editing && !!message && message === siteMessage({ ...full, timezone: initial.timezone ?? full.timezone });

  function go(to: number) {
    if (to > 0 && missing) {
      setTried(true);
      setStep(0);
      return;
    }
    setStep(to);
  }
  function send() {
    if (missing) return go(1);
    if (!message || over) return;
    if (!editing) keep(null);
    requestClose(true);
    onSend(message);
  }

  const last = step === 2;
  return (
    <Panel
      label={editing ? s.edit : s.title}
      className="site-form"
      icon={<span className="panel-kind"><IconWebPage /></span>}
      title={editing ? s.edit : s.title}
      subtitle={s.subtitle}
      closing={closing}
      onRequestClose={() => requestClose(true)}
      foot={
        <>
          {over > 0 && <p className="field-error small" role="alert">{s.tooLong(over)}</p>}
          {editing && message && !over && <p className="muted small">{rewrites ? s.rewrite : s.cardOnly}</p>}
          <div className="agent-editor-actions">
            {step > 0 ? (
              <button type="button" className="btn btn-ghost" onClick={() => go(step - 1)}>
                <IconLeft /> {s.back}
              </button>
            ) : (
              !editing && Object.values(draft).some(Boolean) && (
                <button type="button" className="btn btn-ghost" onClick={() => setDraft({})}>
                  {s.clear}
                </button>
              )
            )}
            <span className="spacer" />
            {editing && !last && (
              <button type="button" className="btn btn-ghost" disabled={!message || !!over} onClick={send}>
                {s.save}
              </button>
            )}
            <button type="button" className="btn btn-primary" disabled={last && (!!over || !message)} onClick={() => (last ? send() : go(step + 1))}>
              {last ? editing ? message ? s.save : s.nothing : s.create : <>{s.next} <IconRight /></>}
            </button>
          </div>
        </>
      }
    >
      <div ref={top} className="site-steps" role="tablist" aria-label={s.step(step + 1)}>
        {s.steps.map((label, i) => (
          <button key={label} type="button" role="tab" aria-selected={i === step} className={i < step ? "is-done" : ""} onClick={() => go(i)}>
            <span aria-hidden>{i < step ? <IconCheck /> : i + 1}</span> {label}
          </button>
        ))}
      </div>
      {step === 0 && <Activity draft={draft} set={set} tried={tried} />}
      {step === 1 && <Contact draft={draft} set={set} />}
      {step === 2 && <Looks draft={draft} set={set} />}
      {!editing && <p className="muted small site-kept">{s.kept}</p>}
    </Panel>
  );
}

type Step = { draft: SiteDraft; set: (key: SiteField, value: string) => void };

function Field({ name, draft, set, rows, required, tried, type = "text", max = 200, list, children }: Step & {
  name: SiteField; rows?: number; required?: boolean; tried?: boolean; type?: string; max?: number; list?: string; children?: ReactNode;
}) {
  const wrong = required && tried && !draft[name]?.trim();
  const common = {
    className: "input",
    value: draft[name] ?? "",
    maxLength: max,
    placeholder: s.examples[name],
    "aria-invalid": wrong || undefined,
    onChange: (e: { target: { value: string } }) => set(name, e.target.value),
  };
  return (
    <div className="field">
      <label htmlFor={`site-${name}`}>
        {s.fields[name]} {!required && <small className="muted">{s.optional}</small>}
      </label>
      {rows ? <textarea id={`site-${name}`} rows={rows} {...common} /> : <input id={`site-${name}`} type={type} list={list} autoComplete="off" {...common} />}
      {wrong && <span className="field-error small" role="alert">{s.required}</span>}
      {s.hints[name] && <span className="muted small">{s.hints[name]}</span>}
      {children}
    </div>
  );
}

function Activity({ tried, ...step }: Step & { tried: boolean }) {
  return (
    <div className="site-fields">
      <div className="field-grid">
        <Field name="name" required tried={tried} max={90} {...step} />
        <Field name="activity" required tried={tried} max={140} list="site-trades" {...step} />
      </div>
      <datalist id="site-trades">
        {s.trades.map((x) => <option key={x} value={plainSpaces(x)} />)}
      </datalist>
      <Field name="about" rows={4} max={900} {...step} />
      <Field name="offers" rows={5} max={1000} {...step} />
      <Field name="strengths" max={300} {...step} />
    </div>
  );
}

function Contact(step: Step) {
  const { draft, set } = step;
  return (
    <div className="site-fields">
      <div className="field-grid">
        <Field name="city" max={80} {...step} />
        <Field name="address" max={160} {...step} />
        <Field name="phone" type="tel" max={40} {...step} />
        <Field name="email" type="email" max={120} {...step} />
      </div>
      <Field name="hours" max={200} {...step}>
        <span className="site-chips">
          {s.hoursChoices.map((x) => (
            <button key={x} type="button" aria-pressed={draft.hours === plainSpaces(x)} onClick={() => set("hours", plainSpaces(x))}>
              {x}
            </button>
          ))}
        </span>
      </Field>
      <Field name="links" rows={2} max={400} {...step} />
      <Field name="domain" max={120} {...step} />
      <details className="site-legal" open={LEGAL.some((x) => draft[x])}>
        <summary>{s.legal}</summary>
        <p className="muted small">{s.legalHint}</p>
        <div className="field-grid">
          {LEGAL.map((name) => <Field key={name} name={name} max={200} {...step} />)}
        </div>
      </details>
    </div>
  );
}

function Looks({ draft, set }: Step) {
  const options = useSiteOptions();
  const photos = ownPhotos(draft.photos);
  const logo = ownPhotos(draft.logo)[0];
  const library = useLibrary(draft.activity ?? "", 6);
  const own = useOwnImages();
  const chosen = new Set(photos.map((x) => x.id));
  const reusable = (own.data?.images ?? []).filter((x) => x.genre === "photo" && !chosen.has(x.id)).slice(0, 8);
  const write = (next: typeof photos) => set("photos", writePhotos(next.slice(0, 10)));
  const english = /^en|^an/i.test(draft.language ?? "");
  const known = options.data?.couleurs.some((c) => c.nom === draft.color || c.rgb === draft.color);
  return (
    <div className="site-fields">
      <section className="site-block">
        <h3>{s.fields.photos}</h3>
        <p className="muted small">{s.photosHint}</p>
        {photos.length > 0 && (
          <ul className="site-own">
            {photos.map((x, i) => (
              <li key={x.id}>
                <img src={photoUrl(x.id, 360)} alt={x.caption || s.fields.photos} />
                <input
                  className="input"
                  defaultValue={x.caption}
                  maxLength={70}
                  placeholder={s.captionExample}
                  aria-label={s.caption}
                  onChange={(e) => write(photos.map((p, k) => (k === i ? { ...p, caption: e.target.value } : p)))}
                />
                <button type="button" className="icon-btn" aria-label={s.removePhoto} title={s.removePhoto} onClick={() => write(photos.filter((_, k) => k !== i))}>
                  <IconX />
                </button>
              </li>
            ))}
          </ul>
        )}
        <div className="site-row">
          <AddImages className="btn" label={s.addPhotos} onSent={(images) => write([...photos, ...images.filter((x) => !chosen.has(x.id)).map((x) => ({ id: x.id, caption: "" }))])} />
        </div>
        {reusable.length > 0 && (
          <details>
            <summary className="small">{s.reuse}</summary>
            <ul className="photo-grid is-small">
              {reusable.map((x) => (
                <li key={x.id}>
                  <button type="button" onClick={() => write([...photos, { id: x.id, caption: "" }])}>
                    <img src={photoUrl(x.id, 360)} alt={s.addPhotos} loading="lazy" />
                  </button>
                </li>
              ))}
            </ul>
          </details>
        )}
        {library.data && library.data.photos.length > 0 && (
          <div className="site-library">
            <p className="small"><IconImages /> {s.library(library.data.total)}</p>
            <ul className="photo-grid is-small">
              {library.data.photos.map((x) => (
                <li key={x.id}><img src={photoUrl(x.id, 360)} alt={x.alt} loading="lazy" style={{ backgroundColor: x.teinte }} /></li>
              ))}
            </ul>
            <p className="muted small">{s.libraryNote}</p>
          </div>
        )}
      </section>
      <section className="site-block">
        <h3>{s.fields.logo} <small className="muted">{s.optional}</small></h3>
        <p className="muted small">{s.logoHint}</p>
        <div className="site-row">
          {logo && <img className="site-logo" src={photoUrl(logo.id, 360)} alt={s.fields.logo} />}
          <AddImages logo className="btn" label={s.addLogo} onSent={(images) => set("logo", writePhotos([{ id: images[0]!.id, caption: "" }]))} />
          {logo && (
            <button type="button" className="icon-btn" aria-label={s.removePhoto} title={s.removePhoto} onClick={() => set("logo", "")}>
              <IconX />
            </button>
          )}
        </div>
      </section>
      {options.data && (
        <>
          <section className="site-block">
            <h3>{s.fields.style}</h3>
            <StyleChoice styles={options.data.styles} value={draft.style ?? ""} onPick={(x) => set("style", x)} auto />
          </section>
          <section className="site-block">
            <h3>{s.fields.color}</h3>
            <ColorChoice colors={options.data.couleurs} value={draft.color ?? ""} custom={!known} onPick={(x) => set("color", x)} />
          </section>
        </>
      )}
      <section className="site-block">
        <h3>{s.fields.language}</h3>
        <div className="pv-switch" role="radiogroup" aria-label={s.fields.language}>
          {[false, true].map((en) => (
            <button key={String(en)} type="button" role="radio" aria-checked={english === en} onClick={() => set("language", en ? "Anglais" : "")}>
              {en ? s.english : s.french}
            </button>
          ))}
        </div>
      </section>
      <label className="check">
        <input type="checkbox" checked={!!draft.documents} onChange={(e) => set("documents", e.target.checked ? "oui" : "")} />
        <span>{s.withDocuments}<br /><small className="muted">{s.withDocumentsHint}</small></span>
      </label>
    </div>
  );
}

/** Styles montrés par une page en réduction : fond, titre, texte et bouton aux vraies couleurs. */
export function StyleChoice({ styles, value, onPick, auto = false }: { styles: SiteOptions["styles"]; value: string; onPick: (name: string) => void; auto?: boolean }) {
  return (
    <div className="site-styles" role="radiogroup" aria-label={s.fields.style}>
      {auto && (
        <button type="button" role="radio" aria-checked={!value} onClick={() => onPick("")}>
          <span className="site-mini is-auto" aria-hidden><IconWebPage /></span>
          <strong>{s.auto}</strong>
          <small>{s.autoHint}</small>
        </button>
      )}
      {styles.map((x) => (
        <button key={x.id} type="button" role="radio" aria-checked={value === x.nom} onClick={() => onPick(x.nom)}>
          <span className={`site-mini is-${x.id}`} style={{ backgroundColor: x.fond, color: x.texte }} aria-hidden>
            <b>Aa</b><i /><i /><em style={{ backgroundColor: x.accent }} /><u style={{ backgroundColor: x.voile }} />
          </span>
          <strong>{x.nom}</strong>
          <small>{typeset(x.description)}</small>
        </button>
      ))}
    </div>
  );
}

const hex = (rgb: string) => {
  const n = rgb.match(/\d+/g)?.slice(0, 3).map(Number);
  return n?.length === 3 ? `#${n.map((x) => Math.min(255, x).toString(16).padStart(2, "0")).join("")}` : "#1e3a5f";
};

export function ColorChoice({ colors, value, custom, onPick, none = s.anyColor }: { colors: SiteOptions["couleurs"]; value: string; custom: boolean; onPick: (name: string) => void; none?: string }) {
  return (
    <div className="site-colors" role="radiogroup" aria-label={s.fields.color}>
      <button type="button" role="radio" aria-checked={!value} className="site-color-text" onClick={() => onPick("")}>{none}</button>
      {colors.map((c) => (
        <button key={c.nom} type="button" role="radio" aria-checked={value === c.nom || value === c.rgb} aria-label={c.nom} title={c.nom} style={{ backgroundColor: c.rgb }} onClick={() => onPick(c.nom)} />
      ))}
      <label className={`site-color-own ${custom && value ? "is-on" : ""}`} title={s.ownColor}>
        <input type="color" aria-label={s.ownColor} value={hex(custom ? value : "")} onChange={(e) => onPick(`rgb(${[1, 3, 5].map((i) => parseInt(e.target.value.slice(i, i + 2), 16)).join(", ")})`)} />
        {s.ownColor}
      </label>
    </div>
  );
}
