// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Boutique Ragoria (ADR-0079) : prix, commandes, clé de signature des licences, confirmation.
// Réglages Vercel : RAGORIA_PRIX_UTILISATEUR_MOIS (FCFA, entier) ; sans prix ni clé SasPay, la
// boutique est fermée. Facultatif : BREVO_API_KEY et RAGORIA_COURRIEL_EXPEDITEUR pour envoyer la
// licence par courriel.
import crypto from "node:crypto";
import { CONDITIONS } from "./_conditions.js";
import { EDITEUR, peutVendre } from "./_editeur.js";
import { ecrire, lire, lister, uneFois } from "./_rangement.js";
import { detailSession, reglagesSaspay, statutSession } from "./_saspay.js";

export const DEVISE = "XOF";
export const DUREES = [1, 3, 6, 12];
export const MAX_UTILISATEURS = 1000;
const CLE = "boutique/cle-licence";
const COMMANDES = "boutique/commandes/";
// Un contrat conclu en ligne se garde dix ans (Code du numérique, art. 346) ; une commande jamais payée, non.
const GARDE_PAYEE_JOURS = 3660, GARDE_AUTRE_JOURS = 90;

export function reglagesBoutique(env = process.env) {
  const prix = Number.parseInt(env.RAGORIA_PRIX_UTILISATEUR_MOIS || "", 10);
  const saspay = reglagesSaspay(env);
  const prixValide = Number.isInteger(prix) && prix >= 100;
  return {
    prix: prixValide ? prix : null,
    // Sans adresse ni téléphone affichés, la loi interdit de vendre en ligne : seuls les essais SasPay restent possibles.
    ouvert: prixValide && Boolean(saspay.cle) && (saspay.bacASable || peutVendre()),
    saspay,
    brevo: env.BREVO_API_KEY || "",
    expediteur: env.RAGORIA_COURRIEL_EXPEDITEUR || "",
  };
}

// ---------- Dates (jours civils au Bénin, AAAA-MM-JJ) ----------

/** Le Bénin vit une heure après l'heure universelle, toute l'année. Un achat fait à 0 h 10 commence donc bien ce jour-là. */
export function jour(d = new Date()) {
  return new Date(d.getTime() + 3600e3).toISOString().slice(0, 10);
}

function versDate(j) {
  return new Date(`${j}T00:00:00Z`);
}

export function ajouterJours(j, n) {
  const d = versDate(j);
  d.setUTCDate(d.getUTCDate() + n);
  return jour(d);
}

/** Dernier jour pour changer d'avis : quinze jours ouvrables après la commande (art. 348), comptés du lundi au vendredi, ce qui
 *  n'est jamais plus court que la loi. */
export function finRetractation(j) {
  let d = j;
  for (let n = 0; n < 15;) { d = ajouterJours(d, 1); if (![0, 6].includes(versDate(d).getUTCDay())) n += 1; }
  return d;
}

/** Dernier jour couvert : début + n mois, moins un jour (31 janv. + 1 mois → 28 ou 29 févr.). */
export function finPeriode(debut, mois) {
  const d = versDate(debut);
  const cible = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + mois, 1));
  const dernier = new Date(Date.UTC(cible.getUTCFullYear(), cible.getUTCMonth() + 1, 0)).getUTCDate();
  cible.setUTCDate(Math.min(d.getUTCDate(), dernier));
  return ajouterJours(jour(cible), -1);
}

/** « Des jours qui se suivent » : la période commence le jour du paiement, ou le lendemain de
 * l'échéance de la licence en cours si elle court encore. */
export function periode(mois, debutDemande, aujourdhui = jour()) {
  const debut = debutDemande && debutDemande > aujourdhui ? debutDemande : aujourdhui;
  return { debut, fin: finPeriode(debut, mois) };
}

export function devis(prix, utilisateurs, mois) {
  return prix * utilisateurs * mois;
}

// ---------- Validation d'une demande d'achat ----------

const EMAIL = /^[^\s@<>"]{1,64}@[^\s@<>"]{1,180}\.[A-Za-z]{2,24}$/;
const propre = (v, n) => String(v ?? "").replace(/[\u0000-\u001f\u007f\u2028\u2029]/g, " ").replace(/\s+/g, " ").trim().slice(0, n);

