// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Règles communes au formulaire de téléchargement (fichier non publié comme route : nom en « _ »).

export const PROFILS = [
  "Archiviste ou documentaliste", "Avocat ou juriste", "Notaire ou huissier", "Banque ou microfinance", "Assurance",
  "Administration publique", "École ou université", "Clinique ou centre de santé", "Entreprise", "ONG ou institution", "Étudiant ou chercheur", "Autre",
];
export const PAYS = [
  "Bénin", "Burkina Faso", "Cameroun", "Côte d'Ivoire", "Gabon", "Guinée", "Mali", "Niger",
  "Sénégal", "Togo", "RD Congo", "France", "Belgique", "Canada", "Autre",
];

const EMAIL = /^[^\s@<>()[\]\\,;:"]{1,64}@[^\s@<>()[\]\\,;:"]+\.[A-Za-z]{2,24}$/;

function texte(v, min, max) {
  if (typeof v !== "string") return null;
  const t = v.replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim();
  return t.length >= min && t.length <= max ? t : null;
}

/** Une fiche de visiteur s'efface trois ans après sa dernière demande (page Confidentialité). */
export const finVisiteur = (depuis = Date.now()) => ({ fin: new Date(depuis).getTime() + 3 * 365 * 86400e3 });

/** Vérifie la saisie ; renvoie { ok, valeur } ou { ok: false, champ, message }. */
export function valider(b, accord = "Votre accord est nécessaire pour télécharger.") {
  if (!b || typeof b !== "object") return { ok: false, champ: null, message: "Requête invalide." };
  if (b.site) return { ok: false, champ: null, message: "Requête invalide." }; // champ piège rempli par les robots
  const ouvert = Number(b.ouvert_depuis_ms);
  if (!Number.isFinite(ouvert) || ouvert < 2500) return { ok: false, champ: null, message: "Merci de prendre le temps de remplir le formulaire." };
  const nom = texte(b.nom, 2, 120);
  if (!nom) return { ok: false, champ: "nom", message: "Indiquez votre nom (2 caractères au moins)." };
  const email = texte(b.email, 6, 200);
  if (!email || !EMAIL.test(email)) return { ok: false, champ: "email", message: "Adresse électronique invalide." };
  const organisation = texte(b.organisation, 2, 160);
  if (!organisation) return { ok: false, champ: "organisation", message: "Indiquez votre organisation." };
  if (!PROFILS.includes(b.profil)) return { ok: false, champ: "profil", message: "Choisissez votre profil." };
  if (!PAYS.includes(b.pays)) return { ok: false, champ: "pays", message: "Choisissez votre pays." };
  const usage = b.usage ? texte(b.usage, 0, 600) : "";
  if (usage === null) return { ok: false, champ: "usage", message: "Usage prévu : 600 caractères au plus." };
  if (b.consentement !== true) return { ok: false, champ: "consentement", message: accord };
  return {
    ok: true,
    valeur: { nom, email: email.toLowerCase(), organisation, profil: b.profil, pays: b.pays, usage,
              nouvelles: b.nouvelles === true },
  };
}

export function json(corps, statut = 200, entetes = {}) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", ...entetes },
  });
}
