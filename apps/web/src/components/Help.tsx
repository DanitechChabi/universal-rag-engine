// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// L'aide de Dossi (ADR-0143) : elle répond avec les fiches rédigées, sait sur quel écran on est, et montre l'endroit sur
// l'écran lui-même. Aucune IA, aucun envoi : elle aide aussi sans connexion, et quand plus rien d'autre ne répond.
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { ORG_ADMIN, useAuth } from "../auth";
import { isDesktop } from "../desktop";
import { searchHelp, settingsFor, showsFor, suggestionsFor, type Show } from "../guide";
import { HELP, readable, type HelpEntry } from "../help";
import { t } from "../i18n";
import { settingHref } from "../settingsIndex";
import { Dossi, hasVoice } from "./Dossi";
import { IconHere, IconLeft, IconListen, IconMail, IconRight, IconSearch, IconStop, IconX } from "./icons";
import { usePlace, visible } from "./pointing";

const a = t.aide;
const EVENT = "ragoria-aide";
/** Menu à ouvrir pour que l'élément montré soit visible : sur téléphone, et groupe « Gestion » replié. */
export const MENU_EVENT = "ragoria-menu";

/** Ouvre l'aide depuis n'importe quel écran, sur une fiche ou directement sur le pas à pas. */
export function openHelp(id?: string, show = false) {
  window.dispatchEvent(new CustomEvent(EVENT, { detail: { id, show } }));
}

export function useHelp() {
  const { me } = useAuth();
  const roles = me?.roles ?? [];
  const [open, setOpen] = useState(false);
  const [id, setId] = useState<string | null>(null);
  const [steps, setSteps] = useState<Show[] | null>(null);
  const before = useRef<HTMLElement | null>(null);

  const show = (sheet: string) => {
    const places = showsFor(sheet, roles);
    if (!places.length) return;
    setId(sheet);
    setOpen(false);
    setSteps(places);
  };
  const start = useCallback(() => {
    before.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setSteps(null);
    setOpen(true);
  }, []);
  const close = useCallback(() => {
    setOpen(false);
    setId(null);
    before.current?.focus?.({ preventScroll: true });
  }, []);

  const showing = useRef(show);
  showing.current = show;
  // Avant l'affichage : F1 répond dès que l'écran se voit.
  useLayoutEffect(() => {
    const asked = (e: Event) => {
      const { id: sheet, show: point } = (e as CustomEvent<{ id?: string; show: boolean }>).detail;
      if (sheet && point) return showing.current(sheet);
      setId(sheet ?? null);
      start();
    };
    const key = (e: KeyboardEvent) => {
      if (e.key !== "F1") return;
      e.preventDefault();
      start();
    };
    window.addEventListener(EVENT, asked);
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener(EVENT, asked);
      window.removeEventListener("keydown", key);
    };
  }, [start]);

  const view = (
    <>
      {open && <HelpPanel id={id} onSheet={setId} onShow={show} onClose={close} />}
      {steps && (
        <Guide
          steps={steps}
          onEnd={(back) => {
            setSteps(null);
            if (back) start();
            else setId(null);
          }}
        />
      )}
    </>
  );
  return { open, toggle: () => (open ? close() : start()), view };
}

