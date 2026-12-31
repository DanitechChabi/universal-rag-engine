// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Les profils proposés sur les deux pages d'accueil sont exactement ceux que le serveur accepte.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { PROFILS } from "../api/_prospects.js";

for (const page of ["index.html", "en/index.html"]) {
  test(`profils de ${page}`, () => {
    const html = readFileSync(new URL(`../${page}`, import.meta.url), "utf8");
    const liste = html.match(/<select name="profil"[\s\S]*?<\/select>/)[0];
    const choix = [...liste.matchAll(/<option value="([^"]+)"/g)].map((m) => m[1]);
    assert.deepEqual(choix, PROFILS);
    assert.ok(choix.includes("Archiviste ou documentaliste"));
  });
}
