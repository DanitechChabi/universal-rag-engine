// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Donne l'accord demandé par Ragoria dans la vraie page Nextcloud, comme une personne le ferait (Login Flow v2).
// Sert aux essais contre un vrai serveur (tests/integration/test_vrais_serveurs.py), jamais à l'application.
//   node tests/e2e/approuver-nextcloud.mjs <adresse de la demande> <compte> ; mot de passe dans NEXTCLOUD_MDP
import { createRequire } from "node:module";
const { chromium } = createRequire(new URL("../../apps/web/package.json", import.meta.url))("playwright");
const [url, account] = process.argv.slice(2);
const browser = await chromium.launch();
const page = await browser.newPage({ locale: "fr-FR" });
await page.goto(url);
await page.locator("#login-form input[type=submit]").click();
await page.locator('input[name="user"]').fill(account);
await page.locator('input[name="password"]').fill(process.env.NEXTCLOUD_MDP);
await page.locator('form[name="login"] button[type="submit"]').click();
await page.locator('form[action*="/login/v2/grant"] input[type=submit]').click({ timeout: 30_000 });
await page.waitForLoadState("networkidle");
console.log(await page.locator("body").innerText());
await browser.close();
