// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// L'aide de Dossi (ADR-0143) : elle répond sans IA, sait sur quel écran on est, et montre l'endroit sur l'écran lui-même.
import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

import { SHOWS } from "../../src/guide";

type Info = { password: string; admin: string; alice: string };
const info = (): Info => JSON.parse(readFileSync(process.env.URAG_E2E_INFO!, "utf-8"));

async function login(page: Page, who: "admin" | "alice") {
  await page.addInitScript(() => sessionStorage.setItem("ragoria-intro", "1"));
  await page.goto("/connexion");
  await page.getByLabel("Identifiant").fill(info()[who]);
  await page.getByLabel("Mot de passe").fill(info().password);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByLabel("Posez votre question…")).toBeVisible();
}

const help = (page: Page) => page.getByRole("complementary", { name: "Aide" });
const guide = (page: Page) => page.getByRole("dialog", { name: "Dossi vous montre" });

/** L'anneau entoure cet élément, à quelques pixels près. */
async function ringed(page: Page, selector: string) {
  await expect(async () => {
    const ring = (await page.locator(".tour-hole").boundingBox())!;
    const el = (await page.locator(selector).first().boundingBox())!;
    expect(Math.abs(ring.x + 6 - el.x) + Math.abs(ring.y + 6 - el.y) + Math.abs(ring.width - 12 - el.width)).toBeLessThan(4);
  }).toPass({ timeout: 8_000 });
}

test("aide : trouver une réponse, puis se faire montrer l'endroit, étape par étape", async ({ page }) => {
  const asked: string[] = [];
  await login(page, "admin");
  // Une question part en POST ; les relèves de l'écran (GET) peuvent encore arriver juste après la connexion.
  page.on("request", (r) => r.method() === "POST" && /\/(chat|search|assist)/.test(r.url()) && asked.push(r.url()));
  await page.getByRole("complementary", { name: "Ouvrir le menu" }).getByRole("button", { name: "Aide", exact: true }).click();
  await expect(help(page).getByRole("heading", { name: "Sur cet écran" })).toBeVisible();
  await expect(help(page).getByRole("button", { name: "Utiliser Ragoria en 4 gestes" })).toBeVisible();

  await help(page).getByLabel("Que voulez-vous faire ?").fill("ajouter un colègue"); // une faute de frappe
  await help(page).getByLabel("Que voulez-vous faire ?").press("Enter");
  await expect(help(page).getByRole("heading", { name: "Créer le compte d'un collègue" })).toBeFocused();

  // Le groupe « Gestion » est replié : Dossi l'ouvre pour montrer « Administration ».
  await help(page).getByRole("button", { name: "Me montrer" }).click();
  await expect(help(page)).toBeHidden();
  await expect(guide(page)).toContainText("Étape 1 sur 2");
  await ringed(page, '.sidebar a[href="/administration"]');
  await page.locator('.sidebar a[href="/administration"]').click(); // la personne fait le geste elle-même
  await expect(guide(page)).toContainText("Étape 2 sur 2");
  await expect(page).toHaveURL(/onglet=utilisateurs/);
  await ringed(page, "#reglage-nouvel-utilisateur");
  await guide(page).getByRole("button", { name: "J'ai compris" }).click();
  await expect(guide(page)).toBeHidden();
  expect(asked).toEqual([]); // ni IA, ni recherche : rien n'est compté
});

test("aide : au clavier, et une question sans réponse toute prête", async ({ page }) => {
  await login(page, "admin");
  await page.getByLabel("Posez votre question…").focus();
  await page.keyboard.press("F1");
  const field = help(page).getByLabel("Que voulez-vous faire ?");
  await expect(field).toBeFocused();
  await field.fill("thème sombre");
  await expect(help(page).getByRole("link", { name: /Thème clair ou sombre/ })).toBeVisible();
  await field.fill("le loyer du bail Zinsou");
  await expect(help(page)).toContainText("Je n'ai pas de réponse toute prête à cela.");
  await field.press("Escape"); // vide le champ, puis ferme
  await expect(field).toHaveValue("");
  await field.press("Escape");
  await expect(help(page)).toBeHidden();
  await expect(page.getByLabel("Posez votre question…")).toBeFocused();

  await page.keyboard.press("F1");
  await field.fill("le loyer du bail Zinsou");
  await help(page).getByRole("button", { name: "Poser la question à mes documents" }).click();
  await expect(page.getByLabel("Posez votre question…")).toHaveValue("le loyer du bail Zinsou");
});

test("aide sur téléphone : le menu s'ouvre pour montrer, et un dépôt fermé se dit", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 780 });
  await login(page, "admin");
  await page.locator(".topbar").getByRole("button", { name: "Aide" }).click();
  await help(page).getByRole("button", { name: "Ajouter vos propres documents" }).click();
  await help(page).getByRole("button", { name: "Me montrer" }).click();
  await ringed(page, '.sidebar a[href="/mes-documents"]');
  await guide(page).getByRole("button", { name: "Suivant" }).click();
  await expect(page).toHaveURL(/mes-documents/);
  await expect(guide(page)).toContainText(/Prenez une photo du papier|Ouvrez d'abord le dépôt/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.keyboard.press("Escape");
  await expect(guide(page)).toBeHidden();
});

test("aide : une personne sans droits d'administration ne voit que ce qui la concerne", async ({ page }) => {
  await login(page, "alice");
  await page.keyboard.press("F1");
  await expect(help(page)).toContainText("La personne qui gère Ragoria chez vous peut écrire à notre équipe.");
  await expect(help(page).getByRole("link", { name: /Écrire à l'équipe/ })).toHaveCount(0);
  await help(page).getByLabel("Que voulez-vous faire ?").fill("créer un utilisateur");
  await expect(help(page).getByRole("button", { name: "Créer le compte d'un collègue" })).toHaveCount(0);
});

test("aide : chaque « Me montrer » mène à un endroit affiché, sur ordinateur et sur téléphone", async ({ page }) => {
  test.setTimeout(240_000);
  await login(page, "admin");
  const elsewhere = ["ordinateur", "mise-a-jour", "recherche-web"]; // la fenêtre Windows (bureau.spec.ts) ; un bouton que cette organisation n'a pas ouvert
  for (const [width, height] of [[1280, 800], [390, 780]] as const) {
    await page.setViewportSize({ width, height });
    for (const [id, steps] of Object.entries(SHOWS).filter(([x]) => !elsewhere.includes(x))) {
      await page.evaluate((sheet) => window.dispatchEvent(new CustomEvent("ragoria-aide", { detail: { id: sheet, show: true } })), id);
      for (const step of steps) {
        const said = guide(page).getByText(new RegExp([step.say, step.or?.say].filter((x) => x !== undefined).map((x) => x.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s/g, "\\s")).join("|")));
        await expect(said, `${id} (${width} px) : ${step.say}`).toBeVisible();
        await expect(page.locator(".tour-hole")).toBeInViewport();
        const card = (await guide(page).boundingBox())!;
        expect(card.x >= 0 && card.y >= 0 && card.x + card.width <= width && card.y + card.height <= height, `${id} : bulle dans l'écran`).toBe(true);
        await guide(page).locator(".btn-primary").click();
      }
      await expect(guide(page)).toBeHidden();
    }
  }
});