export function validerAchat(b, aujourdhui = jour()) {
  const erreurs = {};
  const organisation = propre(b?.organisation, 120);
  const nom = propre(b?.nom, 120);
  const email = String(b?.email ?? "").trim().toLowerCase();
  const utilisateurs = Number(b?.utilisateurs);
  const mois = Number(b?.mois);
  if (organisation.length < 2) erreurs.organisation = "Indiquez le nom de l’organisation, tel qu’il apparaît dans Ragoria.";
  if (nom.length < 2) erreurs.nom = "Indiquez votre nom.";
  if (!EMAIL.test(email)) erreurs.email = "Adresse électronique invalide.";
  if (!Number.isInteger(utilisateurs) || utilisateurs < 1 || utilisateurs > MAX_UTILISATEURS)
    erreurs.utilisateurs = `Entre 1 et ${MAX_UTILISATEURS} utilisateurs.`;
  if (!DUREES.includes(mois)) erreurs.mois = `Durée possible : ${DUREES.join(", ")} mois.`;
  let debut = null;
  if (b?.debut) {
    const ok = /^\d{4}-\d{2}-\d{2}$/.test(b.debut) && jour(versDate(b.debut)) === b.debut;
    if (!ok || b.debut > ajouterJours(aujourdhui, 400)) erreurs.debut = "Date de début invalide.";
    else debut = b.debut;
  }
  let retour = null;
  if (b?.retour) {
    try {
      const u = new URL(String(b.retour));
      const local = u.protocol === "http:" && ["localhost", "127.0.0.1"].includes(u.hostname);
      if ((u.protocol !== "https:" && !local) || u.username || u.password || String(b.retour).length > 500) throw new Error();
      retour = u.toString();
    } catch {
      erreurs.retour = "Adresse de retour invalide.";
    }
  }
  const origine = b?.origine === "application" ? "application" : "site";
  // Accord aux conditions, et, pour un consommateur, le choix de commencer tout de suite ou après le délai (art. 354).
  const acheteur = ["professionnel", "consommateur"].includes(b?.acheteur) ? b.acheteur : null;
  if (!acheteur) erreurs.acheteur = "Dites si vous achetez pour une organisation ou pour vous.";
  const depart = acheteur === "consommateur" ? b?.depart : "tout_de_suite";
  if (acheteur && !["tout_de_suite", "apres_delai"].includes(depart)) erreurs.depart = "Choisissez quand la licence commence.";
  if (b?.conditions !== true) erreurs.conditions = "Acceptez les conditions de vente pour continuer.";
  if (depart === "apres_delai") { const j = ajouterJours(finRetractation(aujourdhui), 1); if (!debut || debut < j) debut = j; }
  if (Object.keys(erreurs).length) return { erreurs };
  return { valeur: { organisation, nom, email, utilisateurs, mois, debut, retour, origine, acheteur, depart } };
}

// ---------- Stockage ----------

export function nouvelleCommande(maintenant = new Date()) {
  const j = jour(maintenant).replaceAll("-", "").slice(2);
  return `${j}-${crypto.randomBytes(8).toString("hex")}`;
}

export const empreinte = (jeton) => crypto.createHash("sha256").update(String(jeton)).digest("hex");

const memes = (a, b) => { const x = Buffer.from(a), y = Buffer.from(b); return x.length === y.length && crypto.timingSafeEqual(x, y); };
export function jetonValide(commande, jeton) {
  if (!commande || typeof jeton !== "string" || jeton.length < 20) return false;
  return [commande.jeton_sha256, ...(commande.autres_jetons || [])].some((j) => memes(empreinte(jeton), j || ""));
}

/** Lien perdu : le numéro de commande (64 bits tirés au hasard) et le courriel de l'achat ouvrent un nouveau lien. */
export async function retrouver(id, email) {
  const c = await lireCommande(String(id ?? "").trim().replace(/^RAG-/i, "").toLowerCase());
  if (!c || !memes(empreinte(String(email ?? "").trim().toLowerCase()), empreinte(c.email))) return null;
  const jeton = crypto.randomBytes(24).toString("base64url");
  const avec = { ...c, autres_jetons: [...(c.autres_jetons || []), empreinte(jeton)].slice(-5) };
  await ecrireCommande(avec);
  return { commande: avec, jeton };
}

