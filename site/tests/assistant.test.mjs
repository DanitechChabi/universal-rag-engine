// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La fenêtre de l'assistant et la page Assistance (ADR-0135).
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const SITE = join(dirname(fileURLToPath(import.meta.url)), ".."), lire = (f) => readFileSync(join(SITE, f), "utf8");
const PAGES = readdirSync(SITE, { recursive: true }).map(String).filter((f) => f.endsWith("index.html") && !f.includes("node_modules"));

test("le bouton est sur chaque page, mène à l'assistance sans script, et charge des fichiers qui existent", () => {
  assert.ok(PAGES.length > 50);
  for (const p of PAGES) {
    const h = lire(p), b = [...h.matchAll(/<a class="aide-btn"[^>]*>/g)];
    assert.equal(b.length, 1, p);
    assert.equal(h.split('src="/assistant.js').length, 2, p);
    const en = p.startsWith("en/"), a = Object.fromEntries([...b[0][0].matchAll(/([\w-]+)="([^"]*)"/g)].map((m) => [m[1], m[2]]));
    assert.equal(a.href, en ? "/en/assistance/" : "/assistance/");
    assert.match(a["data-fiches"], en ? /questions-en/ : /questions-fr/);
    for (const n of ["data-style", "data-essai", "data-moteur", "data-fiches"]) assert.ok(existsSync(join(SITE, a[n].split("?")[0])) && /\?v=\w{8}$/.test(a[n]), `${p} ${n}`);
  }
});

test("chaque question proposée a une réponse toute prête, dans les deux langues, pour les mêmes pages", () => {
  const cles = {};
  for (const l of ["fr", "en"]) {
    const window = {}, c = vm.createContext({ window });
    for (const f of ["essai.js", `questions-${l}.js`, "questions.js"]) vm.runInContext(lire(f), c);
    const Q = window.RAGORIA_QUESTIONS;
    cles[l] = Object.keys(Q.idees).join();
    for (const [page, idees] of Object.entries(Q.idees)) for (const q of idees) assert.equal(window.RagoriaQuestions.chercher(Q, q)[0]?.f.q, q, `${l} ${page}`);
  }
  assert.equal(cles.fr, cles.en);
});

test("la fenêtre n'appelle que l'aide de ce site, et prévient avant que la question parte", () => {
  for (const f of ["assistant.js", "assistance.js"]) assert.deepEqual([...new Set([...lire(f).matchAll(/fetch\(([^,]+)/g)].map((m) => m[1]))], ['"/api/aide"'], f);
  const s = lire("assistant.js");
  for (const mots of ["N’écrivez rien de confidentiel", "passe par une IA en ligne", "Write nothing confidential", "Rédigé par une IA", "Written by an AI"]) assert.ok(s.includes(mots), mots);
  assert.ok(!/localStorage[^;]*ragoria-aide/.test(s), "la conversation doit disparaître avec l'onglet");
});

test("assistance : les deux langues disent la même chose, et chaque panne a un geste", () => {
  const [fr, en] = ["assistance/index.html", "en/assistance/index.html"].map(lire);
  const compter = (h, r) => (h.match(r) || []).length;
  for (const r of [/<details>/g, /<li>/g, /data-sujet="/g, /class="sv-groupe"/g]) assert.equal(compter(fr, r), compter(en, r), String(r));
  assert.ok(compter(fr, /class="sv-groupe"/g) === 5 && compter(fr, /class="sv-encore"/g) === 5);
  assert.deepEqual([...fr.matchAll(/data-sujet="(\w+)"/g)].map((m) => m[1]), [...en.matchAll(/data-sujet="(\w+)"/g)].map((m) => m[1]));
});

test("les boutons cités dans l'assistance existent dans l'application", () => {
  const appli = readFileSync(join(SITE, "../apps/web/src/i18n.ts"), "utf8") + readFileSync(join(SITE, "../apps/desktop/src-tauri/src/lib.rs"), "utf8");
  for (const mot of ["Relire", "Synchroniser", "Activer une licence", "Mot de passe oublié ?", "Pour le dépannage", "En cas de souci", "Redémarrer Ragoria", "Connecteurs", "Échec", "Cet ordinateur"]) assert.ok(appli.includes(mot) && lire("assistance/index.html").replace(/\u00a0/g, " ").includes(mot), mot);
});
