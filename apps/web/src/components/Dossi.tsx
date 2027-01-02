// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Dossi, l'assistante de Ragoria (ADR-0139, ADR-0143) : le même dessin que sur le site (dossi.js, recopié par
// tools/site/pages.mjs). Ses gestes disent ce qui se passe ; avec « moins d'animations », elle reste immobile.
import { useEffect, useRef } from "react";
import "../dossi.js";

export type Gesture = "repos" | "accueille" | "ecoute" | "cherche" | "montre" | "desolee" | "ravie";
type Drawn = { geste: (name: Gesture, next?: Gesture, ms?: number) => Drawn; levres: (f: null) => void; arreter: () => void };
type Look = { geste?: Gesture; vue?: "visage" | "buste"; fixe?: boolean; langue?: string; nom?: string };
type Kit = {
  dessin: (look: Look) => string;
  poser: (el: Element, look: Look) => Drawn;
  voix: (language: string) => SpeechSynthesisVoice | null;
  parler: (drawn: Drawn, text: string, language: string, done: () => void) => () => void;
  taire: () => void;
};

const kit = () => (window as unknown as { RagoriaDossi: Kit }).RagoriaDossi;

/** La voix française de l'appareil, si elle existe : sans elle, rien n'est proposé. */
export const hasVoice = () => !!kit().voix("fr");

export function Dossi({ gesture = "repos", face = false, still = false, say, onSaid }: { gesture?: Gesture; face?: boolean; still?: boolean; say?: string | null; onSaid?: () => void }) {
  const place = useRef<HTMLSpanElement>(null);
  const drawn = useRef<Drawn | null>(null);
  useEffect(() => {
    const look: Look = { geste: gesture, vue: face ? "visage" : "buste", fixe: still, langue: "fr" };
    if (still) {
      place.current!.innerHTML = kit().dessin(look); // un simple dessin : rien ne tourne
      return;
    }
    drawn.current = kit().poser(place.current!, look);
    return () => drawn.current?.arreter();
  }, [face, still]);
  useEffect(() => {
    drawn.current?.geste(gesture);
  }, [gesture]);
  // Elle lit la fiche à voix haute : la voix de l'appareil, et ses lèvres suivent.
  const said = useRef(onSaid);
  said.current = onSaid;
  useEffect(() => {
    if (!say || !drawn.current) return;
    return kit().parler(drawn.current, say, "fr", () => said.current?.());
  }, [say]);
  return <span ref={place} className={`dossi ${face ? "dossi-face" : ""}`} aria-hidden />;
}