export const lireCommande = (id) => (/^\d{6}-[0-9a-f]{16}$/.test(id) ? lire(`${COMMANDES}${id}`) : Promise.resolve(null));
const gardee = (c, depuis) => depuis + (c.statut === "payee" ? GARDE_PAYEE_JOURS : GARDE_AUTRE_JOURS) * 86400e3;
export const ecrireCommande = (c) => ecrire(`${COMMANDES}${c.id}`, c, { fin: gardee(c, Date.now()) });
/** Jusqu'à quand se garde une commande remise depuis une copie de sécurité (ADR-0149). */
export const finCommande = (c) => gardee(c, Date.parse(c.payee_a || c.cree));

/** Commandes en attente des trois derniers jours (au-delà, la session SasPay a expiré). */
export async function commandesEnAttente(maintenant = new Date(), max = 30) {
  const prefixes = [0, 1, 2].map((n) => `${COMMANDES}${ajouterJours(jour(maintenant), -n).replaceAll("-", "").slice(2)}-`);
  const fiches = (await Promise.all(prefixes.map(lister))).flat();
  return fiches.map((f) => f.valeur).filter((c) => c.statut === "en_attente").slice(0, max);
}

// ---------- Clé de signature des licences ----------

/** Paire Ed25519 tirée par le site à la première vente, gardée dans son stockage privé. */
export async function cleBoutique() {
  const fiche = await uneFois(CLE, () => {
    const { privateKey, publicKey } = crypto.generateKeyPairSync("ed25519");
    return {
      prive: privateKey.export({ type: "pkcs8", format: "pem" }),
      publique: publicKey.export({ type: "spki", format: "pem" }),
    };
  });
  return { prive: crypto.createPrivateKey(fiche.prive), publique: fiche.publique };
}

