// Conversation vocale mains libres (ADR-0036) : écoute au micro, fin de phrase détectée au silence,
// transcription par l'API (/transcribe), lecture de la réponse par la synthèse vocale du système.
// Le son n'est conservé nulle part : il part une seule fois vers l'API puis il est abandonné.
import { raw } from "./api";

export const MAX_SECONDES = 60; // limite de l'API et de la passerelle (4 Mo)

export type Disponibilite = { available: boolean; engine: string | null; reason: string | null };

/** Le navigateur (ou WebView2) sait-il enregistrer le micro ? */
export function micPossible(): boolean {
  return typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined";
}

/** Format d'enregistrement accepté à la fois par le navigateur et par l'API. */
export function formatEnregistrement(supporte: (t: string) => boolean): string | undefined {
  return ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"].find(supporte);
}

/** Texte de la réponse tel qu'il doit être lu : sans références [n], ni mise en forme, ni liens. */
export function texteALire(md: string): string {
  return md
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/\s?\[\d{1,3}(?:\s*,\s*\d{1,3})*\]/g, "")
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/https?:\/\/\S+/g, "")
    .replace(/^\s{0,3}#{1,6}\s+/gm, "")
    .replace(/^\s*(?:[-*+]|\d+[.)])\s+/gm, "")
    .replace(/^\s*\|?[\s:|-]+\|[\s:|-]*$/gm, "") // séparateurs de tableau
    .replace(/\|/g, ", ")
    .replace(/(\*\*|__|\*|_|`|~~|>)/g, "")
    .replace(/[ \t]+/g, " ")
    .replace(/\n{2,}/g, "\n")
    .trim();
}

/** Découpe en phrases courtes : certaines synthèses s'arrêtent seules sur un texte trop long. */
export function phrases(texte: string, max = 220): string[] {
  const out: string[] = [];
  for (const brut of texte.split(/(?<=[.!?…:;])\s+|\n+/)) {
    let p = brut.trim();
    while (p.length > max) {
      const coupe = p.lastIndexOf(" ", max);
      const i = coupe > max / 2 ? coupe : max;
      out.push(p.slice(0, i).trim());
      p = p.slice(i).trim();
    }
    if (p) out.push(p);
  }
  return out;
}

export type EtatFin = "attente" | "parole" | "fin" | "rien";

/**
 * Détection de fin de phrase par le niveau sonore. On ajuste d'abord le seuil au bruit de fond
 * (première demi-seconde), puis : parole quand le niveau dépasse le seuil, fin après un silence
 * prolongé consécutif à au moins un peu de parole ; « rien » si personne ne parle.
 */
export class FinDePhrase {
  private debut: number | null = null;
  private bruit = 0;
  private mesures = 0;
  private parole = 0; // durée cumulée de parole (ms)
  private dernierSon: number | null = null;
  private precedent: number | null = null;

  constructor(
    private readonly opts = { silenceMs: 1300, paroleMinMs: 250, attenteMaxMs: 8000, maxMs: MAX_SECONDES * 1000, seuilMin: 0.012 },
  ) {}

  /** Un peu de parole a-t-elle été entendue ? (sinon rien n'est envoyé) */
  aParle(): boolean {
    return this.parole >= this.opts.paroleMinMs;
  }

  seuil(): number {
    return Math.max(this.opts.seuilMin, this.bruit * 2.5);
  }

  /** niveau : RMS entre 0 et 1 ; t : horodatage en ms. */
  mesure(niveau: number, t: number): EtatFin {
    this.debut ??= t;
    const ecoule = t - this.debut;
    const pas = this.precedent === null ? 0 : Math.min(t - this.precedent, 200);
    this.precedent = t;
    // Calibrage sur les niveaux faibles seulement : quelqu'un qui parle d'emblée n'est pas du bruit de fond.
    if (ecoule < 500 && this.parole === 0 && niveau < 0.05) {
      this.mesures += 1;
      this.bruit += (niveau - this.bruit) / this.mesures;
      return "attente";
    }
    if (niveau >= this.seuil()) {
      this.parole += pas;
      this.dernierSon = t;
    }
    if (ecoule >= this.opts.maxMs) return this.parole >= this.opts.paroleMinMs ? "fin" : "rien";
    if (this.parole < this.opts.paroleMinMs) return ecoule >= this.opts.attenteMaxMs ? "rien" : "attente";
    if (this.dernierSon !== null && t - this.dernierSon >= this.opts.silenceMs) return "fin";
    return "parole";
  }
}

export type Ecoute = {
  /** Fin anticipée (« J'ai fini ») : le son déjà enregistré est envoyé, s'il contient de la parole. */
  terminer: () => void;
  /** Abandon : rien n'est envoyé. */
  annuler: () => void;
  /** Son enregistré, ou null si personne n'a parlé / écoute annulée. */
  resultat: Promise<Blob | null>;
};

/** Écoute une prise de parole ; niveau() reçoit le niveau sonore (animation). */
export async function ecouter(niveau?: (n: number) => void): Promise<Ecoute> {
  const flux = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
  });
  const mimeType = formatEnregistrement((x) => MediaRecorder.isTypeSupported(x));
  const enregistreur = new MediaRecorder(flux, mimeType ? { mimeType, audioBitsPerSecond: 32_000 } : undefined);
  const ctx = new AudioContext();
  const analyseur = ctx.createAnalyser();
  analyseur.fftSize = 1024;
  ctx.createMediaStreamSource(flux).connect(analyseur);
  const donnees = new Float32Array(analyseur.fftSize);
  const morceaux: Blob[] = [];
  const fin = new FinDePhrase();
  let envoyer = true;
  let minuterie = 0;

  const resultat = new Promise<Blob | null>((resolve) => {
    enregistreur.ondataavailable = (e) => e.data.size && morceaux.push(e.data);
    enregistreur.onstop = () => {
      window.clearInterval(minuterie);
      flux.getTracks().forEach((p) => p.stop());
      void ctx.close();
      const type = (enregistreur.mimeType || mimeType || "audio/webm").split(";")[0];
      resolve(envoyer && morceaux.length ? new Blob(morceaux, { type }) : null);
    };
  });

  const arreter = () => enregistreur.state !== "inactive" && enregistreur.stop();
  minuterie = window.setInterval(() => {
    analyseur.getFloatTimeDomainData(donnees);
    let somme = 0;
    for (const v of donnees) somme += v * v;
    const rms = Math.sqrt(somme / donnees.length);
    niveau?.(Math.min(1, rms / Math.max(fin.seuil() * 4, 0.05)));
    const etat = fin.mesure(rms, performance.now());
    if (etat === "fin") arreter();
    else if (etat === "rien") {
      envoyer = false;
      arreter();
    }
  }, 50);
  enregistreur.start(250);

  return {
    terminer: () => {
      if (!fin.aParle()) envoyer = false; // « J'ai fini » avant d'avoir parlé : rien à transcrire
      arreter();
    },
    annuler: () => {
      envoyer = false;
      arreter();
    },
    resultat,
  };
}

/** Envoie le son à l'API : texte reconnu. */
export async function transcrire(son: Blob, langue = "fr"): Promise<string> {
  const r = await raw(`/transcribe?language=${langue}`, { method: "POST", body: son, headers: { "Content-Type": son.type || "audio/webm" } });
  return ((await r.json()) as { text: string }).text.trim();
}

/** Voix française de la machine, locale de préférence (rien ne sort de la machine). */
function voixFrancaise(): SpeechSynthesisVoice | undefined {
  const toutes = window.speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().startsWith("fr"));
  return toutes.find((v) => v.localService && /fr-fr/i.test(v.lang)) ?? toutes.find((v) => v.localService) ?? toutes[0];
}

export function lecturePossible(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

let interrompre: (() => void) | null = null;

/** Lit le texte à voix haute ; la promesse se résout à la fin ou à l'interruption (lireStop). */
export function lire(md: string): Promise<void> {
  const liste = phrases(texteALire(md));
  if (!lecturePossible() || !liste.length) return Promise.resolve();
  const synthese = window.speechSynthesis;
  synthese.cancel();
  const voix = voixFrancaise();
  return new Promise((resolve) => {
    // Garde-fou : une synthèse muette (aucune voix installée) ne doit pas bloquer la conversation.
    const garde = window.setTimeout(() => lireStop(), 5000 + liste.join(" ").length * 90);
    const fini = () => {
      window.clearTimeout(garde);
      if (interrompre === fini) interrompre = null; // une lecture annulée ne libère pas la suivante
      resolve();
    };
    interrompre = fini;
    let reste = liste.length;
    for (const p of liste) {
      const u = new SpeechSynthesisUtterance(p);
      u.lang = voix?.lang ?? "fr-FR";
      if (voix) u.voice = voix;
      u.rate = 1.05;
      u.onend = u.onerror = () => {
        reste -= 1;
        if (reste <= 0) fini();
      };
      synthese.speak(u);
    }
  });
}

export function lireStop(): void {
  const fin = interrompre;
  interrompre = null;
  if (lecturePossible()) window.speechSynthesis.cancel();
  fin?.();
}
