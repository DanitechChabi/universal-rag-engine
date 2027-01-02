// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/**
 * Index des réglages (ADR-0057) : chaque réglage a une seule place, dans une famille
 * et un onglet, et se retrouve par ses mots à lui ou par ceux de l'utilisateur.
 */
import { plain } from "./help";

export type Family = "personnes" | "documents" | "assistant" | "systeme" | "compte";

export const FAMILIES: { id: Family; label: string }[] = [
  { id: "personnes", label: "Personnes" },
  { id: "documents", label: "Documents" },
  { id: "assistant", label: "Assistant" },
  { id: "systeme", label: "Système" },
  { id: "compte", label: "Paramètres" },
];

/** Onglets de l'administration, rangés par famille (dans l'ordre d'affichage). */
export const ADMIN_TABS: { id: string; key: "users" | "groups" | "identities" | "signIn" | "spaces" | "settings" | "ai" | "jobs" | "backups" | "license" | "api" | "assistance"; family: Family }[] = [
  { id: "utilisateurs", key: "users", family: "personnes" },
  { id: "groupes", key: "groups", family: "personnes" },
  { id: "correspondances", key: "identities", family: "personnes" },
  { id: "connexion", key: "signIn", family: "personnes" },
  { id: "espaces", key: "spaces", family: "documents" },
  { id: "parametres", key: "settings", family: "documents" },
  { id: "ia", key: "ai", family: "assistant" },
  { id: "taches", key: "jobs", family: "systeme" },
  { id: "sauvegardes", key: "backups", family: "systeme" },
  { id: "licence", key: "license", family: "systeme" },
  { id: "api", key: "api", family: "systeme" },
  { id: "assistance", key: "assistance", family: "systeme" },
];

export type Setting = {
  /** Identifiant stable : l'élément visé porte l'id `reglage-<id>`. */
  id: string;
  title: string;
  hint: string;
  family: Family;
  /** Onglet de l'administration ; absent pour « Mon compte ». */
  tab?: string;
  /** Synonymes et mots de l'utilisateur (sans souci d'accents). */
  words: string;
};