/** Même forme canonique que le produit (urag_core.licensing.canonical) : clés triées, sans espaces. */
export function canonique(v) {
  if (Array.isArray(v)) return `[${v.map(canonique).join(",")}]`;
  if (v && typeof v === "object") {
    return `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${canonique(v[k])}`).join(",")}}`;
  }
  return JSON.stringify(v);
}

export function contenuLicence(c, payeLe) {
  const { debut, fin } = periode(c.mois, c.debut_demande, payeLe);
  return {
    license_id: `RAG-${c.id}`,
    organization: c.organisation,
    license_type: "server",
    issued_at: payeLe,
    starts_at: debut,
    expires_at: fin,
    max_users: c.utilisateurs,
    features: [],
    issuer: "boutique",
    order: c.id,
  };
}

export function signerLicence(payload, prive) {
  const signature = crypto.sign(null, Buffer.from(canonique(payload), "utf8"), prive).toString("base64");
  return { payload, signature };
}

// ---------- Confirmation ----------

/** Va vérifier chez SasPay ; signe la licence une seule fois quand la session est payée. */
export async function confirmer(c, reglages, maintenant = new Date()) {
  if (c.statut !== "en_attente") return c;
  const s = await statutSession(reglages.saspay, c.session_id);
  if (s?.status === "PAID") {
    let payeLe = jour(maintenant), payeA = maintenant.toISOString();
    try {
      const d = await detailSession(reglages.saspay, c.session_id);
      if (d?.paid_at) { payeA = new Date(d.paid_at).toISOString(); payeLe = jour(new Date(payeA)); }
    } catch {
      /* date du jour à défaut */
    }
    const { prive } = await cleBoutique();
    const licence = signerLicence(contenuLicence(c, payeLe), prive);
    const payee = { ...c, statut: "payee", payee_le: payeLe, payee_a: payeA, licence, transaction: s.transaction_reference || s.transaction_id || null };
    await ecrireCommande(payee);
    await envoyerLicence(payee, reglages).catch(() => {});
    return payee;
  }
  if (s?.status === "EXPIRED" || s?.status === "CANCELLED") {
    const close = { ...c, statut: s.status === "EXPIRED" ? "expiree" : "annulee" };
    await ecrireCommande(close);
    return close;
  }
  return c;
}

/** Ce que voit l'acheteur (ou l'application) : jamais le jeton ni les données de session. */
export function vueCommande(c) {
  const p = c.licence?.payload;
  return {
    commande: c.id,
    statut: c.statut,
    organisation: c.organisation,
    utilisateurs: c.utilisateurs,
    mois: c.mois,
    montant: c.montant,
    devise: c.devise,
    debut: p?.starts_at ?? null,
    fin: p?.expires_at ?? null,
    licence: c.licence ?? null,
    checkout_url: c.statut === "en_attente" ? c.checkout_url : null,
    // De quoi dresser le reçu (loi 2007-21, art. 13 ; Acte uniforme OHADA, art. 59) et rappeler le délai pour changer d'avis.
    recu: c.statut !== "payee" ? null : {
      paye: c.payee_a || c.payee_le, reference: c.transaction || null, nom: c.nom, email: c.email, prix: c.prix,
      conditions: c.conditions?.version || null,
      renoncer_avant: c.acheteur === "consommateur" ? finRetractation(jour(new Date(c.cree))) : null,
      vendeur: { nom: EDITEUR.nom, exploitant: EDITEUR.exploitant, rccm: EDITEUR.rccm, ifu: EDITEUR.ifu, adresse: EDITEUR.adresse || EDITEUR.ville.fr, telephone: EDITEUR.telephone, courriel: EDITEUR.courriel },
    },
  };
}

/** Ce que l'acheteur a accepté, gardé avec sa commande : la version, son empreinte, la date. */
export const accord = (v, maintenant = new Date()) => ({ acheteur: v.acheteur, depart: v.depart, conditions: { ...CONDITIONS, acceptees_le: maintenant.toISOString() } });

const echapper = (s) => String(s).replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch]);

export async function envoyerLicence(c, reglages) {
  if (!reglages.brevo || !reglages.expediteur || !c.licence) return false;
  const p = c.licence.payload;
  const texte = [
    `Bonjour ${c.nom},`,
    "",
    `Merci pour votre paiement. Voici la licence Ragoria de « ${c.organisation} » :`,
    `${c.utilisateurs} utilisateur(s), du ${p.starts_at} au ${p.expires_at}.`,
    "",
    "Pour l’activer : dans Ragoria, ouvrez Administration, Licence, « Activer une licence », puis choisissez le fichier joint.",
    "Votre reçu et votre licence restent à l’adresse de votre commande, sur le site.",
    "",
    "Archivexa. Message envoyé automatiquement après votre achat sur le site Ragoria.",
  ].join("\n");
  const html = `<p>Bonjour ${echapper(c.nom)},</p><p>Merci pour votre paiement. Voici la licence Ragoria de « ${echapper(c.organisation)} » : <strong>${c.utilisateurs} utilisateur(s), du ${p.starts_at} au ${p.expires_at}</strong>.</p><p>Pour l’activer : dans Ragoria, ouvrez Administration, Licence, « Activer une licence », puis choisissez le fichier joint. Votre reçu et votre licence restent à l’adresse de votre commande, sur le site.</p><p style="color:#777">Archivexa. Message envoyé automatiquement après votre achat sur le site Ragoria.</p>`;
  const r = await fetch("https://api.brevo.com/v3/smtp/email", {
    method: "POST",
    headers: { "api-key": reglages.brevo, accept: "application/json", "content-type": "application/json" },
    body: JSON.stringify({
      sender: { name: "Ragoria", email: reglages.expediteur },
      to: [{ email: c.email, name: c.nom }],
      subject: `Votre licence Ragoria pour ${c.organisation}`,
      textContent: texte,
      htmlContent: html,
      attachment: [{ name: `licence-ragoria-${c.id}.json`, content: Buffer.from(JSON.stringify(c.licence, null, 2)).toString("base64") }],
    }),
    signal: AbortSignal.timeout(10_000),
  });
  return r.ok;
}
