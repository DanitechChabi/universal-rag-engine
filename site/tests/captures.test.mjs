// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Les images de l'application montrées sur le site sont celles de la version que l'on télécharge (ADR-0146).
import assert from "node:assert/strict";
import { readFileSync, statSync } from "node:fs";
import { test } from "node:test";

const lire = (chemin) => readFileSync(new URL(`../../${chemin}`, import.meta.url), "utf8");

test("les captures viennent de la dernière version : sinon, tools/site/captures.py --publier", () => {
  const { version } = JSON.parse(lire("site/media/captures.json"));
  assert.equal(version, Object.keys(JSON.parse(lire("core/src/urag_core/nouveautes.json")))[0]);
});

test("les images de l'application restent légères pour un téléphone", () => {
  for (const [nom, max] of [["app-telephone.webp", 80e3], ["app-ordinateur-m.webp", 45e3], ["app-ordinateur.webp", 110e3]])
    assert.ok(statSync(new URL(`../media/${nom}`, import.meta.url)).size < max, nom);
});