export const SETTINGS: Setting[] = [
  { id: "comptes", family: "personnes", tab: "utilisateurs", title: "Comptes des utilisateurs", hint: "Rôles, désactivation, code pour un mot de passe oublié", words: "utilisateur collegue compte role admin desactiver suspendre code recuperation liste personnes" },
  { id: "nouvel-utilisateur", family: "personnes", tab: "utilisateurs", title: "Créer un utilisateur", hint: "Identifiant, nom, mot de passe provisoire, rôle", words: "ajouter inviter nouveau compte identifiant creer embaucher" },
  { id: "groupes", family: "personnes", tab: "groupes", title: "Groupes", hint: "Une équipe, un service : les mêmes accès en une fois", words: "groupe equipe service membres departement" },
  { id: "correspondances", family: "personnes", tab: "correspondances", title: "Comptes liés", hint: "Le même collègue dans vos logiciels de documents", words: "identite externe correspondance relier lier alfresco m-files sharepoint drive droits origine" },
  { id: "import-csv", family: "personnes", tab: "correspondances", title: "Importer des correspondances (CSV)", hint: "Relier beaucoup de comptes d'un coup", words: "csv fichier import tableur excel masse" },
  { id: "sso", family: "personnes", tab: "connexion", title: "Annuaire de l'entreprise (SSO)", hint: "Connexion unique avec Entra ID, Okta, Keycloak…", words: "sso annuaire entreprise openid oidc entra azure microsoft okta keycloak authentification unique federation" },
  { id: "scim", family: "personnes", tab: "connexion", title: "Provisionnement automatique (SCIM)", hint: "L'annuaire crée et désactive les comptes", words: "scim provisionnement annuaire synchronisation comptes automatique depart arrivee entra okta jeton" },
  { id: "google", family: "personnes", tab: "connexion", title: "Connexion avec Google", hint: "Se connecter avec son compte Google, domaines autorisés", words: "google gmail workspace oauth sso domaine drive connexion" },
  { id: "github", family: "personnes", tab: "connexion", title: "Connexion avec GitHub", hint: "Se connecter avec son compte GitHub", words: "github oauth sso connexion" },
  { id: "recuperation", family: "personnes", tab: "connexion", title: "Mot de passe oublié", hint: "Proposer la récupération sur l'écran de connexion", words: "mot de passe oublie recuperation code consigne reinitialiser perdu" },
  { id: "courriels", family: "personnes", tab: "connexion", title: "Courriels automatiques", hint: "Bienvenue, mot de passe oublié, identifiants de démonstration", words: "courriel email mail smtp serveur bienvenue mot de passe oublie reinitialisation lien demo envoi gmail expediteur" },
  { id: "connecteurs-lien", family: "personnes", tab: "connexion", title: "Connexion des connecteurs en un clic", hint: "Applications Notion, Microsoft 365 et Google Drive", words: "connecteur notion microsoft 365 sharepoint onedrive google drive lien clic oauth application consentement relier brancher" },
  { id: "espaces", family: "documents", tab: "espaces", title: "Accès aux documents", hint: "Qui voit quels documents", words: "espace droits permissions acces partage confidentialite qui voit autoriser" },
  { id: "depot", family: "documents", tab: "parametres", title: "Dépôt de documents personnels", hint: "« Mes documents » : nombre et taille des fichiers", words: "mes documents depot upload televerser deposer quota taille fichier personnel" },
  { id: "partage", family: "documents", tab: "parametres", title: "Partage d'un site par un lien", hint: "Qui peut envoyer une page hors de l'organisation, et les liens ouverts", words: "partager partage lien url site page web envoyer publier externe client dehors lien public arreter" },
  { id: "conservation", family: "documents", tab: "parametres", title: "Durées de conservation", hint: "Effacement automatique des conversations et du journal", words: "conservation retention effacer purge supprimer conversations journal audit rgpd jours historique" },
  { id: "choix-ia", family: "assistant", tab: "ia", title: "Choisir son IA", hint: "L'IA en ligne, celle de cet ordinateur, ou votre propre compte", words: "ia intelligence artificielle choisir hors ligne sans connexion local ordinateur prive confidentialite installer modele compte mistral gemini openai chatgpt claude groq openrouter cle" },
  { id: "politique-ia", family: "assistant", tab: "ia", title: "Règles d'envoi à l'extérieur", hint: "Ce qui peut partir vers une IA en ligne", words: "ia politique externe cloud hybride envoi confidentialite serveur autorisation" },
  { id: "ia-code", family: "assistant", tab: "ia", title: "IA pour le code", hint: "Une IA choisie pour écrire les scripts et les sites", words: "code programmation script site web developpeur developper logiciel ia dediee modele compte mistral claude openai python javascript html" },
  { id: "donnees-masquees", family: "assistant", tab: "ia", title: "Données personnelles", hint: "Noms, téléphones et comptes cachés à l'IA en ligne", words: "masquer masquage cacher anonymiser anonyme donnees personnelles confidentiel confidentialite rgpd apdp nom telephone vie privee secret" },
  { id: "recherche-web", family: "assistant", tab: "ia", title: "Recherche sur internet", hint: "Chercher en ligne quand les documents ne suffisent pas", words: "web internet en ligne recherche google navigateur" },
  { id: "reponses", family: "assistant", tab: "ia", title: "Qualité des réponses", hint: "Extraits lus, texte mal reconnu, questions au journal", words: "reponse qualite extraits passages reconstitution ocr scan manuscrit journal questions precision" },
  { id: "modeles", family: "assistant", tab: "ia", title: "Modèles d'IA", hint: "Lesquels répondent, dans quel ordre", words: "modele llm priorite ordre" },
  { id: "fournisseurs", family: "assistant", tab: "ia", title: "Fournisseurs d'IA", hint: "Serveurs d'IA et clés d'accès", words: "fournisseur cle api serveur endpoint adresse ollama" },
  { id: "plafonds", family: "assistant", tab: "ia", title: "Plafonds de dépense", hint: "Limites par jour et par mois", words: "plafond budget cout argent limite jetons tokens quota depense" },
  { id: "consommation", family: "assistant", tab: "ia", title: "Consommation de l'IA", hint: "Appels et coût du mois", words: "consommation usage cout facture mois appels statistiques" },
  { id: "etat", family: "systeme", tab: "taches", title: "État de Ragoria", hint: "Tout va bien ? Réparer en un geste", words: "etat sante reparer reparation panne probleme marche plus bloque casse lent disque place espace index retrouvable verifier diagnostic" },
  { id: "activite", family: "systeme", tab: "taches", title: "Activité", hint: "Lecture des documents en cours, relance des échecs", words: "activite taches jobs indexation lecture echec erreur relancer file attente" },
  { id: "sauvegardes", family: "systeme", tab: "sauvegardes", title: "Sauvegardes", hint: "Dernière sauvegarde et vérification", words: "sauvegarde backup restauration copie securite donnees" },
  { id: "licence", family: "systeme", tab: "licence", title: "Licence", hint: "Votre abonnement et sa date de fin", words: "licence abonnement expiration validite contrat" },
  { id: "activer-licence", family: "systeme", tab: "licence", title: "Activer une licence", hint: "Importer le fichier de licence reçu", words: "activer licence fichier importer cle renouveler" },
  { id: "api", family: "systeme", tab: "api", title: "API Ragoria", hint: "Offre, quota du mois et adresse de l'API", words: "api developpeur integration logiciel application quota offre requetes curl rest" },
  { id: "cles-api", family: "systeme", tab: "api", title: "Clés d'API", hint: "Brancher vos propres logiciels, révoquer une clé", words: "cle api token jeton developpeur integration revoquer brancher logiciel application" },
  { id: "ecrire-equipe", family: "systeme", tab: "assistance", title: "Écrire à l'équipe Ragoria", hint: "Une personne répond sous 24 heures", words: "assistance aide support contact contacter joindre ecrire equipe archivexa service client question probleme panne bug telephone whatsapp courriel demande ticket suivi" },
  { id: "partage-etat", family: "systeme", tab: "assistance", title: "Partager l'état de l'installation", hint: "L'équipe voit ce qui est arrêté ; éteint par défaut", words: "assistance etat technique partager equipe accord consentement poste ordinateur version memoire suivi surveillance telemetrie confidentialite" },
  { id: "liens-partages", family: "compte", title: "Mes liens partagés", hint: "Copier, prolonger ou arrêter un lien envoyé", words: "lien partage partager site page envoye arreter prolonger copier mes liens" },
  { id: "preferences", family: "compte", title: "Comment l'assistant vous répond", hint: "Longueur, présentation, ton, niveau : pour vous seul", words: "preferences personnalisation personnaliser longueur courte detaillee presentation listes paragraphes ton style chaleureux direct niveau simple expert jargon" },
  { id: "agent-defaut", family: "compte", title: "Mon agent par défaut", hint: "L'agent de chaque nouvelle conversation", words: "agent defaut accueil assistant choisir nouvelle conversation" },
  { id: "theme", family: "compte", title: "Thème clair ou sombre", hint: "Apparence de Ragoria sur cet appareil", words: "theme apparence clair sombre nuit couleur mode" },
  { id: "fenetre", family: "compte", title: "La fenêtre Ragoria pour Windows", hint: "Raccourci clavier, rappels, ouverture avec Windows, mises à jour", words: "version mise a jour nouvelle telecharger windows bureau ordinateur raccourci clavier touches rappel notification echeance demarrage demarrer fenetre application explorateur" },
  { id: "mot-de-passe", family: "compte", title: "Changer mon mot de passe", hint: "Ferme vos autres sessions", words: "mot de passe changer modifier securite" },
  { id: "mes-comptes", family: "compte", title: "Mes comptes", hint: "Boîte mail, Nextcloud", words: "courriel mail email gmail yahoo icloud imap messagerie nextcloud owncloud webdav relier connecter" },
  { id: "drive", family: "compte", title: "Mon Google Drive", hint: "Ajouter vos fichiers Drive à vos documents", words: "google drive synchronisation fichiers connecter" },
];

