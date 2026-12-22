// Relais de connexion (ADR-0096) : Archivexa déclare UNE fois son application chez Microsoft, Google,
// Dropbox, Notion et Slack ; toutes les installations de Ragoria ont alors un bouton « Relier », sans rien
// déclarer elles-mêmes.
//
// Le relais ne garde rien : ni jeton, ni document, ni adresse de courriel. Il n'est qu'un passage.
//   1. départ  : l'installation envoie la personne ici, avec l'empreinte d'un secret qu'elle garde ;
//   2. accord  : la personne accepte chez le fournisseur, qui la ramène ici ;
//   3. billet  : elle repart vers SON Ragoria avec un billet scellé, valable trois minutes ;
//   4. échange : l'installation présente le billet ET son secret, et reçoit le jeton de serveur à serveur.
// Un billet volé ne sert à rien sans le secret, et aucun jeton ne passe jamais par une adresse web.
// Les secrets des applications restent dans les réglages Vercel ; ils ne sont dans aucune installation.
import crypto from "node:crypto";
import { listPage, putPrivate, readPrivateJson } from "./_blob.js";

export const ETAT_S = 15 * 60;
export const BILLET_S = 3 * 60;
const CLE = "connexion/cle.json";
// Seule page de Ragoria où une personne peut être ramenée.
const RETOUR = "/api/v1/connexion/retour";
// Adresse déclarée chez les fournisseurs : fixe, quel que soit le nom par lequel le site est ouvert.
export const ORIGINE = "https://ragoria.vercel.app";
// Serveurs tenus par Archivexa. Les autres sont montrés à la personne avant de partir (page « C'est bien vous ? »).
const HOTES = ["ragoria-demo.vercel.app", "ragoria.go.altare.global"];
const COOKIE = "__Host-ragoria-connexion";

const MS = "https://login.microsoftonline.com/common/oauth2/v2.0";
const FOURNISSEURS = {
  microsoft: { autoriser: `${MS}/authorize`, jeton: `${MS}/token`, secret: true },
  google: { autoriser: "https://accounts.google.com/o/oauth2/v2/auth", jeton: "https://oauth2.googleapis.com/token", secret: true },
  dropbox: { autoriser: "https://www.dropbox.com/oauth2/authorize", jeton: "https://api.dropboxapi.com/oauth2/token", secret: false },
  notion: { autoriser: "https://api.notion.com/v1/oauth/authorize", jeton: "https://api.notion.com/v1/oauth/token", secret: true },
  slack: { autoriser: "https://slack.com/oauth/v2/authorize", jeton: "https://slack.com/api/oauth.v2.access", secret: true },
};
const G = "https://www.googleapis.com/auth";
const GRAPH = "https://graph.microsoft.com";
// Lecture seule partout : aucune de ces autorisations ne permet d'écrire, d'envoyer ni de supprimer.
export const SERVICES = {
  outlook: { nom: "Outlook", fournisseur: "microsoft", lit: "vos courriels", portees: ["offline_access", `${GRAPH}/User.Read`, `${GRAPH}/Mail.Read`] },
  onedrive: { nom: "OneDrive", fournisseur: "microsoft", lit: "vos fichiers OneDrive", portees: ["offline_access", `${GRAPH}/User.Read`, `${GRAPH}/Files.Read`] },
  sharepoint: { nom: "SharePoint", fournisseur: "microsoft", lit: "les sites SharePoint que vous suivez", portees: ["offline_access", `${GRAPH}/User.Read`, `${GRAPH}/Sites.Read.All`] },
  gmail: { nom: "Gmail", fournisseur: "google", lit: "vos courriels", portees: ["openid", "email", `${G}/gmail.readonly`] },
  google_drive: { nom: "Google Drive", fournisseur: "google", lit: "vos fichiers Google Drive", portees: ["openid", "email", `${G}/drive.readonly`] },
  google_workspace: {
    nom: "Google Workspace", fournisseur: "google", lit: "les fichiers partagés et l'annuaire de votre organisation",
    portees: ["openid", "email", `${G}/drive.readonly`, `${G}/admin.directory.user.readonly`, `${G}/admin.directory.group.readonly`, `${G}/admin.directory.group.member.readonly`],
  },
  dropbox: { nom: "Dropbox", fournisseur: "dropbox", lit: "vos fichiers Dropbox", portees: ["account_info.read", "files.metadata.read", "files.content.read"] },
  notion: { nom: "Notion", fournisseur: "notion", lit: "les pages que vous choisirez", portees: [] },
  slack: {
    nom: "Slack", fournisseur: "slack", lit: "les canaux où vous inviterez Ragoria",
    portees: ["channels:read", "channels:history", "groups:read", "groups:history", "users:read", "users:read.email"],
  },
};

