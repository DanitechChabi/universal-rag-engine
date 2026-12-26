// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Partage d'un site par un lien (ADR-0101), de bout en bout : l'application, le vrai code de la passerelle (stockage
// en mémoire) et la vraie page de lecture, avec ses règles de sécurité.
import { readFileSync } from "node:fs";
import { expect, test, type Browser, type Page } from "@playwright/test";

type Info = { password: string; admin: string; alice: string; base_url: string };
const info = (): Info => JSON.parse(readFileSync(process.env.URAG_E2E_INFO!, "utf-8"));

async function login(page: Page, who: "admin" | "alice") {
  await page.addInitScript(() => {
    try {
      sessionStorage.setItem("ragoria-intro", "1");
      localStorage.setItem("ragoria.menu-gestion", "1");
    } catch {
      /* cadre fermé */
    }
  });
  await page.goto("/connexion");
  await page.getByLabel("Identifiant").fill(info()[who]);
  await page.getByLabel("Mot de passe").fill(info().password);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByLabel("Posez votre question…")).toBeVisible();
}

/** Les parcours joués avant sur le même serveur ont pu ajouter des modèles trop petits pour coder un site. */
async function roomForSites(page: Page) {
  const ai = await (await page.request.get("/api/v1/admin/ai")).json();
  const csrf = (await page.context().cookies()).find((c) => c.name === "urag_csrf")?.value ?? "";
  for (const m of ai.models.filter((x: { context_window: number }) => x.context_window < 32_000)) {
    const r = await page.request.patch(`/api/v1/admin/ai/models/${m.id}`, { headers: { "X-CSRF-Token": csrf }, data: { context_window: 32_000 } });
    expect(r.ok()).toBe(true);
  }
}

