// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Le navigateur des captures (voir captures.py) : ordinateur et téléphone, accueil puis réponse avec la page du document.
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";

const { chromium } = createRequire(new URL("../../apps/web/package.json", import.meta.url))("@playwright/test");
const o = JSON.parse(readFileSync(0, "utf8"));
const ECRANS = {
  ordinateur: { viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 },
  telephone: { viewport: { width: 390, height: 760 }, deviceScaleFactor: 2.5, isMobile: true, hasTouch: true },
};

const navigateur = await chromium.launch();
for (const [nom, ecran] of Object.entries(ECRANS)) {
  const contexte = await navigateur.newContext({ ...ecran, locale: "fr-FR", reducedMotion: "reduce" });
  const page = await contexte.newPage();
  await page.addInitScript(() => sessionStorage.setItem("ragoria-intro", "1"));
  await page.goto(`${o.adresse}/connexion`);
  await page.getByLabel("Identifiant").fill(o.login);
  await page.getByLabel("Mot de passe").fill(o.mot_de_passe);
  await page.getByRole("button", { name: "Se connecter" }).click();
  const zone = page.getByLabel("Posez votre question…");
  await zone.waitFor();
  await page.waitForTimeout(1500);
  const prendre = (suite) => page.screenshot({ path: `${o.dossier}/${nom}-${suite}.png` });
  await prendre("accueil");
  await zone.fill(o.question);
  await zone.press("Enter");
  const reponse = page.locator(".msg-answer").last();
  await reponse.locator(".answer-foot").waitFor({ timeout: 40_000 });
  await page.waitForTimeout(900);
  await prendre("reponse");
  await reponse.locator("button.cite").first().click();
  await page.getByText("C'est écrit ici").first().waitFor({ timeout: 40_000 }); // la phrase est retrouvée sur la page scannée
  await page.waitForTimeout(1200);
  await prendre("source");
  console.log(nom, "pris");
  await contexte.close();
}
await navigateur.close();
