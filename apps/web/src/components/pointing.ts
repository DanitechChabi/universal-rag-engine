// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Montrer un endroit de l'écran : la visite (ADR-0078) et le pas à pas de Dossi (ADR-0143) suivent un élément réel.
import { useLayoutEffect, useState } from "react";

export function visible(el: Element | null | undefined): el is HTMLElement {
  if (!(el instanceof HTMLElement)) return false;
  const r = el.getBoundingClientRect();
  return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== "hidden";
}

/** Place de l'élément à l'écran, `null` tant qu'il n'y est pas. Suivi à chaque image : la réponse finit de s'afficher, la
 *  page défile, le clavier s'ouvre ; un rendu seulement quand il a bougé. `scroll` : l'amener en vue quand il apparaît. */
export function usePlace(target: string | null, find: (target: string) => Element | null | undefined, scroll?: ScrollIntoViewOptions): DOMRect | null {
  const [place, setPlace] = useState<DOMRect | null>(null);
  useLayoutEffect(() => {
    setPlace(null);
    if (!target) return;
    let frame = 0;
    let last = "";
    const follow = () => {
      const el = find(target); // l'élément peut être remplacé par un nouveau rendu
      if (visible(el)) {
        if (!last && scroll) el.scrollIntoView(scroll);
        const r = el.getBoundingClientRect();
        const key = `${r.top}|${r.left}|${r.width}|${r.height}`;
        if (key !== last) setPlace(r);
        last = key;
      }
      frame = requestAnimationFrame(follow);
    };
    follow();
    return () => cancelAnimationFrame(frame);
  }, [target]);
  return place;
}
