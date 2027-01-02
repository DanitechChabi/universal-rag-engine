// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Assistance (ADR-0136) : l'état technique de l'installation, dit en phrases. L'écran montre ainsi, avant l'accord, tout
// ce que l'équipe lira ; et qui préfère ne rien partager copie la fiche et l'envoie lui-même.
import { t } from "./i18n";

const a = t.assistance;

export type Etat = "ok" | "attention" | "panne" | "coupe";
export type Payload = {
  client: string;
  poste: {
    nom: string; forme: "windows" | "serveur"; version: string; systeme: string; coeurs: number | null; memoire_go: number | null;
    memoire_libre_go: number | null; disque_libre_go: number | null; installe: string | null; demarre: string;
  };
  pieces: { piece: string; etat: Etat; code: string | null }[];
  documents: { lus: number; attente: number; erreurs: Record<string, number>; sources: Record<string, number> };
  ia: { mode: "en_ligne" | "locale" | "compte" | "aucune"; modele: string | null; questions_7j: number; sans_reponse_7j: number };
  sessions: { role: string; appareil: string; systeme: string; depuis: string; vue: string }[];
  personnes: { comptes: number; actives_7j: number };
  licence: { numero: string | null; utilisateurs: number | null; fin: string | null };
  sauvegarde: { derniere: string | null; etat: "ok" | "echec" | "aucune" };
  erreurs: { code: string; le: string; fois: number }[];
};
export type TeamMessage = { le: string; texte: string };
export type AskState = "recue" | "en_cours" | "repondue" | "close";
export type Ask = { numero: string; sujet: keyof typeof a.subjects; cree: string; limite: string | null; etat: AskState | null; nouvelle: boolean };
/** Ce que l'équipe a écrit et que personne n'a encore lu. */
export type News = { message: TeamMessage | null; reponses: Pick<Ask, "numero" | "sujet">[] };
export type Data = {
  accord: boolean; client: string; poste: string; envoye: string | null; echec: string | null; cause: string | null; message: TeamMessage | null;
  a_retirer: boolean; apercu: Payload; demandes: Ask[]; contact: { nom: string; courriel: string };
};
export type Thread = {
  numero: string; sujet: string; etat: AskState; cree: string; limite: string | null;
  avis: { satisfait: boolean } | null; echanges: { de: "client" | "equipe"; le: string; texte: string }[]; efface?: boolean;
};

const nf = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 });
const day = (iso: string) => new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });

export function ago(iso: string, now = Date.now()): string {
  const s = Math.max(0, (now - new Date(iso).getTime()) / 1000);
  return s < 90 ? a.ago.now : s < 5400 ? a.ago.minutes(Math.round(s / 60)) : s < 129_600 ? a.ago.hours(Math.round(s / 3600)) : a.ago.days(Math.round(s / 86_400));
}

/** « lecture.mot_de_passe » → « un mot de passe les protège ». Un code inconnu reste lisible. */
export function cause(code: string | null): string {
  const key = (code ?? "").split(".").pop() ?? "";
  return (a.causes as Record<string, string>)[key] ?? key.replace(/_/g, " ");
}

export type Line = { text: string; tone?: "warn" | "danger" };
export type Block = { title: string; lines: Line[] };

/** « Base de données » → « base de données » ; « IA en ligne » garde ses capitales. */
const small = (s: string) => (/^[A-Z]{2}/.test(s) ? s : s.charAt(0).toLowerCase() + s.slice(1));
const plain = (...texts: (string | false | null | undefined)[]): Line[] => texts.filter((x): x is string => !!x).map((text) => ({ text }));
/** Du plus fréquent au plus rare : « fichier abîmé (2), aucun texte lisible ». */
const list = (o: Record<string, number>, name: (k: string) => string) => Object.entries(o).sort((x, y) => y[1] - x[1]).map(([k, n]) => name(k) + (n > 1 ? ` (${nf.format(n)})` : "")).join(", ");

