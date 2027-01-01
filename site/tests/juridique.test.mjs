// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Les textes légaux disent ce que la loi demande (ADR-0137) : Code du numérique du Bénin (loi 2017-20 modifiée), loi 2007-21 sur la
// protection du consommateur, Acte uniforme OHADA sur le droit commercial. Un article supprimé ou récrit sans y penser se voit ici.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { CONDITIONS } from "../api/_conditions.js";
import { EDITEUR, peutVendre } from "../api/_editeur.js";

const SITE = join(dirname(fileURLToPath(import.meta.url)), ".."), lire = (f) => readFileSync(join(SITE, f), "utf8");
const PAGES = ["mentions-legales", "conditions", "conditions-vente", "confidentialite", "donnees-organisations"];
const main = (p) => { const h = lire(`${p}/index.html`); return h.slice(h.indexOf("<main"), h.indexOf("</main>")); };
const texte = (p) => main(p).replace(/<(svg|script|style)[\s\S]*?<\/\1>/g, "").replace(/<[^>]+>/g, " ").replace(/&amp;/g, "&").replace(/[\s\u00a0\u202f]+/g, " ");
const dit = (p, attendus) => { const t = texte(p); for (const [loi, motif] of attendus) assert.match(t, motif, `${p} ne dit plus : ${loi}`); };

test("mentions légales : qui est l'entreprise, qui héberge le site", () => {
  dit("mentions-legales", [["nom (art. 328)", /Archivexa, entreprise individuelle/], ["exploitant", /Daniel Joseph Junior CHABI BOUKO/], ["registre du commerce (OHADA art. 59)", /RB\/ABC\/26 A 146247/], ["identifiant fiscal", /0202641955226/], ["courriel", /read\.archicorp@gmail\.com/], ["lieu", /Abomey-Calavi, Bénin/],
    ["hébergeur du site", /Vercel Inc\./], ["adresse de l'hébergeur", /Covina/], ["hébergeur des données", /Supabase/]]);
});

test("conditions de vente : les informations de l'article 338 du Code du numérique", () => {
  dit("conditions-vente", [
    ["1. les étapes de la commande", /en quatre temps/], ["2. la langue", /se fait en français/], ["3. les données personnelles", /données personnelles|informations personnelles/], ["4. corriger ses erreurs", /corrigez ce qu’il faut/],
    ["5. la confirmation", /Votre reçu s’affiche aussitôt/], ["6. sans confirmation", /n’est pas payée s’annule d’elle-même/], ["7. les conditions pour acheter", /il faut être majeur ou agir pour une organisation/], ["8. la conclusion", /La vente est conclue quand le paiement est confirmé/],
    ["9 et 10. la durée, la fin", /s’arrête à sa date de fin/], ["11. la livraison", /se télécharge sur la page de votre commande/], ["12. la date de livraison", /dès que le paiement est confirmé/], ["13. mauvaise exécution", /rendre contre un remboursement total/],
    ["14. les réclamations", /Un problème avec une commande/], ["15. le contact", /read\.archicorp@gmail\.com/], ["16. les recours", /association de consommateurs/], ["17. la rétractation (art. 347)", /quinze jours ouvrables pour renoncer/], ["18. le remboursement (art. 351)", /dans les trente jours ouvrables/],
    ["19. l'après-vente", /assistance sont comprises pendant toute la durée/], ["20 et 21. les garanties (art. 357 à 370)", /défaut caché.*vingt-quatre mois/], ["22. l'archivage (art. 346)", /pendant dix ans/], ["23. la signature", /La licence se vérifie sur votre ordinateur/], ["24. les codes de conduite", /code de conduite/],
  ]);
  dit("conditions-vente", [["le prix, frais compris (art. 339)", /frais compris/], ["la TVA", /ne facture pas la TVA/], ["aucun prélèvement automatique", /Aucun paiement n’est programmé/], ["le début immédiat, avec accord (art. 350)", /Votre accord est demandé avant le paiement/], ["un exemple chiffré", /2 400 FCFA.*9 600 FCFA/]]);
  // Sans adresse ni téléphone affichés (338-15), la boutique ne s'ouvre pas.
  if (peutVendre()) { assert.ok(texte("mentions-legales").includes(EDITEUR.adresse) && texte("mentions-legales").includes(EDITEUR.telephone)); } else assert.ok(!EDITEUR.adresse || !EDITEUR.telephone);
});

test("confidentialité : ce que demandent les articles 415 à 421 et 437 à 441", () => {
  dit("confidentialite", [["le responsable", /Archivexa/], ["l'usage de chaque information", /Commande : organisation, nom, courriel/], ["le fondement", /Votre accord/], ["la durée", /Trois ans/], ["les destinataires", /Groq.*Supabase|Supabase.*Groq/], ["l'étranger", /hors du Bénin|États-Unis/], ["voir, corriger, effacer, refuser", /à les corriger, à les effacer, ou vous opposer/], ["l'autorité de contrôle", /APDP/], ["son adresse", /contact@apdp\.bj/]]);
  dit("donnees-organisations", [["les rôles (art. 386)", /sous-traitant/], ["les consignes", /instruction/], ["les protections", /chiffrés/], ["les prestataires", /prestataires/], ["une fuite (art. 427)", /vous prévient sans délai/], ["la fin", /À la fin/]]);
});

test("chaque article a sa phrase simple, et les deux langues se correspondent", () => {
  for (const p of PAGES) {
    const fr = main(p), en = main(`en/${p}`), ids = (h) => [...h.matchAll(/<article class="ju-art" id="([\w-]+)">/g)].map((m) => m[1]);
    assert.deepEqual(ids(fr), ids(en), p);
    assert.ok(ids(fr).length >= 4, p);
    for (const h of [fr, en]) {
      const claires = [...h.matchAll(/<p class="ju-clair">([^<]+)<\/p>/g)].map((m) => m[1]);
      assert.equal(claires.length, ids(h).length, p);
      for (const c of claires) assert.ok(c.length <= 95, `${p} : ${c}`);
    }
    for (const q of [`${p}/index.html`, `en/${p}/index.html`]) assert.ok(PAGES.every((n) => lire(q).includes(`/${n}/"`)), `${q} : un texte légal manque dans le pied de page`);
  }
});

test("une version publiée des conditions de vente ne change plus", () => {
  const versions = JSON.parse(lire("textes/versions.json"));
  for (const [v, trace] of Object.entries(versions)) {
    assert.ok(existsSync(join(SITE, `textes/conditions-vente-${v}.txt`)), `le texte de la version ${v} a disparu`);
    assert.equal(createHash("sha256").update(lire(`textes/conditions-vente-${v}.txt`)).digest("hex"), trace, v);
  }
  assert.equal(versions[CONDITIONS.version], CONDITIONS.empreinte);
});
