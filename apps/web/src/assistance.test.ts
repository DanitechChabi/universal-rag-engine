// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La fiche de l'installation (ADR-0136) : ce qui part, dit en phrases. Rien de ce qui part ne doit manquer à l'écran.
import { describe, expect, it } from "vitest";
import motifs from "../../../core/src/urag_core/motifs.py?raw";
import module from "../../../core/src/urag_core/assistance.py?raw";
import { ago, cause, sheet, sheetText, type Payload } from "./assistance";
import { t } from "./i18n";
import { plainSpaces } from "./typography";

const NOW = Date.parse("2027-01-02T12:00:00Z");
const P: Payload = {
  client: "Étude Dossou",
  poste: { nom: "Accueil", forme: "windows", version: "0.5.0", systeme: "Windows 11 (26200)", coeurs: 4, memoire_go: 7.8, memoire_libre_go: 2.1, disque_libre_go: 120, installe: "2026-12-26T08:00:00Z", demarre: "2027-01-02T09:00:00Z" },
  pieces: [
    { piece: "base", etat: "ok", code: null }, { piece: "recherche", etat: "panne", code: "recherche.injoignable" }, { piece: "lecture", etat: "ok", code: null },
    { piece: "ia_locale", etat: "coupe", code: null }, { piece: "sauvegarde", etat: "attention", code: "sauvegarde.ancienne" },
  ],
  documents: { lus: 1240, attente: 3, erreurs: { mot_de_passe: 2, sans_texte: 1 }, sources: { local_files: 2, google_drive: 1 } },
  ia: { mode: "en_ligne", modele: "IA en ligne Archivexa", questions_7j: 34, sans_reponse_7j: 2 },
  sessions: [{ role: "administrateur", appareil: "ordinateur", systeme: "Windows, Edge", depuis: "2027-01-01T08:00:00Z", vue: "2027-01-02T11:55:00Z" }],
  personnes: { comptes: 1, actives_7j: 1 },
  licence: { numero: "RAG-270101-abc", utilisateurs: 5, fin: "2027-06-30" },
  sauvegarde: { derniere: "2026-12-20T08:00:00Z", etat: "ok" },
  erreurs: [{ code: "lecture.mot_de_passe", le: "2027-01-01T12:00:00Z", fois: 2 }],
};
const texte = (p = P) => plainSpaces(sheetText(p, NOW));

