// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Fiches d'une page à transmettre (ADR-0127) : présentes, légères, d'une seule page, et fidèles au texte du site.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { existsSync, readFileSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const SITE = join(dirname(fileURLToPath(import.meta.url)), "..");
const lire = (f) => readFileSync(join(SITE, f), "utf8");
const METIERS = ["archivistes", "administrations", "notaires-avocats", "banques-microfinance", "ressources-humaines", "ecoles-universites", "cliniques-sante", "ong-projets"];
const racine = (langue) => (langue === "en" ? "en/" : "");

/** Ce que fiches.py lit dans une page : le public, le titre, le tableau. */
function texte(langue, page) {
  const h = lire(`${racine(langue)}${page === "accueil" ? "" : `${page}/`}index.html`);
  const titre = h.match(/<h1[^>]*>([\s\S]*?)<\/h1>/)[1];
  if (page === "accueil") return titre + ["administrations", "notaires-avocats", "banques-microfinance"].map((p) => texte(langue, p)).join("");
  return h.match(/<p class="kicker">(.*?)<\/p>/)[1] + titre + [...h.matchAll(/<div class="diff-l" role="row">(.*?)<\/div>/g)].map((m) => m[1]).join("");
}

test("chaque page de métier propose sa fiche, dans sa langue", () => {
  for (const langue of ["fr", "en"]) for (const page of METIERS) {
    const h = lire(`${racine(langue)}${page}/index.html`), pdf = `/media/fiches/ragoria-${page}-${langue}.pdf`;
    assert.ok(h.includes(`href="${pdf}"`) && h.includes(`data-fiche="${pdf}"`), `${langue}/${page}`);
    const annonce = Number(h.match(/<small>[^<]*?(\d+)\sK[oB]<\/small>/)[1]);
    assert.equal(annonce, Math.round(statSync(join(SITE, pdf)).size / 1024), `${pdf} : poids annoncé`);
  }
  for (const langue of ["fr", "en"]) assert.ok(lire(`${racine(langue)}index.html`).includes(`href="/media/fiches/ragoria-${langue}.pdf"`));
});

test("les fiches tiennent sur une page et restent légères", () => {
  for (const nom of Object.keys(JSON.parse(readFileSync(join(SITE, "../tools/site/fiches.json"), "utf8")))) {
    const pdf = readFileSync(join(SITE, `media/fiches/${nom}.pdf`));
    assert.equal(pdf.subarray(0, 5).toString(), "%PDF-", nom);
    assert.equal((pdf.toString("latin1").match(/\/Type\s*\/Page\b(?!s)/g) || []).length, 1, `${nom} : une page`);
    assert.ok(pdf.length < 150 * 1024, `${nom} : ${pdf.length} octets`);
    assert.ok(existsSync(join(SITE, `media/fiches/${nom}.webp`)), `${nom} : aperçu`);
  }
});

test("les fiches disent la même chose que les pages (sinon : python tools/site/fiches.py)", () => {
  const empreintes = JSON.parse(readFileSync(join(SITE, "../tools/site/fiches.json"), "utf8"));
  assert.equal(Object.keys(empreintes).length, 2 * (METIERS.length + 1));
  for (const langue of ["fr", "en"]) for (const page of ["accueil", ...METIERS]) {
    const nom = page === "accueil" ? `ragoria-${langue}` : `ragoria-${page}-${langue}`;
    assert.equal(createHash("sha256").update(texte(langue, page)).digest("hex").slice(0, 12), empreintes[nom], nom);
  }
});
