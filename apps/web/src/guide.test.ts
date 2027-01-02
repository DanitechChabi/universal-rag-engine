// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { searchHelp, settingsFor, SHOWS, showsFor, suggestionsFor } from "./guide";
import { HELP } from "./help";

const ADMIN = ["org_admin"];
const USER = ["user"];
const ids = (q: string, roles = ADMIN, pc = false) => searchHelp(q, roles, pc).map((e) => e.id);
/** Le code de tous les écrans : un endroit montré doit y être écrit. */
const sources = Object.values(import.meta.glob<string>(["./components/*.tsx", "./pages/*.tsx"], { query: "?raw", import: "default", eager: true })).join("\n");

describe("Dossi trouve la bonne fiche (ADR-0143)", () => {
  // De vraies façons de demander, fautes comprises.
  it.each([
    ["ajouter un papier", "mes-documents"],
    ["comment je mets mes fichiers dedans", "mes-documents"],
    ["scaner un courrier", "mes-documents"],
    ["j'ai oublié mon mot de passe", "mot-de-passe"],
    ["changer mot de pase", "mot-de-passe"],
    ["il ne trouve pas mon document", "document-introuvable"],
    ["la réponse est fausse", "reponse-a-revoir"],
    ["plus de questions", "questions-du-jour"],
    ["que demander à ragoria", "que-demander"],
    ["je ne sais pas quoi écrire", "que-demander"],
    ["des exemples de questions", "que-demander"],
    ["ajouter un collègue", "utilisateur"],
    ["donner accès à un dossier", "acces"],
    ["qui voit quoi", "acces"],
    ["google drive", "sources"],
    ["connecter sharepoint", "sources"],
    ["boîte mail", "mes-comptes"],
    ["faire un excel", "productions"],
    ["powerpoint", "productions"],
    ["parler au micro", "voix"],
    ["créer un site internet", "creer-un-site"],
    ["supprimer une conversation", "conversations"],
    ["document en échec", "document-en-echec"],
    ["renommer les fichiers", "renommage"],
    ["activer ma licence", "licence"],
    ["travailler sans internet", "ia"],
    ["contacter le support", "equipe"],
    ["qui a consulté ce document", "journal"],
    ["télécharger en pdf", "exporter"],
    ["confier une tâche", "taches"],
    ["combien de temps pour lire mes documents", "lecture"],
    ["est-ce que je dois attendre la fin de la lecture", "lecture"],
    ["ragoria est lent à lire", "lecture"],
    ["poser une question pendant la lecture", "lecture"],
    ["le courant a coupé pendant la lecture", "lecture"],
    ["puis-je éteindre l'ordinateur", "lecture"],
  ])("« %s »", (query, id) => {
    expect(ids(query)[0]).toBe(id);
  });
  it("ne répond pas à côté", () => {
    for (const q of ["", "   ", "comment faire", "le loyer du bail Zinsou", "xyzxyz", "météo demain"]) expect(ids(q)).toEqual([]);
  });
  it("ne montre que ce que la personne peut faire, sur son appareil", () => {
    expect(ids("ajouter un collègue", USER)).not.toContain("utilisateur");
    expect(ids("mot de passe", USER, true)).not.toContain("mot-de-passe"); // Windows : la session de l'ordinateur suffit
    expect(ids("clic droit", USER, true)[0]).toBe("ordinateur");
    expect(ids("clic droit", USER)).not.toContain("ordinateur");
    for (const q of ["mettre à jour ragoria", "nouvelle version", "faire la mise à jour", "ai-je la dernière version"]) expect(ids(q, ADMIN, true)[0]).toBe("mise-a-jour");
    expect(ids("nouvelle version")).not.toContain("mise-a-jour"); // un serveur d'équipe : son administrateur choisit le moment
    expect(settingsFor("sauvegarde", USER)).toEqual([]);
    expect(settingsFor("thème sombre", USER)[0]!.id).toBe("theme");
    expect(settingsFor("sauvegarde", ADMIN)[0]!.id).toBe("sauvegardes");
  });
});

describe("Dossi sait sur quel écran on est", () => {
  it.each([
    ["/mes-documents", "mes-documents"],
    ["/connecteurs", "sources"],
    ["/administration?onglet=ia", "ia"],
    ["/administration", "utilisateur"],
    ["/?c=1b2", "citations"],
    ["/", "premiers-pas"],
  ])("%s", (address, id) => {
    const s = suggestionsFor(address, ADMIN);
    expect(s.here[0]!.id).toBe(id);
    expect(s.often.length).toBeGreaterThan(2);
    expect(s.often.filter((e) => s.here.includes(e))).toEqual([]);
  });
});

describe("Dossi montre des endroits qui existent", () => {
  const places = Object.entries(SHOWS).flatMap(([id, steps]) => steps.map((s) => [id, s] as const));
  it("chaque pas à pas correspond à une fiche", () => {
    expect(Object.keys(SHOWS).filter((id) => !HELP.some((e) => e.id === id))).toEqual([]);
  });
  it.each(places)("%s : %o", (_, s) => {
    expect(!!s.menu !== !!s.target).toBe(true);
    if (s.menu) expect(sources).toContain(`to: "${s.menu}"`);
    for (const target of [s.target, s.or?.target].filter((x) => x !== undefined)) {
      for (const [, attribute, value] of target.matchAll(/\[([\w-]+)="([^"]+)"\]/g)) expect(sources).toContain(`${attribute}="${value}"`);
      for (const [, id] of target.matchAll(/#([\w-]+)/g)) expect(sources).toContain(`id="${id}"`);
      for (const [, name] of target.matchAll(/\.([a-z][\w-]+)/g)) expect(sources).toMatch(new RegExp(`className="[^"]*\\b${name}\\b`));
    }
    for (const say of [s.say, s.or?.say, s.absent].filter((x) => x !== undefined)) {
      expect(say.length).toBeLessThanOrEqual(100);
      expect(say).toMatch(/^[A-ZÀÉ].*\.$/);
    }
  });
  it("un écran d'administration n'est jamais montré à une autre personne", () => {
    for (const e of HELP.filter((x) => !x.roles)) for (const s of showsFor(e.id, USER)) expect(`${s.at ?? ""}${s.menu ?? ""}`).not.toContain("/administration");
  });
});
