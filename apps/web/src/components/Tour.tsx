// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Visite guidée (ADR-0078) : une minute pour découvrir l'écran, sur l'interface réelle.
// Chaque étape éclaire un vrai élément (zone de question, modes, pièce jointe, voix, espaces, Mes
// documents, historique) ; une étape dont l'élément n'est pas à l'écran (droit absent, téléphone) est
// sautée. La visite ne se termine pas sur un texte mais sur une vraie réponse : elle propose une
// première question sur un document de l'utilisateur, puis montre le numéro de source qui la prouve.
// Elle ne s'impose plus à l'arrivée (ADR-0131) : après la première réponse, seule la dernière étape se montre, sans
// assombrir l'écran ni prendre la main (« proof »).
import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { t } from "../i18n";

const v = t.tour;

type Step = { target: string; title: string; body: string };

const STEPS: Step[] = [
  { target: "#question", title: v.question.title, body: v.question.body },
  { target: '[data-tour="modes"]', title: v.modes.title, body: v.modes.body },
  { target: '[data-tour="attach"]', title: v.attach.title, body: v.attach.body },
  { target: '[data-tour="voice"]', title: v.voice.title, body: v.voice.body },
  { target: '[data-tour="spaces"]', title: v.spaces.title, body: v.spaces.body },
  { target: '.sidebar a[href="/mes-documents"]', title: v.mine.title, body: v.mine.body },
  { target: '[data-tour="history"]', title: v.history.title, body: v.history.body },
];
const CITE = ".thread .cite";

/** L'élément à éclairer. Pour la preuve : le premier numéro de la dernière réponse, celle que la personne vient de lire. */
function find(target: string): Element | null {
  if (target !== CITE) return document.querySelector(target);
  return [...document.querySelectorAll(".thread .msg-answer")].at(-1)?.querySelector(".cite") ?? null;
}

export function tourKey(userId: string) {
  return `ragoria.visite.${userId}`;
}

export function tourSeen(userId: string | undefined): boolean {
  if (!userId) return true;
  try {
    return localStorage.getItem(tourKey(userId)) === "vue";
  } catch {
    return true; // stockage indisponible : on ne l'impose pas à chaque visite
  }
}

function visible(el: Element | null): el is HTMLElement {
  if (!(el instanceof HTMLElement)) return false;
  const r = el.getBoundingClientRect();
  return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== "hidden";
}

type Phase = { kind: "step"; index: number } | { kind: "finale" } | { kind: "waiting" } | { kind: "cite" };

