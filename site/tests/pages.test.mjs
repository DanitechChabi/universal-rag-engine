// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Pages communes (ADR-0123) : ce que tools/site/pages.mjs écrit est à jour, et chaque lien du site mène quelque part.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, posix } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { PAGES, fabriquer } from "../../tools/site/pages.mjs";

const SITE = join(dirname(fileURLToPath(import.meta.url)), "..");
const lire = (f) => readFileSync(join(SITE, f), "utf8");
const html = new Map(PAGES.map((p) => [p, lire(p)]));

test("pages à jour : lancer « node tools/site/pages.mjs » après chaque changement", () => {
  const retard = [...fabriquer()].filter(([f, contenu]) => !existsSync(join(SITE, f)) || lire(f) !== contenu).map(([f]) => f);
  assert.deepEqual(retard, []);
});

test("aucune marque de fusion oubliée dans une page", () => {
  for (const [page, h] of html) assert.ok(!/^(?:<{7}|={7}|>{7})/m.test(h), page);
});

test("liens internes : la page existe, l'ancre aussi", () => {
  const fautes = [];
  // Servis par une fonction (vercel.json) ou ouverts par un script : pas de fichier ni d'ancre à chercher.
  const connus = new Set(["/demo"]), gestes = new Set(["essayer", "telecharger-maintenant"]);
  for (const [page, h] of html) for (const [, adresse] of h.matchAll(/<a\b[^>]*\bhref="([^"]+)"/g)) {
    if (/^(https?:|mailto:)/.test(adresse)) continue;
    const [chemin, ancre] = adresse.split("#"), sans = chemin.split("?")[0];
    if (connus.has(sans)) continue;
    if (/\.\w+$/.test(sans)) { if (!existsSync(join(SITE, sans.slice(1)))) fautes.push(`${page} : ${adresse}`); continue; } // un fichier (film)
    const cible = sans === "" ? page : posix.join(sans.startsWith("/") ? sans.slice(1) : posix.join(posix.dirname(page), sans), "index.html");
    if (!html.has(cible)) fautes.push(`${page} : ${adresse}`);
    else if (ancre && !gestes.has(ancre) && !html.get(cible).includes(`id="${ancre}"`)) fautes.push(`${page} : ${adresse} (ancre absente)`);
  }
  assert.deepEqual(fautes, []);
});

test("images, styles et scripts : chaque fichier demandé existe", () => {
  const fautes = [];
  for (const [page, h] of html) for (const [, a] of h.matchAll(/\b(?:src|srcset|href)="(\/[^"#?]+\.(?:css|js|svg|png|jpe?g|webp|woff2))(?:\?[^"]*)?"/g)) if (!existsSync(join(SITE, a.slice(1)))) fautes.push(`${page} : ${a}`);
  for (const [page, h] of html) for (const [, a] of h.matchAll(/content="https:\/\/ragoria\.vercel\.app(\/[^"?]+\.jpg)/g)) if (!existsSync(join(SITE, a.slice(1)))) fautes.push(`${page} : ${a}`);
  assert.deepEqual(fautes, []);
});

test("les deux langues : même liste de pages, chacune annonce l'autre", () => {
  const seules = new Set(["404.html", "acheter/index.html"]); // en français seulement
  for (const page of html.keys()) {
    if (seules.has(page)) continue;
    const autre = page.startsWith("en/") ? page.slice(3) : `en/${page}`;
    assert.ok(html.has(autre), `${page} : ${autre} manque`);
    const adresse = `https://ragoria.vercel.app/${autre.replace(/index\.html$/, "")}`;
    assert.ok(html.get(page).includes(`hreflang="${autre.startsWith("en/") ? "en" : "fr"}" href="${adresse}"`), `${page} : n'annonce pas ${adresse}`);
    assert.ok(html.get(page).includes(`<html lang="${page.startsWith("en/") ? "en" : "fr"}"`), `${page} : langue`);
  }
});

test("identifiants : jamais deux fois le même sur une page", () => {
  for (const [page, h] of html) {
    const ids = [...h.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1]);
    assert.deepEqual(ids.filter((id, i) => ids.indexOf(id) !== i), [], page);
  }
});

