// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Sur le téléphone de l'équipe (ADR-0135 et 0136) : une demande arrive, ou un poste tombe en panne. La notification le dit, et
// s'ouvre au bon endroit. Elle ne contient rien du client. Ce fichier ne garde aucune page et n'intercepte aucune demande.
const DIT = {
  demande: ["Un client attend votre réponse", "Touchez pour voir sa demande et le temps qui reste.", "/equipe#demandes"],
  poste: ["Un poste est en panne chez un client", "Touchez pour voir lequel, et quoi faire.", "/equipe#clients"],
  copie: ["Trente jours sans copie de sécurité", "Touchez pour en faire une. Cela prend une minute.", "/equipe#reglages"],
};
self.addEventListener("push", (e) => {
  let quoi = "demande"; // une alerte vide vient d'une inscription plus ancienne : c'est une demande
  try { quoi = e.data.json().quoi; } catch { /* alerte vide */ }
  if (!Object.hasOwn(DIT, quoi)) quoi = "demande";
  const [titre, body, data] = DIT[quoi];
  e.waitUntil(self.registration.showNotification(titre, { body, tag: quoi, renotify: true, data }));
});
self.addEventListener("notificationclick", (e) => {
  const ou = e.notification.data;
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((l) => {
    const ouverte = l.find((c) => new URL(c.url).pathname.startsWith("/equipe"));
    if (!ouverte) return self.clients.openWindow(ou);
    ouverte.postMessage({ ou });
    return ouverte.focus();
  }));
});