/** Identifiant et secret de l'application chez ce fournisseur, ou null si elle n'est pas déclarée. */
export function application(fournisseur) {
  const f = fournisseur.toUpperCase();
  const id = (process.env[`RAGORIA_CONNEXION_${f}_ID`] || "").trim();
  const secret = (process.env[`RAGORIA_CONNEXION_${f}_SECRET`] || "").trim();
  if (!id || (FOURNISSEURS[fournisseur].secret && !secret)) return null;
  return { id, secret };
}

export const disponibles = () => Object.keys(SERVICES).filter((s) => application(SERVICES[s].fournisseur));

// ------------------------------------------------------------------ sceau (AES-256-GCM, clé tirée par le site)

let cleEnMemoire = null;

async function cle() {
  if (cleEnMemoire) return cleEnMemoire;
  const lire = async () => {
    const b = (await listPage(CLE)).blobs?.find((x) => x.pathname === CLE);
    return b ? readPrivateJson(b.url) : null;
  };
  let fiche = await lire();
  if (!fiche) {
    const nouvelle = { cle: crypto.randomBytes(32).toString("base64"), date: new Date().toISOString() };
    try {
      await putPrivate(CLE, JSON.stringify(nouvelle)); // sans remplacement : une seule clé, même en concurrence
      fiche = nouvelle;
    } catch {
      fiche = await lire();
      if (!fiche) throw new Error("clé du relais impossible à enregistrer");
    }
  }
  cleEnMemoire = Buffer.from(fiche.cle, "base64");
  return cleEnMemoire;
}

const derivee = async (usage) => Buffer.from(crypto.hkdfSync("sha256", await cle(), Buffer.alloc(0), `ragoria-connexion:${usage}`, 32));

export async function sceller(usage, valeur, duree) {
  const iv = crypto.randomBytes(12);
  const c = crypto.createCipheriv("aes-256-gcm", await derivee(usage), iv);
  const clair = JSON.stringify({ ...valeur, exp: Math.floor(Date.now() / 1000) + duree });
  return Buffer.concat([iv, c.update(clair, "utf8"), c.final(), c.getAuthTag()]).toString("base64url");
}

/** Contenu d'un sceau encore valable, ou null. */
export async function desceller(usage, texte) {
  if (typeof texte !== "string" || !/^[A-Za-z0-9_-]{40,6000}$/.test(texte)) return null;
  try {
    const b = Buffer.from(texte, "base64url");
    const d = crypto.createDecipheriv("aes-256-gcm", await derivee(usage), b.subarray(0, 12));
    d.setAuthTag(b.subarray(-16));
    const v = JSON.parse(d.update(b.subarray(12, -16), undefined, "utf8") + d.final("utf8"));
    return v.exp > Date.now() / 1000 ? v : null;
  } catch {
    return null;
  }
}

export const empreinte = (secret) => crypto.createHash("sha256").update(secret).digest("base64url");

// ------------------------------------------------------------------ demande

const locale = (h) => h === "127.0.0.1" || h === "localhost" || h === "[::1]";

/** Demande de départ vérifiée, ou null. L'adresse de retour ne peut être qu'une page de retour de Ragoria. */
export function lireDemande(p) {
  const service = String(p.get("service") || "");
  const defi = String(p.get("defi") || "");
  const etat = String(p.get("etat") || "");
  let retour;
  try {
    retour = new URL(String(p.get("retour") || ""));
  } catch {
    return null;
  }
  const chiffre = retour.protocol === "https:" || (retour.protocol === "http:" && locale(retour.hostname));
  if (!Object.hasOwn(SERVICES, service) || !chiffre || retour.pathname !== RETOUR) return null;
  if (retour.search || retour.hash || retour.username || retour.password) return null;
  if (!/^[A-Za-z0-9_-]{43}$/.test(defi) || !/^[A-Za-z0-9_-]{16,128}$/.test(etat)) return null;
  return { service, retour: retour.href, hote: retour.host, local: locale(retour.hostname), defi, etat };
}

const hotesArchivexa = () => [...HOTES, ...(process.env.RAGORIA_CONNEXION_HOTES || "").split(",").map((h) => h.trim().toLowerCase()).filter(Boolean)];

/** Hôtes déjà confirmés dans ce navigateur : la question n'est posée qu'une fois par serveur. */
export async function hotesConfirmes(request) {
  const brut = (request.headers.get("cookie") || "").split(/;\s*/).find((c) => c.startsWith(`${COOKIE}=`));
  const v = brut ? await desceller("hotes", brut.slice(COOKIE.length + 1)) : null;
  return Array.isArray(v?.hotes) ? v.hotes : [];
}

