// Demande de démonstration (ADR-0037) : le visiteur remplit le formulaire, un compte Ragoria lui est
// créé dans l'instance de démonstration, et ses accès partent par e-mail (_mail.js). Sans messagerie
// réglée, ou si l'envoi échoue, ils s'affichent une fois à l'écran. « Renvoyer mes accès » tire un
// nouveau mot de passe (code de récupération émis par le compte de service) et l'envoie à la même adresse.
//
// Réglages du projet Vercel (jamais dans le code) :
//   RAGORIA_DEMO_URL                adresse https de la démonstration (aussi utilisée par /demo ; à défaut, relais public)
//   RAGORIA_DEMO_SERVICE_LOGIN      compte de service Ragoria (infrastructure/scripts/preparer-demo-publique.sh)
//   RAGORIA_DEMO_SERVICE_PASSWORD   son mot de passe (réglage « Sensitive »)
// Facultatifs : RAGORIA_DEMO_JOURS (7), RAGORIA_DEMO_PAR_IP (3 par jour), RAGORIA_DEMO_GROUPE (Démonstration).
import { exists, listPage, putPrivate, readPrivateJson } from "./_blob.js";
import { demoAllumee } from "./demo.js";
import { envoyerAcces, masquer } from "./_mail.js";
import { json, valider } from "./_prospects.js";

const ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"; // sans 0/O, 1/l/I
const PREFIXE = /^demo-(\d{2})(\d{2})(\d{2})-[a-z0-9]{4}$/;

