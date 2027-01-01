// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Demande de démonstration (ADR-0037) : le visiteur remplit le formulaire, un compte Ragoria lui est
// créé dans l'instance de démonstration, et son identifiant et son mot de passe lui sont remis une fois.
//
// Réglages du projet Vercel (jamais dans le code) :
//   RAGORIA_DEMO_URL                adresse https de la démonstration (aussi utilisée par /demo)
//   RAGORIA_DEMO_SERVICE_LOGIN      compte de service Ragoria (site-demo par défaut)
// Connexion du compte de service : signée par la clé du site (ADR-0077, rien à régler ici ; clé
// publique à donner au serveur, /api/demo-cle), sinon RAGORIA_DEMO_SERVICE_PASSWORD (ancien serveur).
// Facultatifs : RAGORIA_DEMO_JOURS (7), RAGORIA_DEMO_PAR_IP (3 par jour), RAGORIA_DEMO_GROUPE (Démonstration).
import { ajouter, ecrire, lire } from "./_rangement.js";
import { adresseDemo } from "./demo.js";
import { cleSite, signer } from "./_cle-site.js";
import { finVisiteur, json, valider } from "./_prospects.js";

const ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"; // sans 0/O, 1/l/I
const PREFIXE = /^demo-(\d{2})(\d{2})(\d{2})-[a-z0-9]{4}$/;

function reglages() {
  return {
    url: adresseDemo(process.env.RAGORIA_DEMO_URL),
    login: process.env.RAGORIA_DEMO_SERVICE_LOGIN || "site-demo",
    password: process.env.RAGORIA_DEMO_SERVICE_PASSWORD || "",
    jours: Math.max(1, Number(process.env.RAGORIA_DEMO_JOURS) || 7),
    parIp: Math.max(1, Number(process.env.RAGORIA_DEMO_PAR_IP) || 3),
    groupe: process.env.RAGORIA_DEMO_GROUPE || "Démonstration",
  };
}

// Mot de passe facile à lire et à taper sur un téléphone : trois mots courants sans accent et trois chiffres
// (« lagune-mangue-baobab-482 »). 138 mots : plus de 2 milliards de combinaisons, pour un compte de 7 jours
// protégé par le blocage après plusieurs échecs.
const MOTS = (
  "abeille acacia agrume aigle alouette ananas arbre argile atelier avion badge baie balcon bambou banane " +
  "baobab barque bassin bateau bougie boussole branche brique cacao cadre caille calme campagne canard canoe " +
  "carnet carte cascade cerise chalet chameau champ chanson chemin citron coton colline comete corail cuivre " +
  "dauphin delta desert dune ecorce epice etoile falaise fanal farine fenetre figue flamme fleuve foret fougere " +
  "galet gazelle girafe glacier goyave grenier hamac herbe hibou horizon ile jardin jasmin kapok lagune lampe " +
  "lanterne laurier lezard lion livre lotus lune mangue marche melon miel montagne mouette nuage oasis ocean " +
  "olive orange orchidee papaye papillon parasol perle phare piment pirogue plage plume pomme port prairie " +
  "puits racine radeau raisin recif riviere rocher rose sable safran savane sentier soleil source table " +
  "tambour tapis terrasse tigre tortue toucan tresor tulipe vallee vanille verger village voile volcan zebre"
).split(" ");

function motDePasseFacile() {
  const mots = [0, 1, 2].map(() => MOTS[tirage(MOTS.length)]);
  return `${mots.join("-")}-${100 + tirage(900)}`;
}

/** Entier sans biais dans [0, n). */
function tirage(n) {
  const limite = Math.floor(65536 / n) * n;
  for (;;) {
    const v = crypto.getRandomValues(new Uint16Array(1))[0];
    if (v < limite) return v % n;
  }
}

function hasard(n, alphabet = ALPHABET) {
  const octets = crypto.getRandomValues(new Uint8Array(n * 2));
  let s = "";
  for (let i = 0; s.length < n && i < octets.length; i++) {
    // rejet des valeurs qui biaiseraient le tirage
    if (octets[i] < 256 - (256 % alphabet.length)) s += alphabet[octets[i] % alphabet.length];
  }
  return s.length === n ? s : hasard(n, alphabet);
}