export async function cookieHotes(hotes) {
  const an = 365 * 24 * 3600;
  return `${COOKIE}=${await sceller("hotes", { hotes: hotes.slice(-20) }, an)}; Max-Age=${an}; Path=/; Secure; HttpOnly; SameSite=Lax`;
}

/** Retour sur l'ordinateur de la personne, serveur d'Archivexa, ou serveur déjà confirmé ici. */
export const connu = (d, confirmes) => d.local || hotesArchivexa().includes(d.hote) || confirmes.includes(d.hote);

const ADRESSE_RETOUR = `${ORIGINE}/api/connexion/retour`;

/** Page d'accord du fournisseur. */
export async function pageAccord(d) {
  const s = SERVICES[d.service];
  const app = application(s.fournisseur);
  const v = crypto.randomBytes(48).toString("base64url");
  const state = await sceller("etat", { service: d.service, retour: d.retour, defi: d.defi, etat: d.etat, v }, ETAT_S);
  const q = new URLSearchParams({ client_id: app.id, response_type: "code", redirect_uri: ADRESSE_RETOUR, state });
  if (s.fournisseur === "microsoft") {
    q.set("scope", s.portees.join(" "));
    q.set("response_mode", "query");
    q.set("prompt", "select_account"); // la personne choisit le compte professionnel ou personnel à relier
  } else if (s.fournisseur === "google") {
    q.set("scope", s.portees.join(" "));
    q.set("access_type", "offline");
    q.set("prompt", "consent select_account");
    q.set("include_granted_scopes", "false");
  } else if (s.fournisseur === "dropbox") {
    q.set("scope", s.portees.join(" "));
    q.set("token_access_type", "offline");
  } else if (s.fournisseur === "notion") {
    q.set("owner", "user");
  } else {
    q.delete("response_type");
    q.set("scope", s.portees.join(","));
  }
  if (["microsoft", "google", "dropbox"].includes(s.fournisseur)) {
    q.set("code_challenge", empreinte(v));
    q.set("code_challenge_method", "S256");
  }
  return `${FOURNISSEURS[s.fournisseur].autoriser}?${q}`;
}

// ------------------------------------------------------------------ jetons

const RENDUS = ["access_token", "refresh_token", "expires_in", "scope", "workspace_id", "workspace_name", "bot_id", "team", "ok", "error"];

/** Appel au fournisseur avec le secret d'Archivexa ; seuls les champs utiles sont rendus, rien n'est journalisé. */
async function demanderJeton(fournisseur, corps) {
  const app = application(fournisseur);
  if (!app) return { statut: 503, corps: { erreur: "indisponible" } };
  const f = FOURNISSEURS[fournisseur];
  const headers = { accept: "application/json" };
  let body;
  if (fournisseur === "notion" || fournisseur === "slack") {
    headers.authorization = `Basic ${Buffer.from(`${app.id}:${app.secret}`).toString("base64")}`;
  } else {
    corps = { ...corps, client_id: app.id, ...(app.secret ? { client_secret: app.secret } : {}) };
  }
  if (fournisseur === "notion") {
    headers["content-type"] = "application/json";
    headers["notion-version"] = "2026-12-01"; // même version que le connecteur Notion
    body = JSON.stringify(corps);
  } else {
    headers["content-type"] = "application/x-www-form-urlencoded";
    body = new URLSearchParams(corps).toString();
  }
  let r;
  try {
    r = await fetch(f.jeton, { method: "POST", headers, body, redirect: "error", signal: AbortSignal.timeout(20_000) });
  } catch {
    return { statut: 502, corps: { erreur: "injoignable" } };
  }
  const recu = await r.json().catch(() => ({}));
  if (!r.ok || recu.ok === false || !recu.access_token) {
    // « invalid_grant » : accord retiré ou expiré, il faut reconnecter ; le reste passera peut-être plus tard.
    const refuse = r.status < 500 && r.status !== 429;
    return { statut: refuse ? 400 : 502, corps: { erreur: refuse ? "refuse" : "injoignable", motif: String(recu.error || r.status).slice(0, 80) } };
  }
  return { statut: 200, corps: Object.fromEntries(RENDUS.filter((k) => recu[k] !== undefined).map((k) => [k, recu[k]])) };
}

export async function echanger(billet, verificateur) {
  const b = await desceller("billet", billet);
  if (!b || typeof verificateur !== "string" || !/^[A-Za-z0-9_-]{43,128}$/.test(verificateur)) return { statut: 400, corps: { erreur: "expire" } };
  const recu = Buffer.from(empreinte(verificateur));
  const attendu = Buffer.from(String(b.defi));
  if (recu.length !== attendu.length || !crypto.timingSafeEqual(recu, attendu)) return { statut: 400, corps: { erreur: "expire" } };
  const { fournisseur } = SERVICES[b.service];
  const corps = { code: b.code, redirect_uri: ADRESSE_RETOUR };
  if (fournisseur !== "slack") corps.grant_type = "authorization_code";
  if (["microsoft", "google", "dropbox"].includes(fournisseur)) corps.code_verifier = b.v;
  const r = await demanderJeton(fournisseur, corps);
  return r.statut === 200 ? { statut: 200, corps: { service: b.service, ...r.corps } } : r;
}