test("mots simples : aucun terme d'informaticien sur l'accueil, les pages de métier et la page Installer", () => {
  // La page Sécurité, les connecteurs et les pages des développeurs ont le droit d'en employer.
  const JARGON = /\b(indexer|indexation|index(?:ed|ing)?|passages? indexés?|vecteurs?|vectors?|embeddings?|tokens?|LLM|RAG|OCR|SCIM|SSO|API REST|PostgreSQL|Argon2id|backend|frontend|provisionnement|provisioning|chunks?|prompt)\b/i;
  const visees = [...html].filter(([p]) => /^(en\/)?(index\.html|(installer|administrations|notaires-avocats|banques-microfinance|ressources-humaines|ecoles-universites|cliniques-sante|ong-projets)\/)/.test(p));
  assert.equal(visees.length, 18);
  for (const [page, h] of visees) {
    const texte = h.slice(h.indexOf("<main"), h.indexOf("</main>")).replace(/<(script|style|svg)\b[\s\S]*?<\/\1>/g, " ").replace(/<[^>]+>/g, " ");
    assert.equal(texte.match(JARGON)?.[0], undefined, page);
  }
});

test("cache : tout style et script est demandé avec la version de son contenu, il peut donc être gardé un an", () => {
  const fautes = [];
  for (const [page, h] of html) for (const [, a] of h.matchAll(/\b(?:src|href)="([^"]+\.(?:css|js)(?:\?[^"]*)?)"/g)) if (!/^https?:/.test(a) && !/\?v=[0-9a-f]{8}$/.test(a)) fautes.push(`${page} : ${a}`);
  assert.deepEqual(fautes, []);
  const regles = JSON.parse(lire("vercel.json")).headers;
  assert.ok(regles.some((r) => r.source.includes("(css|js)") && r.headers.some((e) => e.value.includes("immutable"))));
});

test("page Installer : les étapes annoncées existent, le formulaire est celui de l'accueil, la version est celle en ligne", () => {
  for (const [prefixe, mot] of [["", "étapes"], ["en/", "steps"]]) {
    const h = html.get(`${prefixe}installer/index.html`), accueil = html.get(`${prefixe}index.html`);
    for (const appareil of ["windows", "android"]) {
      const etapes = [...h.matchAll(new RegExp(`id="${appareil}-(\\d)"`, "g"))].map((m) => Number(m[1]));
      assert.deepEqual(etapes, etapes.map((_, i) => i + 1), `${prefixe}${appareil}`);
      assert.match(h, new RegExp(`href="#${appareil}">[^<]*\\b${etapes.length}\\s${mot}<`), `${prefixe}${appareil} : nombre d'étapes annoncé`);
    }
    const formulaire = (x) => x.match(/<!-- formulaire -->[\s\S]*?<!-- \/formulaire -->/)[0];
    assert.equal(formulaire(h), formulaire(accueil), `${prefixe}formulaire`);
    const version = JSON.parse(readFileSync(join(SITE, "../apps/desktop/src-tauri/tauri.conf.json"), "utf8")).version;
    assert.ok(Number(version.replace(/\D/g, "")) >= Number(h.match(/Ragoria_([\d.]+)_x64-setup\.exe/)[1].replace(/\D/g, "")), `${prefixe}version`);
    // Ce qui se dessine ne se lit pas deux fois : les dessins sont cachés aux lecteurs d'écran, le texte dit tout.
    assert.equal((h.match(/class="in-vue" aria-hidden="true"/g) || []).length, 11, `${prefixe}dessins`);
  }
});

test("espaces insécables : aucun signe double ne peut commencer une ligne, en français", () => {
  for (const [page, h] of html) {
    if (page.startsWith("en/") || page === "404.html") continue;
    const texte = h.slice(h.indexOf("<body")).replace(/<!-- essai:(\w+) -->[\s\S]*?<!-- \/essai:\1 -->/g, "").replace(/<!--[\s\S]*?-->/g, "").replace(/<(script|style|pre|code|textarea)\b[\s\S]*?<\/\1>/g, "").replace(/<[^>]+>/g, "\n");
    assert.equal(texte.match(/.{0,30} [?:;»]/)?.[0], undefined, page);
  }
});