/** La fiche, telle que l'équipe la lira : rien de plus, rien de moins que ce qui part. */
export function sheet(p: Payload, now = Date.now()): Block[] {
  const c = p.poste, go = (n: number) => `${nf.format(n)} Go`;
  const wrong = p.pieces.filter((x) => x.etat === "attention" || x.etat === "panne");
  const fine = p.pieces.filter((x) => x.etat === "ok").map((x) => a.pieces[x.piece as keyof typeof a.pieces]);
  const unread = Object.values(p.documents.erreurs).reduce((x, y) => x + y, 0);
  const s = p.sauvegarde, l = p.licence;
  return [
    {
      title: c.forme === "windows" ? a.sheet.computer : a.sheet.server,
      lines: plain(
        [p.client, c.nom].filter(Boolean).join(", ") || a.sheet.noName,
        `Ragoria ${c.version}, ${c.systeme}`,
        [
          c.memoire_go !== null && a.sheet.memory(go(c.memoire_go), c.memoire_libre_go === null ? "" : go(c.memoire_libre_go)),
          c.coeurs !== null && a.sheet.cores(c.coeurs),
          c.disque_libre_go !== null && a.sheet.disk(go(c.disque_libre_go)),
        ].filter(Boolean).join(", "),
        c.installe && a.sheet.since(day(c.installe), ago(c.demarre, now)),
      ),
    },
    {
      title: a.sheet.works,
      lines: [
        ...wrong.map((x) => ({
          text: `${a.pieces[x.piece as keyof typeof a.pieces]} : ${x.code ? cause(x.code) : x.etat === "panne" ? a.sheet.down : a.sheet.watch}`,
          tone: x.etat === "panne" ? ("danger" as const) : ("warn" as const),
        })),
        ...plain(fine.length > 0 && a.sheet.fine(fine.map(small).join(", "), wrong.length > 0)),
      ],
    },
    {
      title: a.sheet.documents,
      lines: plain(
        a.sheet.read(nf.format(p.documents.lus), nf.format(p.documents.attente), p.documents.attente),
        unread > 0 && a.sheet.unread(nf.format(unread), unread, list(p.documents.erreurs, cause)),
        Object.keys(p.documents.sources).length > 0 && a.sheet.from(list(p.documents.sources, (k) => t.kinds[k] ?? k)),
      ),
    },
    {
      title: a.sheet.ai,
      lines: plain(
        p.ia.modele && p.ia.modele !== a.modes[p.ia.mode] ? `${a.modes[p.ia.mode]} (${p.ia.modele})` : a.modes[p.ia.mode],
        a.sheet.asked(nf.format(p.ia.questions_7j), p.ia.questions_7j, nf.format(p.ia.sans_reponse_7j), p.ia.sans_reponse_7j),
      ),
    },
    {
      title: a.sheet.sessions,
      lines: plain(
        ...p.sessions.map((x) => a.sheet.session(a.roles[x.role as keyof typeof a.roles] ?? x.role, a.devices[x.appareil as keyof typeof a.devices] ?? x.appareil, x.systeme, day(x.depuis), ago(x.vue, now))),
        a.sheet.people(p.personnes.comptes, p.personnes.actives_7j),
      ),
    },
    {
      title: a.sheet.licence,
      lines: plain(
        l.numero ? a.sheet.licensed(l.numero, l.utilisateurs, l.fin ? day(l.fin) : "") : a.sheet.unlicensed,
        s.etat === "aucune" ? a.sheet.noBackup : a.sheet.backup(s.etat === "echec", s.derniere ? ago(s.derniere, now) : ""),
      ),
    },
    ...(p.erreurs.length ? [{ title: a.sheet.errors, lines: plain(...p.erreurs.map((e) => a.sheet.error(a.tasks[e.code.split(".")[0] as keyof typeof a.tasks] ?? e.code, cause(e.code), e.fois, ago(e.le, now)))) }] : []),
  ];
}

/** La même fiche en texte, à coller dans un message. */
export const sheetText = (p: Payload, now = Date.now()) => sheet(p, now).map((b) => [b.title, ...b.lines.map((l) => `- ${l.text}`)].join("\n")).join("\n\n");
