// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La page dans la fenêtre Windows (ADR-0095), contre la vraie API : seules la fenêtre (Tauri) et les routes réservées
// au poste (/desktop/*) sont simulées. Leur vrai comportement est couvert par tests/integration/test_bureau.py.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

type Info = { password: string; admin: string };
const info = (): Info => JSON.parse(readFileSync(process.env.URAG_E2E_INFO!, "utf-8"));
const DAY = 86_400;

type Folder = { kind: string; name: string; path: string; count: number; complete: boolean; cloud: number; kinds: Record<string, number>; newest: number | null; added: boolean };
const folder = (over: Partial<Folder>): Folder => ({
  kind: "documents", name: "Documents", path: "C:\\Users\\Afi\\Documents", count: 214, complete: true, cloud: 0,
  kinds: { pdf: 170, photos: 44 }, newest: Date.now() / 1000 - 3 * DAY, added: false, ...over,
});

type Opened = { files: { id: string; name: string; size: number; document_id: string | null }[]; folders: { id: string; name: string; path: string; count: number }[] };

/** Ordinateur simulé ; `poste` se modifie en cours de test comme le ferait la vraie fenêtre. */
async function ordinateur(page: Page, { folders = [] as Folder[], health = null as object | null, noSource = false } = {}) {
  const poste = { opened: { files: [], folders: [] } as Opened, added: [] as string[][], cleared: 0, repaired: 0, saved: 0 };
  await page.addInitScript(() => {
    sessionStorage.setItem("ragoria-intro", "1");
    const w = window as unknown as Record<string, unknown>;
    const app: Record<string, unknown> = { version: "1.0.0", data_dir: "C:\\Ragoria", autostart: true, reminders: true, shortcut: true, shortcut_keys: "Ctrl + Alt + R" };
    const names: Record<string, string> = { demarrage: "autostart", raccourci: "shortcut", rappels: "reminders" };
    w.isTauri = true;
    w.calls = [];
    w.__TAURI_INTERNALS__ = {
      invoke: async (cmd: string, args?: { name: string; on: boolean }) => {
        (w.calls as unknown[]).push([cmd, args]);
        if (cmd === "app_info") return app;
        if (cmd === "set_option") {
          if (args!.name === "demarrage") throw new Error("refusé");
          app[names[args!.name]!] = args!.on;
          return { ...app };
        }
        return cmd === "pick_folder" ? "D:\\Archives" : null;
      },
    };
  });
  await page.route("**/api/v1/desktop/folders", async (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: { items: folders } });
    poste.added.push(route.request().postDataJSON().paths);
    return route.fulfill({ status: 201, json: { added: ["x"], already: [] } });
  });
  await page.route("**/api/v1/desktop/opened", (route) => {
    if (route.request().method() !== "DELETE") return route.fulfill({ json: poste.opened });
    poste.cleared++;
    poste.opened = { files: [], folders: [] };
    return route.fulfill({ status: 204 });
  });
  await page.route("**/api/v1/desktop/opened/*", (route) =>
    route.fulfill({ contentType: "text/plain", body: `Facture ${route.request().url().split("/").pop()} : 12 500 FCFA à régler avant le 30/12/2026.` }),
  );
  if (health) {
    await page.route("**/api/v1/admin/entretien", (route) => {
      if (route.request().method() === "POST") poste.repaired++;
      return route.fulfill({ json: route.request().method() === "POST" ? { restored: 12, retried: 2, removed: 0 } : health });
    });
    await page.route("**/api/v1/admin/backup", (route) => {
      poste.saved++;
      return route.fulfill({ status: 202, json: {} });
    });
  }
  if (noSource) await page.route("**/api/v1/sources", (r) => (r.request().method() === "GET" ? r.fulfill({ json: { items: [], local_roots: [] } }) : r.continue()));
  await page.request.post("/api/v1/auth/login", { data: { login: info().admin, password: info().password } });
  return poste;
}
const say = (page: Page, event: string) => page.evaluate((e) => window.dispatchEvent(new Event(e)), event);

