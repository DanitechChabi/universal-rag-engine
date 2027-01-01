// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Un seul prix, partout le même, et un devis qui calcule comme la boutique (ADR-0138).
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { PRIX } from "../../tools/site/tarifs.mjs";
import { ajouterJours, devis, DUREES, finPeriode, MAX_UTILISATEURS } from "../api/_boutique.js";

const SITE = join(dirname(fileURLToPath(import.meta.url)), ".."), lire = (f) => readFileSync(join(SITE, f), "utf8").replace(/[\u00a0\u202f]/g, " ");
const PAGES = readdirSync(SITE, { recursive: true }).map(String).filter((f) => f.endsWith("index.html") && !f.includes("node_modules"));
const fr = PRIX.toLocaleString("fr-FR").replace(/\s/g, " "), en = PRIX.toLocaleString("en-GB");

test("le prix est le même sur l'accueil, les tarifs, les réponses et les conditions de vente", () => {
  for (const f of ["index.html", "tarifs/index.html", "questions-fr.js", "conditions-vente/index.html"]) assert.ok(lire(f).includes(`${fr} FCFA`), f);
  for (const f of ["en/index.html", "en/tarifs/index.html", "questions-en.js", "en/conditions-vente/index.html"]) assert.ok(lire(f).includes(`FCFA ${en}`), f);
  for (const f of ["tarifs/index.html", "en/tarifs/index.html"]) assert.match(lire(f), new RegExp(`data-prix="${PRIX}"`), f);
  assert.ok(!PAGES.some((p) => /(?:20 \$|\$20) ?(?:<\/strong>|par mois|a month|per month)/.test(lire(p))), "le prix en dollars passe avant le prix en francs CFA");
});

test("le devis de la page tombe les mêmes jours et au même montant que la boutique", () => {
  const source = lire("tarifs.js"), fin = new Function(`${source.match(/function fin\(debut, m\) \{[\s\S]*?\n  \}/)[0]}; return fin;`)();
  for (let j = "2027-01-01", i = 0; i < 800; i += 1, j = ajouterJours(j, 1)) for (const m of DUREES) assert.equal(fin(new Date(`${j}T00:00:00Z`), m).toISOString().slice(0, 10), finPeriode(j, m), `${j}, ${m} mois`);
  assert.equal(devis(PRIX, 4, 12), 576000);
  assert.match(lire("tarifs/index.html"), /data-total[^>]*>576 000 FCFA</);
  assert.deepEqual([...lire("tarifs/index.html").matchAll(/data-mois="(\d+)"/g)].map((m) => Number(m[1])), DUREES);
  assert.equal(Number(source.match(/MAX = (\d+)/)[1]), MAX_UTILISATEURS);
});

test("la page des tarifs reprend les forfaits de l'accueil, mot pour mot", () => {
  for (const b of ["", "en/"]) {
    const nu = (h) => h.slice(h.indexOf('<div class="plans">'), h.indexOf("</table>", h.indexOf('<div class="plans">'))).replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").replace(/Voir le détail des trois forfaits|Comparer les forfaits ligne par ligne|See what each plan includes|Compare the plans line by line/g, "");
    const [a, t] = [nu(lire(`${b}index.html`)), nu(lire(`${b}tarifs/index.html`))];
    assert.ok(a.length > 1200); assert.equal(t, a, b || "fr");
  }
});