async function empreinte(texte) {
  const h = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(texte));
  return [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** Identifiant daté : la date de création permet la désactivation après N jours (ADR-0037). */
export function nouvelIdentifiant(maintenant = new Date()) {
  const d = maintenant.toISOString();
  return `demo-${d.slice(2, 4)}${d.slice(5, 7)}${d.slice(8, 10)}-${hasard(4, "abcdefghijkmnpqrstuvwxyz23456789")}`;
}

/** Le compte de démonstration est-il plus vieux que `jours` ? (identifiants d'un autre format : jamais) */
export function expire(login, jours, maintenant = new Date()) {
  const m = PREFIXE.exec(login);
  if (!m) return false;
  const cree = Date.UTC(2000 + Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return maintenant.getTime() - cree >= jours * 86400000;
}

class Ragoria {
  constructor(url) {
    this.base = `${url}/api/v1`;
    this.jeton = null;
  }

  async appel(chemin, { method = "GET", corps } = {}) {
    const r = await fetch(`${this.base}${chemin}`, {
      method,
      redirect: "manual",
      signal: AbortSignal.timeout(15000),
      headers: {
        "content-type": "application/json",
        ...(this.jeton ? { authorization: `Bearer ${this.jeton}` } : {}),
      },
      body: corps === undefined ? undefined : JSON.stringify(corps),
    });
    const texte = await r.text();
    let donnees = null;
    try {
      donnees = texte ? JSON.parse(texte) : null;
    } catch {
      donnees = null;
    }
    return { statut: r.status, donnees };
  }

  /** Connexion signée par la clé du site (ADR-0077) ; serveur sans cette route : mot de passe. */
  async connexion(login, password) {
    const signee = await this.appel("/auth/site-demo", { method: "POST", corps: signer((await cleSite()).prive, login) });
    if (signee.statut === 200) {
      this.jeton = signee.donnees.access_token;
      return;
    }
    if (signee.statut !== 404 || !password) throw new Error(`connexion signée du site refusée (${signee.statut})`);
    const r = await this.appel("/auth/login", { method: "POST", corps: { login, password } });
    if (r.statut !== 200) throw new Error(`connexion du compte de service refusée (${r.statut})`);
    this.jeton = r.donnees.access_token;
  }

  /** Ajoute l'utilisateur au groupe ; la liste est remplacée en bloc, d'où la relecture. */
  async ajouterAuGroupe(nomGroupe, userId) {
    for (let essai = 0; essai < 4; essai++) {
      const g = await this.appel("/groups");
      const groupe = (g.donnees?.items || []).find((x) => x.name === nomGroupe);
      if (!groupe) throw new Error(`groupe « ${nomGroupe} » absent : lancer preparer-demo-publique.sh`);
      if (groupe.members.includes(userId)) return;
      const r = await this.appel(`/groups/${groupe.id}/members`, {
        method: "PUT",
        corps: [...groupe.members, userId],
      });
      if (r.statut !== 204) throw new Error(`ajout au groupe refusé (${r.statut})`);
    }
    throw new Error("ajout au groupe non confirmé");
  }

  /**
   * Documents du serveur jamais montrés aux visiteurs (ADR-0106). Un serveur d'avant la bibliothèque publique
   * ouvrait ses dossiers au groupe à chaque démarrage : le site retire ces accès. Dès que la bibliothèque existe, le
   * serveur s'en charge lui-même et l'administrateur décide seul de ce qu'il ouvre. Rend le nombre d'espaces fermés.
   */
  async fermerPrives(nomGroupe) {
    const e = await this.appel("/spaces");
    if (e.statut !== 200) throw new Error(`liste des espaces refusée (${e.statut})`);
    const espaces = e.donnees.items;
    if (espaces.some((x) => x.name.startsWith("Bibliothèque"))) return 0;
    const visiteurs = (g) => g.principal_type === "group" && g.name === nomGroupe;
    let n = 0;
    for (const x of espaces.filter((x) => x.grants.some(visiteurs))) {
      const corps = x.grants.filter((g) => !visiteurs(g)).map(({ principal_type, principal_id }) => ({ principal_type, principal_id }));
      const r = await this.appel(`/spaces/${x.id}/grants`, { method: "PUT", corps });
      if (r.statut >= 300) throw new Error(`fermeture d'un espace refusée (${r.statut})`);
      n++;
    }
    return n;
  }

  /** Désactive les comptes de démonstration expirés ; renvoie leur nombre. */
  async menage(jours) {
    const u = await this.appel("/users");
    let n = 0;
    for (const x of u.donnees?.items || []) {
      if (x.status === "active" && expire(x.login, jours)) {
        const r = await this.appel(`/users/${x.id}`, { method: "PATCH", corps: { status: "disabled" } });
        if (r.statut === 204) n++;
      }
    }
    return n;
  }
}

function ipDe(request) {
  return (request.headers.get("x-forwarded-for") || "").split(",")[0].trim() || "inconnue";
}

/**
 * Démonstration momentanément indisponible (serveur arrêté, compte de service refusé…) : la demande
 * n'est jamais perdue. Elle est gardée comme prospect « accès à ouvrir » et le visiteur est prévenu
 * qu'on lui écrit ; l'adresse n'est pas marquée comme servie, il pourra réessayer lui-même.
 */
async function enAttente(request, valeur, cause) {
  const id = crypto.randomUUID();
  const fiche = {
    id,
    ...valeur,
    demande: "demonstration",
    compte: null,
    acces_a_ouvrir: true,
    cause,
    date: new Date().toISOString(),
    pays_detecte: request.headers.get("x-vercel-ip-country") || "",
    ville_detectee: decodeURIComponent(request.headers.get("x-vercel-ip-city") || ""),
  };
  const ok = await ecrire(`prospects/${id}`, fiche, finVisiteur()).then(
    () => true,
    (e) => (console.error("demande-demo, fiche en attente :", e.message), false),
  );
  if (!ok) {
    return json({ message: "La démonstration est momentanément indisponible. Réessayez dans quelques minutes ou écrivez-nous." }, 503);
  }
  return json({ en_attente: true, email: valeur.email }, 202);
}

export async function POST(request) {
  const cfg = reglages();
  if (!cfg.url) {
    return json({ message: "La démonstration en ligne n’est pas encore ouverte. Écrivez-nous pour une démonstration.", ferme: true }, 503);
  }
  let corps;
  try {
    corps = await request.json();
  } catch {
    return json({ message: "Requête invalide." }, 400);
  }
  const v = valider(corps, "Votre accord est nécessaire pour ouvrir un compte de démonstration.");
  if (!v.ok) return json({ message: v.message, champ: v.champ }, 400);

  const jour = new Date().toISOString().slice(0, 10);
  const ip = await empreinte(`${jour}|${ipDe(request)}`);
  // Sans l'espace de stockage, ni limite par connexion ni trace du compte : aucun accès n'est ouvert.
  const cleIp = `demo/ip/${jour}/${ip}`;
  const cleEmail = `demo/emails/${await empreinte(v.valeur.email)}`;
  let deja, ancienne;
  try {
    [deja, ancienne] = await Promise.all([lire(cleIp), lire(cleEmail)]);
  } catch (e) {
    console.error("demande-demo, stockage :", e.message);
    return json({ message: "Les nouveaux accès à la démonstration sont fermés pour le moment. Réessayez plus tard ou écrivez-nous." }, 503);
  }
  if ((deja || 0) >= cfg.parIp) {
    return json({ message: "Trop de demandes depuis cette connexion aujourd’hui. Réessayez demain ou écrivez-nous." }, 429);
  }
  // Une adresse = un compte par serveur de démonstration. Un compte ouvert sur un ancien serveur
  // (trace sans « serveur » ou avec un autre) ou expiré n'existe plus : on en ouvre un nouveau.
  if (ancienne && ancienne.serveur === cfg.url && !expire(ancienne.login || "", cfg.jours)) {
    return json(
      { message: "Un compte de démonstration a déjà été ouvert pour cette adresse. Écrivez-nous si vous avez perdu vos accès.", champ: "email" },
      409,
    );
  }

  const r = new Ragoria(cfg.url);
  const sante = await r.appel("/admin/health").catch(() => ({ statut: 0 }));
  if (sante.statut !== 200) return enAttente(request, v.valeur, `serveur injoignable (${sante.statut})`);

  let login;
  let password;
  let courriel = false;
  let entree = null;
  try {
    await r.connexion(cfg.login, cfg.password);
    await r.fermerPrives(cfg.groupe); // avant tout : pas de compte ouvert sur des documents privés
    let cree = null;
    for (let essai = 0; essai < 3 && !cree; essai++) {
      login = nouvelIdentifiant();
      password = motDePasseFacile();
      const u = await r.appel("/users", {
        method: "POST",
        // Courriel « Vos accès à la démonstration » (ADR-0075) : identifiant et lien pour choisir son mot de
        // passe, envoyé par Ragoria si sa messagerie est réglée ; le mot de passe n'y figure jamais.
        corps: { login, display_name: v.valeur.nom, email: v.valeur.email, password, roles: ["user"], demo_days: cfg.jours },
      });
      if (u.statut === 201) {
        cree = u.donnees.id;
        courriel = u.donnees.welcome === "queued";
      }
      else if (u.statut !== 409) throw new Error(`création du compte refusée (${u.statut})`);
    }
    if (!cree) throw new Error("identifiant indisponible");
    await r.ajouterAuGroupe(cfg.groupe, cree);
    // Lien d'accès à usage unique (ADR-0082) : le visiteur entre sans recopier ses identifiants. Un serveur
    // plus ancien ne le connaît pas (404) : les identifiants restent le moyen d'entrer.
    try {
      const t = await r.appel("/auth/entry-tickets", { method: "POST", corps: { user_id: cree } });
      if (t.statut === 201 && typeof t.donnees?.ticket === "string") entree = t.donnees.ticket;
    } catch (e) {
      console.error("demande-demo, lien d’accès :", e.message);
    }
  } catch (e) {
    console.error("demande-demo :", e.message);
    return enAttente(request, v.valeur, e.message);
  }

  // Traces (sans mot de passe) : adresse déjà servie, compteur de l'adresse IP, fiche du visiteur.
  const id = crypto.randomUUID();
  const date = new Date().toISOString();
  const dans = (jours) => Date.now() + jours * 86400e3;
  await Promise.allSettled([
    ecrire(cleEmail, { login, serveur: cfg.url, date }, { fin: dans(cfg.jours + 1) }),
    ajouter(cleIp, dans(2)),
    ecrire(`prospects/${id}`, {
      id,
      ...v.valeur,
      demande: "demonstration",
      compte: login,
      date,
      pays_detecte: request.headers.get("x-vercel-ip-country") || "",
      ville_detectee: decodeURIComponent(request.headers.get("x-vercel-ip-city") || ""),
    }, finVisiteur()),
  ]);

  // Désactivation des comptes expirés, au plus une fois par heure.
  try {
    if (await ecrire(`demo/menage/${date.slice(0, 13)}`, true, { neuf: true, fin: dans(1) })) await r.menage(cfg.jours);
  } catch (e) {
    console.error("demande-demo, ménage :", e.message);
  }

  return json({ login, password, jours: cfg.jours, url: "/demo", courriel, ...(entree ? { entree } : {}) }, 201);
}

/** Ouvert dans un navigateur : rien à voir. Au passage, au plus une fois par heure, la fermeture est revérifiée. */
export async function GET() {
  const cfg = reglages();
  try {
    if (cfg.url && (await ecrire(`demo/fermeture/${new Date().toISOString().slice(0, 13)}`, true, { neuf: true, fin: Date.now() + 86400e3 }))) {
      const r = new Ragoria(cfg.url);
      await r.connexion(cfg.login, cfg.password);
      console.log("demande-demo, espaces fermés aux visiteurs :", await r.fermerPrives(cfg.groupe));
    }
  } catch (e) {
    console.error("demande-demo, fermeture :", e.message);
  }
  return json({ message: "Utilisez le formulaire du site." }, 405, { allow: "POST" });
}