export const familyLabel = (f: Family) => FAMILIES.find((x) => x.id === f)?.label ?? f;

/** Adresse d'un réglage : l'onglet de l'administration ou « Mon compte ». */
export function settingHref(s: Setting): string {
  return s.tab ? `/administration?onglet=${s.tab}&reglage=${s.id}` : `/parametres?reglage=${s.id}`;
}

/** Distance d'édition (lettre en plus, en moins, changée ou deux lettres inversées). */
function distance(a: string, b: string): number {
  const d: number[][] = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)]);
  for (let j = 1; j <= b.length; j++) d[0][j] = j;
  for (let i = 1; i <= a.length; i++)
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
    }
  return d[a.length][b.length];
}

/** Le mot cherché commence un mot du texte (ou s'en approche à une lettre près). */
export function wordHit(token: string, word: string): boolean {
  if (word.startsWith(token)) return true;
  // Une faute tolérée à partir de 4 lettres, deux à partir de 8 ; comparée au début du mot.
  if (token.length < 4) return false;
  const allowed = token.length >= 8 ? 2 : 1;
  return [token.length - 1, token.length, token.length + 1].some((n) => n <= word.length && distance(token, word.slice(0, n)) <= allowed);
}

const words = (text: string) => plain(text).split(" ").filter(Boolean);
const STOP = new Set(["de", "du", "des", "la", "le", "les", "l", "d", "un", "une", "et", "a", "au", "aux", "en", "mon", "ma", "mes", "pour"]);

