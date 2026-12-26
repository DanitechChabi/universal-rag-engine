// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Visite de l'administration (ADR-0115) : les vrais écrans, remplis avec une entreprise fictive.
// À l'adresse « /visite », AUCUNE requête ne part vers le serveur : les lectures sont servies par
// `visite-donnees.ts`, les modifications sont refusées ici même. Les droits du compte ne changent pas.

export const VISIT_BASE = "/visite";
/** Décidé une fois, au chargement de la page : on entre dans la visite et on en sort par un vrai lien. */
export const VISITE = /^\/visite(\/|$)/.test(window.location.pathname);

/** Un geste vient d'être retenu : le bandeau le dit. */
export const VISIT_KEPT = "urag:visite-rien-modifie";
export const signalKept = () => window.dispatchEvent(new Event(VISIT_KEPT));

/** Quitter la page pour un autre service : jamais depuis la visite. */
export const leave = (url: string) => (VISITE ? signalKept() : window.location.assign(url));

/** Liens directs vers le serveur (ouvrir un document, exporter, relier un service) : retenus aussi. */
export function guardVisit(): () => void {
  document.documentElement.dataset.visite = "1";
  const stop = (e: MouseEvent) => {
    const link = (e.target as Element | null)?.closest?.<HTMLAnchorElement>("a[href]");
    if (!link) return;
    const to = new URL(link.href, window.location.href);
    const server = to.origin === window.location.origin && to.pathname.startsWith("/api/");
    if (!server && !to.hostname.endsWith(".test")) return; // « .test » : adresses de l'entreprise fictive
    e.preventDefault();
    e.stopPropagation();
    signalKept();
  };
  document.addEventListener("click", stop, true);
  document.addEventListener("auxclick", stop, true);
  return () => {
    delete document.documentElement.dataset.visite;
    document.removeEventListener("click", stop, true);
    document.removeEventListener("auxclick", stop, true);
  };
}