async function askSite(page: Page) {
  const box = page.getByLabel("Posez votre question…");
  await box.fill("Crée un site web sur les congés du règlement intérieur");
  await box.press("Enter");
  const answer = page.locator(".msg-answer").last();
  await expect(answer.locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  return answer;
}

/** La personne qui reçoit le lien : autre navigateur, sans compte. */
async function open(browser: Browser, url: string) {
  const context = await browser.newContext({ locale: "fr-FR", viewport: { width: 390, height: 780 } });
  await context.route("https://ragoria-ia.vercel.app/**", async (route) => {
    const r = await fetch(route.request().url().replace("https://ragoria-ia.vercel.app", new URL(url).origin));
    await route.fulfill({ status: r.status, headers: Object.fromEntries(r.headers), body: await r.text() });
  });
  const page = await context.newPage();
  await page.goto(url);
  return { page, close: () => context.close() };
}

test("un site se partage par un lien, se met à jour à la même adresse, puis s'arrête", async ({ page, browser, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await login(page, "admin");
  await roomForSites(page);
  const answer = await askSite(page);
  await answer.getByRole("button", { name: "Partager", exact: true }).first().click();
  const panel = page.getByRole("dialog", { name: "Partager par un lien" });
  // Avant l'envoi : ce que le lien donne à lire, ce qui manque, et la promesse exacte.
  await expect(panel.getByRole("region", { name: "Ce que ce lien donne à lire" }).getByRole("listitem")).toHaveCount(1);
  await expect(panel).toContainText("1 information");
  await expect(panel).toContainText(/1 élément reste à compléter\s: téléphone/);
  await expect(panel).toContainText("Archivexa l'héberge sans pouvoir la lire");
  await panel.getByText("7 jours").click();
  await panel.getByRole("button", { name: "Créer le lien" }).click();
  await expect(panel.getByText("Le lien est créé et copié.")).toBeVisible();
  const url = await panel.getByLabel("Lien de la page").inputValue();
  expect(url).toMatch(/^http:\/\/127\.0\.0\.1:\d+\/[\w-]{22}#[1-9A-HJ-NP-Za-km-z]{20,22}$/);
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(url);
  await expect(panel.getByRole("link", { name: "Par courriel" })).toHaveAttribute("href", new RegExp(encodeURIComponent(url).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));

  // La personne qui le reçoit voit la page, sans compte et sans référence aux documents internes.
  const seen = await open(browser, url);
  const inside = seen.page.frameLocator("#page");
  await expect(inside.getByRole("heading", { name: "Notre règlement" })).toBeVisible();
  expect(await inside.locator("html").innerHTML()).not.toMatch(/data-source|data-origine/);
  await expect(seen.page.getByText("Page partagée avec Ragoria")).toBeVisible();
  await seen.close();

  // Une nouvelle version du site dans la même conversation propose de mettre à jour le lien déjà envoyé.
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
  const second = await askSite(page);
  await second.getByRole("button", { name: "Partager", exact: true }).first().click();
  await expect(panel.getByText("Le site a changé depuis l'envoi du lien.")).toBeVisible();
  await panel.getByRole("button", { name: "Mettre à jour la page" }).click();
  await expect(panel.getByText("La page est à jour, à la même adresse.")).toBeVisible();
  await expect(panel.getByLabel("Lien de la page")).toHaveValue(url);
  await page.keyboard.press("Escape");

  // Tous ses liens au même endroit ; un lien arrêté ne montre plus rien.
  await page.goto("/parametres?section=partage");
  const mine = page.getByRole("region", { name: "Mes liens partagés" });
  await expect(mine.getByText("Notre règlement").first()).toBeVisible();
  page.once("dialog", (d) => void d.accept());
  await mine.getByRole("button", { name: "Arrêter" }).click();
  await expect(mine.getByText("Le partage est arrêté et la page effacée")).toBeVisible();
  await mine.getByText("1 lien fermé").click();
  await expect(mine.getByText("Arrêté par vous")).toBeVisible();
  const after = await open(browser, url);
  await expect(after.page.getByRole("heading", { name: "Cette page n'est plus partagée" })).toBeVisible();
  await after.close();
});

test("partage : fermé aux utilisateurs au départ, ouvert puis refermé par l'administrateur", async ({ page, browser }) => {
  const context = await browser.newContext({ locale: "fr-FR", baseURL: test.info().project.use.baseURL });
  const alice = await context.newPage();
  await login(alice, "alice");
  const answer = await askSite(alice);
  await answer.getByRole("button", { name: "Partager", exact: true }).first().click();
  const panel = alice.getByRole("dialog", { name: "Partager par un lien" });
  await expect(panel.getByText("seuls les administrateurs partagent")).toBeVisible();
  await expect(panel.getByRole("button", { name: "Créer le lien" })).toHaveCount(0);
  await alice.keyboard.press("Escape");

  await login(page, "admin");
  await page.goto("/administration?onglet=parametres&reglage=partage");
  const card = page.getByRole("region", { name: "Partage d'un site par un lien" });
  await expect(card.getByRole("radio", { name: /Les administrateurs/ })).toBeChecked();
  await card.getByText("Tous les utilisateurs").click();
  await expect(card.getByRole("radio", { name: /Tous les utilisateurs/ })).toBeChecked();
  await expect(card.getByRole("status")).toBeVisible();

  await answer.getByRole("button", { name: "Partager", exact: true }).first().click();
  await panel.getByRole("button", { name: "Créer le lien" }).click();
  const url = await panel.getByLabel("Lien de la page").inputValue();
  await page.reload();
  await expect(card.getByText("1 lien ouvert")).toBeVisible(); // l'auteur et les dates, jamais l'adresse
  expect(await card.innerHTML()).not.toContain(new URL(url).pathname.slice(1));
  await card.getByText("Personne", { exact: true }).click();
  await expect(card.getByText("Aucun lien ouvert")).toBeVisible({ timeout: 10_000 });
  const seen = await open(browser, url);
  await expect(seen.page.getByRole("heading", { name: "Cette page n'est plus partagée" })).toBeVisible();
  await seen.close();
  await card.getByText("Les administrateurs", { exact: true }).click();
  await context.close();
});

test("partage depuis l'aperçu : la palette choisie part avec la page, Échap ne ferme que le partage", async ({ page, browser }) => {
  await login(page, "admin");
  await roomForSites(page);
  const answer = await askSite(page);
  await answer.getByRole("button", { name: "Voir le résultat" }).click();
  const preview = page.getByRole("dialog").first();
  await preview.locator('.pv-palette input[type="color"]').first().fill("#0a6b4f");
  await preview.locator("> .agent-editor-panel > .agent-editor-foot").getByRole("button", { name: "Partager", exact: true }).click();
  const panel = page.getByRole("dialog", { name: "Partager par un lien" });
  await panel.getByRole("button", { name: "Créer le lien" }).click();
  const url = await panel.getByLabel("Lien de la page").inputValue();
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
  await expect(preview).toBeVisible();
  const seen = await open(browser, url);
  const inside = seen.page.frameLocator("#page");
  await expect(inside.getByRole("heading", { name: "Notre règlement" })).toBeVisible();
  expect(await inside.locator("html").innerHTML()).toContain("rgb(10, 107, 79)");
  await seen.close();
});

// Créer un site (ADR-0111) : la personne décrit son activité, envoie une photo, retouche l'aperçu, complète, publie.
test("un site sur mesure : décrit, illustré, retouché, complété, partagé et téléchargé", async ({ page, browser }) => {
  test.setTimeout(60_000);
  await page.setViewportSize({ width: 390, height: 780 });
  await login(page, "admin");
  await roomForSites(page);
  await page.getByRole("button", { name: /Créer un site web/ }).click();
  const form = page.getByRole("dialog", { name: "Créer un site" });
  await form.getByRole("button", { name: "Continuer" }).click();
  await expect(form.getByText("À remplir pour continuer")).toHaveCount(2);
  await form.getByLabel("Nom").fill("Les Épis d'Akpakpa");
  await form.getByLabel("Activité").fill("boulangerie et pâtisserie");
  await form.getByLabel(/^Ce que vous proposez/).fill("Baguette : 150 FCFA\nGâteau : sur commande");
  await form.getByRole("button", { name: "Continuer" }).click();
  await form.getByLabel(/^Téléphone/).fill("+229 01 97 00 00 00");
  await form.getByRole("button", { name: /lundi à samedi/ }).click();
  await form.getByRole("button", { name: "Continuer" }).click();
  // Sa photo passe devant celles de la photothèque.
  await form.getByLabel("Ajouter des photos").setInputFiles("../../core/src/urag_core/phototheque/four-a-bois.webp");
  await form.getByLabel("Ce que montre la photo").fill("notre four");
  await form.getByRole("radio", { name: /Élégant/ }).click();
  await form.getByRole("button", { name: "Créer mon site" }).click();

  // L'aperçu s'ouvre seul : rien d'autre à trouver.
  const preview = page.getByRole("dialog").filter({ has: page.getByRole("tab", { name: "Résultat" }) });
  const site = preview.frameLocator("iframe");
  await expect(site.getByRole("heading", { name: "Le pain du quartier" })).toBeVisible({ timeout: 30_000 });
  await expect(site.locator('img[data-photo^="p-"]').first()).toBeVisible();
  expect(await site.locator("img").evaluateAll((all) => all.every((x) => (x as HTMLImageElement).src.startsWith("data:")))).toBe(true);
  await expect(site.locator("html")).toHaveJSProperty("scrollWidth", await site.locator("html").evaluate((x) => x.clientWidth)); // rien ne dépasse

  // Un texte et une photo touchés changent aussitôt.
  await preview.getByRole("button", { name: "Retoucher" }).click();
  await site.getByRole("heading", { name: "Le pain du quartier" }).click();
  await preview.getByLabel("Texte", { exact: true }).fill("Le pain encore tiède");
  await preview.getByRole("button", { name: "Appliquer" }).click();
  await expect(site.getByRole("heading", { name: "Le pain encore tiède" })).toBeVisible();
  await preview.getByRole("region", { name: "Photos de la page" }).getByRole("button").last().click();
  const picker = page.getByRole("dialog", { name: "Choisir une photo" });
  await picker.getByLabel("Chercher une photo").first().fill("café");
  await picker.getByLabel("Chercher une photo").first().press("Enter");
  await picker.getByRole("button", { name: /café/i }).first().click();
  await expect(preview.getByText("2 retouches à enregistrer")).toBeVisible();
  await preview.getByRole("button", { name: "Enregistrer" }).click();
  await expect(preview.getByText("2 retouches à enregistrer")).toHaveCount(0);
  await expect(site.getByRole("heading", { name: "Le pain encore tiède" })).toBeVisible({ timeout: 30_000 });

  // Ce qui manque se remplit dans le contrôle ; la page le reprend mot pour mot.
  await preview.getByRole("tab", { name: /^Contrôle/ }).click();
  await preview.getByLabel("Forme juridique").fill("Entreprise individuelle");
  await preview.getByRole("button", { name: "Compléter le site" }).click();
  await expect(site.getByRole("heading", { name: "Le pain encore tiède" })).toBeVisible({ timeout: 30_000 });
  await preview.getByRole("tab", { name: /^Contrôle/ }).click();
  await expect(preview.getByLabel("Forme juridique")).toHaveCount(0);

  const [file] = await Promise.all([page.waitForEvent("download"), preview.getByRole("link", { name: "Télécharger le site" }).click()]);
  expect(file.suggestedFilename()).toBe("site-les-epis-d-akpakpa.zip");

  await preview.getByRole("button", { name: "Partager", exact: true }).click();
  const panel = page.getByRole("dialog", { name: "Partager par un lien" });
  await panel.getByRole("button", { name: "Créer le lien" }).click();
  const seen = await open(browser, await panel.getByLabel("Lien de la page").inputValue());
  const inside = seen.page.frameLocator("#page");
  await expect(inside.getByRole("heading", { name: "Le pain encore tiède" })).toBeVisible();
  expect(await inside.locator("img").first().evaluate((x) => (x as HTMLImageElement).naturalWidth)).toBeGreaterThan(300);
  await seen.close();

  // Dans la conversation : des mots et une image du site, ni code ni référence.
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: /Voir et retoucher le site/ }).last()).toBeVisible();
  await expect(page.locator(".messages-inner")).not.toContainText("(image p-");
  await expect(page.locator(".messages-inner")).not.toContainText("style.css");
});
