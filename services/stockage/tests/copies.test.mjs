// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Vercel publie chaque dossier séparément : le client du stockage existe en deux exemplaires, qui doivent rester les mêmes.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

test("le site et la passerelle utilisent le même client", () => {
  const lire = (chemin) => readFileSync(new URL(`../../../${chemin}`, import.meta.url), "utf8");
  assert.equal(lire("site/api/_stockage.js"), lire("services/gateway/api/_lib/stockage.js"));
});