describe("la fiche montrée avant l'accord", () => {
  it("se lit comme un constat", () => {
    const s = texte();
    for (const phrase of [
      "Étude Dossou, Accueil", "Ragoria 0.5.0, Windows 11 (26200)", "7,8 Go de mémoire, dont 2,1 Go libres, 4 cœurs, 120 Go de place sur le disque", "Installé le 26 décembre 2026, ouvert il y a 3 h",
      "Recherche : ne répond pas", "Sauvegarde : elle date de plus de dix jours", "Le reste marche : base de données, lecture des documents",
      "3 en attente", "3 non lus : protégé par un mot de passe (2), aucun texte lisible", "Ils viennent de : Fichiers locaux (2), Google Drive",
      "34 questions ces sept jours, dont 2 sans réponse dans les documents", "Administrateur, sur ordinateur (Windows, Edge), depuis le 1 janvier 2027, vu il y a 5 min",
      "Licence RAG-270101-abc, 5 personnes, jusqu'au 30 juin 2027", "Sauvegardé il y a 13 jours", "Lecture d'un document : protégé par un mot de passe, 2 fois, il y a 24 h",
    ]) expect(s).toContain(phrase);
    expect(s).toMatch(/1\s?240 lus/);
  });

  it("met ce qui ne va pas en premier, et le signale", () => {
    const works = sheet(P, NOW).find((b) => b.title === t.assistance.sheet.works)!;
    expect(works.lines.map((l) => l.tone)).toEqual(["danger", "warn", undefined]);
  });

  it("montre chaque valeur de ce qui part : rien n'est envoyé sans être dit", () => {
    // Chaque nombre, chaque mot de la fiche change l'écran quand il change.
    const change = (path: string[], value: unknown) => {
      const copy = structuredClone(P) as unknown as Record<string, unknown>;
      let at = copy;
      for (const k of path.slice(0, -1)) at = at[k] as Record<string, unknown>;
      at[path[path.length - 1]!] = value;
      return texte(copy as unknown as Payload);
    };
    const before = texte(), seen = new Set<string>();
    for (const [path, value] of [
      [["client"], "Autre"], [["poste", "nom"], "Autre"], [["poste", "version"], "9.9.9"], [["poste", "systeme"], "Linux"], [["poste", "coeurs"], 99], [["poste", "memoire_go"], 99], [["poste", "memoire_libre_go"], 99],
      [["poste", "disque_libre_go"], 99], [["poste", "installe"], "2020-01-01T00:00:00Z"], [["poste", "demarre"], "2026-12-01T00:00:00Z"], [["poste", "forme"], "serveur"], [["pieces", "0", "etat"], "panne"], [["pieces", "1", "code"], "recherche.a_reparer"],
      [["documents", "lus"], 7], [["documents", "attente"], 9], [["documents", "erreurs", "sans_texte"], 9], [["documents", "sources", "google_drive"], 9], [["ia", "mode"], "locale"], [["ia", "modele"], "autre"],
      [["ia", "questions_7j"], 77], [["ia", "sans_reponse_7j"], 7], [["sessions", "0", "role"], "utilisateur"], [["sessions", "0", "appareil"], "telephone"], [["sessions", "0", "systeme"], "Android 14"],
      [["sessions", "0", "vue"], "2027-01-01T11:55:00Z"], [["sessions", "0", "depuis"], "2026-12-01T11:55:00Z"], [["personnes", "comptes"], 8], [["personnes", "actives_7j"], 0], [["licence", "numero"], "RAG-2"], [["licence", "utilisateurs"], 9], [["licence", "fin"], "2028-01-01"],
      [["sauvegarde", "derniere"], "2026-11-01T00:00:00Z"], [["sauvegarde", "etat"], "echec"], [["erreurs", "0", "code"], "source.injoignable"], [["erreurs", "0", "fois"], 9], [["erreurs", "0", "le"], "2026-12-29T00:00:00Z"],
    ] as [string[], unknown][]) {
      expect(change(path, value), path.join(".")).not.toBe(before);
      seen.add(path.filter((k) => !/^\d+$/.test(k)).join("."));
    }
    // Un champ ajouté un jour à l'envoi, et oublié à l'écran, fait échouer cet essai.
    const all = (o: unknown, at: string[] = []): string[] =>
      Array.isArray(o) ? o.flatMap((x) => all(x, at)) : o && typeof o === "object" ? Object.entries(o).flatMap(([k, v]) => all(v, [...at, k])) : [at.join(".")];
    const covered = new Set([...seen, "pieces.piece", "documents.erreurs.mot_de_passe", "documents.sources.local_files"]);
    expect([...new Set(all(P))].filter((x) => !covered.has(x))).toEqual([]);
  });

  it("dit une installation neuve sans rien inventer", () => {
    const vide = texte({ ...P, client: "", poste: { ...P.poste, nom: "", installe: null, memoire_go: null, coeurs: null, disque_libre_go: null }, pieces: [], documents: { lus: 0, attente: 0, erreurs: {}, sources: {} },
      ia: { mode: "aucune", modele: null, questions_7j: 0, sans_reponse_7j: 0 }, sessions: [], licence: { numero: null, utilisateurs: null, fin: null }, sauvegarde: { derniere: null, etat: "aucune" }, erreurs: [] });
    for (const phrase of ["Sans nom", "0 lus", "Aucune IA pour le moment", "Aucune question ces sept jours", "Pas de licence : essai ou forfait gratuit", "Pas encore de sauvegarde"]) expect(vide).toContain(phrase);
    expect(vide).not.toMatch(/null|undefined|NaN/);
  });
});

describe("les codes", () => {
  it("ont tous une explication en français", () => {
    const codes = [...motifs.matchAll(/^\s+\("([a-z_]+)", r"/gm)].map((m) => m[1]!);
    const states = [...module.matchAll(/_piece\("[a-z_]+", "(?:attention|panne)", "([a-z_]+)"\)/g)].map((m) => m[1]!);
    expect(codes.length).toBeGreaterThan(12);
    expect(states.length).toBeGreaterThan(8);
    for (const c of [...codes, ...states, "injoignable", "refusee", "interrompue", "autre"]) expect(t.assistance.causes, c).toHaveProperty(c);
  });

  it("un code inconnu reste lisible", () => expect(cause("lecture.tout_nouveau_cas")).toBe("tout nouveau cas"));
  it("le temps se dit en mots", () => {
    expect([30, 600, 7200, 3 * 86_400].map((s) => ago(new Date(NOW - s * 1000).toISOString(), NOW))).toEqual(["à l'instant", "il y a 10 min", "il y a 2 h", "il y a 3 jours"]);
  });
});
