// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { t } from "../i18n";
import { IconMore } from "./icons";

export type MoreItem = { label: string; icon?: ReactNode; onSelect: () => void; danger?: boolean; disabled?: boolean } | false | null | undefined;

const WIDTH = 230;

/**
 * « Plus d'actions » d'une ligne : l'action courante reste un bouton, les autres se rangent ici.
 * Posé au-dessus de tout (position fixe) : ni un tableau qui défile, ni le bord de l'écran ne le coupent.
 */
export function MoreMenu({ label, items }: { label: string; items: MoreItem[] }) {
  const [style, setStyle] = useState<CSSProperties | null>(null);
  const wrap = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const shown = items.filter((x) => !!x);

  /** Le menu suit son bouton ; il se ferme quand celui-ci quitte l'écran. */
  function place() {
    const r = button.current?.getBoundingClientRect();
    if (!r || r.bottom < 0 || r.top > window.innerHeight) return setStyle(null);
    const height = shown.length * 42 + 16;
    const up = window.innerHeight - r.bottom < height + 12 && r.top > height + 12;
    setStyle({
      left: Math.max(12, Math.min(r.right - WIDTH, window.innerWidth - WIDTH - 12)),
      width: WIDTH,
      ...(up ? { bottom: window.innerHeight - r.top + 6, top: "auto" } : { top: r.bottom + 6, bottom: "auto" }),
    });
  }

  const open = style !== null;
  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => !wrap.current?.contains(e.target as Node) && setStyle(null);
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    // La page change de hauteur sous le menu (une liste qui se met à jour) : il reste accroché à son bouton.
    const moved = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(place);
    moved?.observe(button.current?.closest(".page") ?? document.body);
    document.addEventListener("pointerdown", outside);
    wrap.current?.querySelector<HTMLButtonElement>('[role="menuitem"]:not(:disabled)')?.focus({ preventScroll: true });
    return () => {
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
      moved?.disconnect();
      document.removeEventListener("pointerdown", outside);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- seule l'ouverture compte ; place() lit la position du moment.
  }, [open]);

  return (
    <div
      className="more-menu"
      ref={wrap}
      onKeyDown={(e) => {
        if (!open) return;
        if (e.key === "Escape") {
          e.stopPropagation();
          setStyle(null);
          button.current?.focus();
        } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          const all = Array.from(wrap.current!.querySelectorAll<HTMLButtonElement>('[role="menuitem"]:not(:disabled)'));
          const at = all.indexOf(document.activeElement as HTMLButtonElement);
          all[(at + (e.key === "ArrowDown" ? 1 : -1) + all.length) % all.length]?.focus();
        }
      }}
    >
      <button ref={button} type="button" className="icon-btn" aria-haspopup="menu" aria-expanded={open} aria-label={t.common.moreFor(label)} title={t.common.more} onClick={() => (open ? setStyle(null) : place())}>
        <IconMore />
      </button>
      {style && (
        <div className="menu more-menu-list" role="menu" aria-label={t.common.moreFor(label)} style={style}>
          {shown.map((x) => (
            <button
              key={x.label}
              type="button"
              role="menuitem"
              className={x.danger ? "is-danger" : undefined}
              disabled={x.disabled}
              onClick={() => {
                setStyle(null);
                button.current?.focus({ preventScroll: true });
                x.onSelect();
              }}
            >
              {x.icon}
              {x.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
