// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Vercel publie chaque dossier séparément : ce que le site et la passerelle partagent existe en deux exemplaires, qui doivent
// rester les mêmes.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const lire = (chemin) => readFileSync(new URL(`../../../${chemin}`, import.meta.url), "utf8");
for (const nom of ["stockage", "identite", "sceau"]) {
  test(`le site et la passerelle ont le même fichier : ${nom}.js`, () => {
    assert.equal(lire(`site/api/_${nom}.js`), lire(`services/gateway/api/_lib/${nom}.js`));
  });
}
