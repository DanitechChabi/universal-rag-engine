// Envoi des accès de démonstration par e-mail (SMTP, par défaut Gmail avec un mot de passe d'application).
//
// Réglages du projet Vercel (jamais dans le code) :
//   RAGORIA_SMTP_USER       adresse qui envoie (ex. le Gmail d'Archivexa)
//   RAGORIA_SMTP_PASSWORD   mot de passe d'application de ce compte (réglage « Sensitive »)
// Facultatifs : RAGORIA_SMTP_HOST (smtp.gmail.com), RAGORIA_SMTP_PORT (465), RAGORIA_MAIL_FROM (« Ragoria <user> »).
// Sans ces réglages, aucun mail ne part et les accès s'affichent à l'écran comme avant.
import nodemailer from "nodemailer";

const SITE = "https://ragoria.vercel.app";

export function mailPret() {
  return Boolean(process.env.RAGORIA_SMTP_USER && process.env.RAGORIA_SMTP_PASSWORD);
}

function transport() {
  const port = Number(process.env.RAGORIA_SMTP_PORT) || 465;
  return nodemailer.createTransport({
    host: process.env.RAGORIA_SMTP_HOST || "smtp.gmail.com",
    port,
    secure: port === 465,
    auth: { user: process.env.RAGORIA_SMTP_USER, pass: process.env.RAGORIA_SMTP_PASSWORD },
    connectionTimeout: 8000,
    greetingTimeout: 8000,
    socketTimeout: 12000,
  });
}

/** « daniel@gmail.com » → « d•••••@gmail.com » : affiché à l'écran sans dévoiler l'adresse entière. */
export function masquer(email) {
  const [nom, domaine] = String(email).split("@");
  if (!domaine) return "";
  return `${nom.slice(0, 1)}${"•".repeat(Math.min(6, Math.max(3, nom.length - 1)))}@${domaine}`;
}

const echap = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

function dateFr(d) {
  return d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" });
}

/** Corps du message : texte brut et HTML (styles en ligne, lisible sans images). */
export function message({ prenom, login, password, jours, expire, renvoi }) {
  const ouvrir = `${SITE}/demo`;
  const fin = dateFr(expire);
  const sujet = renvoi ? "Vos nouveaux accès à la démonstration Ragoria" : "Vos accès à la démonstration Ragoria";
  const intro = renvoi
    ? "Voici un nouveau mot de passe pour votre démonstration. L'ancien ne fonctionne plus."
    : "Votre espace de démonstration est prêt. Voici vos accès.";
  const texte = [
    `Bonjour ${prenom},`,
    "",
    intro,
    "",
    `Identifiant : ${login}`,
    `Mot de passe : ${password}`,
    "",
    `Ouvrir la démonstration : ${ouvrir}`,
    "",
    `Le compte reste actif jusqu'au ${fin} (${jours} jours).`,
    "Posez vos questions sur les documents d'exemple, ou déposez jusqu'à 2 de vos documents dans « Mes documents » (aucun document confidentiel).",
    "Chaque réponse cite ses sources : cliquez sur un renvoi pour voir l'extrait.",
    "",
    "Une question ? Répondez simplement à ce message.",
    "",
    "Ragoria, par Archivexa",
  ].join("\n");

  const ligne = (etiquette, valeur) => `
    <tr><td style="padding:12px 16px;border-bottom:1px solid #ece9e2;font:500 12px/1.4 Arial,sans-serif;color:#7a766d;letter-spacing:.04em;text-transform:uppercase;width:120px">${etiquette}</td>
    <td style="padding:12px 16px;border-bottom:1px solid #ece9e2;font:600 16px/1.4 'Courier New',monospace;color:#141414">${echap(valeur)}</td></tr>`;

  const html = `<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><title>${sujet}</title></head>
<body style="margin:0;padding:0;background:#f4f2ed">
<div style="display:none;max-height:0;overflow:hidden">${intro} Identifiant : ${echap(login)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f2ed"><tr><td align="center" style="padding:32px 14px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#ffffff;border:1px solid #e8e6e1;border-radius:14px">
  <tr><td style="padding:28px 28px 8px;font:700 20px/1 Arial,sans-serif;color:#141414;letter-spacing:-.02em">Ragoria</td></tr>
  <tr><td style="padding:14px 28px 0;font:400 15px/1.6 Arial,sans-serif;color:#141414">
    <p style="margin:0 0 10px">Bonjour ${echap(prenom)},</p>
    <p style="margin:0">${intro}</p></td></tr>
  <tr><td style="padding:20px 28px 0">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#fafaf8;border:1px solid #ece9e2;border-radius:10px;border-collapse:separate">
      ${ligne("Identifiant", login)}${ligne("Mot de passe", password).replace(/border-bottom:1px solid #ece9e2;/g, "")}
    </table></td></tr>
  <tr><td align="center" style="padding:24px 28px 4px">
    <a href="${ouvrir}" style="display:inline-block;padding:13px 26px;border-radius:999px;background:#b08a2e;color:#ffffff;font:600 15px/1 Arial,sans-serif;text-decoration:none">Ouvrir la démonstration</a></td></tr>
  <tr><td style="padding:18px 28px 0;font:400 14px/1.6 Arial,sans-serif;color:#57554f">
    <p style="margin:0 0 8px">Le compte reste actif jusqu'au <b style="color:#141414">${fin}</b>.</p>
    <p style="margin:0 0 8px">Posez vos questions sur les documents d'exemple, ou déposez jusqu'à 2 de vos documents dans « Mes documents » (aucun document confidentiel).</p>
    <p style="margin:0">Chaque réponse cite ses sources : cliquez sur un renvoi pour voir l'extrait.</p></td></tr>
  <tr><td style="padding:22px 28px 28px;font:400 13px/1.6 Arial,sans-serif;color:#7a766d;border-top:1px solid #ece9e2">
    <p style="margin:18px 0 0">Une question ? Répondez simplement à ce message.<br>Ragoria, par Archivexa</p></td></tr>
</table></td></tr></table></body></html>`;
  return { sujet, texte, html };
}

/** Envoie les accès ; renvoie true si le serveur de messagerie a accepté le message. */
export async function envoyerAcces({ email, nom, login, password, jours, expire, renvoi = false }) {
  if (!mailPret()) return false;
  const prenom = String(nom || "").trim().split(/\s+/)[0] || "";
  const { sujet, texte, html } = message({ prenom, login, password, jours, expire, renvoi });
  const de = process.env.RAGORIA_MAIL_FROM || `Ragoria <${process.env.RAGORIA_SMTP_USER}>`;
  try {
    const info = await transport().sendMail({ from: de, to: email, subject: sujet, text: texte, html });
    return (info.accepted || []).length > 0;
  } catch (e) {
    console.error("envoi des accès :", e.code || e.message);
    return false;
  }
}
