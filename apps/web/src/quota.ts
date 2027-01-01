// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Indicateur des questions d'IA en ligne restantes aujourd'hui (passerelle Archivexa).
// Les chiffres viennent du serveur ; rien n'est déduit ni compté ici.

export type QuotaIA = { restant: number; quota: number; recharge: string | null };

/** Heure locale de recharge (« 01:00 »), ou null si la date reçue est illisible. */
export function heureRecharge(recharge: string | null, locale = "fr-FR"): string | null {
  if (!recharge) return null;
  const d = new Date(recharge);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" });
}

/** Ton de l'indicateur : normal, bientôt épuisé (3 ou moins), épuisé. */
export function tonQuota(q: QuotaIA): "ok" | "bas" | "vide" {
  if (q.restant <= 0) return "vide";
  return q.restant <= 3 ? "bas" : "ok";
}

export function texteQuota(q: QuotaIA, locale = "fr-FR"): string {
  const heure = heureRecharge(q.recharge, locale);
  const retour = heure ? ` Elles reviennent à ${heure}.` : " Elles reviennent demain.";
  if (q.restant <= 0) return `Vous avez utilisé vos ${q.quota} questions du jour.${retour}`;
  return q.restant === 1
    ? `Il vous reste 1 question sur ${q.quota} aujourd'hui.`
    : `Il vous reste ${q.restant} questions sur ${q.quota} aujourd'hui.`;
}