function reglages() {
  return {
    login: process.env.RAGORIA_DEMO_SERVICE_LOGIN || "",
    password: process.env.RAGORIA_DEMO_SERVICE_PASSWORD || "",
    jours: Math.max(1, Number(process.env.RAGORIA_DEMO_JOURS) || 7),
    parIp: Math.max(1, Number(process.env.RAGORIA_DEMO_PAR_IP) || 3),
    groupe: process.env.RAGORIA_DEMO_GROUPE || "Démonstration",
  };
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

  async connexion(login, password) {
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

  /** Nouveau mot de passe pour un compte existant : code à usage unique, puis réinitialisation. */
  async nouveauMotDePasse(userId, login, password) {
    const c = await this.appel(`/users/${userId}/password-reset`, { method: "POST", corps: {} });
    if (c.statut !== 201) throw new Error(`code de récupération refusé (${c.statut})`);
    const r = await this.appel("/auth/reset-password", {
      method: "POST",
      corps: { login, code: c.donnees.code, new_password: password },
    });
    if (r.statut !== 204) throw new Error(`réinitialisation refusée (${r.statut})`);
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

const FERMEE = { message: "La démonstration est arrêtée pour le moment. Écrivez-nous : nous l'ouvrons pour vous.", ferme: true };
const EMAIL = /^[^\s@<>()[\]\\,;:"]{1,64}@[^\s@<>()[\]\\,;:"]+\.[A-Za-z]{2,24}$/;

/** Date de fin du compte, à partir de la date portée par l'identifiant (demo-AAMMJJ-xxxx). */
function finDuCompte(login, jours) {
  const m = PREFIXE.exec(login);
  const d = m ? Date.UTC(2000 + Number(m[1]), Number(m[2]) - 1, Number(m[3])) : Date.now();
  return new Date(d + jours * 86400000);
}

/** Trace d'une adresse déjà servie, ou null. */
async function lireTrace(cle) {
  const fiche = (await listPage(cle)).blobs?.find((b) => b.pathname === cle);
  return fiche ? readPrivateJson(fiche.url) : null;
}

/** Compteur par jour dans le stockage privé ; renvoie false si la limite est atteinte. */
async function compter(prefixe, limite) {
  const p = await listPage(prefixe);
  if ((p.blobs || []).length >= limite) return false;
  await putPrivate(`${prefixe}${crypto.randomUUID()}.json`, "{}");
  return true;
}

/** Renvoi des accès : réponse identique que l'adresse soit connue ou non (rien n'est dévoilé). */
async function renvoyer(corps, request, cfg) {
  const email = typeof corps.email === "string" ? corps.email.trim().toLowerCase() : "";
  if (!EMAIL.test(email)) return json({ message: "Adresse électronique invalide.", champ: "email" }, 400);
  const neutre = json({ envoye: true, a: masquer(email), renvoi: true }, 200);
  const jour = new Date().toISOString().slice(0, 10);
  const ip = await empreinte(`${jour}|${ipDe(request)}`);
  if (!(await compter(`demo/renvoi-ip/${jour}/${ip}/`, 5))) {
    return json({ message: "Trop de demandes depuis cette connexion aujourd'hui. Réessayez demain." }, 429);
  }
  const h = await empreinte(email);
  const trace = await lireTrace(`demo/emails/${h}.json`);
  if (!trace?.login) return neutre;
  const url = await demoAllumee();
  if (!url) return json(FERMEE, 503);
  if (trace.serveur !== url || expire(trace.login, cfg.jours)) {
    return json({ message: "Ce compte n'est plus actif. Remplissez à nouveau le formulaire pour en ouvrir un nouveau.", perime: true }, 410);
  }
  if (!(await compter(`demo/renvoi/${jour}/${h}/`, 2))) {
    return json({ message: "Vos accès ont déjà été renvoyés deux fois aujourd'hui. Regardez aussi dans les courriers indésirables." }, 429);
  }
  const r = new Ragoria(url);
  const password = hasard(16);
  try {
    await r.connexion(cfg.login, cfg.password);
    let id = trace.id;
    if (!id) {
      const u = await r.appel("/users");
      id = (u.donnees?.items || []).find((x) => x.login === trace.login)?.id;
    }
    if (!id) return neutre;
    await r.nouveauMotDePasse(id, trace.login, password);
  } catch (e) {
    console.error("renvoi des accès :", e.message);
    return json({ message: "Le renvoi a échoué. Réessayez dans un instant ou écrivez-nous." }, 502);
  }
  const ok = await envoyerAcces({
    email, nom: trace.nom || "", login: trace.login, password, jours: cfg.jours,
    expire: finDuCompte(trace.login, cfg.jours), renvoi: true,
  });
  if (!ok) return json({ message: "L'envoi du mail a échoué. Écrivez-nous : nous vous renvoyons vos accès." }, 502);
  return neutre;
}

export async function POST(request) {
  // APERÇU SEULEMENT (branche claude/apercu-demo-ecrans, jamais en production) : réponse simulée.
  const corps = await request.json().catch(() => ({}));
  await new Promise((r) => setTimeout(r, 2600));
  const ecran = String(corps.email || "").includes("+ecran");
  const fin = new Date(Date.now() + 7 * 864e5).toISOString().slice(0, 10);
  const json = (o) => new Response(JSON.stringify(o), { headers: { "content-type": "application/json" } });
  if (corps.renvoyer) return json({ envoye: true, renvoi: true, a: "t••••••@gmail.com" });
  if (ecran) return json({ envoye: false, login: "demo-261213-k7q2", password: "Vh3mQ8rT2xLp", jours: 7, fin, url: "/demo" });
  return json({ envoye: true, a: "t••••••@gmail.com", login: "demo-261213-k7q2", jours: 7, fin, url: "/demo" });
}

export async function POST_REEL(request) {
  const cfg = reglages();
  if (!cfg.login || !cfg.password) {
    return json({ message: "La démonstration en ligne n'est pas encore ouverte. Écrivez-nous pour une démonstration.", ferme: true }, 503);
  }
  let corps;
  try {
    corps = await request.json();
  } catch {
    return json({ message: "Requête invalide." }, 400);
  }
  if (corps && corps.renvoyer === true) return renvoyer(corps, request, cfg);

  const v = valider(corps, "Votre accord est nécessaire pour ouvrir un compte de démonstration.");
  if (!v.ok) return json({ message: v.message, champ: v.champ }, 400);

  const jour = new Date().toISOString().slice(0, 10);
  const ip = await empreinte(`${jour}|${ipDe(request)}`);
  const parIp = await listPage(`demo/ip/${jour}/${ip}/`);
  if ((parIp.blobs || []).length >= cfg.parIp) {
    return json({ message: "Trop de demandes depuis cette connexion aujourd'hui. Réessayez demain ou écrivez-nous." }, 429);
  }
  const url = await demoAllumee();
  if (!url) return json(FERMEE, 503);

  // Une adresse = un compte par serveur de démonstration. Un compte ouvert sur un ancien serveur
  // (trace sans « serveur » ou avec un autre) n'existe plus : on en ouvre un nouveau.
  const cleEmail = `demo/emails/${await empreinte(v.valeur.email)}.json`;
  const ancienne = await lireTrace(cleEmail);
  if (ancienne && ancienne.serveur === url && !expire(ancienne.login, cfg.jours)) {
    return json(
      { message: "Un compte de démonstration existe déjà pour cette adresse.", champ: "email", existe: true },
      409,
    );
  }
  const r = new Ragoria(url);

  let login;
  let password;
  let cree = null;
  try {
    await r.connexion(cfg.login, cfg.password);
    for (let essai = 0; essai < 3 && !cree; essai++) {
      login = nouvelIdentifiant();
      password = hasard(16);
      const u = await r.appel("/users", {
        method: "POST",
        corps: { login, display_name: v.valeur.nom, email: v.valeur.email, password, roles: ["user"] },
      });
      if (u.statut === 201) cree = u.donnees.id;
      else if (u.statut !== 409) throw new Error(`création du compte refusée (${u.statut})`);
    }
    if (!cree) throw new Error("identifiant indisponible");
    await r.ajouterAuGroupe(cfg.groupe, cree);
  } catch (e) {
    console.error("demande-demo :", e.message);
    return json({ message: "La création du compte a échoué. Réessayez dans un instant ou écrivez-nous." }, 502);
  }

  const envoye = await envoyerAcces({
    email: v.valeur.email, nom: v.valeur.nom, login, password, jours: cfg.jours, expire: finDuCompte(login, cfg.jours),
  });

  // Traces (sans mot de passe) : adresse déjà servie, compteur de l'adresse IP, fiche du visiteur.
  const id = crypto.randomUUID();
  const date = new Date().toISOString();
  await Promise.allSettled([
    putPrivate(cleEmail, JSON.stringify({ login, id: cree, nom: v.valeur.nom, serveur: url, date }), "application/json", { remplacer: true }),
    putPrivate(`demo/ip/${jour}/${ip}/${id}.json`, "{}"),
    putPrivate(
      `prospects/${id}.json`,
      JSON.stringify(
        {
          id,
          ...v.valeur,
          demande: "demonstration",
          compte: login,
          acces_envoyes_par_mail: envoye,
          date,
          pays_detecte: request.headers.get("x-vercel-ip-country") || "",
          ville_detectee: decodeURIComponent(request.headers.get("x-vercel-ip-city") || ""),
        },
        null,
        1,
      ),
    ),
  ]);

  // Désactivation des comptes expirés, au plus une fois par heure.
  const heure = `demo/menage/${date.slice(0, 13)}.json`;
  try {
    if (!(await exists(heure))) {
      const n = await r.menage(cfg.jours);
      await putPrivate(heure, JSON.stringify({ desactives: n }));
    }
  } catch (e) {
    console.error("demande-demo, ménage :", e.message);
  }

  const fin = finDuCompte(login, cfg.jours).toISOString().slice(0, 10);
  if (envoye) return json({ envoye: true, a: masquer(v.valeur.email), login, jours: cfg.jours, fin, url: "/demo" }, 201);
  return json({ envoye: false, login, password, jours: cfg.jours, fin, url: "/demo" }, 201);
}

export function GET() {
  return json({ message: "Utilisez le formulaire du site." }, 405, { allow: "POST" });
}
