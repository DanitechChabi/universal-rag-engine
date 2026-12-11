// Projecteur (ADR-0070) : sur ordinateur, une lueur dorée suit le pointeur sur la carte survolée,
// et son filet de bordure s'éclaire du côté du pointeur. Un seul écouteur pour toute l'application,
// une écriture par image au plus ; rien sur écran tactile ni quand le système demande moins d'animations.

const SELECTOR = ".card, .settings-card, .connector-card";

export function installSpotlight(doc: Document = document): () => void {
  const fine = window.matchMedia?.("(hover: hover) and (pointer: fine)").matches;
  const calm = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  if (!fine || calm) return () => {};
  let current: HTMLElement | null = null;
  let frame = 0;
  let x = 0;
  let y = 0;
  const paint = () => {
    frame = 0;
    if (!current) return;
    const r = current.getBoundingClientRect();
    current.style.setProperty("--mx", `${Math.round(x - r.left)}px`);
    current.style.setProperty("--my", `${Math.round(y - r.top)}px`);
  };
  const leave = () => {
    current?.removeAttribute("data-spot");
    current = null;
  };
  const move = (e: PointerEvent) => {
    const target = (e.target instanceof Element ? e.target.closest(SELECTOR) : null) as HTMLElement | null;
    if (target !== current) {
      leave();
      current = target;
      current?.setAttribute("data-spot", "");
    }
    if (!current) return;
    x = e.clientX;
    y = e.clientY;
    if (!frame) frame = requestAnimationFrame(paint);
  };
  doc.addEventListener("pointermove", move, { passive: true });
  doc.documentElement.addEventListener("pointerleave", leave);
  return () => {
    doc.removeEventListener("pointermove", move);
    doc.documentElement.removeEventListener("pointerleave", leave);
    if (frame) cancelAnimationFrame(frame);
    leave();
  };
}
