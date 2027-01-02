// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Le premier jour (ADR-0145) : on demande dès que les mots sont lus, et un long document dit où il en est. La lecture en
// deux temps elle-même est vérifiée par tests/integration/test_premier_jour.py ; ici, ce que la personne en voit.
import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

const info = (): Record<string, string> => JSON.parse(readFileSync(process.env.URAG_E2E_INFO!, "utf-8"));

async function entrer(page: Page, qui: "admin" | "alice") {
  await page.addInitScript(() => sessionStorage.setItem("ragoria-intro", "1"));
  await page.goto("/connexion");
  await page.getByLabel("Identifiant").fill(info()[qui]!);
  await page.getByLabel("Mot de passe").fill(info().password!);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByLabel("Posez votre question…")).toBeVisible();
}

const rien = { active: false, scanning: false, running: [] as object[], running_count: 0, queued: 0, done: 0, failed: 0, refining: 0 };

test("la lecture se voit page après page, puis la personne sait qu'elle peut demander", async ({ page }) => {
  let vu: typeof rien = { ...rien, active: true, running: [{ name: "Registre foncier 1998.pdf", progress: 0.376 }], running_count: 1, queued: 11, done: 29 };
  await page.route("**/api/v1/indexing", (route) => route.fulfill({ json: vu }));
  await entrer(page, "admin");
  const carte = page.locator(".ix-card");
  await expect(carte).toContainText("Lecture en cours");
  await expect(carte).toContainText("29 sur 41");
  await expect(carte).toContainText("38 % · Registre foncier 1998.pdf");

  vu = { ...rien, done: 41, refining: 41 };
  await expect(carte.getByRole("status")).toHaveText("Lecture terminée", { timeout: 15_000 });
  await expect(carte.getByRole("status")).toHaveText("Vous pouvez demander", { timeout: 15_000 });
  await expect(carte).toContainText("Encore 41 documents à étudier");
  // La phrase tient dans la carte, sans points de suspension.
  expect(await carte.locator(".ix-file").evaluate((e) => e.scrollWidth - e.clientWidth)).toBeLessThanOrEqual(0);
  await expect(carte).toHaveAttribute("title", /même si votre question emploie d'autres mots/);
  await expect(page.getByLabel("Posez votre question…")).toBeEditable();
  await page.screenshot({ path: "test-results/premier-jour-demander.png" });

  // Sur un téléphone, rien dans la barre du haut : il n'y a rien à attendre.
  await page.setViewportSize({ width: 390, height: 780 });
  await expect(page.locator(".ix-pill")).toHaveCount(0);
  vu = { ...rien };
  await expect(carte).toHaveCount(0, { timeout: 15_000 });
});

test("un long document joint dit où il en est, et n'échoue pas après trois minutes", async ({ page }) => {
  await page.clock.install();
  const fichier = { name: "Plan cadastral.pdf", size_bytes: 9_400_000, status: "processing", detail: null, document_id: null as string | null, progress: null as number | null, refining: false };
  let coupe = false;
  await page.route("**/api/v1/me/documents**", async (route) => {
    if (route.request().method() === "POST") return route.fulfill({ status: 201, json: { name: fichier.name, size_bytes: fichier.size_bytes, status: "pending" } });
    if (coupe) return route.abort();
    return route.fulfill({ json: { enabled: true, available: true, max_documents: 20, max_size_mb: 50, formats: ["pdf", "txt"], used: 1, items: [fichier], source_id: null, naming_rule: null } });
  });
  await entrer(page, "alice");
  await page.locator('input[type="file"]').first().setInputFiles({ name: fichier.name, mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4") });
  const puce = page.locator(".attachment").filter({ hasText: fichier.name });
  await expect(puce).toContainText("lecture…");
  await page.getByLabel("Posez votre question…").fill("À qui appartient la parcelle 12 ?");
  await expect(page.getByRole("button", { name: "Envoyer" })).toBeDisabled();
  fichier.progress = 0.381;
  await page.clock.runFor(1_500);
  await expect(puce).toContainText("lecture… 38 %");

  // Cinq minutes plus tard, et après une coupure du réseau : toujours en lecture, jamais « échec ».
  for (let i = 0; i < 20; i++) await page.clock.runFor(15_000);
  coupe = true;
  for (let i = 0; i < 4; i++) await page.clock.runFor(3_000);
  coupe = false;
  await expect(puce).toContainText("lecture… 38 %");
  Object.assign(fichier, { status: "indexed", document_id: "6a1e0f5e-3a55-4a64-9d6f-6d1b0c0e7a11", progress: null, refining: true });
  await page.clock.runFor(4_000);
  await expect(puce).toContainText("joint");
  await expect(page.getByRole("button", { name: "Envoyer" })).toBeEnabled();
});