export async function rafraichir(service, refresh_token) {
  if (!Object.hasOwn(SERVICES, service) || typeof refresh_token !== "string" || !refresh_token || refresh_token.length > 8000) {
    return { statut: 400, corps: { erreur: "demande" } };
  }
  return demanderJeton(SERVICES[service].fournisseur, { grant_type: "refresh_token", refresh_token });
}

// ------------------------------------------------------------------ pages

export const ACCORDS = "https://login.microsoftonline.com https://accounts.google.com https://www.dropbox.com https://api.notion.com https://slack.com";
const html = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

/** Page sobre, aux couleurs de Ragoria, sans script. */
export function page(titre, contenu, statut = 200) {
  return new Response(
    `<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>${html(titre)}</title><style>
:root{--fond:#f7f4ec;--carte:#fffefa;--encre:#101010;--doux:#5d5a52;--trait:#e4dfd2;--or:#e9b949}
@media(prefers-color-scheme:dark){:root{--fond:#121110;--carte:#1b1a18;--encre:#f3efe6;--doux:#a9a498;--trait:#2f2d29}}
*{box-sizing:border-box}body{margin:0;min-height:100dvh;display:grid;place-items:center;padding:24px 16px;background:var(--fond);color:var(--encre);font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{width:100%;max-width:440px;background:var(--carte);border:1px solid var(--trait);border-radius:20px;padding:32px 28px;box-shadow:0 20px 50px -30px rgb(0 0 0/35%)}
.m{font-weight:700;letter-spacing:.22em;font-size:13px;margin:0 0 22px}.m::after{content:"";display:block;width:34px;height:3px;border-radius:2px;background:var(--or);margin-top:10px}
h1{font-size:22px;line-height:1.3;margin:0 0 10px;text-wrap:balance}p{margin:0 0 14px;color:var(--doux)}
.h{display:block;padding:12px 14px;border:1px solid var(--trait);border-radius:12px;color:var(--encre);font-weight:600;overflow-wrap:anywhere;margin:0 0 14px}
button{width:100%;min-height:48px;border:0;border-radius:12px;background:var(--encre);color:var(--carte);font:600 16px/1 inherit;font-family:inherit;cursor:pointer}
button:focus-visible{outline:3px solid var(--or);outline-offset:2px}.s{font-size:14px;margin:14px 0 0}
</style></head><body><main><p class="m">RAGORIA</p>${contenu}</main></body></html>`,
    {
      status: statut,
      headers: {
        "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "referrer-policy": "no-referrer", "x-content-type-options": "nosniff",
        "x-frame-options": "DENY", "content-security-policy": `default-src 'none'; style-src 'unsafe-inline'; form-action 'self' ${ACCORDS}; frame-ancestors 'none'; base-uri 'none'`,
      },
    },
  );
}

export const pageExpiree = () =>
  page("Demande expirée", "<h1>Cette demande a expiré</h1><p>Revenez dans Ragoria et touchez de nouveau « Relier ». Rien n'a été partagé.</p>", 400);

export function pageConfirmation(d) {
  const s = SERVICES[d.service];
  const champs = [["service", d.service], ["retour", d.retour], ["defi", d.defi], ["etat", d.etat]]
    .map(([n, v]) => `<input type="hidden" name="${n}" value="${html(v)}">`).join("");
  return page(
    `Relier ${s.nom}`,
    `<h1>Relier ${html(s.nom)} à ce Ragoria ?</h1><p>Il pourra lire ${html(s.lit)}, sans jamais rien modifier :</p><span class="h">${html(d.hote)}</span>
<form method="post" action="/api/connexion/depart">${champs}<button type="submit">Oui, c'est mon Ragoria</button></form>
<p class="s">Vous ne reconnaissez pas cette adresse ? Fermez cette page : quelqu'un vous a peut-être envoyé un lien trompeur.</p>`,
  );
}

export const json = (corps, statut = 200, entetes = {}) =>
  new Response(JSON.stringify(corps), { status: statut, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", "x-content-type-options": "nosniff", ...entetes } });
export const versAdresse = (url, entetes = {}) => new Response(null, { status: 303, headers: { location: url, "cache-control": "no-store", "referrer-policy": "no-referrer", ...entetes } });
