// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// L'aide de Dossi (ADR-0143) : chercher parmi les fiches rédigées (help.ts), proposer celles de l'écran ouvert, et montrer
// sur l'écran lui-même où se fait chaque geste. Tout est ici : rien n'est envoyé, aucune question d'IA n'est comptée.
import { HELP, plain, readable, type HelpEntry } from "./help";
import { searchSettings, SETTINGS, wordHit, type Setting } from "./settingsIndex";
import { typeset } from "./typography";

/** Un endroit à montrer : une ligne du menu, ou un élément d'une page. `at` : l'écran où il se trouve. `or` : ce qu'il faut
 *  faire d'abord, quand l'endroit n'est pas encore là. `absent` : pourquoi il peut ne jamais y être. */
export type Show = { menu?: string; at?: string; target?: string; say: string; or?: { target: string; say: string }; absent?: string };

const HOME = "/";

/** Où se fait chaque geste. Un essai vérifie que chaque endroit existe dans le code des écrans. */
export const SHOWS: Record<string, Show[]> = typeset<Record<string, Show[]>>({
  "premiers-pas": [
    { at: HOME, target: "#question", say: "Écrivez votre question ici, puis appuyez sur Entrée." },
    { at: HOME, target: '[data-tour="modes"]', say: "Pour une synthèse, une comparaison ou un tableau, choisissez ici." },
  ],
  "que-demander": [
    { at: HOME, target: '[data-tour="attach"]', say: "Ajoutez un papier ici : ses questions s'affichent dès qu'il est lu.", or: { target: ".readable", say: "Touchez l'un de vos documents : ses questions s'ouvrent." } },
  ],
  "document-introuvable": [{ at: HOME, target: '[data-tour="spaces"]', say: "Touchez « Dans » pour chercher dans tous vos documents." }],
  modes: [{ at: HOME, target: '[data-tour="modes"]', say: "Touchez ici, puis choisissez Synthèse, Comparer, Chronologie ou Extraire." }],
  "analyses-avancees": [{ at: HOME, target: '[data-tour="modes"]', say: "Recherche approfondie et Contradictions sont dans cette liste." }],
  productions: [{ at: HOME, target: '[data-tour="modes"]', say: "Le groupe « Produire un fichier » est dans cette liste." }],
  "site-et-code": [{ at: HOME, target: '[data-tour="modes"]', say: "Choisissez « Site web » ou « Code » dans cette liste." }],
  discussion: [{ at: HOME, target: '[data-tour="modes"]', say: "Choisissez « Discussion » dans cette liste." }],
  voix: [{ at: HOME, target: '[data-tour="voice"]', say: "Touchez le micro, puis parlez." }],
  "recherche-web": [
    {
      at: HOME,
      target: '[data-aide="web"]',
      say: "Touchez « Web » : il s'allume quand la recherche est activée.",
      absent: "Le bouton « Web » n'est pas là : l'administrateur ne l'a pas autorisé.",
    },
  ],
  espaces: [{ at: HOME, target: '[data-tour="spaces"]', say: "Touchez « Dans », puis choisissez l'espace." }],
  conversations: [{ target: '[data-tour="history"]', say: "Vos conversations sont ici. Le crayon renomme, la corbeille supprime." }],
  taches: [
    { menu: "/taches", say: "Ouvrez « Tâches ». La pastille dit combien vous attendent." },
    { at: "/taches", target: ".page-head-actions .btn-primary", say: "Créez une tâche ici. Sous une réponse, « Actions » en propose aussi." },
  ],
  "mes-documents": [
    { menu: "/mes-documents", say: "Ouvrez « Mes documents »." },
    {
      at: "/mes-documents",
      target: ".upload-actions",
      say: "Prenez une photo du papier, ou choisissez un fichier.",
      or: { target: '[data-aide="ouvrir-depot"]', say: "Ouvrez d'abord le dépôt : chacun pourra alors ajouter ses papiers." },
    },
  ],
  agents: [
    { menu: "/agents", say: "Ouvrez « Agents IA »." },
    { at: "/agents", target: ".page-head-actions .btn-primary", say: "Dites en une phrase ce que vous attendez de lui. Ragoria prépare le reste." },
  ],
  ordinateur: [{ at: "/parametres?section=ordinateur", target: "#reglage-fenetre", say: "Raccourci clavier, rappels et ouverture avec Windows sont ici." }],
  "mise-a-jour": [
    {
      at: "/parametres?section=ordinateur",
      target: ".update-settings",
      say: "Touchez « Chercher une nouvelle version ». S'il y en a une, elle se télécharge d'ici.",
      absent: "Il n'y a rien à faire ici : le Microsoft Store met cette installation à jour tout seul.",
    },
  ],
  "mot-de-passe": [{ at: "/parametres?section=securite", target: "#reglage-mot-de-passe", say: "Tapez l'ancien mot de passe, puis le nouveau." }],
  "mes-comptes": [{ at: "/parametres?section=connecteurs", target: "#reglage-mes-comptes", say: "Choisissez votre boîte mail ou votre Nextcloud." }],
  utilisateur: [
    { menu: "/administration", say: "Ouvrez « Administration »." },
    { at: "/administration?onglet=utilisateurs", target: "#reglage-nouvel-utilisateur", say: "Un identifiant, un nom, un mot de passe provisoire, puis son rôle." },
  ],
  "code-recuperation": [{ at: "/administration?onglet=utilisateurs", target: "#reglage-comptes", say: "Sur la ligne de votre collègue, touchez « Code de récupération »." }],
  acces: [{ at: "/administration?onglet=espaces", target: "#reglage-espaces", say: "Ouvrez chaque ensemble de documents aux bonnes personnes, juste en dessous." }],
  sources: [
    { menu: "/connecteurs", say: "Ouvrez « Connecteurs »." },
    { at: "/connecteurs", target: ".address-ask", say: "Collez ici l'adresse de vos documents, ou le chemin du dossier." },
  ],
  "document-en-echec": [
    { menu: "/documents", say: "Ouvrez « Documents »." },
    { at: "/documents", target: '[data-aide="filtres"]', say: "Choisissez le statut « En échec » pour ne voir que ceux-là." },
  ],
  renommage: [{ menu: "/renommage", say: "Le renommage se trouve ici." }],
  journal: [{ menu: "/journal", say: "Le journal se trouve ici." }],
  annuaire: [{ at: "/administration?onglet=connexion", target: "#reglage-sso", say: "Reliez votre annuaire ici." }],
  ia: [{ at: "/administration?onglet=ia", target: "#reglage-choix-ia", say: "Choisissez qui répond : l'IA en ligne, celle de l'ordinateur, ou votre compte." }],
  "donnees-masquees": [{ at: "/administration?onglet=ia", target: "#reglage-donnees-masquees", say: "Ajoutez des mots à cacher, et essayez sur un texte." }],
  licence: [{ at: "/administration?onglet=licence", target: "#reglage-activer-licence", say: "Choisissez ici le fichier de licence reçu." }],
  equipe: [{ at: "/administration?onglet=assistance", target: "#reglage-ecrire-equipe", say: "Écrivez ici. Une personne répond sous 24 heures." }],
});