/** Réglages qui contiennent tous les mots cherchés, les plus pertinents d'abord. */
export function searchSettings(query: string, list: Setting[] = SETTINGS): Setting[] {
  const tokens = words(query.replace(/'/g, " ")).filter((t) => !STOP.has(t));
  if (!tokens.length) return [];
  const scored: { s: Setting; score: number; i: number }[] = [];
  list.forEach((s, i) => {
    const title = words(s.title.replace(/'/g, " "));
    const family = words(familyLabel(s.family));
    const rest = words(`${s.hint} ${s.words}`.replace(/'/g, " "));
    let score = 0;
    for (const t of tokens) {
      if (title.some((w) => w.startsWith(t))) score += 6;
      else if (title.some((w) => wordHit(t, w))) score += 4;
      else if (rest.some((w) => w.startsWith(t))) score += 3;
      else if (family.some((w) => w.startsWith(t))) score += 2;
      else if (rest.some((w) => wordHit(t, w))) score += 1;
      else return;
    }
    if (plain(s.title).startsWith(tokens.join(" "))) score += 5;
    scored.push({ s, score, i });
  });
  return scored.sort((a, b) => b.score - a.score || a.i - b.i).map((x) => x.s);
}

/** Découpe un titre en morceaux, ceux qui répondent à la recherche étant marqués. */
export function highlight(title: string, query: string): { text: string; hit: boolean }[] {
  const tokens = words(query.replace(/'/g, " ")).filter((t) => !STOP.has(t));
  return title
    .split(/(\s+|[’'])/)
    .filter((p) => p !== "")
    .map((p) => {
      const w = plain(p).trim();
      return { text: p, hit: !!w && tokens.some((t) => w.startsWith(t) || (t.length >= 4 && wordHit(t, w))) };
    });
}