/** Ouvert d'office sur un vrai poste ; la base d'essai est celle d'un serveur, rendue ensuite telle quelle. */
async function depots(playwright: { request: { newContext: (o: object) => Promise<APIRequestContext> } }, baseURL: string | undefined, enabled: boolean) {
  const api = await playwright.request.newContext({ baseURL });
  await api.post("/api/v1/auth/login", { data: { login: info().admin, password: info().password } });
  const csrf = (await api.storageState()).cookies.find((c) => c.name === "urag_csrf")!.value;
  const r = await api.put("/api/v1/admin/settings/uploads", { data: { enabled, max_documents: 20, max_size_mb: 20 }, headers: { "X-CSRF-Token": csrf } });
  expect(r.status()).toBe(204);
  await api.dispose();
}
test.beforeAll(({ playwright, baseURL }) => depots(playwright, baseURL, true));
test.afterAll(({ playwright, baseURL }) => depots(playwright, baseURL, false));

test("première ouverture : les dossiers trouvés sont proposés, puis lus en un geste", async ({ page }) => {
  const poste = await ordinateur(page, {
    noSource: true,
    folders: [folder({}), folder({ kind: "onedrive", name: "OneDrive", path: "C:\\Users\\Afi\\OneDrive", count: 1, kinds: { word: 1 }, cloud: 312 })],
  });
  await page.goto("/");
  const card = page.getByRole("region", { name: /Où sont vos papiers/ });
  await expect(card).toContainText(/214 papiers · surtout des PDF · le dernier il y a 3 jours/);
  await expect(card).toContainText("312 autres sont restés en ligne");
  await expect(page.getByText("Bien démarrer")).toHaveCount(0); // une seule question à la fois
  await card.getByRole("checkbox", { name: /OneDrive/ }).uncheck();
  await card.getByRole("button", { name: "Lire ce dossier" }).click();
  await expect(page.getByText(/C'est parti\s: Ragoria lit votre dossier/)).toBeVisible();
  expect(poste.added).toEqual([["C:\\Users\\Afi\\Documents"]]);
  await page.getByLabel("Posez votre question…").fill("Et maintenant ?"); // rien n'est bloqué pendant la lecture
});

test("un papier envoyé depuis l'Explorateur arrive joint à la question", async ({ page }) => {
  const poste = await ordinateur(page);
  await page.goto("/");
  await expect(page.getByLabel("Posez votre question…")).toBeVisible();
  const id = `${Date.now()}`;
  poste.opened = { files: [{ id, name: `facture-${id}.txt`, size: 60, document_id: null }], folders: [] };
  await say(page, "ragoria-ouvrir");
  const chip = page.locator(".attachment");
  await expect(chip).toContainText(`facture-${id}`);
  await expect(chip).toHaveClass(/attachment-ready/, { timeout: 20_000 });
  expect(poste.cleared).toBe(1); // reçu une fois, jamais deux
  await expect(page.getByLabel("Posez votre question…")).toBeFocused();
});

test("un dossier envoyé depuis l'Explorateur demande l'accord, puis se lit", async ({ page }) => {
  const poste = await ordinateur(page);
  poste.opened = { files: [], folders: [{ id: "d", name: "Papiers maison", path: "D:\\Papiers maison", count: 48 }] };
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Reçu de votre ordinateur" })).toBeVisible();
  await expect(page.locator(".share-card")).toContainText("48 papiers");
  expect(poste.added).toEqual([]);
  await page.getByRole("button", { name: "Lire ce dossier" }).click();
  await expect(page).toHaveURL(/\/connecteurs$/);
  expect(poste.added).toEqual([["D:\\Papiers maison"]]);
});

test("raccourci clavier et rappel du matin ouvrent le bon écran", async ({ page }) => {
  await ordinateur(page);
  await page.goto("/taches");
  await expect(page.locator("h1")).toBeVisible();
  await say(page, "ragoria-question");
  await expect(page.getByLabel("Posez votre question…")).toBeFocused();
  await say(page, "ragoria-echeances");
  await expect(page).toHaveURL(/\/mes-documents$/);
});

test("« Cet ordinateur » : l'état, la réparation, la sauvegarde et les réglages de la fenêtre", async ({ page }) => {
  const poste = await ordinateur(page, {
    health: {
      documents: 1507, index: { available: true, lost: 12, restoring: 0 }, failed: { count: 1, items: [{ id: "1", title: "Contrat 2019", reason: "Ce PDF est protégé par un mot de passe." }] },
      pending: 0, away: [{ name: "Clé USB", reason: "Disque débranché." }], last_backup: new Date().toISOString(), disk: { free: 142e9, total: 476e9 }, database_bytes: 1,
    },
  });
  await page.goto("/parametres?section=ordinateur");
  await expect(page.getByRole("heading", { name: "3 points à regarder." })).toBeVisible();
  await page.getByText("Lesquels, et pourquoi").click();
  await expect(page.getByText("Ce PDF est protégé par un mot de passe.")).toBeVisible();
  await page.getByRole("button", { name: "Réparer" }).click();
  await expect(page.getByText(/Rien n'est supprimé/)).toBeVisible();
  await page.getByRole("button", { name: "Sauvegarder", exact: true }).click();
  await expect(page.getByText(/Sauvegarde lancée/)).toBeVisible();
  expect([poste.repaired, poste.saved]).toEqual([1, 1]);

  const rappels = page.getByRole("switch", { name: /Prévenir avant une échéance/ });
  await rappels.click();
  await expect(rappels).not.toBeChecked();
  const demarrage = page.getByRole("switch", { name: /Ouvrir avec Windows/ });
  await demarrage.click();
  await expect(page.getByText(/Windows a refusé ce changement/)).toBeVisible();
  await expect(demarrage).toBeChecked(); // un refus ne laisse jamais croire que c'est fait
  await expect(page.getByText("Mot de passe", { exact: true })).toHaveCount(0); // la session Windows en tient lieu
});

test("IA en ligne muette : l'IA de l'ordinateur s'installe sous l'erreur, puis reprend la question", async ({ page }) => {
  await ordinateur(page);
  const model = { id: "legere", size: 1_200_000_000, done: 0, right: 7, memory: 6e9, fits: true };
  const ai = { available: true, state: "absent", message: null, pct: null as number | null, model: null as string | null, speed: null, memory: 8e9, recommended: "legere", choices: [model] };
  await page.route("**/api/v1/admin/ai/local", (route) => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toEqual({ model: "legere" });
      Object.assign(ai, { state: "downloading", pct: 42 });
      return route.fulfill({ status: 202, json: ai });
    }
    return route.fulfill({ json: ai });
  });
  let asked = 0;
  await page.route("**/api/v1/chat", (route) => {
    asked++;
    if (asked > 1) return route.continue();
    const data = { code: "ai.unavailable", detail: "", message: "Vos questions du jour sont épuisées." };
    return route.fulfill({ contentType: "text/event-stream", body: `event: error\ndata: ${JSON.stringify(data)}\n\n` });
  });
  await page.goto("/");
  const box = page.getByRole("textbox", { name: /Posez votre question/ });
  await box.fill("Quel est le montant du loyer ?");
  await box.press("Enter");
  await expect(page.getByRole("alert")).toHaveText("Vos questions du jour sont épuisées."); // aucun renvoi vers un administrateur
  const offer = page.getByRole("region", { name: "Ragoria peut aussi répondre sans Internet" });
  await expect(offer.getByRole("link", { name: "En savoir plus" })).toBeVisible();
  await offer.getByRole("button", { name: /Installer \(1,2\sGo\)/ }).click();
  await expect(offer.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "42");
  Object.assign(ai, { state: "ready", model: "legere", pct: 100 });
  await offer.getByRole("button", { name: "Reposer ma question" }).click();
  await expect(page.locator(".msg-answer").last().locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  await expect(offer).toHaveCount(0);
  expect(asked).toBe(2);
});

test("écran de démarrage : le nom s'encre avec les vraies étapes, sans jamais reculer (ADR-0112)", async ({ page }) => {
  await page.addInitScript(() => {
    const w = window as unknown as Record<string, unknown>;
    w.__TAURI__ = {
      core: { invoke: async (cmd: string) => (cmd === "app_info" ? { version: "1.0.0" } : null) },
      event: { listen: (_: string, on: (e: object) => void) => (w.etape = (payload: object) => on({ payload })) },
    };
  });
  await page.goto(pathToFileURL(resolve(import.meta.dirname, "../../../desktop/ui/index.html")).href);
  const word = page.getByRole("progressbar", { name: "Démarrage de Ragoria" });
  const step = (s: object) => page.evaluate((x) => (window as unknown as { etape: (y: object) => void }).etape(x), s);
  const inked = async () => Number(await word.getAttribute("aria-valuenow"));
  let before = 0;
  for (const s of [{ step: "profile" }, { step: "database" }, { step: "vectors" }, { step: "models", pct: 50, message: "Téléchargement" }, { step: "api" }]) {
    await step({ state: "starting", ...s });
    expect(await inked()).toBeGreaterThan(before);
    before = await inked();
    if ("pct" in s) await expect(page.getByText("Téléchargement · 50 %")).toBeVisible();
  }
  // Premier téléchargement (ADR-0131) : où il en est, le temps qui reste, et ce qui se passe quand la connexion tombe.
  await step({ state: "starting", step: "models", pct: 41.6, message: "Téléchargement de ce qui sert à lire vos documents\n540 Mo sur 1,3 Go, encore 12 minutes. Une seule fois." });
  await expect(page.locator("#status")).toHaveText("Téléchargement de ce qui sert à lire vos documents · 42 %");
  await expect(page.locator("#hint")).toHaveText("540 Mo sur 1,3 Go, encore 12 minutes. Une seule fois.");
  await step({ state: "starting", step: "models", pct: 41.6, message: "Connexion perdue\nVérifiez votre accès à Internet." });
  await expect(page.locator("#hint")).toHaveText("Vérifiez votre accès à Internet.");
  await step({ state: "starting", step: "database" }); // une étape revient : l'encre reste où elle est
  expect(await inked()).toBe(before);
  await expect(page.locator("#hint")).toBeEmpty();
  await step({ state: "error", message: "Le disque est plein." });
  await expect(page.getByText("Le disque est plein.")).toBeVisible();
  await page.getByRole("button", { name: "Réessayer" }).click();
  expect(await inked()).toBe(0);
  await step({ state: "ready" });
  expect(await inked()).toBe(100);
});

test("fenêtre Windows : l'application reprend le nom déjà encré, sans rejouer l'ouverture (ADR-0112)", async ({ page }) => {
  await page.addInitScript(() => ((window as unknown as { isTauri: boolean }).isTauri = true));
  let answer = () => {};
  const late = new Promise<void>((resolve) => (answer = resolve));
  await page.route("**/api/v1/auth/me", async (route) => (await late, route.continue()));
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("data-ouverture", "suite");
  await expect(page.locator("#ouverture .encre")).toHaveCSS("mask-image", "none");
  await expect(page.locator("#ouverture .encre")).toHaveCSS("animation-name", "none");
  answer();
  await expect(page.locator("#ouverture")).toHaveCount(0, { timeout: 2_000 });
});

test("mises à jour : annoncée avec ce qu'elle apporte, téléchargée par le navigateur, puis racontée une fois", async ({ page }) => {
  await ordinateur(page);
  const suivante = { version: "9.1.0", taille: 268_000_000, nouveautes: ["La recherche répond deux fois plus vite."], lien: "https://github.com/DanitechChabi/ragoria-telechargements/releases/download/v9.1.0/Ragoria_9.1.0_x64-setup.exe" };
  const vu = { version: "9.0.0", nouveautes: [] as string[], store: false, suivie: true, prevenir: true, verifie: "2027-01-02T08:00:00+00:00", suivante: suivante as typeof suivante | null };
  const fait = { cherche: 0, regle: [] as boolean[] };
  await page.route("**/api/v1/mises-a-jour**", (route) => {
    const r = route.request();
    if (r.method() === "POST") fait.cherche++;
    if (r.method() === "PUT") {
      vu.prevenir = r.postDataJSON().prevenir;
      fait.regle.push(vu.prevenir);
    }
    return route.fulfill({ json: vu });
  });
  const ouvertes: string[] = [];
  await page.context().route("https://github.com/**", (route) => {
    ouvertes.push(route.request().url());
    return route.fulfill({ contentType: "text/html", body: "téléchargement" });
  });
  await page.goto("/");
  const annonce = page.getByRole("complementary", { name: "Ragoria 9.1.0 est prêt" });
  await expect(annonce).toContainText("La recherche répond deux fois plus vite.");
  await expect(annonce).toContainText("vos réglages restent en place");
  await annonce.getByRole("link", { name: "Télécharger (268 Mo)" }).click();
  await expect.poll(() => ouvertes).toEqual([suivante.lien]);
  await expect(annonce.getByRole("listitem").filter({ hasText: "Exécuter quand même" })).toBeVisible();
  await annonce.getByRole("button", { name: "Fermer" }).click();
  await expect(annonce).toHaveCount(0);
  await page.reload(); // une semaine de calme
  await expect(page.getByLabel("Posez votre question…")).toBeVisible();
  await expect(annonce).toHaveCount(0);

  // « Rechercher des mises à jour », près de l'horloge : la page des réglages cherche toute seule.
  vu.suivante = null;
  await say(page, "ragoria-mises-a-jour");
  const carte = page.locator("#reglage-fenetre");
  await expect(carte.getByRole("status")).toHaveText("C'est la dernière version.");
  await expect(page).toHaveURL(/section=ordinateur/);
  expect(fait.cherche).toBe(1);
  await carte.getByRole("switch", { name: /Prévenir quand une version plus récente est prête/ }).click();
  await expect.poll(() => fait.regle).toEqual([false]);

  // « Comment mettre à jour ? » : Dossi répond, puis montre l'endroit, depuis un autre écran (ADR-0143).
  await page.goto("/mes-documents");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.keyboard.press("F1");
  const aide = page.getByRole("complementary", { name: "Aide" });
  await aide.getByLabel("Que voulez-vous faire ?").fill("mettre à jour");
  await aide.getByLabel("Que voulez-vous faire ?").press("Enter");
  await expect(aide.getByRole("heading", { name: "Mettre Ragoria à jour" })).toBeFocused();
  await aide.getByRole("button", { name: "Me montrer" }).click();
  await expect(page).toHaveURL(/section=ordinateur/);
  await expect(page.getByRole("dialog", { name: "Dossi vous montre" })).toContainText("Chercher une nouvelle version");
  await expect(page.locator(".tour-hole")).toBeInViewport();
  await page.getByRole("dialog", { name: "Dossi vous montre" }).getByRole("button", { name: "J'ai compris" }).click();

  // Mis à jour : ce qui a changé se lit une fois. Les vraies phrases de la dernière version, toutes : c'est le cas le plus haut.
  const vraies = Object.values(JSON.parse(readFileSync("../../core/src/urag_core/nouveautes.json", "utf-8")) as Record<string, Record<string, string[]>>).at(-1)!;
  const toutes = [...vraies.tous!, ...vraies.administrateur!];
  const suite = toutes.length - 3 >= 2; // trois d'abord, les autres d'une touche
  Object.assign(vu, { version: "9.1.0", nouveautes: toutes });
  await page.goto("/");
  const raconte = page.getByRole("complementary", { name: "Ragoria a été mis à jour : version 9.1.0" });
  await expect(raconte.getByRole("listitem")).toHaveText(suite ? toutes.slice(0, 3) : toutes);
  // Sur un petit écran, le mot prend sa place sans coller au menu ni ajouter une deuxième barre de défilement.
  await page.setViewportSize({ width: 1016, height: 690 });
  const place = await page.locator("main").evaluate((m) => {
    // Un accueil long, avec un mot pour les lecteurs d'écran tout en bas : vu sous Windows avec de vrais documents.
    const bas = document.createElement("div");
    bas.style.cssText = "flex: none; height: 1500px; padding-top: 1400px";
    bas.innerHTML = '<span class="visually-hidden">Fin de la liste</span>';
    m.querySelector(".welcome")!.append(bas);
    const marge = m.querySelector(".team-note")!.getBoundingClientRect().left - m.getBoundingClientRect().left;
    const deborde = m.scrollHeight - m.clientHeight;
    bas.remove();
    return { deborde, marge };
  });
  expect(place.deborde).toBeLessThanOrEqual(1);
  expect(place.marge).toBeGreaterThanOrEqual(12);
  await expect(page.getByLabel("Posez votre question…")).toBeInViewport();
  if (suite) await raconte.getByRole("button", { name: `Voir ${toutes.length - 3} autres nouveautés` }).click();
  await expect(raconte.getByRole("listitem")).toHaveText(toutes);
  await raconte.getByRole("button", { name: "C'est compris" }).click();
  await page.reload();
  await expect(page.getByLabel("Posez votre question…")).toBeVisible();
  await expect(raconte).toHaveCount(0);
});
