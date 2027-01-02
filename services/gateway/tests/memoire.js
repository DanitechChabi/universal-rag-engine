// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Stockage en mémoire pour les essais : mêmes gestes que api/_lib/magasin.js, fins comprises.
export function memoire({ maintenant = () => 0 } = {}) {
  const m = new Map();
  const fins = new Map();
  let lectures = 0;
  const fini = (k) => fins.get(k)?.fin <= maintenant();
  return {
    m, fins, lectures: () => lectures,
    async lire(k) { lectures += 1; return (fini(k) ? fins.get(k).ensuite : m.get(k)) ?? null; },
    async ecrire(k, v, { fin, ensuite } = {}) { m.set(k, v); fins.set(k, { fin, ensuite }); return true; },
    async ajouter(k, { fin }) { const n = (fini(k) ? 0 : m.get(k) ?? 0) + 1; m.set(k, n); fins.set(k, { fin }); return n; },
    async lister(p) { return [...m.keys()].filter((k) => k.startsWith(p) && !fini(k)).sort().map((cle) => ({ cle, valeur: m.get(cle) })); },
    async effacer(k) { fins.delete(k); return m.delete(k); },
    async etat() { return { octets: 50e6, plafond: 400e6, lus: 1e6, plafond_lus: 4e9, pages: 2 }; },
  };
}