/** Gestes réservés : une fiche visible de tous, mais dont l'endroit est un écran d'administration. */
const ADMIN_ONLY = new Set(["donnees-masquees"]);

const allowed = (roles: string[], onPc: boolean) => HELP.filter((e) => readable(e, roles, onPc));

export function showsFor(id: string, roles: string[]): Show[] {
  return ADMIN_ONLY.has(id) && !roles.includes("org_admin") ? [] : (SHOWS[id] ?? []);
}

/** Les fiches utiles sur l'écran ouvert. Le premier motif qui convient l'emporte. */
const SCREENS: [RegExp, string[]][] = [
  [/^\/mes-documents/, ["mes-documents", "document-introuvable", "telephone"]],
  [/^\/taches/, ["taches"]],
  [/^\/agents/, ["agents"]],
  [/^\/connecteurs/, ["sources", "acces", "document-en-echec"]],
  [/^\/documents/, ["document-en-echec", "sources", "acces"]],
  [/^\/renommage/, ["renommage"]],
  [/^\/journal/, ["journal"]],
  [/^\/administration\?.*onglet=(espaces|groupes)/, ["acces", "utilisateur"]],
  [/^\/administration\?.*onglet=connexion/, ["annuaire", "code-recuperation"]],
  [/^\/administration\?.*onglet=ia/, ["ia", "donnees-masquees", "recherche-web", "questions-du-jour"]],
  [/^\/administration\?.*onglet=licence/, ["licence", "questions-du-jour"]],
  [/^\/administration\?.*onglet=assistance/, ["equipe"]],
  [/^\/administration/, ["utilisateur", "acces", "code-recuperation", "equipe"]],
  [/^\/parametres\?.*section=connecteurs/, ["mes-comptes", "sources"]],
  [/^\/parametres\?.*section=ordinateur/, ["ordinateur", "mise-a-jour"]],
  [/^\/parametres/, ["mot-de-passe", "ordinateur", "telephone"]],
  [/^\/tableau-de-bord/, ["document-en-echec", "sources"]],
  [/^\/\?.*c=/, ["citations", "reponse-a-revoir", "exporter", "taches"]],
  [/^\//, ["premiers-pas", "que-demander", "mes-documents", "citations"]],
];
const OFTEN = ["mes-documents", "sources", "document-introuvable", "reponse-a-revoir", "questions-du-jour", "utilisateur", "mot-de-passe", "productions", "voix"];

export type Suggestions = { here: HelpEntry[]; often: HelpEntry[] };

/** Proposées à l'ouverture : d'abord l'écran où l'on est, puis les questions les plus courantes. */
export function suggestionsFor(address: string, roles: string[], onPc = false): Suggestions {
  const open = allowed(roles, onPc);
  const pick = (ids: string[]) => ids.map((id) => open.find((e) => e.id === id)).filter((e): e is HelpEntry => !!e);
  const here = pick(SCREENS.find(([r]) => r.test(address))?.[1] ?? []).slice(0, 4);
  return { here, often: pick(OFTEN).filter((e) => !here.includes(e)).slice(0, 5) };
}

const NOISE = new Set(
  ("a ai au aux avec ce ces c comment d dans de des du elle en est et fait faire il ils j je l la le les leur ma me mes mon n ne nos notre ou pas peut peux pour puis qu que quel quelle quels quelles qui quoi " +
    "s sa se ses si son sur t ta te tes ton tout un une vos votre vous y voudrais veux dois faut ragoria bonjour merci svp plait aide aider savoir besoin").split(" "),
);
const words = (text: string) => plain(text).replace(/'/g, " ").split(" ").filter(Boolean);

/** Les fiches qui répondent le mieux, la meilleure d'abord. Une faute de frappe est tolérée. */
export function searchHelp(query: string, roles: string[], onPc = false): HelpEntry[] {
  const asked = words(query).filter((w) => !NOISE.has(w));
  if (!asked.length) return [];
  const whole = ` ${words(query).join(" ")} `;
  const scored = allowed(roles, onPc).map((e, i) => {
    const title = words(e.title);
    const keys = e.keywords.flatMap(words);
    const steps = words(e.steps.join(" "));
    let score = 0;
    let found = 0;
    for (const w of asked) {
      const gain = title.some((x) => x.startsWith(w)) ? 5
        : keys.some((x) => x.startsWith(w)) ? 4
        : title.some((x) => wordHit(w, x)) ? 3
        : keys.some((x) => wordHit(w, x)) ? 2
        : w.length > 3 && steps.some((x) => x.startsWith(w)) ? 1
        : 0; // prettier-ignore
      score += gain;
      found += gain ? 1 : 0;
    }
    // Une tournure entière (« mot de passe », « boîte mail ») vaut mieux que ses mots épars.
    score += 4 * e.keywords.filter((k) => k.includes(" ") && whole.includes(` ${words(k).join(" ")} `)).length;
    return { e, i, score: (score * found) / asked.length };
  });
  scored.sort((a, b) => b.score - a.score || a.i - b.i);
  const best = scored[0]?.score ?? 0;
  return scored.filter((x) => x.score >= Math.max(1.3, best * 0.45)).slice(0, 5).map((x) => x.e);
}

/** Les réglages qui portent ces mots, parmi ceux que la personne peut ouvrir. */
export function settingsFor(query: string, roles: string[]): Setting[] {
  return searchSettings(query, SETTINGS.filter((s) => !s.tab || roles.includes("org_admin"))).slice(0, 3);
}