function HelpPanel({ id, onSheet, onShow, onClose }: { id: string | null; onSheet: (id: string | null) => void; onShow: (id: string) => void; onClose: () => void }) {
  const { me, can } = useAuth();
  const roles = me?.roles ?? [];
  const onPc = isDesktop();
  const location = useLocation();
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const panel = useRef<HTMLElement>(null);
  const sheet = HELP.find((e) => e.id === id && readable(e, roles, onPc)) ?? null;
  const asked = query.trim();
  const found = asked ? searchHelp(asked, roles, onPc) : [];
  const settings = asked ? settingsFor(asked, roles) : [];
  const nothing = !!asked && !found.length && !settings.length;
  const proposed = suggestionsFor(location.pathname + location.search, roles, onPc);

  useEffect(() => {
    if (!sheet) input.current?.focus({ preventScroll: true });
  }, [sheet]);

  const list = (title: string, entries: HelpEntry[]) =>
    entries.length > 0 && (
      <section>
        <h3>{title}</h3>
        <ul>
          {entries.map((e) => (
            <li key={e.id}>
              <button type="button" onClick={() => onSheet(e.id)}>
                <span>{e.title}</span>
                <IconRight />
              </button>
            </li>
          ))}
        </ul>
      </section>
    );

  return (
    <aside
      ref={panel}
      className="aide"
      aria-label={a.open}
      onKeyDown={(e) => {
        if (e.key !== "Escape") return;
        e.stopPropagation();
        if (query && !sheet) setQuery("");
        else onClose();
      }}
    >
      <header className="aide-head">
        <Dossi face gesture={sheet ? "montre" : nothing ? "desolee" : asked ? "cherche" : "accueille"} />
        <div>
          <h2>{a.name}</h2>
          <p className="small muted">{a.role}</p>
        </div>
        <button type="button" className="icon-btn" onClick={onClose} aria-label={a.close} title={a.close}>
          <IconX />
        </button>
      </header>
      {sheet ? (
        <Sheet key={sheet.id} sheet={sheet} shown={showsFor(sheet.id, roles).length > 0} onShow={() => onShow(sheet.id)} onBack={() => onSheet(null)} />
      ) : (
        <div className="aide-body">
          <form
            role="search"
            onSubmit={(e) => {
              e.preventDefault();
              if (found[0]) onSheet(found[0].id);
            }}
          >
            <label className="visually-hidden" htmlFor="aide-question">
              {a.ask}
            </label>
            <span className="aide-find">
              <IconSearch />
              <input ref={input} id="aide-question" type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder={a.ask} maxLength={120} autoComplete="off" />
            </span>
          </form>
          {!asked && list(a.here, proposed.here)}
          {!asked && list(a.often, proposed.often)}
          <div aria-live="polite">
            {asked && list(a.answers(found.length), found)}
            {settings.length > 0 && (
              <section>
                <h3>{a.settings}</h3>
                <ul>
                  {settings.map((s) => (
                    <li key={s.id}>
                      <Link to={settingHref(s)} onClick={onClose}>
                        <span>
                          {s.title}
                          <small className="muted">{s.hint}</small>
                        </span>
                        <IconRight />
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {nothing && (
              <div className="aide-none">
                <p>{a.none}</p>
                <p className="small muted">{a.noneHint}</p>
                <button
                  type="button"
                  className="btn small"
                  onClick={() => {
                    onClose();
                    navigate("/", { state: { fresh: Date.now(), draft: asked } });
                  }}
                >
                  {a.askDocuments}
                </button>
              </div>
            )}
          </div>
        </div>
      )}
      <footer className="aide-foot">
        {can(...ORG_ADMIN) && !me?.demo ? (
          <Link className="aide-team" to="/administration?onglet=assistance&reglage=ecrire-equipe" onClick={onClose}>
            <IconMail />
            <span>
              {a.team}
              <small className="muted">{a.teamHint}</small>
            </span>
          </Link>
        ) : (
          <p className="small muted">{a.manager}</p>
        )}
        <p className="small muted">{a.written}</p>
      </footer>
    </aside>
  );
}

function Sheet({ sheet, shown, onShow, onBack }: { sheet: HelpEntry; shown: boolean; onShow: () => void; onBack: () => void }) {
  const [saying, setSaying] = useState(false);
  const title = useRef<HTMLHeadingElement>(null);
  const [voice] = useState(hasVoice);
  useEffect(() => title.current?.focus({ preventScroll: true }), []);
  return (
    <div className="aide-body">
      <button type="button" className="link-btn aide-back" onClick={onBack}>
        <IconLeft /> {a.back}
      </button>
      <h3 ref={title} className="aide-title" tabIndex={-1}>
        {sheet.title}
      </h3>
      <ol>
        {sheet.steps.map((s) => (
          <li key={s}>{s}</li>
        ))}
      </ol>
      {saying && <Dossi face say={[sheet.title, ...sheet.steps].join(". ")} onSaid={() => setSaying(false)} />}
      <div className="aide-actions">
        {shown && (
          <button type="button" className="btn btn-primary" onClick={onShow}>
            <IconHere /> {a.show}
          </button>
        )}
        {sheet.link && (
          <Link className={`btn ${shown ? "" : "btn-primary"}`} to={sheet.link.to}>
            {sheet.link.label}
          </Link>
        )}
        {voice && (
          <button type="button" className="btn btn-ghost" aria-pressed={saying} onClick={() => setSaying(!saying)}>
            {saying ? <IconStop /> : <IconListen />} {saying ? a.silence : a.listen}
          </button>
        )}
      </div>
    </div>
  );
}

const selectorOf = (s: Show) => (s.menu ? `.sidebar a[href^="${s.menu}"]` : s.target!);
/** L'endroit prévu s'il est affiché, sinon ce qu'il faut faire d'abord. */
const firstShown = (selectors: string) => selectors.split(" || ").map((s) => document.querySelector(s)).find(visible);

/** L'écran demandé est déjà ouvert : même page, et les mêmes réglages dans l'adresse. */
function isAt(at: string, location: { pathname: string; search: string }): boolean {
  const wanted = new URL(at, "http://x");
  const now = new URLSearchParams(location.search);
  return wanted.pathname === location.pathname && [...wanted.searchParams].every(([k, v]) => now.get(k) === v);
}

/** Pas à pas : un anneau autour du vrai bouton, une phrase, et la page reste utilisable. Toucher l'endroit montré avance. */
function Guide({ steps, onEnd }: { steps: Show[]; onEnd: (back: boolean) => void }) {
  const [index, setIndex] = useState(0);
  const [missing, setMissing] = useState(false);
  const [side, setSide] = useState<React.CSSProperties>({});
  const navigate = useNavigate();
  const location = useLocation();
  const card = useRef<HTMLDivElement>(null);
  const step = steps[index]!;
  const selector = selectorOf(step);
  const wanted = step.or ? `${selector} || ${step.or.target}` : selector;
  const ready = !step.at || isAt(step.at, location);
  const place = usePlace(ready ? wanted : null, firstShown, { block: "center", inline: "nearest" });
  const first = !!place && !!step.or && !visible(document.querySelector(selector)); // le geste d'avant
  const last = index === steps.length - 1;

  const next = useCallback(() => (last ? onEnd(false) : setIndex((i) => i + 1)), [last, onEnd]);

  useEffect(() => {
    if (step.at && !isAt(step.at, location)) navigate(step.at);
    window.dispatchEvent(new CustomEvent(MENU_EVENT, { detail: selector })); // un endroit du menu : le menu s'ouvre
    card.current?.focus({ preventScroll: true });
  }, [index]);
  // La page est ouverte : l'étape du menu est faite, qu'on ait touché la ligne ou « Suivant ».
  const arrived = !!step.menu && location.pathname.startsWith(step.menu);
  useEffect(() => {
    if (arrived) next();
  }, [arrived, next]);
  // L'endroit montré est touché : la leçon est faite.
  useEffect(() => {
    if (step.menu) return;
    const touched = (e: MouseEvent) => {
      if (e.target instanceof Element && e.target.closest(selector)) next(); // le geste d'avant, lui, mène à celui-ci
    };
    document.addEventListener("click", touched, true);
    return () => document.removeEventListener("click", touched, true);
  }, [step, selector, next]);
  useEffect(() => {
    setMissing(false);
    if (place) return;
    const late = window.setTimeout(() => setMissing(true), 2500); // l'endroit peut encore arriver : il sera montré
    return () => window.clearTimeout(late);
  }, [index, !place]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      e.stopPropagation();
      onEnd(false);
    };
    window.addEventListener("keydown", key, true);
    return () => window.removeEventListener("keydown", key, true);
  }, [onEnd]);

  const pad = 6;
  const hole = place && { top: place.top - pad, left: place.left - pad, width: place.width + pad * 2, height: place.height + pad * 2 };
  // Sous l'endroit montré s'il reste de la place, sinon au-dessus, sinon en bas de l'écran.
  useLayoutEffect(() => {
    if (!hole || !card.current) return;
    const { offsetWidth: w, offsetHeight: h } = card.current;
    const under = hole.top + hole.height + 12;
    const over = hole.top - 12 - h;
    const top = under + h <= window.innerHeight - 8 ? under : over >= 8 ? over : window.innerHeight - h - 12;
    setSide({ top, left: Math.max(12, Math.min(hole.left, window.innerWidth - w - 12)) });
  }, [hole?.top, hole?.left, hole?.width, hole?.height, index]);

  if (!place && !missing) return null;
  return (
    <div className="tour tour-light" role="presentation">
      {hole && <div className="tour-hole" style={hole} aria-hidden />}
      <div ref={card} className={`tour-card guide-card ${hole ? "" : "tour-card-center"}`} style={hole ? side : undefined} role="dialog" aria-label={a.guide.label} tabIndex={-1}>
        {steps.length > 1 && <p className="tour-count">{a.guide.count(index + 1, steps.length)}</p>}
        <div className="guide-say">
          <Dossi face gesture={hole ? "montre" : "desolee"} />
          <p aria-live="polite">{!hole ? (step.absent ?? a.guide.missing) : first ? step.or!.say : step.say}</p>
        </div>
        <div className="tour-actions">
          <button type="button" className="link-btn tour-skip" onClick={() => onEnd(true)}>
            {a.guide.back}
          </button>
          {hole && (
            <button type="button" className="btn btn-primary" onClick={() => (step.menu ? navigate(step.menu) : next())}>
              {last ? a.guide.done : a.guide.next}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
