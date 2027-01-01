// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Sur le téléphone de l'équipe (ADR-0135) : une demande arrive, la notification le dit, et s'ouvre sur la page. Elle ne
// contient rien du client. Ce fichier ne garde aucune page et n'intercepte aucune demande.
self.addEventListener("push", (e) => {
  e.waitUntil(self.registration.showNotification("Un client attend votre réponse", { body: "Touchez pour voir sa demande et le temps qui reste.", tag: "demande", renotify: true, data: "/equipe#demandes" }));
});
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((l) => {
    const ouverte = l.find((c) => new URL(c.url).pathname.startsWith("/equipe"));
    return ouverte ? ouverte.focus() : self.clients.openWindow("/equipe#demandes");
  }));
});
