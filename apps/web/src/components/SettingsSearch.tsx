// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/**
 * « Trouver un réglage » (ADR-0057) : une seule saisie pour atteindre n'importe quel
 * réglage, quel que soit l'onglet. Tolère les accents oubliés et une faute de frappe ;
 * le choix ouvre le bon onglet et met la carte en lumière.
 */
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { t } from "../i18n";
import { isDesktop } from "../desktop";
import { ADMIN_TABS, FAMILIES, familyLabel, highlight, searchSettings, settingHref, SETTINGS, type Family, type Setting } from "../settingsIndex";
import { IconSearch, IconX } from "./icons";

const s = t.admin.search;
const reduced = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

function where(r: Setting): string {
  const tab = ADMIN_TABS.find((x) => x.id === r.tab);
  return tab ? `${familyLabel(r.family)} › ${t.admin.tabs[tab.key]}` : familyLabel(r.family);
}

/** Réglages présents ici : la session Windows remplace le mot de passe, et la fenêtre n'existe que sous Windows. */
const here = () => SETTINGS.filter((x) => x.id !== (isDesktop() ? "mot-de-passe" : "fenetre"));

export function SettingsSearch() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [example, setExample] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const listId = useId();
  const results = searchSettings(query, here()).slice(0, 7);
  const trimmed = query.trim();

  // Exemples qui défilent dans la saisie vide : on découvre ce qu'on peut chercher.
  useEffect(() => {
    if (reduced() || open || query) return;
    const id = window.setInterval(() => setExample((x) => (x + 1) % s.examples.length), 3200);
    return () => window.clearInterval(id);
  }, [open, query]);

  // « / » depuis n'importe où dans l'administration.
  useEffect(() => {
    function onKey(e: globalThis.KeyboardEvent) {
      const target = e.target as HTMLElement;
      const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName) || target.isContentEditable;
      if (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();
        input.current?.focus();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Un clic ailleurs referme la liste.
  useEffect(() => {
    if (!open) return;
    function onDown(e: PointerEvent) {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [open]);

  useEffect(() => setActive(0), [query]);

  function go(r: Setting) {
    setOpen(false);
    setQuery("");
    input.current?.blur();
    // Même réglage demandé deux fois : la lumière revient quand même.
    const href = settingHref(r);
    const same = params.get("reglage") === r.id;
    navigate(same ? `${href}&n=${Date.now() % 1000}` : href);
  }

  function pickFamily(f: Family) {
    setQuery(familyLabel(f));
    input.current?.focus();
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown" && results.length) {
      e.preventDefault();
      setOpen(true);
      setActive((x) => (x + 1) % results.length);
    } else if (e.key === "ArrowUp" && results.length) {
      e.preventDefault();
      setActive((x) => (x - 1 + results.length) % results.length);
    } else if (e.key === "Enter" && results[active]) {
      e.preventDefault();
      go(results[active]);
    } else if (e.key === "Escape") {
      if (query) setQuery("");
      else {
        setOpen(false);
        input.current?.blur();
      }
    }
  }

  const showList = open;
  return (
    <div className={`reglages ${open ? "is-open" : ""}`} ref={box}>
      <div className="reglages-field">
        <IconSearch />
        <input
          ref={input}
          className="reglages-input"
          type="search"
          role="combobox"
          aria-label={s.label}
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={showList && results[active] ? `${listId}-${results[active].id}` : undefined}
          placeholder={`${s.placeholder} ${s.examples[example]}`}
          value={query}
          autoComplete="off"
          enterKeyHint="go"
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={onKeyDown}
        />
        {query ? (
          <button type="button" className="reglages-clear" aria-label={s.clear} onClick={() => (setQuery(""), input.current?.focus())}>
            <IconX />
          </button>
        ) : (
          <kbd className="kbd reglages-kbd" aria-hidden>
            /
          </kbd>
        )}
      </div>
      {showList && (
        <div className="reglages-pop">
          {!trimmed && (
            <div className="reglages-families">
              <p className="reglages-caption">{s.byFamily}</p>
              <div className="reglages-chips">
                {FAMILIES.map((f) => (
                  <button key={f.id} type="button" className="reglages-chip" data-family={f.id} onClick={() => pickFamily(f.id)}>
                    <span className="reglages-dot" aria-hidden />
                    {f.label}
                  </button>
                ))}
              </div>
            </div>
          )}
          <ul id={listId} role="listbox" aria-label={s.results} className="reglages-list">
            {results.map((r, i) => (
              <li
                key={r.id}
                id={`${listId}-${r.id}`}
                role="option"
                aria-selected={i === active}
                className="reglages-option"
                data-family={r.family}
                style={{ animationDelay: reduced() ? undefined : `${i * 28}ms` }}
                onPointerMove={() => setActive(i)}
                onPointerDown={(e) => e.preventDefault()}
                onClick={() => go(r)}
              >
                <span className="reglages-dot" aria-hidden />
                <span className="reglages-text">
                  <span className="reglages-title">
                    {highlight(r.title, query).map((p, k) => (p.hit ? <mark key={k}>{p.text}</mark> : <span key={k}>{p.text}</span>))}
                  </span>
                  <span className="reglages-where">{where(r)}</span>
                  <span className="reglages-hint">{r.hint}</span>
                </span>
                <span className="reglages-enter" aria-hidden>
                  ↵
                </span>
              </li>
            ))}
          </ul>
          {trimmed && results.length === 0 && (
            <div className="reglages-empty" role="status">
              <p>{s.none(trimmed)}</p>
              <div className="reglages-chips">
                {s.tryThese.map((w) => (
                  <button key={w} type="button" className="reglages-chip" onClick={() => (setQuery(w), input.current?.focus())}>
                    {w}
                  </button>
                ))}
              </div>
            </div>
          )}
          {trimmed && results.length > 0 && (
            <p className="reglages-foot" aria-live="polite">
              {s.count(results.length)}
              <span className="reglages-keys">{s.keys}</span>
            </p>
          )}
        </div>
      )}
    </div>
  );
}

/**
 * Met en lumière le réglage demandé par `?reglage=` : attend que la carte soit
 * affichée (données chargées), la fait venir en vue, puis lui donne le focus.
 */
export function useSpotlight(sectionOf?: (id: string) => string | undefined) {
  const [params, setParams] = useSearchParams();
  const id = params.get("reglage");
  const nonce = params.get("n");
  useEffect(() => {
    if (!id) return;
    let done = false;
    const shine = () => {
      const el = document.getElementById(`reglage-${id}`) ?? document.querySelector<HTMLElement>(`[data-reglage="${CSS.escape(id)}"]`);
      if (!el || done) return !!el;
      done = true;
      // Un réglage avancé est rangé dans un volet : il s'ouvre pour montrer la carte demandée.
      const fold = el.closest("details");
      if (fold) fold.open = true;
      el.scrollIntoView({ behavior: reduced() ? "auto" : "smooth", block: "start" });
      if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
      el.focus({ preventScroll: true });
      el.classList.remove("reglage-spot");
      void el.offsetWidth; // relance l'animation
      el.classList.add("reglage-spot");
      const off = (e: AnimationEvent) => {
        if (e.target !== el || e.animationName !== "reglage-halo") return;
        el.classList.remove("reglage-spot");
        el.removeEventListener("animationend", off);
      };
      el.addEventListener("animationend", off);
      // L'adresse garde l'onglet, pas la mise en lumière : un rechargement ne la rejoue pas.
      setParams(
        (p) => {
          p.delete("reglage");
          p.delete("n");
          const section = sectionOf?.(id); // « Paramètres » : sans cela, la page reviendrait au profil aussitôt
          if (section) p.set("section", section);
          return p;
        },
        { replace: true },
      );
      return true;
    };
    // On attend que l'écran soit posé (données chargées, cartes au-dessus affichées) :
    // sans quoi la carte visée glisserait hors de vue une fois la page complétée.
    let settle = window.setTimeout(() => shine() && watch.disconnect(), 180);
    const watch = new MutationObserver(() => {
      window.clearTimeout(settle);
      settle = window.setTimeout(() => shine() && watch.disconnect(), 180);
    });
    watch.observe(document.body, { childList: true, subtree: true });
    const stop = window.setTimeout(() => {
      watch.disconnect();
      shine();
    }, 4000);
    return () => {
      watch.disconnect();
      window.clearTimeout(settle);
      window.clearTimeout(stop);
    };
  }, [id, nonce, setParams, sectionOf]);
}