export function Tour({ open, proof = false, onClose, onAsk }: { open: boolean; proof?: boolean; onClose: () => void; onAsk: (q: string) => void }) {
  const { me } = useAuth();
  const [steps, setSteps] = useState<Step[]>([]);
  const [phase, setPhase] = useState<Phase | null>(null);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const card = useRef<HTMLDivElement>(null);
  const docs = useQuery({ queryKey: ["tour"], queryFn: () => api<{ documents: string[] }>("/tour"), enabled: open && !proof });

  const finish = useCallback(() => {
    try {
      if (me) localStorage.setItem(tourKey(me.user_id), "vue");
    } catch {
      /* stockage indisponible */
    }
    setPhase(null);
    onClose();
  }, [me, onClose]);

  // Ouverture : seules les étapes dont l'élément est à l'écran.
  useEffect(() => {
    if (!open) {
      setPhase(null); // conversation quittée avec la bulle à l'écran
      return;
    }
    if (proof) {
      setPhase(visible(find(CITE)) ? { kind: "cite" } : { kind: "waiting" });
      return;
    }
    const present = STEPS.filter((s) => visible(document.querySelector(s.target)));
    setSteps(present);
    setPhase(present.length ? { kind: "step", index: 0 } : { kind: "finale" });
  }, [open]);

  // Le numéro a été touché : la leçon est apprise, la bulle s'en va.
  useEffect(() => {
    if (!proof || phase?.kind !== "cite") return;
    const learnt = (e: MouseEvent) => {
      if (e.target instanceof Element && e.target.closest(".cite, .doc-chip")) finish();
    };
    document.addEventListener("click", learnt, true);
    return () => document.removeEventListener("click", learnt, true);
  }, [proof, phase, finish]);

  const target = phase?.kind === "step" ? steps[phase.index]?.target : phase?.kind === "cite" ? CITE : null;

  // Position de l'élément éclairé, suivie au défilement et au redimensionnement.
  useLayoutEffect(() => {
    if (!target) {
      setRect(null);
      return;
    }
    const el = find(target);
    if (!visible(el)) {
      setRect(null);
      return;
    }
    if (!proof) el.scrollIntoView({ block: "nearest", inline: "nearest" }); // la bulle, elle, ne déplace pas la lecture
    // Suivi à chaque image : la réponse finit de s'afficher, la page défile, le clavier s'ouvre…
    // Mise à jour seulement quand l'élément a bougé (aucun rendu inutile).
    let frame = 0;
    let last = "";
    const place = () => {
      const now = find(target); // l'élément peut être remplacé par un nouveau rendu
      const r = (visible(now) ? now : el).getBoundingClientRect();
      const key = `${r.top}|${r.left}|${r.width}|${r.height}`;
      if (key !== last) {
        last = key;
        setRect(r);
      }
      frame = requestAnimationFrame(place);
    };
    place();
    return () => cancelAnimationFrame(frame);
  }, [target, proof]);

  // Après la première question : attendre le premier numéro de source de la réponse.
  useEffect(() => {
    if (phase?.kind !== "waiting") return;
    const found = () => {
      if (visible(find(CITE))) setPhase({ kind: "cite" });
    };
    const obs = new MutationObserver(found);
    obs.observe(document.body, { childList: true, subtree: true });
    // Pas de source à l'écran : on s'efface. Après une première réponse, rien n'a été montré : ce sera pour la suivante.
    const giveUp = window.setTimeout(() => (proof ? (setPhase(null), onClose()) : finish()), 120_000);
    return () => {
      obs.disconnect();
      window.clearTimeout(giveUp);
    };
  }, [phase, finish, proof, onClose]);

  useEffect(() => {
    // La personne lit, ou écrit déjà sa question suivante : la bulle ne lui prend pas le clavier.
    if (phase && phase.kind !== "waiting" && !proof) card.current?.focus({ preventScroll: true });
  }, [phase, proof]);

  const next = useCallback(() => {
    setPhase((p) => {
      if (!p || p.kind !== "step") return p;
      return p.index + 1 < steps.length ? { kind: "step", index: p.index + 1 } : { kind: "finale" };
    });
  }, [steps.length]);
  const back = useCallback(() => {
    setPhase((p) => (p?.kind === "step" && p.index > 0 ? { kind: "step", index: p.index - 1 } : p?.kind === "finale" && steps.length ? { kind: "step", index: steps.length - 1 } : p));
  }, [steps.length]);

  useEffect(() => {
    if (!phase || phase.kind === "waiting") return;
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        finish();
      } else if (e.key === "ArrowRight" && phase?.kind === "step") next();
      else if (e.key === "ArrowLeft") back();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [phase, next, back, finish]);

  if (!phase || phase.kind === "waiting") return null;
  // Numéro hors de l'écran (longue réponse, ancienne conversation) : la bulle attend qu'on y arrive.
  if (proof && (!rect || rect.top < 0 || rect.bottom > window.innerHeight)) return null;

  const total = steps.length + 1;
  const position = phase.kind === "step" ? phase.index + 1 : total;
  const pad = 6;
  const hole = rect && {
    top: rect.top - pad,
    left: rect.left - pad,
    width: rect.width + pad * 2,
    height: rect.height + pad * 2,
  };
  // Bulle sous l'élément s'il reste de la place, sinon au-dessus ; centrée sans élément.
  const below = hole ? hole.top + hole.height + 220 < window.innerHeight : true;
  const style: React.CSSProperties = hole
    ? {
        left: Math.max(12, Math.min(hole.left, window.innerWidth - 352)),
        ...(below ? { top: hole.top + hole.height + 12 } : { bottom: window.innerHeight - hole.top + 12 }),
      }
    : {};

  const step = phase.kind === "step" ? steps[phase.index] : null;
  const titles = docs.data?.documents ?? [];

  return (
    <div className={`tour ${proof ? "tour-light" : ""}`} role="presentation">
      {hole ? <div className="tour-hole" style={hole} aria-hidden /> : !proof && <div className="tour-scrim" aria-hidden />}
      <div
        ref={card}
        className={`tour-card ${hole ? "" : "tour-card-center"}`}
        style={style}
        role="dialog"
        aria-modal={!proof}
        aria-labelledby="tour-title"
        tabIndex={-1}
      >
        {phase.kind !== "cite" && <p className="tour-count">{v.count(position, total)}</p>}
        {step && (
          <>
            <h2 id="tour-title">{step.title}</h2>
            <p>{step.body}</p>
            <div className="tour-actions">
              <button type="button" className="link-btn tour-skip" onClick={finish}>
                {v.skip}
              </button>
              {phase.kind === "step" && phase.index > 0 && (
                <button type="button" className="btn btn-ghost" onClick={back}>
                  {v.back}
                </button>
              )}
              <button type="button" className="btn btn-primary" onClick={next}>
                {v.next}
              </button>
            </div>
          </>
        )}
        {phase.kind === "finale" && (
          <>
            <h2 id="tour-title">{v.finale.title}</h2>
            <p>{docs.isPending ? v.finale.loading : titles.length ? v.finale.body : v.finale.empty}</p>
            {titles.length > 0 && (
              <ul className="tour-questions">
                {titles.map((title) => (
                  <li key={title}>
                    <button
                      type="button"
                      onClick={() => {
                        setPhase({ kind: "waiting" });
                        onAsk(v.finale.question(title));
                      }}
                    >
                      {v.finale.question(title)}
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <div className="tour-actions">
              {steps.length > 0 && (
                <button type="button" className="btn btn-ghost" onClick={back}>
                  {v.back}
                </button>
              )}
              <button type="button" className="btn btn-primary" onClick={finish}>
                {v.done}
              </button>
            </div>
          </>
        )}
        {phase.kind === "cite" && (
          <>
            <h2 id="tour-title">{v.cite.title}</h2>
            <p>{v.cite.body}</p>
            <div className="tour-actions">
              <button type="button" className="btn btn-primary" onClick={finish}>
                {proof ? v.cite.seen : v.done}
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
