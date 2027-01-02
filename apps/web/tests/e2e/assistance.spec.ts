// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Assistance (ADR-0136), de l'écran de l'administrateur à celui de l'équipe : la vraie interface, la vraie API, et le vrai
// code de la passerelle. L'essai joue l'équipe par les adresses « /_… » du serveur d'essai.
import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

type Info = { password: string; admin: string; equipe: string };
const info = (): Info => JSON.parse(readFileSync(process.env.URAG_E2E_INFO!, "utf-8"));
type Poste = { id: string; client: string; poste: string; version: string };

async function equipe<T>(chemin: string, corps: object = {}): Promise<T> {
  const r = await fetch(info().equipe + chemin, { method: "POST", body: JSON.stringify(corps) });
  expect(r.status, chemin).toBe(200);
  return (await r.json()) as T;
}

async function ouvrir(page: Page) {
  await page.addInitScript(() => sessionStorage.setItem("ragoria-intro", "1"));
  await page.goto("/connexion");
  await page.getByLabel("Identifiant").fill(info().admin);
  await page.getByLabel("Mot de passe").fill(info().password);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByLabel("Posez votre question…")).toBeVisible();
  await page.goto("/administration?onglet=assistance");
  await expect(page.getByRole("heading", { name: "Ce que l'équipe lira" })).toBeVisible();
}

test("partager l'état : montré d'abord, reçu ensuite, effacé à l'arrêt", async ({ page }) => {
  await ouvrir(page);
  const carte = page.locator("#reglage-partage-etat");
  await expect(carte.getByText("Vos documents, et même leurs noms")).toBeVisible();
  await expect(carte.getByText(/^Ragoria \d+\.\d+\.\d+, /)).toBeVisible();
  expect(await equipe<unknown[]>("/_recus")).toEqual([]); // regarder l'écran n'envoie rien

  await carte.getByLabel("Nom de ce serveur").fill("Accueil");
  await expect(carte.getByText("Cabinet Démo, Accueil")).toBeVisible(); // la fiche suit ce qu'on écrit
  await carte.getByRole("button", { name: "Accepter et partager" }).click();
  await expect(carte.getByRole("status")).toContainText("Partagé. Dernier envoi à l'instant.");
  const { postes } = await equipe<{ postes: Poste[] }>("/_postes");
  expect(postes).toHaveLength(1);
  expect([postes[0]!.client, postes[0]!.poste]).toEqual(["Cabinet Démo", "Accueil"]);

  // L'équipe laisse un mot : il s'affiche en haut de l'écran, et ne revient pas une fois lu.
  await equipe("/_poste", { id: postes[0]!.id, geste: "message", texte: "Votre sauvegarde n'a jamais été faite.\nLancez-la une fois." });
  await carte.getByRole("button", { name: "Envoyer maintenant" }).click();
  const mot = page.getByRole("complementary", { name: "Un mot de l'équipe Ragoria" });
  await expect(mot).toContainText("Lancez-la une fois.");
  await mot.getByRole("button", { name: "J'ai lu" }).click();
  await expect(mot).toHaveCount(0);
  await expect.poll(async () => (await equipe<{ poste: { message: { lu: string | null } } }>("/_poste", { id: postes[0]!.id })).poste.message.lu).toBeTruthy();
  await page.reload();
  await expect(carte.getByRole("status")).toContainText("Partagé.");
  await expect(mot).toHaveCount(0);

  page.once("dialog", (d) => void d.accept());
  await carte.getByRole("button", { name: "Arrêter et tout effacer" }).click();
  await expect(carte.getByRole("status")).toContainText("L'équipe n'a plus rien de cette installation.");
  expect((await equipe<{ postes: Poste[] }>("/_postes")).postes).toEqual([]);
  await expect(carte.getByRole("button", { name: "Accepter et partager" })).toBeVisible();
});

test("écrire à l'équipe et suivre sa réponse, sur un téléphone", async ({ browser }) => {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  const page = await context.newPage();
  await ouvrir(page);
  const carte = page.locator("#reglage-ecrire-equipe");
  await carte.getByLabel("De quoi s'agit-il ?").selectOption("documents");
  await carte.getByLabel("Votre message").fill("Trois contrats ne sont pas lus.");
  await carte.getByLabel("Votre adresse électronique").fill("");
  await carte.getByRole("button", { name: "Envoyer à l'équipe" }).click();
  await expect(carte.getByRole("alert")).toContainText("Laissez une adresse électronique ou un numéro WhatsApp");
  await expect(carte.getByLabel("Votre adresse électronique")).toBeFocused(); // le champ à corriger
  await carte.getByLabel("Ou votre numéro WhatsApp").fill("01 00 00 00 00");
  await carte.getByRole("button", { name: "Envoyer à l'équipe" }).click();
  await expect(carte.getByRole("status")).toContainText(/Votre demande porte le numéro R-\d{6}-\w{5}/);
  const numero = /R-\d{6}-\w{5}/.exec((await carte.getByRole("status").textContent()) ?? "")![0];
  await expect(carte.getByLabel("Votre message")).toHaveValue("");

  // La demande s'ouvre d'elle-même ; l'équipe répond, la personne dit si cela suffit.
  const demande = page.getByRole("region", { name: "Vos demandes" });
  await expect(demande.getByText("Trois contrats ne sont pas lus.")).toBeVisible();
  await equipe("/_demande", { numero, geste: "repondre", texte: "S'ouvrent-ils avec un mot de passe ?" });
  // La réponse s'annonce sur n'importe quel écran, et un geste l'ouvre ; lue, elle ne s'annonce plus.
  await page.goto("/");
  const annonce = page.getByRole("complementary", { name: "Un mot de l'équipe Ragoria" });
  await expect(annonce).toContainText("L'équipe Ragoria a répondu à votre demande « Un document mal lu ou introuvable ».");
  await annonce.getByRole("link", { name: "Lire la réponse" }).click();
  await expect(demande.getByText("S'ouvrent-ils avec un mot de passe ?")).toBeVisible();
  await expect(annonce).toHaveCount(0);
  await demande.getByRole("button", { name: "Pas encore" }).click();
  await demande.getByLabel("Dites ce qui manque").fill("Oui, tous les trois. Que faire ?");
  await demande.getByRole("button", { name: "Envoyer", exact: true }).click();
  await expect(demande.getByText("Oui, tous les trois. Que faire ?")).toBeVisible();
  await expect(demande.getByText("Réponse sous 24 h")).toBeVisible();
  await equipe("/_demande", { numero, geste: "repondre", texte: "Retirez-le, puis relancez la lecture." });
  await page.reload(); // l'adresse garde la demande ouverte
  await demande.getByRole("button", { name: "Oui, c'est réglé" }).click();
  await expect(demande.getByText("Réglée")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  page.once("dialog", (d) => void d.accept());
  await demande.getByRole("button", { name: "Effacer cette demande" }).click();
  await expect(demande).toHaveCount(0);
  await context.close();
});
