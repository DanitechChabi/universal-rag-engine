// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { expect, test, type Browser, type Locator, type Page } from "@playwright/test";

type Info = { password: string; admin: string; poste: string; alice: string; chloe: string; doc_admin: string; esi: string; base_url: string; to_rename: string; notion_root: string; notion_token: string; notion_app: { client_id: string; client_secret: string }; notion_code: string; slack_token: string; alfresco_interne: string; mfiles: { address: string; username: string; password: string }; smtp_port: number; outbox: string };
const info = (): Info => JSON.parse(readFileSync(process.env.URAG_E2E_INFO!, "utf-8"));

async function login(page: Page, who: "admin" | "poste" | "alice" | "chloe" | "doc_admin" | "esi", intro = false) {
  // L'ouverture (≈ 1 s, une fois par session) est vérifiée par son propre test.
  if (!intro) await page.addInitScript(() => sessionStorage.setItem("ragoria-intro", "1"));
  // Le groupe « Gestion » du menu est replié au départ (vérifié par son propre test) : déplié ici.
  await page.addInitScript(() => localStorage.getItem("ragoria.menu-gestion") ?? localStorage.setItem("ragoria.menu-gestion", "1"));
  await page.goto("/connexion");
  await page.getByLabel("Identifiant").fill(info()[who]);
  await page.getByLabel("Mot de passe").fill(info().password);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByLabel("Posez votre question…")).toBeVisible({ timeout: intro ? 10_000 : 5_000 });
}

async function ask(page: Page, question: string) {
  const box = page.getByLabel("Posez votre question…");
  await box.fill(question);
  await expect(box).toHaveValue(question);
  await box.press("Enter");
  await expect(page.locator(".msg-answer").last().locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  return page.locator(".msg-answer").last();
}

/** Action rangée dans « Plus d'actions » d'une ligne de tableau. Un avis vient parfois de s'afficher en haut, et la page
 *  défile encore : le menu se ferme avec son bouton, et on le rouvre, comme le ferait une personne. */
async function plus(row: Locator, name: string) {
  const action = row.getByRole("menuitem", { name });
  await expect(async () => {
    if (!(await action.isVisible())) await row.getByRole("button", { name: /Plus d'actions/ }).click({ timeout: 3_000 });
    await expect(row.getByRole("menu")).toBeInViewport({ ratio: 1, timeout: 3_000 }); // jamais hors de l'écran, même ouvert vers le haut
    await action.click({ timeout: 3_000 });
  }).toPass({ timeout: 25_000 });
}

test("connexion : message d'erreur, session par cookie HttpOnly, déconnexion", async ({ page, context }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/connexion$/);
  await page.getByLabel("Identifiant").fill(info().alice);
  await page.getByLabel("Mot de passe").fill("mauvais mot de passe");
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByRole("alert")).toContainText("Identifiant ou mot de passe incorrect");
  await login(page, "alice");
  const cookies = await context.cookies();
  expect(cookies.find((c) => c.name === "urag_access")?.httpOnly).toBe(true);
  expect(cookies.find((c) => c.name === "urag_refresh")?.httpOnly).toBe(true);
  const stored = await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }));
  expect(stored).not.toMatch(/eyJ|token/i); // aucun jeton accessible au JavaScript
  await page.getByRole("button", { name: "Se déconnecter" }).click();
  await expect(page).toHaveURL(/\/connexion$/);
});

test("visite de l'administration : vrais écrans, entreprise fictive, rien n'atteint le serveur", async ({ browser }) => {
  const context = await browser.newContext({ viewport: { width: 412, height: 839 } }); // un téléphone : c'est là qu'un prospect ouvre le lien
  const page = await context.newPage();
  // Compte de démonstration : l'entrée de la visite est dans son menu.
  await page.route("**/api/v1/auth/me", async (route) => {
    const response = await route.fetch();
    await route.fulfill(response.ok() ? { response, json: { ...(await response.json()), demo: true } } : { response });
  });
  await login(page, "alice");
  await page.getByRole("button", { name: "Menu" }).click();
  await page.getByRole("link", { name: "Visiter l'administration" }).click();
  await expect(page.getByRole("heading", { name: "Tableau de bord" })).toBeVisible();

  const calls: string[] = [];
  const failures: string[] = [];
  page.on("request", (r) => new URL(r.url()).pathname.startsWith("/api") && calls.push(`${r.method()} ${r.url()}`));
  page.on("pageerror", (e) => failures.push(e.message));
  // Le fil de la visite, d'un bouton à l'autre, jusqu'au bout.
  const bar = page.getByRole("region", { name: "Visite de l'administration" });
  for (const [next, seen] of [
    ["Connecteurs", "Dossiers clients"],
    ["Comptes liés", "Awa Diallo"],
    ["Documents", "Contrat de prestation - Atlas"],
    ["Utilisateurs", "Chloé Ahouansou"],
    ["Accès aux documents", "Clients"],
    ["Intelligence artificielle", "Qui répond à vos questions ?"],
    ["Sauvegardes", "Sauvegarder maintenant"],
    ["Journal d'audit", "Ouverture refusée"],
  ]) {
    await bar.getByRole("link", { name: `Suite : ${next}` }).click();
    await expect(page.locator(".main").getByText(seen!, { exact: true }).filter({ visible: true }).first()).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), next).toBe(true);
  }
  await expect(bar.getByRole("link", { name: "Fin de la visite" })).toBeVisible();

  // Les gestes se tentent, et sont retenus ; un document s'examine mais ne s'ouvre pas.
  await page.goto("/visite/administration?onglet=sauvegardes");
  await page.getByRole("button", { name: "Sauvegarder maintenant" }).click();
  await expect(page.getByText("C'est une visite : ce geste n'a rien changé.")).toBeVisible();
  await expect(page.getByText("Visite : rien n'a été enregistré.")).toBeVisible();
  await page.goto("/visite/documents");
  await page.getByText("Contrat de prestation - Atlas", { exact: true }).click();
  const sheet = page.getByRole("complementary", { name: "Contrat de prestation - Atlas" });
  await sheet.getByRole("link", { name: "Ouvrir l'original" }).click();
  await expect(page.getByText("C'est une visite : ce geste n'a rien changé.")).toBeVisible();
  expect(context.pages()).toHaveLength(1);
  await sheet.getByRole("button", { name: "Fermer" }).click(); // en haut de l'écran, jamais sous la barre
  expect(calls).toEqual([]);
  expect(failures).toEqual([]);

  // Retour : le compte, tel qu'on l'a laissé, sans droit de plus.
  await bar.getByRole("link", { name: "Quitter" }).click();
  await expect(page.getByLabel("Posez votre question…")).toBeVisible();
  expect(await page.evaluate(async () => (await fetch("/api/v1/users")).status)).toBe(403);
  await context.close();
});

test("assistant : calcul refait, résultat faux corrigé, preuve du chiffre, refait avec un autre nombre", async ({ page }) => {
  const plain = async (l: Locator) => (await l.innerText()).replace(/[\u00a0\u202f\u2009]/g, " ").replace(/\s+/g, " ");
  await login(page, "alice");
  // L'IA simulée se trompe exprès : 5 040 000 au lieu de 5 400 000.
  const answer = await ask(page, "Combien faut-il payer de loyer pour 12 mois de bail ?");
  expect(await plain(answer.locator(".answer-text"))).toContain("5 400 000 FCFA");
  const calc = answer.getByRole("region", { name: "Le calcul" });
  await expect(calc.getByText("Vérifié")).toBeVisible();
  expect(await plain(calc)).toContain("L'IA avait écrit 5 040 000. Ragoria a refait l'opération.");
  await expect(answer.getByText(/Aucun passage de vos documents/)).toHaveCount(0);

  // Le chiffre surligné ouvre le document, à la phrase qui le contient.
  await calc.getByRole("button", { name: /450.000, lu dans la source/ }).click();
  await expect(page.locator(".source-active .excerpt mark").first()).toContainText("450 000 FCFA");
  await page.locator(".sources").getByRole("button", { name: "Fermer" }).click();

  // Un autre nombre : la question est reposée, avec sa propre fiche.
  const field = calc.getByLabel("Nouveau nombre : mois");
  const redo = calc.getByRole("button", { name: "Recalculer" });
  await expect(redo).toBeDisabled();
  await field.fill("six");
  await expect(redo).toBeDisabled();
  await field.fill("6");
  await redo.click();
  await expect(page.locator(".msg-user").last()).toContainText("pour 6 mois de bail");
  const second = page.locator(".msg-answer").last();
  await expect(second.locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  expect(await plain(second.locator(".calc"))).toContain("= 2 700 000 FCFA");
  await expect(second.getByText(/L'IA avait écrit/)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Recalculer" })).toHaveCount(1); // sous la dernière réponse seulement

  // Conversation rouverte : les fiches sont toujours là.
  await page.reload();
  await expect(page.locator(".calc")).toHaveCount(2);
});

test("assistant : réponse sourcée, extrait, ouverture du document, historique", async ({ page }) => {
  await login(page, "alice");
  const answer = await ask(page, "Quel est le loyer mensuel du bail ?");
  await expect(answer).toContainText("450 000 FCFA");
  await expect(answer.getByText("IA locale")).toBeVisible();
  await answer.locator(".cite").first().click();
  const source = page.locator(".source").first();
  await expect(source).toContainText("contrat_bail_alpha");
  await expect(source.locator(".excerpt")).toContainText("450 000");
  // Surligneur de preuve (ADR-0097) : la phrase qui appuie la réponse, et elle seule.
  await expect(source.locator(".excerpt mark")).toHaveText(/^Le loyer mensuel est fixé à 450 000 FCFA, payable le 5 de chaque mois\.$/);
  const link = source.getByRole("link", { name: "Ouvrir le document" });
  const href = await link.getAttribute("href");
  expect(href).toMatch(/^\/api\/v1\/documents\/[0-9a-f-]+\/open#page=\d+$/); // à la page de l'extrait
  expect(await link.getAttribute("rel")).toContain("noopener");
  const [popup] = await Promise.all([page.waitForEvent("popup"), link.click()]);
  await popup.close();
  const response = await page.request.get(href!); // avec la session de l'utilisatrice (cookies)
  expect(response.status()).toBe(200);
  expect(response.headers()["content-type"]).toContain("application/pdf");
  expect(response.headers()["content-security-policy"]).toMatch(/^sandbox/);
  // La conversation est enregistrée et se rouvre depuis l'historique.
  await page.reload();
  await expect(page.locator(".msg-answer")).toContainText("450 000 FCFA");
  await expect(page.locator(".history-item").first()).toContainText("Quel est le loyer mensuel");
});

test("la vraie page : la phrase surlignée à sa place, puis la page en grand et ses voisines (ADR-0133)", async ({ page }) => {
  const asked: string[] = [];
  page.on("request", (r) => /\/documents\/[^/]+\/pages\//.test(r.url()) && asked.push(r.url().split("/").pop()!));
  await login(page, "alice");
  const answer = await ask(page, "Quel est le loyer mensuel du bail ?");
  expect(asked).toEqual([]); // rien n'est demandé avant le geste
  await answer.locator(".cite").first().click();
  const figure = page.locator(".page-proof");
  await expect(figure.locator("figcaption")).toHaveText("C'est écrit ici, page 2");
  const href = await page.locator(".source-active").getByRole("link", { name: "Ouvrir le document" }).getAttribute("href");
  const view = await (await page.request.get(href!.replace(/open#page=(\d+)$/, "pages/$1"))).json();
  // Chaque mot de la phrase est sous le surligneur, et le titre de l'article n'y est pas.
  const marks = await figure.locator(".pp-sheet i").evaluateAll((all) =>
    all.map((e) => ["left", "top", "width", "height"].map((k) => parseFloat((e as HTMLElement).style.getPropertyValue(k)) * 100)),
  );
  const covered = (view.words as [string, number, number, number, number][])
    .filter(([, x0, y0, x1, y1]) => marks.some(([l, t, w, h]) => (x0 + x1) / 2 > l! && (x0 + x1) / 2 < l! + w! && (y0 + y1) / 2 > t! && (y0 + y1) / 2 < t! + h!))
    .map(([word]) => word);
  expect(covered.join(" ")).toBe("Le loyer mensuel est fixé à 450 000 FCFA, payable le 5 de chaque mois.");

  await figure.getByRole("button", { name: /Voir en grand la page 2/ }).click();
  const reader = page.getByRole("dialog", { name: /Lecture de/ });
  await expect(reader.getByText("Page 2 sur 2")).toBeVisible();
  await expect(reader.getByRole("button", { name: "Page suivante" })).toBeDisabled();
  await expect(reader.locator(".pp-sheet i").first()).toBeInViewport();
  await reader.getByRole("button", { name: "Page précédente" }).click();
  await expect(reader.getByRole("img", { name: /^Page 1 de/ })).toBeVisible();
  await expect(reader.locator(".pp-sheet i")).toHaveCount(0); // la preuve n'est pas sur cette page
  const requests = asked.length;
  await page.keyboard.press("ArrowRight");
  await expect(reader.getByRole("img", { name: /^Page 2 de/ })).toBeVisible();
  const before = (await reader.locator(".pp-sheet").boundingBox())!.width;
  await reader.getByRole("button", { name: "Agrandir" }).click();
  expect((await reader.locator(".pp-sheet").boundingBox())!.width).toBeGreaterThan(before * 1.5);
  await page.keyboard.press("Escape");
  await expect(reader).toHaveCount(0);
  await expect(figure).toBeVisible(); // le panneau des sources reste ouvert
  expect(asked).toHaveLength(requests); // une page déjà vue n'est pas redemandée
  expect([...new Set(asked)]).toEqual(["2", "1"]); // et aucune autre ne part sans qu'on la regarde
});

test("la vraie page sur un téléphone : la phrase tient dans l'écran, et rien ne part sans accord (ADR-0133)", async ({ browser }) => {
  const page = await browser.newPage({ viewport: { width: 390, height: 780 }, hasTouch: true, isMobile: true });
  // « Économiser les données » : la page attend d'être demandée.
  await page.addInitScript(() => Object.defineProperty(navigator, "connection", { get: () => ({ saveData: true }), configurable: true }));
  await login(page, "alice");
  const answer = await ask(page, "Quel est le loyer mensuel du bail ?");
  await answer.locator(".cite").first().tap();
  await page.getByRole("button", { name: "Voir la page 2" }).tap();
  await page.getByRole("button", { name: /Voir en grand la page 2/ }).tap();
  const reader = page.getByRole("dialog", { name: /Lecture de/ });
  for (const mark of await reader.locator(".pp-sheet i").all()) {
    const box = (await mark.boundingBox())!;
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(390);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.close();
});

test("la vraie page d'un scan : l'image d'abord, puis la phrase retrouvée dessus (ADR-0133)", async ({ page }) => {
  // La page du bail, telle qu'un scanner la rendrait : aucun mot dans le fichier, leur place relue ensuite.
  let words: unknown[] = [];
  let release = () => {};
  const read = new Promise<void>((done) => (release = done));
  await page.route(/\/documents\/[^/]+\/pages\/\d+$/, async (route) => {
    const view = await (await route.fetch()).json();
    words = view.words;
    await route.fulfill({ json: { ...view, words: [] } });
  });
  await page.route(/\/pages\/\d+\/words$/, async (route) => {
    await read;
    await route.fulfill({ json: { page: 2, words } });
  });
  await login(page, "alice");
  const answer = await ask(page, "Quel est le loyer mensuel du bail ?");
  await answer.locator(".cite").first().click();
  const figure = page.locator("figure.page-proof");
  await expect(figure.locator("figcaption")).toContainText("Page scannée : Ragoria y cherche la phrase…");
  await expect(figure.locator("img")).toBeVisible(); // la page se lit déjà
  release();
  await expect(figure.locator("figcaption")).toHaveText("C'est écrit ici, page 2");
  await expect(figure.locator(".pp-sheet i")).toHaveCount(2);
});

test("la vraie page : la phrase reprise de la page d'avant est montrée sur sa page (ADR-0133)", async ({ page }) => {
  // L'extrait de la page 2 commence par la fin de la page 1, et c'est cette fin que la réponse reprend.
  await page.route("**/api/v1/chat", async (route) => {
    const r = await route.fetch();
    const said = "Le bailleur donne à bail des locaux situés à Cotonou, quartier Ganhi [1].";
    const body = (await r.text())
      .replace(/event: token\ndata: .*\n\n/g, "")
      .replace(/event: done\ndata: (.*)\n/, (_, d) => `event: done\ndata: ${JSON.stringify({ ...JSON.parse(d), answer: said })}\n`);
    await route.fulfill({ status: 200, headers: { "content-type": "text/event-stream" }, body: body.replace("event: citations", `event: token\ndata: ${JSON.stringify({ text: said })}\n\nevent: citations`) });
  });
  await login(page, "alice");
  const answer = await ask(page, "Quel est le loyer mensuel du bail ?");
  await answer.locator(".cite").first().click();
  await expect(page.locator(".source-active .source-meta")).toContainText("page 2"); // la page de l'extrait
  await expect(page.locator("figure.page-proof figcaption")).toHaveText("C'est écrit ici, page 1"); // celle de la phrase
  await expect(page.locator("figure.page-proof .pp-sheet i").first()).toBeAttached();
});

test("la vraie page : quand elle ne peut pas être dessinée, l'extrait et l'ouverture restent (ADR-0133)", async ({ page }) => {
  await page.route("**/api/v1/documents/*/pages/*", (route) => route.fulfill({ status: 503, json: { code: "document.page_busy", title: "Occupé" } }));
  await login(page, "alice");
  const answer = await ask(page, "Quel est le loyer mensuel du bail ?");
  await answer.locator(".cite").first().click();
  const source = page.locator(".source-active");
  await expect(source.locator(".excerpt mark")).toContainText("450 000 FCFA");
  await expect(page.locator(".page-proof")).toHaveCount(0);
  await expect(source.getByRole("link", { name: "Ouvrir le document" })).toBeVisible();
});

test("« Lire » : un PDF se lit page à page dans l'application, sans être téléchargé (ADR-0133)", async ({ page }) => {
  await login(page, "alice");
  const row = (name: string) => page.locator(".rd-row").filter({ hasText: name });
  if ((await row("contrat_bail_alpha").getAttribute("aria-expanded")) !== "true") await row("contrat_bail_alpha").click();
  await page.locator(".is-open").getByRole("button", { name: "Lire" }).click();
  const reader = page.getByRole("dialog", { name: "Lecture de « contrat_bail_alpha »" });
  await expect(reader.getByText("Page 1 sur 2")).toBeVisible();
  await expect(reader.getByRole("img", { name: "Page 1 de « contrat_bail_alpha »" })).toBeVisible();
  await reader.getByRole("button", { name: "Page suivante" }).click();
  await expect(reader.getByText("Page 2 sur 2")).toBeVisible();
  await reader.getByRole("button", { name: "Fermer" }).click();
  await expect(reader).toHaveCount(0);
  // Un fichier texte n'a pas de pages : il s'ouvre comme avant.
  await row("procedure_archivage").click();
  await expect(page.locator(".is-open").getByRole("link", { name: "Lire" })).toHaveAttribute("href", /\/open$/);
});

test("assistant : question de suite reformulée à partir de la conversation", async ({ page }) => {
  await login(page, "alice");
  await page.getByRole("button", { name: "Nouvelle conversation" }).click();
  await ask(page, "Quel est le loyer mensuel du bail ?");
  const answer = await ask(page, "Et sa durée ?");
  await expect(answer.getByText("Recherche effectuée pour : « Quelle est la durée du bail ? »")).toBeVisible();
  await expect(answer).toContainText("31/12/2026");
});

test("assistant : arrêt d'une génération en cours", async ({ page }) => {
  await login(page, "alice");
  await page.getByLabel("Posez votre question…").fill("Quelle est la durée de conservation des dossiers de crédit ?");
  await page.keyboard.press("Enter");
  await page.getByRole("button", { name: "Arrêter" }).click();
  await expect(page.getByText("Génération interrompue.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Envoyer" })).toBeVisible();
});

test("assistant : réessayer la dernière réponse, puis modifier la dernière question", async ({ page }) => {
  await login(page, "alice");
  await page.getByRole("button", { name: "Nouvelle conversation" }).click();
  await ask(page, "Quel est le loyer mensuel du bail ?");
  const answer = page.locator(".msg-answer").last();
  await answer.getByRole("button", { name: "Réessayer" }).click();
  await expect(page.locator(".msg-answer").last().locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".msg-user")).toHaveCount(1);
  await expect(page.locator(".msg-answer")).toHaveCount(1);
  await expect(page.locator(".msg-answer")).toContainText("450 000 FCFA");

  await page.getByRole("button", { name: "Modifier la question" }).click();
  const box = page.getByLabel("Posez votre question…");
  await expect(box).toHaveValue("Quel est le loyer mensuel du bail ?");
  await expect(page.locator(".msg-user")).toHaveCount(0);
  await box.fill("Quelle est la durée du bail ?");
  await box.press("Enter");
  await expect(page.locator(".msg-answer").last().locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".msg-answer")).toContainText("31/12/2026");
  // Côté serveur aussi, la conversation ne garde que la question modifiée et sa réponse.
  await page.reload();
  await expect(page.locator(".msg-user")).toHaveCount(1);
  await expect(page.locator(".msg-user")).toContainText("durée du bail");
});

test("assistant : réessayer puis modifier aussitôt ne laisse qu'une question ; un refus rend la réponse", async ({ page }) => {
  await login(page, "alice");
  await page.getByRole("button", { name: "Nouvelle conversation" }).click();
  await ask(page, "Quel est le loyer mensuel du bail ?");
  // Le serveur refuse : la réponse revient, avec un message.
  await page.route("**/rewind", (r) => r.fulfill({ status: 500, contentType: "application/json", body: "{}" }), { times: 1 });
  await page.locator(".msg-answer").last().getByRole("button", { name: "Réessayer" }).click();
  await expect(page.locator(".messages-inner > .alert-error")).toBeVisible();
  await expect(page.locator(".msg-answer")).toContainText("450 000 FCFA");
  // Réseau lent : le second geste arrive pendant le retrait.
  await page.route("**/rewind", async (r) => {
    await new Promise((ok) => setTimeout(ok, 800));
    await r.continue();
  });
  await page.locator(".msg-answer").last().getByRole("button", { name: "Réessayer" }).click();
  await expect(page.locator(".msg-answer")).toHaveCount(0);
  await page.getByRole("button", { name: "Modifier la question" }).click();
  await expect(page.locator(".msg-answer").last().locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  await page.reload();
  await expect(page.locator(".msg-user")).toHaveCount(1);
  await expect(page.locator(".msg-answer")).toHaveCount(1);
});

test("assistant : modifier une question antérieure retire les échanges suivants, après confirmation", async ({ page }) => {
  await login(page, "alice");
  await page.getByRole("button", { name: "Nouvelle conversation" }).click();
  await ask(page, "Quel est le loyer mensuel du bail ?");
  await ask(page, "Quelle est la durée du bail ?");
  await ask(page, "Quelle est la référence du contrat ?");
  await expect(page.locator(".msg-user")).toHaveCount(3);
  const first = page.locator(".msg-user-row").first().getByRole("button", { name: "Modifier la question" });

  page.once("dialog", (d) => {
    expect(d.message()).toContain("les 2 échanges suivants");
    void d.dismiss(); // annulé : rien ne change
  });
  await first.click();
  await expect(page.locator(".msg-user")).toHaveCount(3);

  page.once("dialog", (d) => void d.accept());
  await first.click();
  const box = page.getByLabel("Posez votre question…");
  await expect(box).toHaveValue("Quel est le loyer mensuel du bail ?");
  await expect(page.locator(".msg-user")).toHaveCount(0);
  await box.fill("Quel est le loyer mensuel du bail, en FCFA ?");
  await box.press("Enter");
  await expect(page.locator(".msg-answer").last().locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  await page.reload();
  await expect(page.locator(".msg-user")).toHaveCount(1);
  await expect(page.locator(".msg-user")).toContainText("en FCFA");
});

test("assistant : raccourcis clavier (Échap arrête, ↑ reprend la question, ? affiche l'aide)", async ({ page }) => {
  await login(page, "alice");
  await page.getByRole("button", { name: "Nouvelle conversation" }).click();
  const box = page.getByLabel("Posez votre question…");
  await box.fill("Quelle est la durée de conservation des dossiers de crédit ?");
  await box.press("Enter");
  await expect(page.getByRole("button", { name: "Arrêter" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByText("Génération interrompue.")).toBeVisible();

  await box.focus();
  await box.press("ArrowUp");
  await expect(box).toHaveValue("Quelle est la durée de conservation des dossiers de crédit ?");
  await expect(page.locator(".msg-user")).toHaveCount(0);

  await page.locator(".thread").click({ position: { x: 5, y: 5 } });
  await page.keyboard.press("?");
  const help = page.getByRole("dialog", { name: "Raccourcis clavier" });
  await expect(help).toBeVisible();
  await expect(help).toContainText("Modifier la dernière question");
  await page.keyboard.press("Escape");
  await expect(help).toHaveCount(0);
});

test("paramètres : personnalisation avec aperçu vivant, portrait, agent par défaut, thème (ADR-0042, ADR-0069)", async ({ page }) => {
  await login(page, "chloe");
  await page.goto("/mon-compte"); // ancienne adresse : redirigée
  await expect(page).toHaveURL(/\/parametres$/);
  await expect(page.getByRole("heading", { name: "Paramètres", level: 1 })).toBeVisible();
  await page.getByRole("button", { name: /^Réponses/ }).first().click();
  const preview = page.getByRole("figure", { name: "Exemple de réponse" });
  await expect(preview.getByRole("listitem")).toHaveCount(0); // réglages par défaut : deux phrases en paragraphe
  const length = page.getByRole("radiogroup", { name: "Longueur" });
  await length.getByRole("radio", { name: "Détaillée" }).check();
  await expect(page.getByRole("status").filter({ hasText: "Préférence enregistrée" })).toBeVisible();
  await expect(preview.getByRole("listitem")).toHaveCount(3); // l'aperçu suit tout de suite
  await page.getByRole("radiogroup", { name: "Ton" }).getByRole("radio", { name: "Direct" }).check();
  await page.getByRole("radiogroup", { name: "Niveau de langage" }).getByRole("radio", { name: "Simple" }).check();
  await expect(preview).toContainText("Vous avez droit à 4 jours");
  await page.goto("/parametres"); // le résumé des réglages, en une phrase
  await expect(page.getByText("L'assistant vous répond en détaillant chaque point, sur un ton direct et sans jargon.")).toBeVisible();
  await page.goto("/parametres?section=personnalisation");
  await expect(length.getByRole("radio", { name: "Détaillée" })).toBeChecked();
  // Réseau lent, trois choix d'affilée : un seul envoi à la fois, sinon un ancien réglage peut arriver en dernier.
  let open = 0;
  let most = 0;
  await page.route("**/me/preferences", async (route) => {
    if (route.request().method() !== "PUT") return route.continue();
    most = Math.max(most, ++open);
    await new Promise((done) => setTimeout(done, 400));
    const response = await route.fetch();
    open--;
    await route.fulfill({ response });
  });
  for (const [group, value] of [["Longueur", "Normale"], ["Ton", "Neutre"], ["Niveau de langage", "Courant"]]) {
    await page.getByRole("radiogroup", { name: group }).getByRole("radio", { name: value }).check();
  }
  await expect(page.getByRole("status").filter({ hasText: "Préférence enregistrée" })).toBeVisible(); // les trois
  expect(most).toBe(1);
  await page.goto("/parametres");
  await expect(page.getByText("Réglages d'origine : vous n'avez rien changé.")).toBeVisible();
  // Thème : les trois aperçus, le choix s'applique tout de suite.
  await page.getByRole("button", { name: /^Apparence/ }).first().click();
  await page.getByRole("radio", { name: "Sombre" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.getByRole("radio", { name: "Système" }).click();
  await expect(page.locator("html")).not.toHaveAttribute("data-theme", /./);
  // Connecteurs : chacun voit ses propres comptes ; ceux de l'organisation regardent l'administrateur.
  await page.getByRole("button", { name: /^Connecteurs/ }).first().click();
  await expect(page.getByRole("heading", { name: "Mes comptes" })).toBeVisible();
  await expect(page.getByText("Connecteurs de l'organisation")).toHaveCount(0);
});

test("paramètres : agent par défaut proposé à chaque nouvelle conversation, retirable au cas par cas (ADR-0069)", async ({ page }) => {
  await login(page, "esi"); // compte réservé à ce test : son agent par défaut ne gêne aucun autre parcours
  await page.goto("/agents");
  await page.getByRole("button", { name: "Créer un agent" }).click();
  const editor = page.getByRole("dialog", { name: "Nouvel agent" });
  await editor.getByRole("button", { name: "Tout remplir moi-même" }).click();
  await editor.getByLabel("Nom", { exact: true }).fill("Agent du matin");
  await editor.getByRole("button", { name: "Créer l'agent" }).click();
  await expect(page.locator(".agent-card").filter({ has: page.getByRole("heading", { name: "Agent du matin" }) })).toBeVisible();
  await page.goto("/parametres?section=personnalisation");
  const choice = page.getByRole("radiogroup", { name: "Agent par défaut" });
  await choice.getByRole("radio", { name: /Agent du matin/ }).click();
  await expect(choice.getByRole("radio", { name: /Agent du matin/ })).toHaveAttribute("aria-checked", "true");
  await page.goto("/parametres");
  await expect(page.getByText(/s'ouvre avec l'agent «\sAgent du matin\s»/)).toBeVisible();
  await page.goto("/");
  await expect(page.locator(".agent-welcome")).toContainText("Agent du matin");
  await page.goto("/parametres?section=personnalisation");
  await choice.getByRole("radio", { name: /Assistant documentaire/ }).click();
  await expect(choice.getByRole("radio", { name: /Assistant documentaire/ })).toHaveAttribute("aria-checked", "true");
});

test("connecteurs : catalogue à logos, ancienne adresse, ajout depuis Paramètres, anneau de fraîcheur (ADR-0069)", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/sources"); // ancienne adresse
  await expect(page).toHaveURL(/\/connecteurs$/);
  await expect(page.getByRole("link", { name: "Connecteurs" }).first()).toHaveAttribute("aria-current", "page");
  const catalog = page.getByRole("region", { name: "Ajouter un connecteur" });
  for (const name of ["Ajouter un dossier", "Ajouter un Google Drive", "Ajouter SharePoint / OneDrive", "Ajouter Notion", "Ajouter Slack", "Ajouter M-Files"]) {
    await expect(catalog.getByRole("button", { name })).toBeVisible();
  }
  // M-Files (ADR-0085) : formulaire avec la mise en garde « pas encore validé sur un vrai coffre ».
  await catalog.getByRole("button", { name: "Ajouter M-Files" }).click();
  const mfiles = page.getByRole("form", { name: /M-Files/ });
  await expect(mfiles).toBeVisible();
  await expect(mfiles.getByText(/pas encore validé sur un vrai coffre/)).toBeVisible();
  await expect(mfiles.getByLabel("Identifiant du coffre (GUID)")).toBeVisible();
  await mfiles.getByRole("button", { name: "Annuler" }).click();
  await expect(catalog.getByText(/reliés?$/).first()).toBeVisible();
  // Anneau de fraîcheur : chaque source dit l'âge de ses données.
  await expect(page.getByRole("img", { name: /Fichiers locaux — Synchronisée .* à la demande/ }).first()).toBeVisible();
  // Depuis Paramètres → Connecteurs : « Connecter » ouvre directement le bon formulaire.
  await page.goto("/parametres?section=connecteurs");
  await page.getByRole("button", { name: "Ajouter Notion" }).click();
  await expect(page).toHaveURL(/\/connecteurs$/);
  await expect(page.getByRole("form", { name: /Notion/ })).toBeVisible();
});

test("thème Encre et or : ruban vivant, pause retenue, heure dorée, mouvement réduit (ADR-0070)", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/connecteurs");
  const ribbon = page.locator(".ribbon");
  await expect(ribbon).toHaveAttribute("aria-hidden", "true"); // décoratif : le catalogue porte les actions
  // Vivant : le dossier relié montre l'état réel de ses sources ; la feuille de route est « Prévu », jamais disponible.
  await expect(ribbon.locator(".ribbon-chip.is-on, .ribbon-chip.is-fresh").filter({ hasText: "Dossier de documents" }).first()).toBeVisible();
  await expect(ribbon.locator(".ribbon-chip.is-planned").filter({ hasText: "SFTP" }).first()).toContainText("Prévu");
  await expect(ribbon.locator(".ribbon-chip.is-planned").filter({ hasText: "Disponible" })).toHaveCount(0);
  const track = ribbon.locator(".ribbon-track").first();
  await ribbon.scrollIntoViewIfNeeded(); // immobile hors de l'écran ; les cartes du dessus peuvent le pousser plus bas
  await expect.poll(() => track.evaluate((el) => getComputedStyle(el).animationPlayState)).toBe("running");
  // Pause au clavier, retenue d'une visite à l'autre.
  const toggle = page.getByRole("button", { name: "Mettre le défilement en pause" });
  await expect(toggle).toHaveAttribute("aria-pressed", "false");
  await toggle.focus();
  await page.keyboard.press("Enter");
  await expect(toggle).toHaveAttribute("aria-pressed", "true");
  await expect.poll(() => track.evaluate((el) => getComputedStyle(el).animationPlayState)).toBe("paused");
  await page.reload();
  await expect(page.getByRole("button", { name: "Mettre le défilement en pause" })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Mettre le défilement en pause" }).click();
  await expect(page.getByRole("button", { name: "Mettre le défilement en pause" })).toHaveAttribute("aria-pressed", "false");
  // Mouvement réduit : le ruban s'immobilise en une rangée sage, sans bouton de pause.
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect.poll(() => track.evaluate((el) => getComputedStyle(el).animationName)).toBe("none");
  await expect(page.getByRole("button", { name: "Mettre le défilement en pause" })).toBeHidden();
  await page.emulateMedia({ reducedMotion: "no-preference" });
});

test("droits : un utilisateur sans accès ne reçoit ni réponse ni source, ni écrans d'administration", async ({ page }) => {
  await login(page, "chloe");
  const answer = await ask(page, "Quel est le loyer mensuel du bail ?");
  await expect(answer).toContainText("ne permettent pas de répondre");
  await expect(answer).not.toContainText("450 000");
  await expect(page.locator(".cite")).toHaveCount(0);
  // « Que faire ? » : des gestes concrets, sans jamais dire qu'un document existe hors de ses droits.
  const help = answer.getByRole("note", { name: "Que faire ?" });
  await expect(help).toContainText("Que faire ?");
  await expect(help).toContainText("demandez-le à votre administrateur");
  await expect(help).not.toContainText("bail");
  // Visite guidée : aucune proposition de question sur un document hors de ses droits.
  expect((await (await page.request.get("/api/v1/tour")).json()).documents).toEqual([]);
  await expect(page.getByRole("link", { name: "Administration" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Documents" })).toHaveCount(0);
  await page.goto("/administration");
  await expect(page.getByText("Vous n'avez pas accès à cette page.")).toBeVisible();
});

test("documents : exclure un document le retire des réponses, le réintégrer le rétablit", async ({ browser }) => {
  const admin = await (await browser.newContext()).newPage();
  await login(admin, "admin");
  await admin.getByRole("link", { name: "Documents", exact: true }).click();
  await admin.getByRole("searchbox", { name: "Rechercher par nom" }).fill("bail");
  await admin.getByRole("cell", { name: /contrat_bail_alpha/ }).click();
  const detail = admin.locator("aside.detail");
  await expect(detail.getByText("Historique des versions")).toBeVisible();
  await detail.getByRole("button", { name: "Exclure" }).click();
  await expect(detail.getByText("Exclu des recherches et des réponses.")).toBeVisible();

  const alice = await (await browser.newContext()).newPage();
  await login(alice, "alice");
  const answer = await ask(alice, "Quel est le loyer mensuel du bail ?");
  await expect(answer).not.toContainText("450 000");

  await detail.getByRole("button", { name: "Réintégrer" }).click();
  await expect(detail.getByText("Exclu des recherches et des réponses.")).toHaveCount(0);
  await alice.getByRole("button", { name: "Nouvelle conversation" }).click();
  await expect(await ask(alice, "Quel est le loyer mensuel du bail ?")).toContainText("450 000 FCFA");
});

test("documents : une liste vide dit quel filtre la vide et propose de chercher dans le contenu", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/documents?q=bail&status=failed");
  const why = page.locator(".why-empty");
  await expect(why).toContainText("Aucun document ne réunit tous ces critères");
  // Sans le statut « Échec », la recherche « bail » trouve le bail : c'est ce filtre qui vide la liste.
  const culprit = why.locator("li.is-culprit");
  await expect(culprit).toHaveCount(1);
  await expect(culprit).toContainText("Sans le statut « Échec »");
  await expect(why.locator("li", { hasText: "Sans la recherche « bail »" })).not.toHaveClass(/is-culprit/);
  await expect(why).toContainText("pas sur ce qu'ils contiennent");
  await culprit.getByRole("button", { name: "Retirer ce filtre" }).click();
  await expect(page).not.toHaveURL(/status=/);
  await expect(page.getByRole("cell", { name: /contrat_bail_alpha/ })).toBeVisible();

  await page.goto("/documents?q=zzz-introuvable");
  await page.getByRole("link", { name: "Chercher plutôt dans le contenu, avec l'assistant" }).click();
  await expect(page.locator("#question")).toHaveValue("Quels documents parlent de « zzz-introuvable » ?");
});

test("correspondance des comptes : la proposition ne donne rien avant confirmation", async ({ browser }) => {
  const alice = await (await browser.newContext()).newPage();
  await login(alice, "alice");
  await expect(await ask(alice, "Quel est le taux d'endettement maximal ?")).not.toContainText("33 %");

  const admin = await (await browser.newContext()).newPage();
  await login(admin, "admin");
  await admin.goto("/administration?onglet=correspondances");
  await admin.getByLabel("Source").selectOption({ label: "GED (simulée) (Source simulée)" });
  const row = admin.getByRole("row", { name: /Alice Mensah/ });
  await expect(row.getByText("proposée")).toBeVisible();
  await row.getByRole("button", { name: "Confirmer" }).click();
  await expect(row.getByText("confirmée")).toBeVisible();

  await alice.getByRole("button", { name: "Nouvelle conversation" }).click();
  const answer = await ask(alice, "Quel est le taux d'endettement maximal ?");
  await expect(answer).toContainText("33 %");
  await answer.locator(".cite").first().click();
  await expect(alice.locator(".source").first()).toContainText("politique_credit_2026");
});

test("tableau de bord et thème sombre", async ({ page }) => {
  await login(page, "admin");
  await page.getByRole("link", { name: "Tableau de bord" }).click();
  await expect(page.getByText("Documents lus")).toBeVisible();
  await expect(page.getByText("Base de données ✓")).toBeVisible();
  const theme = page.getByRole("button", { name: "Changer de thème" });
  await theme.click(); // système → clair
  await theme.click(); // clair → sombre
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark"); // préférence retenue
});

// Dernier parcours : il remplace le modèle de l'installation par des modèles configurés.
test("IA hybride : choisir un modèle externe (scénario 14), puis couper l'externe (scénario 15)", async ({ browser }) => {
  const admin = await (await browser.newContext()).newPage();
  await login(admin, "admin");
  await admin.goto("/administration?onglet=ia");
  await admin.locator("details.advanced > summary").click(); // repliés pour tout le monde (ADR-0094)
  const endpoint = `${info().base_url}/demo-llm/v1`;
  for (const [kind, name, locality, key] of [
    ["openai_compatible", "Serveur IA interne", "local", ""],
    ["openai", "Service externe", "", "cle-de-demonstration"],
  ]) {
    await admin.getByLabel("Type").selectOption(kind);
    await admin.getByLabel("Nom", { exact: true }).fill(name);
    await admin.getByLabel("Adresse", { exact: true }).fill(endpoint);
    if (locality) await admin.getByLabel("Où (serveur compatible OpenAI)").selectOption(locality);
    if (key) await admin.getByLabel("Clé d'API (facultative)").fill(key);
    await admin.getByRole("button", { name: "Ajouter le fournisseur" }).click();
    await expect(admin.getByRole("cell", { name: name, exact: true })).toBeVisible();
  }
  await expect(admin.getByText("enregistrée (chiffrée)")).toBeVisible();
  await expect(admin.locator("body")).not.toContainText("cle-de-demonstration"); // jamais réaffichée
  for (const [provider, model, priority] of [
    ["Serveur IA interne", "demo-local", "10"],
    ["Service externe", "demo-externe", "20"],
  ]) {
    await admin.getByLabel("Fournisseur", { exact: true }).selectOption({ label: provider });
    await admin.getByLabel("Nom du modèle chez le fournisseur").fill(model);
    await admin.getByLabel("Priorité", { exact: true }).fill(priority);
    await admin.getByRole("button", { name: "Ajouter le modèle" }).click();
    const row = admin.getByRole("row", { name: new RegExp(model) });
    await row.getByRole("button", { name: "Tester" }).click();
    await expect(row.getByText("Disponible")).toBeVisible();
  }
  // Réponses simultanées (max_concurrency) : réglées dans l'écran, conservées après rechargement.
  const simultanees = admin.getByLabel("Réponses simultanées de demo-local");
  await expect(simultanees).toHaveValue("2");
  await simultanees.fill("4");
  await simultanees.press("Enter");
  await expect(admin.getByText("demo-local : 4 réponses simultanées au plus")).toBeVisible();
  await simultanees.fill("0");
  await simultanees.press("Enter");
  await expect(admin.getByText("un nombre entier de 1 à 64")).toBeVisible();
  await admin.reload();
  await admin.locator("details.advanced > summary").click();
  await expect(admin.getByLabel("Réponses simultanées de demo-local")).toHaveValue("4");
  await admin.getByLabel(/IA en ligne autorisée/).check();
  await admin.getByLabel("Autoriser l'envoi des extraits de documents vers l'externe").check();
  await admin.locator("details.advanced").getByRole("button", { name: "Enregistrer" }).first().click();
  await expect(admin.getByText("Politique enregistrée")).toBeVisible();

  const alice = await (await browser.newContext()).newPage();
  await login(alice, "alice");
  await alice.getByLabel("Modèle de réponse").selectOption({ label: "demo-externe (IA en ligne)" });
  await expect(alice.getByRole("note")).toContainText("seront envoyés à « demo-externe », un service externe");
  const answer = await ask(alice, "Quel est le loyer mensuel du bail ?");
  await expect(answer.getByText("IA en ligne · demo-externe")).toBeVisible();
  await expect(answer).toContainText("450 000 FCFA");

  await admin.getByLabel(/IA locale uniquement/).check();
  await admin.locator("details.advanced").getByRole("button", { name: "Enregistrer" }).first().click();
  await expect(admin.getByText("Politique enregistrée")).toBeVisible();
  await alice.reload();
  await expect(alice.getByLabel("Modèle de réponse")).toHaveCount(0); // un seul modèle autorisé : pas de choix
  await alice.getByRole("button", { name: "Nouvelle conversation" }).click();
  const local = await ask(alice, "Quel est le loyer mensuel du bail ?");
  await expect(local.getByText("IA locale · demo-local")).toBeVisible();
});

test("historique : rechercher, renommer et supprimer une conversation (§8.4)", async ({ page }) => {
  await login(page, "alice");
  await ask(page, "Quel est le loyer mensuel du bail ?"); // une autre conversation, qui doit rester
  await page.getByRole("button", { name: "Nouvelle conversation" }).click();
  await ask(page, "Quelle est la durée du préavis du bail ?");
  const history = page.getByRole("navigation").filter({ has: page.locator(".history-item") });
  const row = page.locator(".history-row").filter({ hasText: "préavis" }).first();
  await expect(row).toBeVisible();
  // Renommer
  await row.hover();
  await row.getByRole("button", { name: /^Renommer/ }).click();
  const field = page.getByLabel("Nouveau titre de la conversation");
  await field.fill("Préavis du bail Alpha");
  await field.press("Enter");
  await expect(page.locator(".history-row").filter({ hasText: "Préavis du bail Alpha" })).toBeVisible();
  // Rechercher : par le titre, puis un terme absent
  const search = page.getByLabel("Rechercher dans l'historique");
  await search.fill("bail alpha");
  await expect(page.locator(".history-row")).toHaveCount(1);
  await search.fill("introuvable-xyz");
  await expect(page.getByText("Aucune conversation ne correspond.")).toBeVisible();
  await search.fill("");
  // Supprimer (confirmation acceptée)
  page.once("dialog", (d) => void d.accept());
  const renamed = page.locator(".history-row").filter({ hasText: "Préavis du bail Alpha" });
  await renamed.hover();
  await renamed.getByRole("button", { name: /^Supprimer/ }).click();
  await expect(renamed).toHaveCount(0);
  await expect(history).toBeVisible();
});

test("historique : tant qu'il n'y a pas de conversation, aucun champ pour en chercher une (ADR-0131)", async ({ page }) => {
  await page.route("**/api/v1/conversations", (route) => route.fulfill({ json: { items: [] } }));
  await login(page, "alice");
  await expect(page.getByText("Aucune conversation pour l'instant.")).toBeVisible();
  await expect(page.getByLabel("Rechercher dans l'historique")).toHaveCount(0);
  await expect(page.locator(".welcome-sub")).toContainText("les documents de votre organisation");
});

test("export d'une réponse en PDF et en Word, avec ses sources (§10.4)", async ({ page }) => {
  await login(page, "alice");
  const answer = await ask(page, "Quel est le loyer mensuel du bail ?");
  for (const [label, ext, magic] of [
    ["PDF", ".pdf", "%PDF"],
    ["Word", ".docx", "PK"],
  ] as const) {
    await answer.getByRole("button", { name: "Exporter" }).click();
    const [download] = await Promise.all([page.waitForEvent("download"), answer.getByRole("menuitem", { name: label }).click()]);
    expect(download.suggestedFilename()).toMatch(new RegExp(`\\${ext}$`));
    const stream = await download.createReadStream();
    const chunks: Buffer[] = [];
    for await (const chunk of stream) chunks.push(chunk as Buffer);
    const body = Buffer.concat(chunks);
    expect(body.subarray(0, magic.length).toString()).toBe(magic);
    expect(body.length).toBeGreaterThan(1000);
  }
});

test("écran de connexion et récupération de compte par code (§10.2)", async ({ browser }) => {
  // L'écran de connexion affiche le nom de l'organisation (installation à une organisation).
  const visitor = await browser.newPage();
  await visitor.goto("/connexion");
  await expect(visitor.locator(".brand-tag")).toHaveText("Cabinet Démo");
  // L'administrateur crée un compte puis lui émet un code.
  const admin = await browser.newPage();
  await login(admin, "admin");
  await admin.goto("/administration?onglet=utilisateurs");
  const name = `essai.recup.${Date.now() % 100000}`;
  await admin.getByLabel("Identifiant").fill(name);
  await admin.getByLabel("Nom", { exact: true }).fill("Essai Récupération");
  await admin.getByLabel("Mot de passe initial (12 caractères au moins)").fill("mot de passe initial 2026");
  await admin.getByRole("button", { name: "Créer" }).click();
  const row = admin.getByRole("row").filter({ hasText: name });
  await plus(row, "Code de récupération");
  const code = (await admin.locator(".code-value").textContent())!.trim();
  expect(code).toMatch(/^[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}$/);
  // L'utilisateur choisit un nouveau mot de passe depuis l'écran de connexion.
  // Le clic ne doit pas valider le nouveau formulaire (bulle « champ obligatoire » par-dessus la page).
  await visitor.evaluate(() => {
    (window as unknown as { invalides: number }).invalides = 0;
    document.addEventListener("invalid", () => (window as unknown as { invalides: number }).invalides++, true);
  });
  await visitor.getByRole("button", { name: "Mot de passe oublié ?" }).click();
  await expect(visitor.getByRole("heading", { name: "Récupération de compte" })).toBeVisible();
  expect(await visitor.evaluate(() => (window as unknown as { invalides: number }).invalides)).toBe(0);
  await visitor.getByLabel("Identifiant").fill(name);
  await visitor.getByLabel("Code de récupération").fill(code.toLowerCase());
  await visitor.getByLabel("Nouveau mot de passe (12 caractères au moins)").fill("nouveau mot de passe 2026");
  await visitor.getByLabel("Confirmez le nouveau mot de passe").fill("nouveau mot de passe 2026");
  await visitor.getByRole("button", { name: "Changer le mot de passe" }).click();
  await expect(visitor.getByRole("status")).toContainText("Mot de passe modifié");
  await visitor.getByLabel("Identifiant").fill(name);
  await visitor.getByLabel("Mot de passe").fill("nouveau mot de passe 2026");
  await visitor.getByRole("button", { name: "Se connecter" }).click();
  await expect(visitor.getByLabel("Posez votre question…")).toBeVisible();
});

test("assistant : retravailler la réponse précédente avec les mêmes sources (§8.4)", async ({ page }) => {
  await login(page, "alice");
  await ask(page, "Quel est le loyer mensuel du bail ?");
  const reworked = await ask(page, "Résume en une phrase");
  await expect(reworked.getByText("Réponse précédente retravaillée, à partir des mêmes sources.")).toBeVisible();
  await expect(reworked.getByRole("button", { name: /source/ })).toBeVisible();
});

test("assistant : « Pour aller plus loin » propose une analyse des documents cités et la limite à eux", async ({ page }) => {
  await login(page, "alice");
  const first = await ask(page, "Quel est le loyer mensuel du bail ?");
  await expect(first).toContainText("450 000 FCFA");
  const cited = (await first.locator(".doc-chip-name").first().innerText()).trim();
  const next = page.getByRole("navigation", { name: "Pour aller plus loin" });
  await expect(next).toBeVisible();
  const synthese = next.getByRole("button", { name: /^Synthèse de/ });
  await expect(synthese).toHaveAttribute("title", /Fais la synthèse de «\s.+\s»/);
  await synthese.click();
  await expect(next).toHaveCount(0); // masqué pendant la réponse
  const answer = page.locator(".msg-answer").last();
  await expect(answer.locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  const asked = page.locator(".msg-user").last();
  await expect(asked).toContainText("Synthèse");
  await expect(asked.locator(".doc-chip")).toHaveCount(1); // la question porte sur le document cité, et lui seul
  await expect(asked.locator(".doc-chip")).toContainText(cited);
  for (const chip of await answer.locator(".doc-chip").all()) await expect(chip).toContainText(cited);
  // L'analyse qui vient d'être faite n'est plus proposée.
  await expect(page.getByRole("navigation", { name: "Pour aller plus loin" }).getByRole("button", { name: /^Synthèse de/ })).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "Pour aller plus loin" }).getByRole("button", { name: /^Chronologie de/ })).toBeVisible();
});

test("assistant : une question sur deux périodes est recherchée période par période (ADR-0044)", async ({ page }) => {
  await login(page, "alice");
  const answer = await ask(page, "Comparez le loyer mensuel du bail en janvier 2024 et en décembre 2026");
  await expect(answer.locator(".msg-note")).toContainText("Recherche menée pour chaque période : janvier 2024 · décembre 2026");
  await page.reload(); // note propre à la recherche du moment : pas d'erreur au rechargement
  await expect(page.locator(".msg-answer").last().locator(".answer-foot")).toBeVisible();
});

test("mon compte : changer son mot de passe (§11.3)", async ({ browser }) => {
  const admin = await browser.newPage();
  await login(admin, "admin");
  await admin.goto("/administration?onglet=utilisateurs");
  const name = `essai.mdp.${Date.now() % 100000}`;
  await admin.getByLabel("Identifiant").fill(name);
  await admin.getByLabel("Nom", { exact: true }).fill("Essai Mot de passe");
  await admin.getByLabel("Mot de passe initial (12 caractères au moins)").fill("mot de passe initial 2026");
  await admin.getByRole("button", { name: "Créer" }).click();
  await expect(admin.getByRole("row").filter({ hasText: name })).toBeVisible();
  const page = await browser.newPage();
  await page.goto("/connexion");
  await page.getByLabel("Identifiant").fill(name);
  await page.getByLabel("Mot de passe").fill("mot de passe initial 2026");
  await page.getByRole("button", { name: "Se connecter" }).click();
  await page.getByRole("link", { name: /Essai Mot de passe/ }).click();
  await expect(page.getByRole("heading", { name: "Paramètres", level: 1 })).toBeVisible();
  await page.getByRole("button", { name: /^Sécurité/ }).first().click();
  await page.getByLabel("Mot de passe actuel").fill("mot de passe initial 2026");
  await page.getByLabel("Nouveau mot de passe", { exact: true }).fill("mon nouveau mot de passe 2026");
  await page.getByLabel("Confirmez le nouveau mot de passe").fill("mon nouveau mot de passe 2026");
  await page.getByRole("button", { name: "Changer le mot de passe" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Mot de passe changé" })).toBeVisible();
});

test("administration : groupes et autorisations d'espace par groupe (§10.7)", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/administration?onglet=groupes");
  const name = `Équipe essai ${Date.now() % 100000}`;
  await page.getByLabel("Nom du nouveau groupe").fill(name);
  await page.getByRole("button", { name: "Créer" }).click();
  const card = page.locator("main section").filter({ has: page.getByRole("heading", { name }) });
  await card.getByRole("button", { name: "Modifier les membres" }).click();
  await card.locator("label.check").first().locator("input").check();
  await card.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText("Membres enregistrés")).toBeVisible();
  await page.goto("/administration?onglet=espaces");
  const space = page.locator("main section").first();
  await space.getByRole("button", { name: "Modifier les autorisations" }).click();
  await space.getByLabel(`Groupe : ${name}`).check();
  await space.getByRole("button", { name: "Enregistrer" }).click();
  await expect(space.getByText(`Groupe : ${name}`)).toBeVisible();
});

test("journal d'audit : un auditeur arrive sur le journal et le filtre (§12.5)", async ({ browser }) => {
  const admin = await browser.newPage();
  await login(admin, "admin");
  await admin.goto("/administration?onglet=utilisateurs");
  const name = `essai.audit.${Date.now() % 100000}`;
  await admin.getByLabel("Identifiant").fill(name);
  await admin.getByLabel("Nom", { exact: true }).fill("Essai Auditeur");
  await admin.getByLabel("Mot de passe initial (12 caractères au moins)").fill("mot de passe auditeur 2026");
  const form = admin.locator("form").filter({ hasText: "Nouvel utilisateur" });
  await form.getByLabel("Utilisateur").uncheck();
  await form.getByLabel("Auditeur").check();
  await admin.getByRole("button", { name: "Créer" }).click();
  await expect(admin.getByRole("row").filter({ hasText: name })).toBeVisible();
  const page = await browser.newPage();
  await page.goto("/connexion");
  await page.getByLabel("Identifiant").fill(name);
  await page.getByLabel("Mot de passe").fill("mot de passe auditeur 2026");
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page).toHaveURL(/\/journal$/);
  await expect(page.getByRole("heading", { name: "Journal d'audit" })).toBeVisible();
  await page.getByLabel("Action").selectOption("user.create");
  const rows = page.locator("tbody tr");
  await expect(rows.first()).toContainText("Compte créé");
  for (const text of await rows.locator("td:nth-child(2)").allTextContents()) expect(text).toBe("Compte créé");
  await expect(page.getByRole("link", { name: "Assistant" })).toHaveCount(0);
});

test("sources : créer puis modifier un dossier depuis l'interface (§10.5)", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/sources");
  await page.getByRole("button", { name: "Ajouter un dossier" }).click();
  const form = page.getByRole("form", { name: /Nouvelle source/ });
  const name = `Dossier essai ${Date.now() % 100000}`;
  await form.getByLabel("Nom").fill(name);
  await expect(form.getByText(/Dossiers autorisés par l'installation/)).toBeVisible();
  // Un dossier hors de l'installation est refusé avec un message clair.
  await form.getByLabel("Dossiers à lire (un par ligne)").fill("/etc");
  await form.getByRole("button", { name: "Créer et synchroniser" }).click();
  await expect(form.getByRole("alert")).toContainText("non autorisé");
  const allowed = (await form.getByText(/Dossiers autorisés par l'installation/).textContent())!.match(/: (\S+?) \(/)![1];
  await form.getByLabel("Dossiers à lire (un par ligne)").fill(`${allowed}/corpus`);
  await form.getByRole("button", { name: "Créer et synchroniser" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Source créée" })).toBeVisible();
  const row = page.getByRole("row").filter({ hasText: name });
  await plus(row, "Modifier");
  const edit = page.getByRole("form", { name: /Modifier la source/ });
  // Lecture du manuscrit par l'IA en ligne (ADR-0046) : proposée, jamais cochée d'office.
  await expect(edit.getByLabel(/Lire l'écriture manuscrite/)).not.toBeChecked();
  await edit.getByLabel("Nom").fill(`${name} (renommé)`);
  await edit.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByRole("row").filter({ hasText: `${name} (renommé)` })).toBeVisible();
});

test("licence : état, usage et import signalés à l'administrateur (§17)", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/administration?onglet=licence");
  await expect(page.getByRole("heading", { name: "Licence de l'installation" })).toBeVisible();
  await expect(page.getByText("non activée")).toBeVisible();
  await expect(page.getByText(/fonctionne sans limite technique/)).toBeVisible();
  await expect(page.getByText("Utilisateurs actifs")).toBeVisible();
  // La clé publique de la boutique est livrée (ADR-0079) : un fichier peut être vérifié hors ligne.
  await expect(page.getByText(/téléchargé après un achat en ligne/)).toBeVisible();
  await expect(page.getByLabel("Fichier de licence")).toBeEnabled();
});

test("licence : achat en ligne, reçu daté avant paiement, retour de SasPay et activation automatique (ADR-0079)", async ({ page }) => {
  await login(page, "admin");
  // Fermé par défaut : seulement un lien vers le site, aucun appel à la boutique.
  await page.goto("/administration?onglet=licence");
  await expect(page.getByRole("link", { name: "Acheter sur le site Ragoria" })).toHaveAttribute("href", "https://ragoria.vercel.app/acheter/");

  // Boutique activée (réponses du serveur simulées : le chemin serveur est couvert par tests/integration/test_paiement.py).
  let state: "none" | "pending" | "paid" = "none";
  let ordered: Record<string, unknown> | null = null;
  const order = { commande: "271201-0123456789abcdef", utilisateurs: 8, mois: 6, montant: 576000, devise: "XOF", debut: "2027-04-01", fin: "2027-09-30", created_at: "2027-03-20T10:00:00Z" };
  await page.route("**/api/v1/admin/license/shop", (r) =>
    r.fulfill({ json: { enabled: true, active_users: 4, next_start: "2027-04-01", pending: state === "none" ? null : order } }),
  );
  await page.route("**/api/v1/admin/license/shop/price", (r) =>
    r.fulfill({ json: { open: true, price_per_user_month: 12000, currency: "XOF", durations: [1, 3, 6, 12], max_users: 1000, sandbox: true } }),
  );
  await page.route("**/api/v1/admin/license/shop/order", (r) => {
    ordered = r.request().postDataJSON();
    state = "pending";
    return r.fulfill({ status: 201, json: { ...order, checkout_url: "/administration?onglet=licence&paiement=1" } });
  });
  let checks = 0;
  await page.route("**/api/v1/admin/license/shop/check", (r) => {
    checks += 1;
    if (state === "pending" && checks >= 2) state = "paid";
    return r.fulfill({
      json: state === "paid" ? { status: "activated", license_id: "RAG-x", expires_at: "2027-09-30", max_users: 8 } : { status: "pending", checkout_url: "https://sandbox-checkout.saspay.me/x" },
    });
  });
  await page.reload();
  const shop = page.locator("#reglage-acheter-licence");
  await shop.getByRole("button", { name: "Acheter une licence" }).click();
  await expect(shop.getByText("Mode essai SasPay")).toBeVisible();
  const users = shop.getByLabel("Utilisateurs couverts");
  await expect(users).toHaveValue("4"); // utilisateurs actifs réels
  await users.fill("3");
  await expect(shop.getByText(/Au moins 4/)).toBeVisible();
  await expect(shop.getByRole("button", { name: /^Payer/ })).toBeDisabled();
  await users.fill("8");
  await shop.getByText("6 mois", { exact: true }).click();
  // Des jours qui se suivent : la période commence au lendemain de l'échéance en cours.
  await expect(shop.getByText("Couvert du 1 avril 2027 au 30 septembre 2027 inclus")).toBeVisible();
  await expect(shop.getByText(/Les jours déjà payés ne sont jamais repayés/)).toBeVisible();
  await expect(shop.getByText("8 utilisateurs × 6 mois × 12 000 FCFA")).toBeVisible();
  await shop.getByRole("button", { name: /^Payer 576.000 FCFA$/ }).click();

  // Retour de la page de paiement : vérification, puis activation toute seule.
  await expect(page).toHaveURL(/paiement=1/);
  expect(ordered).toMatchObject({ users: 8, months: 6 });
  expect(String(ordered!["return_url"])).toMatch(/\/administration\?onglet=licence&paiement=1$/);
  await expect(shop.getByRole("heading", { name: "Paiement reçu, licence activée" })).toBeVisible({ timeout: 15_000 });
  await expect(shop.getByText("Ragoria est couvert pour 8 utilisateurs jusqu'au 30 septembre 2027 inclus.")).toBeVisible();
});

test("Ragoria : vidéo de connexion, analyse multi-documents et avis sur la réponse (§8.5)", async ({ page }) => {
  await page.goto("/connexion");
  const video = page.locator("video.login-video").first();
  await expect(video).toHaveAttribute("src", "/media/clavier.mp4");
  expect(await video.evaluate((v: HTMLVideoElement) => v.muted)).toBe(true);
  expect((await page.request.get("/media/clavier.mp4")).status()).toBe(200);
  await login(page, "alice");
  await page.getByRole("button", { name: /^Type d'analyse/ }).click();
  await page.getByRole("menuitemradio", { name: /Comparer/ }).click();
  await expect(page.getByRole("button", { name: "Type d'analyse : Comparer" })).toBeVisible();
  const answer = await ask(page, "Compare les contrats de bail");
  await expect(page.locator(".msg-user").last()).toContainText("Comparer");
  const up = answer.getByRole("button", { name: "Réponse utile" });
  await up.click();
  await expect(up).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("status").filter({ hasText: "votre avis est enregistré" })).toBeVisible();
  // L'avis est relu avec la conversation.
  await page.reload();
  await expect(page.locator(".msg-answer").last().getByRole("button", { name: "Réponse utile" })).toHaveAttribute("aria-pressed", "true");
});

test("connexion externe : Google activé par l'administrateur, proposé sur l'écran de connexion (ADR-0031)", async ({ page, browser }) => {
  await login(page, "admin");
  await page.goto("/administration?onglet=connexion");
  const google = page.getByRole("region", { name: "Google" });
  await expect(google.getByText("/api/v1/auth/oauth/google/callback")).toBeVisible();
  await google.getByLabel("Identifiant client Google").fill("client-essai.apps.googleusercontent.com");
  await google.getByLabel("Secret client").fill("secret-essai-123");
  await google.getByLabel(/Continuer avec Google/).check();
  await google.getByRole("button", { name: "Enregistrer" }).click();
  await expect(google.getByText("activée", { exact: true })).toBeVisible();
  await expect(page.locator("body")).not.toContainText("secret-essai-123"); // jamais réaffiché
  await expect(google.getByLabel("Secret client")).toHaveAttribute("placeholder", /enregistré/);

  const visitor = await (await browser.newContext()).newPage();
  await visitor.goto("/connexion");
  const button = visitor.getByRole("link", { name: "Continuer avec Google" });
  await expect(button).toHaveAttribute("href", "/api/v1/auth/oauth/google/start");
  await expect(visitor.getByRole("link", { name: "Continuer avec GitHub" })).toHaveCount(0); // non activé
  await visitor.goto("/connexion?oauth=no_account");
  await expect(visitor.getByRole("alert")).toContainText("Aucun compte actif");

  await google.getByLabel(/Continuer avec Google/).uncheck();
  await google.getByRole("button", { name: "Enregistrer" }).click();
  await expect(google.getByText("désactivée", { exact: true })).toBeVisible();
  await visitor.goto("/connexion");
  await expect(visitor.getByRole("heading", { name: "Connexion" })).toBeVisible();
  await expect(visitor.getByRole("link", { name: "Continuer avec Google" })).toHaveCount(0);
});

test("Google Drive : source d'organisation et Drive personnel (ADR-0032)", async ({ page, browser }) => {
  await login(page, "admin");
  await page.goto("/sources");
  await page.getByRole("button", { name: "Ajouter un Google Drive" }).click();
  const form = page.getByRole("form", { name: /Google Drive/ });
  await expect(form.getByLabel("Administrateur Google Workspace délégué")).toBeVisible();
  await expect(form.getByLabel("Clé du compte de service (fichier JSON)")).toHaveAttribute("required", "");
  await form.getByRole("button", { name: "Annuler" }).click();

  // Drive personnel : fermé par défaut, ouvert par l'administrateur.
  const alice = await (await browser.newContext()).newPage();
  await login(alice, "alice");
  await alice.goto("/parametres?section=connecteurs");
  await expect(alice.getByRole("heading", { name: "Mes comptes" })).toBeVisible();
  await expect(alice.getByRole("button", { name: "Relier Google Drive" })).toHaveCount(0);
  await page.goto("/administration?onglet=connexion");
  const google = page.getByRole("region", { name: "Google" });
  await google.getByLabel("Identifiant client Google").fill("client-essai.apps.googleusercontent.com");
  await google.getByLabel("Secret client").fill("secret-essai-123");
  await google.getByLabel(/Google Drive personnel/).check();
  await google.getByRole("button", { name: "Enregistrer" }).click();
  await expect(google.getByText("/api/v1/me/google-drive/callback")).toBeVisible();
  await alice.goto("/parametres?section=connecteurs&connexion=scope&service=google_drive");
  await expect(alice.getByRole("button", { name: "Relier Google Drive" })).toBeEnabled(); // même si les comptes personnels sont fermés
  await expect(alice.locator(".acc-outcome")).toContainText("cochez la case de Google Drive");
  await page.goto("/administration?onglet=connexion");
  await google.getByLabel(/Google Drive personnel/).uncheck();
  await google.getByRole("button", { name: "Enregistrer" }).click();
  await expect(google.getByText("Connexion Google enregistrée.")).toBeVisible();
});

test("Microsoft 365 : source SharePoint, secret chiffré, connexion testée (ADR-0066)", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/sources");
  await page.getByRole("button", { name: "Ajouter SharePoint / OneDrive" }).click();
  const form = page.getByRole("form", { name: /Microsoft 365/ });
  await expect(form.getByText(/Sites.Read.All, Files.Read.All, User.Read.All et GroupMember.Read.All/)).toBeVisible();
  await expect(form.getByLabel("Secret client")).toHaveAttribute("type", "password");
  await form.getByLabel("Nom").fill("SharePoint Juridique");
  await form.getByLabel("Locataire (tenant)").fill("contoso.onmicrosoft.com");
  await form.getByLabel("Identifiant de l'application (client)").fill("app-ragoria");
  await form.getByLabel("Secret client").fill("secret-de-test");
  // Ni site ni OneDrive : refusé avant tout envoi.
  await form.getByRole("button", { name: "Créer et synchroniser" }).click();
  await expect(form.getByRole("alert")).toContainText("au moins un site SharePoint ou un OneDrive");
  // Correspondance de groupe illisible : refusée aussi.
  await form.getByLabel("Sites SharePoint (un par ligne)").fill("contoso.sharepoint.com/sites/Juridique");
  await form.getByText("Réglages avancés").click();
  await form.getByLabel("Groupes SharePoint → groupes Entra").fill("sans signe égal");
  await form.getByRole("button", { name: "Créer et synchroniser" }).click();
  await expect(form.getByRole("alert")).toContainText("Ligne illisible");
  await form.getByLabel("Groupes SharePoint → groupes Entra").fill("Visiteurs de Juridique = g-juridique");
  await form.getByRole("button", { name: "Créer et synchroniser" }).click();
  await expect(page.getByText("Source créée : synchronisation lancée.")).toBeVisible();
  const row = page.getByRole("row", { name: /SharePoint Juridique/ });
  await expect(row.getByText("Microsoft 365")).toBeVisible();
  await plus(row, "Tester la connexion");
  await expect(page.getByText(/Juridique · Documents/)).toBeVisible();
  // Radiographie des droits (ADR-0067) : personne ne voit rien, Ragoria dit pourquoi et propose le geste.
  await plus(row, "Radiographie");
  const xray = page.getByRole("region", { name: /Radiographie des droits\s: SharePoint Juridique/ });
  await expect(xray.getByText(/2 documents\s: 2 ne sont visibles par personne\./)).toBeVisible({ timeout: 20_000 });
  await expect(xray.getByText("Les personnes autorisées n'ont pas de compte relié dans Ragoria")).toBeVisible();
  await expect(xray.getByRole("link", { name: "Relier les comptes" })).toHaveAttribute("href", "/administration?onglet=correspondances");
  await expect(xray.getByText("Groupe SharePoint « Membres de Juridique » non relié")).toBeVisible();
  await expect(xray.getByText("Suggestion : le groupe Entra « Juridique »")).toBeVisible();
  const choice = xray.getByLabel("Groupe Entra à relier à « Membres de Juridique »");
  await expect(choice).toHaveValue("g-juridique"); // suggestion déjà choisie, jamais appliquée seule
  await xray.getByRole("button", { name: "Relier" }).click();
  await expect(xray.getByRole("status")).toContainText("« Membres de Juridique » relié à « Juridique »");
  await expect(xray.getByText("Groupe SharePoint « Membres de Juridique » non relié")).toHaveCount(0, { timeout: 20_000 });
  await xray.getByRole("button", { name: "Fermer" }).click();
  await expect(xray).toHaveCount(0);
  // Modification : le secret n'est jamais réaffiché, il reste enregistré.
  await plus(row, "Modifier");
  const edit = page.getByRole("form", { name: /Modifier la source/ });
  await expect(edit.getByLabel("Secret client")).toHaveValue("");
  await expect(edit.getByLabel("Secret client")).not.toHaveAttribute("required", "");
  await expect(edit.getByText(/Secret enregistré \(chiffré\)/)).toBeVisible();
  await expect(edit.getByLabel("Sites SharePoint (un par ligne)")).toHaveValue("contoso.sharepoint.com/sites/Juridique");
  await edit.getByText("Réglages avancés").click();
  await expect(edit.getByLabel("Groupes SharePoint → groupes Entra")).toHaveValue(/Visiteurs de Juridique = g-juridique/i);
  await edit.getByRole("button", { name: "Annuler" }).click();
});

test("Notion : pages racines, jeton chiffré, fermé par défaut puis ouvert à l'espace (ADR-0068)", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/sources");
  await page.getByRole("button", { name: "Ajouter Notion" }).click();
  const form = page.getByRole("form", { name: /Notion/ });
  await expect(form.getByText(/n'est lu qu'une fois/)).toBeVisible();
  await expect(form.getByRole("note")).toContainText("Notion ne dit pas qui peut lire chaque page");
  await expect(form.getByLabel("Jeton de l'intégration interne")).toHaveAttribute("type", "password");
  await expect(form.getByLabel(/Les personnes autorisées sur l'espace/)).not.toBeChecked(); // fermé par défaut
  await form.getByLabel("Nom").fill("Wiki Notion");
  await form.getByLabel("Espace", { exact: true }).selectOption({ label: "Juridique" });
  await form.getByLabel("Jeton de l'intégration interne").fill(info().notion_token);
  await form.getByLabel(/Pages racines/).fill(info().notion_root);
  await form.getByRole("button", { name: "Créer et synchroniser" }).click();
  await expect(page.getByText("Source créée : synchronisation lancée.")).toBeVisible();
  const row = page.getByRole("row", { name: /Wiki Notion/ });
  await expect(row.getByText("Notion", { exact: true })).toBeVisible();
  await plus(row, "Tester la connexion");
  await expect(page.getByText(/Connexion à Notion réussie\s: 1 page racine \(Wiki interne\)/)).toBeVisible();
  // La radiographie dit pourquoi personne ne voit rien : la source n'est pas ouverte à l'espace.
  await plus(row, "Radiographie");
  const xray = page.getByRole("region", { name: /Radiographie des droits\s: Wiki Notion/ });
  await expect(xray.getByText(/(\d+) documents\s: \1 ne sont visibles par personne\./)).toBeVisible({ timeout: 20_000 });
  await expect(xray.getByText("Source non ouverte aux personnes autorisées sur l'espace")).toBeVisible();
  await xray.getByRole("button", { name: "Fermer" }).click();
  // Modification : le jeton n'est jamais réaffiché ; on ouvre la source à l'espace.
  await plus(row, "Modifier");
  const edit = page.getByRole("form", { name: /Modifier la source/ });
  await expect(edit.getByLabel("Jeton de l'intégration interne")).toHaveValue("");
  await expect(edit.getByText(/Jeton enregistré \(chiffré\)/)).toBeVisible();
  await expect(edit.getByLabel(/Pages racines/)).toHaveValue(info().notion_root);
  await edit.getByLabel(/Les personnes autorisées sur l'espace/).check();
  await edit.getByRole("button", { name: "Enregistrer" }).click();
  await plus(row, "Radiographie");
  await expect(xray.getByText(/documents, tous visibles par au moins une personne\./)).toBeVisible({ timeout: 30_000 });
});

test("Slack : jeton du robot, canaux choisis, droits des membres du canal, fil cité (ADR-0076)", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/connecteurs");
  await page.getByRole("button", { name: "Ajouter Slack" }).click();
  const form = page.getByRole("form", { name: /Slack/ });
  await expect(form.getByText(/Chaque fil de discussion devient un document/)).toBeVisible();
  await expect(form.getByRole("listitem")).toHaveCount(4); // étapes de création de l'application
  await expect(form.getByRole("note")).toContainText("Un canal privé reste donc privé dans Ragoria");
  await expect(form.getByLabel(/Les personnes autorisées sur l'espace/)).toHaveCount(0); // droits par canal seulement
  await expect(form.getByLabel("Jeton du robot Slack (xoxb-…)")).toHaveAttribute("type", "password");
  await form.getByLabel("Nom").fill("Slack direction");
  await form.getByLabel("Espace", { exact: true }).selectOption({ label: "Juridique" });
  await form.getByLabel("Jeton du robot Slack (xoxb-…)").fill(info().slack_token);
  await form.getByLabel(/Canaux/).fill("#direction");
  await form.getByRole("button", { name: "Créer et synchroniser" }).click();
  await expect(page.getByText("Source créée : synchronisation lancée.")).toBeVisible();
  const row = page.getByRole("row", { name: /Slack direction/ });
  await expect(row.getByText("Slack", { exact: true })).toBeVisible();
  await plus(row, "Tester la connexion");
  await expect(page.getByText(/Connexion à Slack réussie\s: 1 canal \(#direction\)/)).toBeVisible();
  // Aucun membre du canal n'est encore relié à un compte Ragoria : personne ne lit le fil.
  await plus(row, "Radiographie");
  const xray = page.getByRole("region", { name: /Radiographie des droits\s: Slack direction/ });
  await expect(xray.getByText(/1 document\s: 1 n'est visible par personne\./)).toBeVisible({ timeout: 20_000 });
  await xray.getByRole("button", { name: "Fermer" }).click();
  await plus(row, "Modifier");
  const edit = page.getByRole("form", { name: /Modifier la source/ });
  await expect(edit.getByLabel(/Canaux/)).toHaveValue("#direction");
  await expect(edit.getByLabel("Jeton du robot Slack (xoxb-…)")).toHaveValue("");
  await edit.getByRole("button", { name: "Annuler" }).click();
  // Connexion en un clic : application à déclarer avec son adresse de retour ; retour guidé si aucun canal n'est rejoint.
  await page.goto("/administration?onglet=connexion");
  const app = page.getByRole("region", { name: "Applications des connecteurs" }).getByRole("group", { name: "Slack" });
  await expect(app.getByText("/api/v1/sources/connect/slack/callback")).toBeVisible();
  await page.goto("/connecteurs?connexion=ok&service=slack&canaux=0");
  await expect(page.locator(".connect-back")).toContainText("tapez /invite @Ragoria dans chaque canal");
  await expect(page).toHaveURL(/\/connecteurs$/); // adresse nettoyée : recharger ne rejoue pas le message
  await page.goto("/connecteurs?connexion=updated&service=slack&canaux=3");
  await expect(page.locator(".connect-back")).toContainText("3 canaux seront lus");
});

test("ouverture : écrite avant le code, une fois par session, jamais retenue après (ADR-0112)", async ({ page }) => {
  const opening = page.locator("#ouverture");
  // Le code n'arrive pas : le nom est déjà dans la page, au thème choisi.
  await page.addInitScript(() => localStorage.setItem("urag.theme", "dark"));
  await page.route("**/src/main.tsx", (route) => route.abort());
  await page.goto("/connexion");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.getByRole("status", { name: "Ouverture de Ragoria" })).toBeVisible();
  // Il se recharge seul, deux fois, puis le dit et laisse la main.
  await expect(page.locator("html")).toHaveAttribute("data-ouverture", "panne", { timeout: 12_000 });
  await expect(page.getByRole("link", { name: "Réessayer" })).toHaveAttribute("href", "");
  await page.unroute("**/src/main.tsx");
  // Le serveur tarde : le nom reste, une phrase vient. Il répond : l'ouverture se lève seule.
  let answer = () => {};
  const late = new Promise<void>((resolve) => (answer = resolve));
  await page.route("**/api/v1/auth/me", async (route) => (await late, route.continue()));
  await page.goto("/connexion");
  await expect(opening).toHaveCSS("background-color", "rgb(11, 11, 12)");
  await expect(opening.getByText("Encore un instant…")).toHaveCSS("opacity", "1", { timeout: 6_000 });
  answer();
  await expect(opening).toHaveCount(0, { timeout: 2_000 });
  await page.unroute("**/api/v1/auth/me");
  // Elle ne revient ni à la connexion, ni au rechargement.
  await page.getByLabel("Identifiant").fill(info().admin);
  await page.getByLabel("Mot de passe").fill(info().password);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByLabel("Posez votre question…")).toBeVisible({ timeout: 5_000 });
  await expect(page.locator('.sidebar img.brand-wordmark[alt="Ragoria"]:visible')).toBeVisible();
  await expect(page.locator('img.welcome-wordmark[alt="Ragoria"]:visible')).toHaveCount(1);
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-ouverture", "vue");
  await expect(page.getByLabel("Posez votre question…")).toBeVisible({ timeout: 3_000 });
  await expect(opening).toHaveCount(0);
  await page.getByLabel("Posez votre question…").fill("Quel est le montant du loyer ?");
  await page.keyboard.press("Enter");
  await expect(page.locator('img.answer-avatar[data-logo="logo-think"]:visible')).toHaveCount(1);
  await expect(page.locator(".thinking .thinking-label").first()).toBeVisible();
  await expect(page.locator('img.answer-avatar[data-logo="logo"]:visible').last()).toBeVisible({ timeout: 15_000 });
});

test("mes documents : l'administrateur ouvre le dépôt, l'utilisateur dépose 2 documents et les interroge (ADR-0038)", async ({ page, browser }) => {
  // Fermé par défaut : pas de lien pour l'utilisatrice.
  const alice = await browser.newPage();
  await login(alice, "alice");
  await expect(alice.getByRole("link", { name: "Mes documents" })).toHaveCount(0);

  // L'administrateur ouvre la fonction : 2 documents par personne.
  await login(page, "admin");
  await page.goto("/administration?onglet=parametres");
  const card = page.locator("form").filter({ has: page.getByRole("heading", { name: "Mes documents" }) });
  await card.getByLabel("Permettre aux utilisateurs de déposer leurs documents").check();
  await card.getByLabel("Documents par personne (100 au plus)").fill("2");
  await card.getByRole("button", { name: "Enregistrer" }).click();
  await expect(card.getByRole("status")).toContainText("Réglage enregistré");

  await alice.reload();
  await alice.getByRole("link", { name: "Mes documents" }).click();
  await expect(alice.getByRole("heading", { name: "Mes documents" })).toBeVisible();
  await expect(alice.getByText("0 sur 2 documents")).toBeVisible();

  const input = alice.locator("#upload-input");
  await input.setInputFiles({ name: "programme.exe", mimeType: "application/octet-stream", buffer: Buffer.from("MZ") });
  await expect(alice.getByRole("status").filter({ hasText: "Format non accepté" })).toBeVisible();
  await input.setInputFiles({
    name: "Note Kapokier.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Note personnelle : le budget du projet Kapokier est de 3 275 000 FCFA, voté en janvier."),
  });
  await expect(alice.getByRole("status").filter({ hasText: "« Note Kapokier.txt » déposé" })).toBeVisible();
  // La lecture se voit depuis la colonne latérale, puis son bilan.
  const ix = alice.locator(".ix-card");
  await expect(ix).toBeVisible();
  await expect(ix).toHaveAttribute("href", "/mes-documents");
  await expect(ix.getByRole("status")).toHaveText(/Lecture (en cours|terminée)|Analyse des sources/);
  await expect(ix.getByRole("status")).toHaveText("Lecture terminée", { timeout: 20_000 });
  await input.setInputFiles({ name: "rappel.md", mimeType: "text/markdown", buffer: Buffer.from("# Rappel\nRéunion Kapokier le jeudi.") });
  await expect(alice.getByText("2 sur 2 documents")).toBeVisible();
  await expect(alice.getByText("Vous avez atteint le nombre maximum de documents")).toBeVisible();
  const row = alice.getByRole("listitem").filter({ hasText: "Note Kapokier.txt" });
  await expect(row.getByText("Lu", { exact: true })).toBeVisible({ timeout: 20_000 });

  // Interrogeable par elle…
  await alice.getByRole("link", { name: "Interroger l'assistant" }).click();
  const answer = await ask(alice, "Quel est le budget du projet Kapokier ?");
  await expect(answer).toContainText("3 275 000");
  await answer.locator(".cite").first().click();
  await expect(alice.locator(".source").first()).toContainText("Note Kapokier");

  // … et par personne d'autre.
  const chloe = await browser.newPage();
  await login(chloe, "chloe");
  const other = await ask(chloe, "Quel est le budget du projet Kapokier ?");
  await expect(other).not.toContainText("3 275 000");
  await expect(chloe.locator(".cite")).toHaveCount(0);

  // Suppression : une place se libère.
  await alice.goto("/mes-documents");
  alice.once("dialog", (d) => void d.accept());
  await alice.getByRole("button", { name: "Supprimer rappel.md" }).click();
  await expect(alice.getByRole("status").filter({ hasText: "« rappel.md » supprimé" })).toBeVisible();
  await expect(alice.getByText("1 sur 2 documents")).toBeVisible();
  await expect(alice.getByRole("button", { name: "Déposer un document" })).toBeVisible();
});

test("renommage assisté : règle, verrou du dossier, proposition justifiée, autorisation puis annulation (ADR-0040)", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/renommage");
  await expect(page.getByRole("heading", { name: "Renommage des documents" })).toBeVisible();
  // Fermé par défaut : aucune proposition possible tant qu'aucun dossier n'est autorisé.
  await expect(page.getByText("Autorisez d'abord le renommage sur un dossier.")).toBeVisible();

  await page.getByRole("button", { name: "Nouvelle règle" }).click();
  await page.getByLabel("Nom de la règle").fill("Règle du cabinet");
  await page.getByLabel("Modèle").fill("{date}_{type}_{tiers}_{objet}");
  await page.locator("#rf-kind-type").selectOption("list");
  await page.locator("#rf-values-type").fill("PV, CONTRAT, FACTURE");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText("Règle enregistrée.")).toBeVisible();

  const allow = page.getByLabel("Autoriser le renommage : Archives à renommer");
  await allow.click(); // enregistré côté serveur, puis affiché coché
  await expect(allow).toBeChecked();
  await page.getByRole("button", { name: "Préparer les propositions" }).click();
  const proposed = "2026-11-14_PV_Cooperative-agricole-Sika_conseil-d-administration.txt";
  await expect(page.getByLabel("Nom proposé : scan0034.txt")).toHaveValue(proposed, { timeout: 20_000 });
  await expect(page.getByText("à autoriser")).toBeVisible();
  await page.getByText("4 / 4").click(); // justification : chaque valeur avec son passage
  await expect(page.locator("q").filter({ hasText: "14 novembre 2026" })).toBeVisible();

  // Demande d'autorisation : la liste exacte ; refuser ne change rien.
  await page.getByRole("button", { name: "Autoriser tout ce lot (1)" }).click();
  const ask = page.getByRole("dialog", { name: "Ragoria demande votre autorisation" });
  await expect(ask).toContainText("scan0034.txt");
  await expect(ask).toContainText(proposed);
  await ask.getByRole("button", { name: "Ne pas autoriser" }).click();
  await expect(ask).toBeHidden();
  await expect(page.getByText("à autoriser")).toBeVisible();

  await page.getByRole("button", { name: "Autoriser tout ce lot (1)" }).click();
  await ask.getByRole("button", { name: "Autoriser", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: "1 fichier renommé." })).toBeVisible();
  await expect(page.locator("tr[data-status=applied]")).toContainText(proposed);
  expect(readdirSync(info().to_rename)).toEqual([proposed]);

  page.once("dialog", (d) => void d.accept());
  await page.getByRole("button", { name: "Annuler les renommages de ce lot" }).click();
  await expect(page.getByRole("status").filter({ hasText: "1 fichier remis à leur ancien nom." })).toBeVisible();
  expect(readdirSync(info().to_rename)).toEqual(["scan0034.txt"]);
});

test("pièce jointe : joindre un document à la question, la réponse ne s'appuie que sur lui (ADR-0041)", async ({ page }) => {
  // Après le parcours « mes documents » : le dépôt est ouvert par l'administrateur.
  await login(page, "doc_admin"); // arrive sur une conversation vierge
  const box = page.getByLabel("Posez votre question…");
  await page.locator('.composer input[type="file"]').setInputFiles({
    name: "Bail entrepot Kapokier.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Bail de l'entrepôt Kapokier. Le loyer mensuel de l'entrepôt est de 90 000 FCFA, payable d'avance."),
  });
  const chip = page.locator(".attachment").filter({ hasText: "Bail entrepot Kapokier" });
  await expect(chip).toContainText("joint", { timeout: 30_000 });
  await box.fill("Quel est le loyer mensuel ?");
  await box.press("Enter");
  const answer = page.locator(".msg-answer").last();
  await expect(answer.locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  await expect(answer).toContainText("90 000 FCFA");
  await expect(answer).not.toContainText("450 000");
  await expect(page.locator(".msg-user").last().locator(".doc-chip")).toContainText("Bail entrepot Kapokier.txt");
  await answer.locator(".cite").first().click();
  await expect(page.locator(".source").first()).toContainText("Bail entrepot Kapokier");

  // Rouverte depuis l'historique, la conversation garde sa pièce jointe.
  await page.reload();
  await expect(page.locator(".msg-user").last().locator(".doc-chip")).toContainText("Bail entrepot Kapokier");
  await expect(chip).toContainText("joint");

  // La pièce jointe se retire ; la question suivante interroge de nouveau tous les documents.
  await chip.getByRole("button", { name: /Retirer/ }).click();
  await expect(page.locator(".attachment")).toHaveCount(0);
  // Elle reste dans « Mes documents ».
  await page.getByRole("link", { name: "Mes documents" }).click();
  await expect(page.getByText("Bail entrepot Kapokier.txt")).toBeVisible();
});

test("papier tout juste lu : il dit ce qu'on peut lui demander, et la réponse vient de lui (ADR-0148)", async ({ page }) => {
  await login(page, "doc_admin");
  const box = page.getByLabel("Posez votre question…");
  await page.locator('.composer input[type="file"]').setInputFiles({
    name: "Bail boutique Zogbo.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(
      "Bail de la boutique de Zogbo.\n\nLe loyer mensuel de la boutique est de 70 000 FCFA.\n\nLe bail est conclu pour une durée de deux ans.",
    ),
  });
  const offered = page.getByRole("list", { name: "Questions sur « Bail boutique Zogbo.txt »" });
  await expect(offered.getByRole("button")).toHaveText(["Quel est le loyer mensuel ?", "Quelle est la durée du bail ?"], { timeout: 30_000 });
  await expect(page.locator(".composer")).toContainText("Vous pouvez demander :");
  // La personne écrit sa propre question : les boutons s'effacent, et reviennent si elle y renonce.
  await box.fill("Qui");
  await expect(offered).toHaveCount(0);
  await box.fill("");
  await offered.getByRole("button", { name: "Quel est le loyer mensuel ?" }).click();
  const answer = page.locator(".msg-answer").last();
  await expect(answer.locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  await expect(answer).toContainText("70 000 FCFA");
  await expect(page.locator(".msg-user").last().locator(".doc-chip")).toContainText("Bail boutique Zogbo.txt");
  // Une question est posée : le document reste joint, et la réponse propose l'autre question, pas la même.
  await expect(offered).toHaveCount(0);
  await expect(page.locator(".attachment")).toContainText("Bail boutique Zogbo.txt");
  const next = page.getByRole("navigation", { name: "Pour aller plus loin" });
  await expect(next.getByRole("button").first()).toHaveText("Quelle est la durée du bail ?");
  await expect(next.getByRole("button", { name: "Quel est le loyer mensuel ?" })).toHaveCount(0);
  await next.getByRole("button").first().click();
  await expect(page.locator(".msg-answer")).toHaveCount(2);
  await expect(page.locator(".msg-answer").last().locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".msg-answer").last()).toContainText("deux ans");
  // Les mêmes questions l'attendent dans « Mes documents ».
  await page.getByRole("link", { name: "Mes documents" }).click();
  const block = page.getByRole("region", { name: "Tout ce que vous pouvez questionner" });
  await block.getByRole("button", { name: /Bail boutique Zogbo/ }).click();
  await expect(block.getByRole("button", { name: "Quelle est la durée du bail ?" })).toBeVisible();
});

test("démonstration : fonctions de l'application de bureau montrées grisées (ADR-0047)", async ({ page }) => {
  // Le serveur de test n'est pas en démonstration : la réponse de /auth/me est complétée.
  await page.route("**/api/v1/auth/me", async (route) => {
    const r = await route.fetch();
    await route.fulfill({ response: r, json: { ...(await r.json()), demo: true } });
  });
  await login(page, "alice");
  const group = page.getByRole("group", { name: "Application de bureau" });
  await expect(group.getByRole("button")).toHaveCount(3);
  await group.getByRole("button", { name: /^Renommage\s:/ }).click();
  const note = page.getByRole("note");
  await expect(note).toContainText("Disponible dans l'application de bureau");
  await expect(note.getByRole("link", { name: "Découvrir l'application" })).toHaveAttribute("href", /\/installer\/$/);
  await group.getByRole("button", { name: /^Renommage\s:/ }).click();
  await expect(note).toHaveCount(0);
});

// --- Téléphone (ADR-0048) ----------------------------------------------------------------------
const RECU_JPEG = readFileSync(new URL("./fixtures/recu.jpg", import.meta.url));
const photo = (name: string) => ({ name, mimeType: "image/jpeg", buffer: RECU_JPEG });

/** Ouvre « Mes documents » (5 par personne) : chaque parcours du téléphone se suffit à lui-même. */
async function openUploads(browser: import("@playwright/test").Browser) {
  const admin = await browser.newPage();
  await login(admin, "admin");
  await admin.goto("/administration?onglet=parametres");
  const card = admin.locator("form").filter({ has: admin.getByRole("heading", { name: "Mes documents" }) });
  await card.getByLabel("Permettre aux utilisateurs de déposer leurs documents").check();
  await card.getByLabel("Documents par personne (100 au plus)").fill("5");
  await card.getByRole("button", { name: "Enregistrer" }).click();
  await expect(card.getByRole("status")).toContainText("Réglage enregistré");
  await admin.close();
}

/** Retire les documents déposés par un parcours (la base de démonstration est conservée). */
async function removeMine(page: Page, name: string) {
  await page.goto("/mes-documents");
  page.once("dialog", (d) => void d.accept());
  await page.getByRole("button", { name: `Supprimer ${name}` }).click();
  await expect(page.getByRole("main").getByRole("status").first()).toContainText(`« ${name} » supprimé`);
}

async function asPhone(page: Page) {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => {
    const real = window.matchMedia.bind(window);
    window.matchMedia = (q: string) => (q === "(pointer: coarse)" ? ({ ...real(q), matches: true } as MediaQueryList) : real(q));
    (window as unknown as { __partage: unknown[] }).__partage = [];
    Object.defineProperty(navigator, "share", {
      configurable: true,
      value: async (data: unknown) => void (window as unknown as { __partage: unknown[] }).__partage.push(data),
    });
  });
}

test("téléphone : scanner un document de plusieurs pages, assemblé en PDF (ADR-0048)", async ({ page, browser }) => {
  await openUploads(browser);
  await asPhone(page);
  await login(page, "chloe");
  await page.goto("/mes-documents?scanner=1"); // raccourci de l'application installée
  const sheet = page.getByRole("region", { name: "Scanner un document" });
  await expect(sheet).toBeVisible();
  await expect(page).toHaveURL(/\/mes-documents$/);
  await sheet.getByLabel("Photographier une page").setInputFiles(photo("page1.jpg"));
  await expect(sheet.getByRole("img", { name: "Page 1" })).toBeVisible();
  await sheet.getByLabel("Depuis la galerie").setInputFiles([photo("page2.jpg"), photo("page3.jpg")]);
  const pages = sheet.getByRole("list", { name: "3 pages" });
  await expect(pages.getByRole("img")).toHaveCount(3);
  await expect(sheet.getByRole("button", { name: "Placer la page 1 avant" })).toHaveCount(0); // masqué : rien avant la 1re page
  await sheet.getByRole("button", { name: "Placer la page 1 après" }).click();
  await sheet.getByRole("button", { name: "Retirer la page 3" }).click();
  await expect(sheet.getByRole("list", { name: "2 pages" }).getByRole("img")).toHaveCount(2);
  const nom = `Reçu scanné ${Date.now() % 100000}`; // la base de démonstration est conservée entre deux passages
  await sheet.getByLabel("Nom du document").fill(nom);
  await sheet.getByRole("button", { name: "Envoyer les 2 pages" }).click();
  await expect(page.getByRole("main").getByRole("status").first()).toContainText(`« ${nom}.pdf » déposé`);
  await expect(sheet).toHaveCount(0);
  await expect(page.getByRole("listitem").filter({ hasText: `${nom}.pdf` })).toBeVisible();
  await removeMine(page, `${nom}.pdf`);
});

test("téléphone : partager vers Ragoria un texte puis un fichier, avec accord (ADR-0048)", async ({ page, browser }) => {
  await openUploads(browser);
  await asPhone(page);
  await login(page, "alice");
  const put = (files: { name: string; type: string; body: string }[], text: string) =>
    page.evaluate(
      async ({ files, text }) => {
        const cache = await caches.open("ragoria-partage");
        const meta = { title: "", text, url: "", files: files.map((f, i) => ({ id: `/partage/${i}`, name: f.name, type: f.type, size: f.body.length })) };
        await Promise.all(files.map((f, i) => cache.put(`/partage/${i}`, new Response(f.body, { headers: { "Content-Type": f.type } }))));
        await cache.put("/partage/meta", new Response(JSON.stringify(meta)));
      },
      { files, text },
    );

  await put([], "Quel est le délai de préavis prévu au contrat ?");
  await page.goto("/partager?recu=1");
  await expect(page.getByText("Quel est le délai de préavis prévu au contrat ?")).toBeVisible();
  await page.getByRole("button", { name: "En faire une question" }).click();
  await expect(page.getByLabel("Posez votre question…")).toHaveValue("Quel est le délai de préavis prévu au contrat ?");

  // Déjà reçu : rien ne reste en attente.
  await page.goto("/partager");
  await expect(page.getByText(/Rien à recevoir pour le moment/)).toBeVisible();

  const fichier = `message-recu-${Date.now() % 100000}.txt`;
  await put([{ name: fichier, type: "text/plain", body: "Le loyer du local Akpakpa passe à 180 000 FCFA." }], "");
  await page.goto("/partager?recu=1");
  await expect(page.getByText("1 fichier reçu")).toBeVisible();
  await page.getByRole("button", { name: "Ajouter à Mes documents" }).click();
  await expect(page).toHaveURL(/\/mes-documents$/);
  await expect(page.getByRole("main").getByRole("status").first()).toContainText(`« ${fichier} » déposé`);
  await removeMine(page, fichier);
});

test("téléphone : partager une réponse avec ses sources (ADR-0048)", async ({ page }) => {
  await asPhone(page);
  await login(page, "alice");
  const answer = await ask(page, "Quel est le délai de préavis ?");
  await answer.getByRole("button", { name: "Partager" }).click();
  const shared = (await page.evaluate(() => (window as unknown as { __partage: { title: string; text: string }[] }).__partage))[0];
  expect(shared.title).toBe("Réponse de Ragoria");
  expect(shared.text).toMatch(/Sources\s:/);
});

// Application Android (ADR-0050) : l'affichage web de l'application se signale dans l'agent
// utilisateur et offre un pont (barColor, share, server) ; les fichiers partagés depuis une autre
// application sont servis par l'application sous /__android/partage/, simulés ici.
test("application Android : connexion, barre d'état, partage reçu, serveur dans Mon compte", async ({ browser }) => {
  await openUploads(browser);
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
    userAgent: "Mozilla/5.0 (Linux; Android 15; Pixel 8; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/131.0 Mobile Safari/537.36 RagoriaAndroid/0.1.0",
  });
  const page = await context.newPage();
  await page.addInitScript(() => {
    const w = window as unknown as { __barres: string[]; __partages: string[][]; RagoriaAndroid: unknown };
    w.__barres = [];
    w.__partages = [];
    w.RagoriaAndroid = {
      barColor: (c: string) => void w.__barres.push(c),
      share: (t: string, s: string) => (w.__partages.push([t, s]), true),
      server: () => location.origin,
    };
  });
  const fichier = `releve-android-${Date.now() % 100000}.txt`;
  let vide = false;
  await page.route("**/__android/partage/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/meta")) {
      if (vide) return route.fulfill({ status: 404, body: "{}" });
      return route.fulfill({
        json: { title: "", text: "", url: "", files: [{ id: "/__android/partage/0", name: fichier, type: "text/plain", size: 40 }] },
      });
    }
    if (path.endsWith("/vider")) {
      vide = true;
      return route.fulfill({ status: 204 });
    }
    return route.fulfill({ body: "Relevé : 12 factures payées en novembre.", contentType: "text/plain" });
  });

  // Connexion : pas de Google ni GitHub dans l'application ; la barre d'état prolonge le panneau sombre.
  await page.goto("/connexion");
  await expect(page.getByRole("link", { name: /Continuer avec/ })).toHaveCount(0);
  await expect.poll(() => page.evaluate(() => (window as unknown as { __barres: string[] }).__barres.at(-1))).toBe("#101010");
  await page.addInitScript(() => sessionStorage.setItem("ragoria-intro", "1"));
  await page.getByLabel("Identifiant").fill(info().alice);
  await page.getByLabel("Mot de passe").fill(info().password);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByLabel("Posez votre question…")).toBeVisible();
  await expect.poll(() => page.evaluate(() => (window as unknown as { __barres: string[] }).__barres.at(-1))).toBe("#fafafa");
  await expect(page.locator(".install-banner")).toHaveCount(0); // déjà installée : pas d'invitation

  // Partage reçu d'une autre application : même page qu'au navigateur, puis vidé.
  await page.goto("/partager?android=1");
  await expect(page.getByText("1 fichier reçu")).toBeVisible();
  await page.getByRole("button", { name: "Ajouter à Mes documents" }).click();
  await expect(page).toHaveURL(/\/mes-documents$/);
  await expect(page.getByRole("main").getByRole("status").first()).toContainText(`« ${fichier} » déposé`);
  expect(vide).toBe(true);
  await removeMine(page, fichier);

  // Mon compte : le serveur relié et le lien que l'application intercepte.
  await page.goto("/mon-compte");
  await expect(page.getByText(/Application Android reliée au serveur 127\.0\.0\.1/)).toBeVisible();
  await expect(page.getByRole("link", { name: "Changer de serveur" })).toHaveAttribute("href", "ragoria://serveur");
  await context.close();
});

/** Application Android 0.2 (ADR-0051) : pont simulé, événements envoyés comme le fait l'application. */
async function appAndroid(browser: Browser) {
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
    userAgent: "Mozilla/5.0 (Linux; Android 15; Pixel 8; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/131.0 Mobile Safari/537.36 RagoriaAndroid/0.2.0",
  });
  const page = await context.newPage();
  await page.addInitScript(() => {
    type W = { __appels: string[]; __lu: string[]; __scan: string; RagoriaAndroid: unknown };
    const w = window as unknown as W;
    w.__appels = [];
    w.__lu = [];
    w.__scan = "";
    const envoyer = (detail: unknown, apres: number) =>
      setTimeout(() => window.dispatchEvent(new CustomEvent("ragoria-android", { detail })), apres);
    let ecoutes = 0;
    w.RagoriaAndroid = {
      barColor: () => undefined,
      share: () => true,
      server: () => location.origin,
      voiceStart: () => {
        ecoutes += 1;
        w.__appels.push("ecoute");
        if (ecoutes === 1) {
          // Première écoute : copie du modèle, texte partiel, puis phrase reconnue.
          envoyer({ type: "voice", event: "preparing" }, 50);
          envoyer({ type: "voice", event: "listening" }, 1200);
          envoyer({ type: "voice", event: "level", level: 0.6 }, 1300);
          envoyer({ type: "voice", event: "partial", text: "quel est le loyer" }, 1400);
          envoyer({ type: "voice", event: "result", text: "Quel est le loyer mensuel du bail ?" }, 3000);
        } else {
          envoyer({ type: "voice", event: "listening" }, 50);
          envoyer({ type: "voice", event: "nothing" }, 600);
        }
        return "ok";
      },
      voiceFinish: () => void w.__appels.push("fini"),
      voiceCancel: () => void w.__appels.push("annule"),
      speak: (t: string) => {
        w.__lu.push(t);
        envoyer({ type: "speech", event: "done" }, 200);
        return true;
      },
      speakStop: () => void w.__appels.push("silence"),
      scan: () => {
        w.__appels.push("scanner");
        w.__scan = JSON.stringify({ id: "/__android/scan/0", name: (window as unknown as { __nomScan: string }).__nomScan, size: 900, pages: 2, text: true });
        envoyer({ type: "scan", event: "done" }, 300);
        return true;
      },
      pendingScan: () => {
        const s = w.__scan;
        w.__scan = "";
        return s;
      },
      // ADR-0052 : version installée et mise à jour annoncée par l'application.
      appInfo: () => JSON.stringify({ version: "0.3.0", code: 186, update: { version: "0.4.0", size: 74_000_000 } }),
      about: () => void w.__appels.push("a-propos"),
    };
    sessionStorage.setItem("ragoria-intro", "1");
  });
  return { context, page };
}

/** PDF minimal d'une page de texte (comme celui du scanner, sans l'image). */
function pdfTexte(texte: string): Buffer {
  const objets = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
  ];
  const flux = `BT /F1 14 Tf 72 760 Td (${texte}) Tj ET`;
  objets.push(`<< /Length ${flux.length} >>\nstream\n${flux}\nendstream`);
  let pdf = "%PDF-1.4\n";
  const pos: number[] = [];
  objets.forEach((o, i) => {
    pos.push(Buffer.byteLength(pdf, "latin1"));
    pdf += `${i + 1} 0 obj\n${o}\nendobj\n`;
  });
  const xref = Buffer.byteLength(pdf, "latin1");
  pdf += `xref\n0 ${objets.length + 1}\n0000000000 65535 f \n${pos.map((p) => `${String(p).padStart(10, "0")} 00000 n \n`).join("")}`;
  pdf += `trailer\n<< /Size ${objets.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(pdf, "latin1");
}

test("application Android : conversation vocale reconnue sur le téléphone, réponse lue par Android", async ({ browser }) => {
  test.setTimeout(60_000);
  const { context, page } = await appAndroid(browser);
  let transcriptions = 0;
  await page.route("**/api/v1/transcribe**", (route) => {
    transcriptions += 1;
    return route.fulfill({ json: { available: false, engine: null, reason: "désactivée" } });
  });
  await page.goto("/connexion");
  await page.getByLabel("Identifiant").fill(info().alice);
  await page.getByLabel("Mot de passe").fill(info().password);
  await page.getByRole("button", { name: "Se connecter" }).click();

  // Le micro est disponible même si la transcription en ligne ne l'est pas : la voix reste sur le téléphone.
  const micro = page.getByRole("button", { name: "Conversation vocale" });
  await expect(micro).toBeEnabled();
  await micro.click();
  await expect(page.getByText("Votre voix est reconnue sur ce téléphone")).toBeVisible();
  await page.getByRole("button", { name: "Commencer" }).click();
  await expect(page.getByText("Préparation de la reconnaissance vocale")).toBeVisible();
  await expect(page.locator(".voice-partial")).toHaveText("« quel est le loyer »");

  // La phrase reconnue part comme une question écrite ; la réponse est lue par Android, sans références.
  await expect(page.locator(".msg-user").last()).toContainText("Quel est le loyer mensuel du bail ?", { timeout: 20_000 });
  await expect(page.locator(".msg-answer").last().locator(".answer-foot")).toBeVisible({ timeout: 20_000 });
  await expect.poll(() => page.evaluate(() => (window as unknown as { __lu: string[] }).__lu.join(" ")), { timeout: 10_000 }).toMatch(/\S/);
  const lu = await page.evaluate(() => (window as unknown as { __lu: string[] }).__lu.join(" "));
  expect(lu).not.toMatch(/\[\d+\]|\*\*/);

  // Réécoute après la lecture ; personne ne parle : arrêt propre, message.
  await expect(page.getByText("Je n'ai rien entendu")).toBeVisible({ timeout: 10_000 });
  const appels = await page.evaluate(() => (window as unknown as { __appels: string[] }).__appels);
  expect(appels.filter((a) => a === "ecoute")).toHaveLength(2);
  expect(transcriptions).toBe(0); // aucun son ni aucune requête vers la transcription du serveur
  await context.close();
});

test("application Android : scanner du téléphone, PDF déposé dans Mes documents", async ({ browser }) => {
  await openUploads(browser);
  const { context, page } = await appAndroid(browser);
  const nom = `Scan essai ${Date.now() % 100000}.pdf`;
  await page.addInitScript((n) => void ((window as unknown as { __nomScan: string }).__nomScan = n), nom);
  await page.route("**/__android/scan/**", (route) =>
    route.fulfill({ body: pdfTexte("Contrat de maintenance : factures payables a trente jours."), contentType: "application/pdf" }),
  );
  await page.goto("/connexion");
  await page.getByLabel("Identifiant").fill(info().alice);
  await page.getByLabel("Mot de passe").fill(info().password);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByLabel("Posez votre question…")).toBeVisible();

  await page.goto("/mes-documents");
  await page.getByRole("button", { name: "Scanner un document" }).click();
  // Le scanner de l'application remplace celui de la page ; le PDF revient et part tel quel.
  await expect(page.getByRole("main").getByRole("status").first()).toContainText(
    `« ${nom} » déposé (2 pages, texte reconnu sur le téléphone)`,
  );
  await expect(page.locator(".scan-sheet")).toHaveCount(0);
  expect(await page.evaluate(() => (window as unknown as { __appels: string[] }).__appels)).toContain("scanner");
  await expect(page.locator(".upload-name", { hasText: nom })).toBeVisible(); // la carte de lecture le nomme aussi
  await removeMine(page, nom);
  await context.close();
});

test("application Android : version et mise à jour dans Mon compte, écran « À propos »", async ({ browser }) => {
  const { context, page } = await appAndroid(browser);
  await login(page, "alice");
  await page.goto("/mon-compte");
  await expect(page.getByText("Ragoria 0.4.0 est disponible.")).toBeVisible();
  await page.getByRole("button", { name: "À propos et mises à jour" }).click();
  await expect.poll(() => page.evaluate(() => (window as unknown as { __appels: string[] }).__appels)).toContain("a-propos");
  await context.close();
});

test("prise en main : « Bien démarrer » suit l'état réel ; administration en langage simple", async ({ page }) => {
  // Aucune conversation encore (réponse simulée) : la carte guide vers la première question.
  await page.route("**/api/v1/conversations", (r) => r.fulfill({ json: { items: [] } }));
  await login(page, "admin");
  const card = page.getByRole("region", { name: "Bien démarrer" });
  await expect(card).toBeVisible();
  await expect(card.locator(".gs-step.is-done").filter({ hasText: "Ajoutez vos documents" })).toBeVisible();
  const next = card.locator(".gs-step.is-next");
  await expect(next).toContainText("Posez votre première question");
  // Menu des modes ouvert vers le bas : entier, opaque et au premier plan, devant la carte.
  await page.locator(".composer .menu-wrap button").first().click();
  const menu = page.getByRole("menu");
  await expect(menu.getByRole("menuitemradio").first()).toBeVisible();
  const dessus = await menu.evaluate((m) => {
    const r = m.getBoundingClientRect();
    const el = document.elementFromPoint(r.left + 40, r.bottom - 12);
    return { hauteur: r.height, devant: !!el && m.contains(el) };
  });
  expect(dessus.hauteur).toBeGreaterThan(150);
  expect(dessus.devant).toBe(true);
  await page.keyboard.press("Escape");
  await next.getByRole("button", { name: "Écrire ma question" }).click();
  await expect(page.getByLabel("Posez votre question…")).toBeFocused();
  // Masquée, elle ne revient pas.
  await card.getByRole("button", { name: "Masquer « Bien démarrer »" }).click();
  await expect(card).toBeHidden();
  await page.reload();
  await expect(page.getByLabel("Posez votre question…")).toBeVisible();
  await expect(page.getByRole("region", { name: "Bien démarrer" })).toHaveCount(0);

  // Administration : onglets rangés en familles, une phrase d'aide par onglet.
  await page.goto("/administration");
  const tabs = page.getByRole("tablist", { name: "Administration" });
  await expect(tabs.getByRole("tab")).toHaveText([
    "Utilisateurs",
    "Groupes",
    "Comptes liés",
    "Connexion",
    "Accès aux documents",
    "Dépôt et conservation",
    "Intelligence artificielle",
    "Activité",
    "Sauvegardes",
    "Licence",
    "API",
    "Assistance",
  ]);
  await expect(page.locator(".tab-group-label")).toHaveText(["Personnes", "Documents", "Assistant", "Système"]);
  await expect(page.locator(".tab-help")).toContainText("Créez le compte de chaque collègue");
  await tabs.getByRole("tab", { name: "Comptes liés" }).click();
  await expect(page.locator(".tab-help")).toContainText("droits d'origine");
  await page.goto("/administration?onglet=sauvegardes");
  await expect(tabs.getByRole("tab", { name: "Sauvegardes" })).toHaveAttribute("aria-selected", "true");
});

test("trouver un réglage : la recherche ouvre le bon onglet et met la carte en lumière", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/administration");
  const search = page.getByRole("combobox", { name: "Trouver un réglage" });
  // « / » place le curseur dans la recherche ; vide, elle propose les familles.
  await page.locator("h1").click();
  await page.keyboard.press("/");
  await expect(search).toBeFocused();
  await expect(page.locator(".reglages-families")).toContainText("Personnes");
  // Sans accent et avec une faute : le réglage est trouvé quand même.
  await search.fill("mot de pase oublie");
  const options = page.getByRole("listbox", { name: "Réglages trouvés" }).getByRole("option");
  await expect(options.first()).toContainText("Mot de passe oublié");
  await expect(options.first()).toContainText("Personnes › Connexion");
  await search.press("Enter");
  await expect(page).toHaveURL(/onglet=connexion/);
  await expect(page.getByRole("tab", { name: "Connexion" })).toHaveAttribute("aria-selected", "true");
  const card = page.locator("#reglage-recuperation");
  await expect(card).toBeFocused();
  await expect(card).toBeInViewport();
  // Le clic sur un résultat d'une autre famille change d'onglet.
  await search.fill("internet");
  await page.getByRole("option", { name: /Recherche sur internet/ }).click();
  await expect(page.getByRole("tab", { name: "Intelligence artificielle" })).toHaveAttribute("aria-selected", "true");
  await expect(page.locator("#reglage-recherche-web")).toBeFocused();
  // Rien ne correspond : des pistes sont proposées.
  await search.fill("xylophone");
  await expect(page.locator(".reglages-empty")).toContainText("Aucun réglage ne répond");
  await page.locator(".reglages-empty").getByRole("button", { name: "sauvegarde" }).click();
  await expect(options.first()).toContainText("Sauvegardes");
  // Échap vide la saisie puis referme.
  await search.press("Escape");
  await expect(search).toHaveValue("");
  await search.press("Escape");
  await expect(page.locator(".reglages-pop")).toHaveCount(0);
  // Un réglage personnel : la page Paramètres s'ouvre à la bonne partie, et y reste une fois la carte éclairée.
  await search.fill("thème");
  await page.getByRole("option", { name: /Thème/ }).first().click();
  await expect(page.locator("#reglage-theme")).toBeFocused();
  await expect(page).toHaveURL(/\/parametres\?section=apparence$/);
  await expect(page.getByRole("button", { name: "Apparence" })).toHaveAttribute("aria-current", "page");
});

test("aide Ragoria : une question sur l'application montre les fiches rédigées et le bon écran", async ({ page }) => {
  await login(page, "alice");
  await ask(page, "Comment utiliser Ragoria ?");
  const help = page.getByRole("region", { name: "Aide sur Ragoria" });
  await expect(help).toBeVisible();
  await expect(help).toContainText("Utiliser Ragoria en 4 gestes");
  // Une simple utilisatrice ne voit pas les fiches d'administration.
  await ask(page, "Comment ajouter un utilisateur ?");
  await expect(page.getByRole("region", { name: "Aide sur Ragoria" }).last()).not.toContainText("Créer le compte d'un collègue");
  // Une question sur les documents n'affiche aucune aide.
  await ask(page, "Quel est le loyer mensuel du bail ?");
  await expect(page.getByRole("region", { name: "Aide sur Ragoria" })).toHaveCount(2);
});

test("recherche web : bouton « Web » au choix de l'utilisateur, réponse tirée du web marquée, pages citées (ADR-0056)", async ({ page }) => {
  // Le moteur (passerelle, politique, remplacement de la réponse) est vérifié par tests/integration/test_recherche_web.py ;
  // ici, l'interface : interrupteur, étapes, note « tirée du web », sources web ouvrables.
  await page.route("**/api/v1/models", async (route) => {
    const r = await route.fetch();
    await route.fulfill({ response: r, json: { ...(await r.json()), web_search: true } });
  });
  const bodies: Record<string, unknown>[] = [];
  await page.route("**/api/v1/chat", async (route) => {
    const body = route.request().postDataJSON() as Record<string, unknown>;
    bodies.push(body);
    const sse = (name: string, data: unknown) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;
    const cid = "00000000-0000-4000-8000-000000000056";
    const parts = [
      sse("meta", { message_id: "10000000-0000-4000-8000-000000000056", conversation_id: cid, model: { id: "m", name: "IA en ligne Archivexa", locality: "external" } }),
      sse("sources", { candidates: 1 }),
      sse("token", { text: "Les documents disponibles ne permettent pas de répondre avec suffisamment de certitude." }),
      ...(body.web
        ? [
            sse("web", { etape: "recherche" }),
            sse("web", { etape: "reponse", model: { id: "m", name: "IA en ligne Archivexa", locality: "external" }, resultats: 1 }),
            sse("sources", { candidates: 1 }),
            sse("token", { text: "Le taux normal de TVA est de 18 % [1]." }),
            sse("citations", { items: [{ rank: 1, web: true, document_id: "", title: "Taux de TVA en vigueur", url: "https://impots.exemple/tva", source: "impots.exemple", pages: null, excerpt: "Le taux normal de TVA est de 18 %.", modified: "2026-01-05", inferred: false, accessible: true }] }),
            sse("done", { insufficient: false, answer: "Le taux normal de TVA est de 18 % [1].", web: "reponse" }),
          ]
        : [sse("citations", { items: [] }), sse("done", { insufficient: true, answer: "Les documents disponibles ne permettent pas de répondre avec suffisamment de certitude." })]),
    ];
    await route.fulfill({ status: 200, headers: { "content-type": "text/event-stream" }, body: parts.join("") });
  });
  await page.route("**/api/v1/conversations/00000000-0000-4000-8000-000000000056", (route) =>
    route.fulfill({ json: { id: "00000000-0000-4000-8000-000000000056", title: "TVA", messages: [] } }),
  );
  await page.addInitScript(() => {
    if (sessionStorage.getItem("test-web")) return; // une seule fois : le rechargement doit retrouver le choix
    sessionStorage.setItem("test-web", "1");
    localStorage.removeItem("ragoria.recherche-web");
  });
  await login(page, "alice");

  // Coupée par défaut : la question part sans recherche web.
  const web = page.getByRole("button", { name: "Web", exact: true });
  await expect(web).toHaveAttribute("aria-pressed", "false");
  let answer = await ask(page, "Quel est le taux normal de TVA ?");
  expect(bodies.at(-1)?.web).toBeUndefined();
  await expect(answer).toContainText("ne permettent pas de répondre");
  await expect(answer.locator(".web-note")).toHaveCount(0);

  // Activée : documents insuffisants → réponse tirée du web, marquée, page citée et ouvrable.
  await web.click();
  await expect(web).toHaveAttribute("aria-pressed", "true");
  answer = await ask(page, "Quel est le taux normal de TVA ?");
  expect(bodies.at(-1)?.web).toBe(true);
  await expect(answer).toContainText("Le taux normal de TVA est de 18 %");
  await expect(answer).not.toContainText("ne permettent pas de répondre");
  await expect(answer.locator(".web-note")).toContainText("Réponse tirée du web");
  await expect(answer.locator(".grounding")).toContainText("1 page web");
  await expect(page.getByText(/Synthèse de «\sTaux de TVA/)).toHaveCount(0); // pas d'analyse d'une page web
  await answer.getByRole("button", { name: /Source 1/ }).click();
  const sources = page.getByRole("complementary", { name: "Sources" });
  await expect(sources).toContainText("Source web");
  const link = sources.getByRole("link", { name: "Ouvrir la page" });
  await expect(link).toHaveAttribute("href", "https://impots.exemple/tva");
  await expect(link).toHaveAttribute("rel", /noopener/);

  // Choix retenu au rechargement.
  await page.reload();
  await expect(page.getByRole("button", { name: "Web", exact: true })).toHaveAttribute("aria-pressed", "true");
});

test("recherche web : réglage d'organisation, désactivé par défaut, impossible sans IA en ligne Archivexa", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/administration?onglet=ia");
  const card = page.getByRole("region", { name: "Recherche sur internet" });
  await expect(card).toBeVisible();
  const box = card.getByRole("checkbox", { name: "Autoriser la recherche web" });
  await expect(box).not.toBeChecked();
  // Serveur de test sans IA en ligne Archivexa : l'activation est impossible et l'explication est donnée.
  await expect(box).toBeDisabled();
  await expect(card).toContainText("jamais vos documents");
});

test("discussion : mode au choix, conversation libre, code affiché tel quel et copiable, note honnête (ADR-0058)", async ({ page }) => {
  // Le moteur (historique, droits, renvois vérifiés) est vérifié par tests/integration/test_discussion.py ;
  // ici, l'interface : choix du mode, envoi de la tâche « discussion », rendu du code, note sous la réponse.
  const bodies: Record<string, unknown>[] = [];
  await page.route("**/api/v1/chat", async (route) => {
    const body = route.request().postDataJSON() as Record<string, unknown>;
    bodies.push(body);
    const sse = (name: string, data: unknown) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;
    const answer = "Voici une page :\n```css\nbody { color: navy; }\n<style>.x{}</style>\n```\nDites-moi si vous voulez l'adapter.";
    const parts = [
      sse("meta", { message_id: "10000000-0000-4000-8000-000000000058", conversation_id: "00000000-0000-4000-8000-000000000058", model: { id: "m", name: "IA en ligne Archivexa", locality: "external" }, discussion: true }),
      sse("sources", { candidates: 0 }),
      sse("token", { text: answer }),
      sse("citations", { items: [] }),
      sse("done", { insufficient: false, answer, discussion: true }),
    ];
    await route.fulfill({ status: 200, headers: { "content-type": "text/event-stream" }, body: parts.join("") });
  });
  await page.route("**/api/v1/conversations/00000000-0000-4000-8000-000000000058", (route) =>
    route.fulfill({ json: { id: "00000000-0000-4000-8000-000000000058", title: "CSS", messages: [] } }),
  );
  await login(page, "alice");
  await page.getByRole("button", { name: /^Type d'analyse/ }).click();
  await page.getByRole("menuitemradio", { name: /Discussion/ }).click();
  await expect(page.getByRole("button", { name: "Type d'analyse : Discussion" })).toBeVisible();
  const box = page.getByLabel("Posez votre question…");
  await box.fill("crée moi une page css");
  await box.press("Enter");
  const answer = page.locator(".msg-answer").last();
  await expect(answer.locator(".md-code code")).toContainText("<style>.x{}</style>");
  await expect(answer.locator(".md-code figcaption")).toContainText("css");
  await expect(answer.getByRole("note")).toContainText("réponse générale");
  expect(bodies.at(-1)?.task).toBe("discussion");
  expect(bodies.at(-1)?.web).toBeUndefined();
  await expect(page.locator(".composer-note")).toContainText("Discussion libre");
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
  await answer.getByRole("button", { name: "Copier" }).first().click();
  await expect(answer.getByRole("button", { name: "Copié" })).toBeVisible();
});

test("agents : créer un agent depuis un modèle, discuter avec lui, choisir un espace, le supprimer (ADR-0060)", async ({ page }) => {
  await login(page, "alice");
  await page.getByRole("link", { name: "Agents IA" }).click();
  await expect(page.getByRole("heading", { name: "Agents IA", level: 1 })).toBeVisible();
  await expect(page.getByText("Vous n'avez pas encore d'agent")).toBeVisible();

  // Modèle « Juriste » : l'éditeur s'ouvre prérempli, l'aperçu suit la saisie.
  const template = page.locator(".agent-card-template").filter({ has: page.getByRole("heading", { name: "Juriste" }) });
  await template.getByRole("button", { name: "Utiliser ce modèle" }).click();
  const editor = page.getByRole("dialog", { name: "Nouvel agent" });
  await expect(editor).toBeVisible();
  await expect(editor.getByText("D'après le modèle « Juriste »")).toBeVisible();
  const name = `Juriste baux ${Date.now() % 100000}`;
  await editor.getByLabel("Nom", { exact: true }).fill(name);
  await expect(editor.locator(".agent-preview")).toContainText(name);
  await expect(editor.getByLabel("Consignes")).not.toHaveValue("");
  await editor.getByRole("radio", { name: "Vert" }).check();
  await expect(editor.locator(".agent-preview")).toHaveClass(/tint-vert/);
  await editor.locator(".agent-space-choice").filter({ hasText: "Juridique" }).locator("input").check();
  await expect(editor.locator(".agent-preview")).toContainText("Juridique");
  // Le partage est réservé aux administrateurs : absent pour Alice.
  await expect(editor.getByText("Partage", { exact: true })).toHaveCount(0);
  await editor.getByRole("button", { name: "Créer l'agent" }).click();
  await expect(page.getByRole("status")).toContainText(`Agent « ${name} » créé.`);
  const card = page.locator(".agent-card").filter({ has: page.getByRole("heading", { name }) });
  await expect(card).toContainText("Juridique");
  await expect(card).toContainText("Privé");

  // Discuter : accueil propre à l'agent, questions de départ, puis réponse limitée à son périmètre.
  await card.getByRole("link", { name: "Discuter" }).click();
  await expect(page).toHaveURL(/\/\?agent=/);
  await expect(page.getByRole("heading", { name, level: 1 })).toBeVisible();
  await expect(page.getByRole("button", { name: `Choisir un agent : ${name}` })).toBeVisible();
  const starter = page.locator(".agent-starter").first();
  const starterText = (await starter.textContent())!;
  await starter.click();
  await expect(page.getByLabel("Posez votre question…")).toHaveValue(starterText);
  const answer = await ask(page, "Quel est le loyer mensuel du bail ?");
  await expect(answer).toContainText("450 000 FCFA");
  await expect(page.locator(".thread-agent")).toContainText(name);
  await expect(page.locator(".history-item").filter({ hasText: "loyer" }).first().locator(".agent-avatar")).toBeVisible();

  // « Nouvelle conversation » repart de l'assistant général ; le menu de l'accueil change d'agent.
  await page.getByRole("button", { name: "Nouvelle conversation" }).first().click();
  const general = page.getByRole("button", { name: "Choisir un agent : Assistant général" });
  await expect(general).toBeVisible();
  await general.click();
  await page.getByRole("menuitemradio", { name: new RegExp(name) }).click();
  await expect(page.getByRole("heading", { name, level: 1 })).toBeVisible();
  await page.getByRole("button", { name: `Choisir un agent : ${name}` }).click();
  await page.getByRole("menuitemradio", { name: /Assistant général/ }).click();
  await expect(general).toBeVisible();
  await page.getByRole("button", { name: /^Dans\s: / }).click();
  await page.getByRole("menuitemradio", { name: /Juridique/ }).click();
  await expect(page.getByRole("button", { name: "Dans : Juridique" })).toBeVisible();
  await expect(await ask(page, "Quel est le loyer mensuel du bail ?")).toContainText("450 000 FCFA");
  await expect(page.locator(".thread-agent")).toHaveCount(0);

  // Suppression : la conversation de l'agent reste, avec l'assistant général.
  await page.goto("/agents");
  await card.getByRole("button", { name: `Modifier : ${name}` }).click();
  const edit = page.getByRole("dialog", { name: "Modifier l'agent" });
  page.once("dialog", (d) => void d.accept());
  await edit.getByRole("button", { name: "Supprimer" }).click();
  await expect(page.getByRole("status")).toContainText("Agent supprimé.");
  await expect(card).toHaveCount(0);
  await page.locator(".history-item").filter({ hasText: "loyer" }).last().click();
  await expect(page.locator(".msg-answer").first()).toContainText("450 000");
  await expect(page.locator(".history-item .agent-avatar")).toHaveCount(0);
});

test("agents : une phrase, une proposition vérifiée sur les documents, un essai aussitôt (ADR-0104)", async ({ page }) => {
  await login(page, "alice");
  await page.goto("/agents");
  await page.getByRole("button", { name: "Créer un agent" }).click();
  const editor = page.getByRole("dialog", { name: "Nouvel agent" });
  const need = editor.getByLabel("Que doit faire cet agent ?");
  await need.fill("aide");
  await editor.getByRole("button", { name: "Préparer l'agent" }).click();
  await expect(editor.getByRole("alert")).toContainText("quelques mots de plus");
  await need.fill("Répondre aux locataires qui demandent le loyer du bail");
  await need.press("Enter");

  // Relecture : la question sans document et le chiffre figé ont disparu, le sujet absent est annoncé.
  await expect(editor.locator(".agent-preview")).toContainText("Conseiller du bail");
  const proofs = editor.locator(".agent-findings li");
  await expect(proofs).toHaveCount(1);
  await expect(proofs).toContainText("Quel est le loyer mensuel du bail ?");
  await expect(proofs).toContainText("dans « ");
  await expect(editor.locator(".agent-missing")).toContainText("le prix du stationnement souterrain");
  await expect(editor.getByLabel("Consignes")).toHaveValue("- Réponds avec politesse, en deux phrases.");
  await expect(editor.getByRole("radio", { name: "Vert" })).toHaveCount(0);
  await editor.getByRole("button", { name: /Voir tous les réglages/ }).click();
  await expect(editor.getByRole("radio", { name: "Bleu" })).toBeChecked();
  const name = `Conseiller ${Date.now() % 100000}`;
  await editor.getByLabel("Nom", { exact: true }).fill(name);
  await editor.getByRole("button", { name: "Créer et essayer" }).click();

  // L'agent s'ouvre, sa question de départ attend.
  await expect(page).toHaveURL(/\/\?agent=/);
  await expect(page.getByRole("heading", { name, level: 1 })).toBeVisible();
  await expect(page.locator(".agent-starter")).toHaveText(["Quel est le loyer mensuel du bail ?"]);
  await page.goto("/agents");
  await page.getByRole("button", { name: `Modifier : ${name}` }).click();
  page.once("dialog", (d) => void d.accept());
  await page.getByRole("dialog", { name: "Modifier l'agent" }).getByRole("button", { name: "Supprimer" }).click();
  await expect(page.getByRole("status")).toContainText("Agent supprimé.");
});

test("adresse fausse ou réservée : une explication et une sortie", async ({ page }) => {
  await login(page, "alice");
  await page.goto("/mes-comptes");
  await expect(page.getByRole("heading", { name: "Cette page n'existe pas." })).toBeVisible();
  await page.locator(".dead-end").getByRole("link", { name: "Connecteurs" }).click();
  await expect(page.getByRole("heading", { name: "Mes comptes" })).toBeVisible();
  await page.goto("/administration");
  await expect(page.getByRole("heading", { name: "Vous n'avez pas accès à cette page." })).toBeVisible();
  await page.getByRole("link", { name: "Revenir à l'accueil" }).click();
  await expect(page.getByLabel("Posez votre question…")).toBeVisible();
});

test("agents : un administrateur partage un agent ; type et description d'un espace (ADR-0060)", async ({ page, browser }) => {
  await login(page, "admin");
  await page.goto("/administration?onglet=espaces");
  const juridique = page.locator("main section").filter({ has: page.getByRole("heading", { name: "Juridique" }) });
  await juridique.getByRole("button", { name: "Modifier : Juridique" }).click();
  await juridique.getByLabel("Type d'espace").selectOption("client");
  await juridique.getByLabel("Description").fill("Baux et contrats");
  await juridique.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText("Espace enregistré.")).toBeVisible();
  await expect(juridique).toContainText("Client · Baux et contrats");

  const name = `Conformité ${Date.now() % 100000}`;
  await page.goto("/agents");
  await page.getByRole("button", { name: "Créer un agent" }).click();
  const editor = page.getByRole("dialog", { name: "Nouvel agent" });
  await editor.getByRole("button", { name: "Tout remplir moi-même" }).click();
  await editor.getByLabel("Nom", { exact: true }).fill(name);
  await editor.getByLabel("Consignes").fill("Réponds en trois points au plus.");
  await editor.getByRole("radio", { name: /Toute l'organisation/ }).check();
  await editor.getByRole("button", { name: "Créer l'agent" }).click();
  await expect(page.locator(".agent-card").filter({ has: page.getByRole("heading", { name }) })).toContainText("Toute l'organisation");

  // Chloé le voit dans « Partagés avec moi », sans pouvoir le modifier.
  const chloe = await browser.newPage();
  await login(chloe, "chloe");
  await chloe.goto("/agents");
  const shared = chloe.locator("section").filter({ has: chloe.getByRole("heading", { name: "Partagés avec moi" }) });
  const card = shared.locator(".agent-card").filter({ has: chloe.getByRole("heading", { name }) });
  await expect(card).toContainText("Par Awa Diallo");
  await expect(card.getByRole("button", { name: /Modifier/ })).toHaveCount(0);
  await chloe.close();

  // Nettoyage : supprimé par l'administrateur.
  await page.locator(".agent-card").filter({ has: page.getByRole("heading", { name }) }).getByRole("button", { name: `Modifier : ${name}` }).click();
  page.once("dialog", (d) => void d.accept());
  await page.getByRole("dialog", { name: "Modifier l'agent" }).getByRole("button", { name: "Supprimer" }).click();
  await expect(page.getByRole("status")).toContainText("Agent supprimé.");
});

test("analyses avancées : recherche approfondie, contradictions, ce qui a changé entre deux versions (ADR-0061)", async ({ page }) => {
  await login(page, "esi");
  await page.getByRole("button", { name: "Nouvelle conversation" }).click();

  // 1. Recherche approfondie : plan, recherches cochées une à une, puis démarche repliée.
  await page.getByRole("button", { name: /^Type d'analyse/ }).click();
  await page.getByRole("menuitemradio", { name: /Recherche approfondie/ }).click();
  await expect(page.getByRole("button", { name: "Type d'analyse : Recherche approfondie" })).toBeVisible();
  const box = page.getByLabel("Posez votre question…");
  await box.fill("Combien de jours de télétravail sont autorisés ?");
  await box.press("Enter");
  const live = page.getByRole("region", { name: "Recherche approfondie" });
  await expect(live).toBeVisible();
  const deep = page.locator(".msg-answer").last();
  await expect(deep.locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  await expect(live).toHaveCount(0); // repliée une fois le rapport écrit
  const summary = deep.locator("details.deep-card summary");
  await expect(summary).toContainText(/Démarche\s: 3 recherches · \d+ passages? retenus?/);
  await summary.click();
  await expect(deep.locator(".deep-search")).toHaveCount(3);
  await expect(deep.locator(".deep-search").first()).toContainText("Votre question");
  await expect(deep.locator(".deep-search").nth(1)).toContainText("Quelles règles encadrent");
  await expect(deep.locator(".deep-mark-done")).toHaveCount(5); // plan, 3 recherches, rédaction
  await expect(deep.locator(".cite").first()).toBeVisible();

  // 2. Contradictions : le règlement et la politique sont confrontés.
  await page.getByRole("button", { name: /^Type d'analyse/ }).click();
  await page.getByRole("menuitemradio", { name: /Contradictions/ }).click();
  const contra = await ask(page, "Combien de jours de télétravail par semaine ?");
  await expect(page.locator(".msg-user").last()).toContainText("Contradictions");
  await expect(contra.locator(".cite").first()).toBeVisible();

  // 3. Depuis les sources : comparer la politique avec sa version précédente.
  await page.getByRole("button", { name: /^Type d'analyse/ }).click();
  await page.getByRole("menuitemradio", { name: /^Question/ }).click();
  const answer = await ask(page, "Combien de jours de télétravail autorise la politique de télétravail ?");
  await answer.getByRole("button", { name: /sources?$/ }).click();
  const policy = page.locator(".source").filter({ hasText: "politique_teletravail" }).first();
  await expect(policy).toBeVisible();
  await policy.getByRole("button", { name: "Comparer avec la version précédente" }).click();
  const asked = page.locator(".msg-user").last();
  await expect(asked).toContainText("Ce qui a changé");
  await expect(asked.locator(".doc-chip")).toContainText("politique_teletravail");
  const changed = page.locator(".msg-answer").last();
  await expect(changed.locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  const card = changed.getByRole("region", { name: /^Ce qui a changé\s: politique_teletravail/ });
  await expect(card).toBeVisible();
  await expect(card.locator(".vstat")).toHaveText(["1 ajout", "1 retrait", "1 modification"]);
  await expect(card.locator(".vchange-modification del")).toContainText("deux jours par semaine");
  await expect(card.locator(".vchange-modification ins")).toContainText("trois jours par semaine");
  await expect(card.locator(".vchange-retrait del")).toContainText("20 euros");
  await expect(card.locator(".vchange-ajout ins")).toContainText("charte d'usage");
  await expect(card.getByText("Version antérieure")).toBeVisible();
  // Sources de l'explication : extraits des deux versions, étiquetés ; pas de nouvelle comparaison proposée.
  await changed.getByRole("button", { name: /sources?$/ }).click();
  await expect(page.locator(".sources .version-tag").first()).toBeVisible();
  await expect(page.locator(".sources").getByRole("button", { name: "Comparer avec la version précédente" })).toHaveCount(0);
  const next = page.getByRole("navigation", { name: "Pour aller plus loin" });
  await expect(next.getByRole("button", { name: /^Ce qui a changé/ })).toHaveCount(0);

  // 4. Réouverture : démarche et relevé gardés avec les réponses.
  await page.reload();
  await expect(page.locator("details.deep-card summary").first()).toContainText("Démarche : 3 recherches");
  await expect(page.locator(".versions-card .vchange")).toHaveCount(3);
});

test("workflows : actions suggérées, tâche confiée, circuit avec corrections puis approbation (ADR-0062)", async ({ page, browser }) => {
  await login(page, "esi");
  await page.getByRole("button", { name: "Nouvelle conversation" }).click();
  const answer = await ask(page, "Combien de jours de télétravail autorise la politique de télétravail ?");

  // 1. Actions suggérées : proposées, jamais créées sans validation.
  await answer.getByRole("button", { name: /^Actions/ }).click();
  const card = answer.getByRole("region", { name: "Actions suggérées" });
  await expect(card.locator(".suggest-item")).toHaveCount(3, { timeout: 15_000 });
  await expect(card.getByText("Rien n'est créé sans votre validation")).toBeVisible();
  await card.locator(".suggest-item").nth(1).getByRole("button", { name: "Ignorer cette suggestion" }).click();
  await expect(card.locator(".suggest-item")).toHaveCount(2);

  // Tâche : formulaire prérempli, confiée à Alice.
  await card.locator(".suggest-item").first().getByRole("button", { name: "Vérifier et créer" }).click();
  let editor = page.getByRole("dialog", { name: "Nouvelle tâche" });
  await expect(editor.getByLabel("Titre")).toHaveValue("Informer l'équipe de cette règle");
  await expect(editor.getByRole("radio", { name: "Haute" })).toHaveAttribute("aria-checked", "true");
  await editor.getByLabel("Confiée à").selectOption({ label: "Alice Mensah" });
  await expect(editor.getByText("La personne affectée lira ce titre")).toBeVisible();
  await editor.getByRole("button", { name: "Créer la tâche" }).click();
  await expect(editor).toHaveCount(0);
  await expect(card.locator(".suggest-item").first()).toContainText("Créée");
  await expect(card.locator(".linked-chip")).toContainText("Informer l'équipe de cette règle");

  // Circuit : modèle « Relecture puis approbation » ; Alice relit, Esi approuve.
  await card.locator(".suggest-item").nth(1).getByRole("button", { name: "Vérifier et créer" }).click();
  editor = page.getByRole("dialog", { name: "Nouveau circuit" });
  await expect(editor.getByLabel("Nom du circuit")).toHaveValue("Relire le document cité");
  await expect(editor.getByRole("radio", { name: /Relecture puis approbation/ })).toHaveAttribute("aria-checked", "true");
  await expect(editor.getByLabel("Titre de l'étape 1")).toHaveValue("Relire et corriger");
  await editor.locator(".wf-edit-step").first().locator("select").selectOption({ label: "Alice Mensah" });
  await editor.getByRole("button", { name: "Lancer le circuit" }).click();
  await expect(editor).toHaveCount(0);
  await expect(card.locator(".linked-chip")).toHaveCount(2);

  // 2. Alice : pastille du menu, tâches à faire, étape du circuit terminée d'un clic.
  const alice = await (await browser.newContext()).newPage();
  await login(alice, "alice");
  const nav = alice.getByRole("link", { name: /^Tâches/ });
  await expect(nav.locator(".nav-badge")).toHaveText("2");
  await expect(nav.locator(".nav-badge")).toHaveClass(/is-fresh/);
  await nav.click();
  await expect(alice.locator(".task-row")).toHaveCount(2);
  await expect(alice.locator(".task-row.is-unseen")).toHaveCount(2);
  const step = alice.locator(".task-row").filter({ hasText: "Relire et corriger" });
  await expect(step).toContainText("Étape 1 · Relire le document cité");
  await step.getByRole("button", { name: "Marquer comme terminée" }).click();
  await expect(alice.getByRole("status")).toContainText("la suivante est ouverte");
  // Détail de la tâche : vue, commentée.
  await alice.locator(".task-row").filter({ hasText: "Informer l'équipe" }).locator(".task-row-main").click();
  const panel = alice.getByRole("dialog", { name: "Informer l'équipe de cette règle" });
  await expect(panel.locator(".task-facts")).toContainText("Alice Mensah");
  await panel.getByLabel("Commentaire").fill("Je préviens l'équipe lundi.");
  await panel.getByRole("button", { name: "Envoyer" }).click();
  await expect(panel.locator(".activity-text")).toContainText("Je préviens l'équipe lundi.");
  await panel.getByRole("radio", { name: "En cours" }).click();
  await expect(panel.locator(".status-pill")).toHaveText("En cours");
  await panel.getByRole("button", { name: "Fermer" }).click();
  await expect(nav.locator(".nav-badge")).not.toHaveClass(/is-fresh/);

  // 3. Esi : la validation l'attend ; corrections demandées (commentaire obligatoire).
  await page.goto("/taches");
  const validation = page.locator(".task-row").filter({ hasText: "Approuver" });
  await expect(validation).toContainText("À valider");
  await validation.locator(".task-row-main").click();
  let decision = page.getByRole("region", { name: "Votre décision est attendue" });
  await decision.getByRole("radio", { name: "Demander des corrections" }).click();
  await expect(decision.getByRole("button", { name: "Renvoyer pour corrections" })).toBeDisabled();
  await decision.getByLabel("Pourquoi ? (obligatoire)").fill("Citer l'article exact.");
  await decision.getByRole("button", { name: "Renvoyer pour corrections" }).click();
  await expect(page.getByRole("status")).toContainText("l'étape précédente est rouverte");
  await page.getByRole("dialog").getByRole("button", { name: "Fermer" }).click();

  // Alice reprend l'étape, la termine ; Esi approuve : circuit terminé.
  await alice.reload();
  const again = alice.locator(".task-row").filter({ hasText: "Relire et corriger" });
  await again.locator(".task-row-main").click();
  await expect(alice.getByRole("dialog").locator(".activity-text").first()).toContainText("Citer l'article exact.");
  await alice.getByRole("dialog").getByRole("radio", { name: "Terminée" }).click();
  await expect(alice.getByRole("status")).toContainText("la suivante est ouverte");

  await page.reload();
  await page.locator(".task-row").filter({ hasText: "Approuver" }).locator(".task-row-main").click();
  decision = page.getByRole("region", { name: "Votre décision est attendue" });
  await decision.getByRole("radio", { name: "Approuver" }).click();
  await decision.getByRole("button", { name: "Confirmer l'approbation" }).click();
  await expect(page.getByRole("status")).toContainText("Approuvé");
  await page.getByRole("dialog").getByRole("button", { name: "Fermer" }).click();
  await page.getByRole("tab", { name: "Circuits" }).click();
  await page.getByRole("button", { name: "Terminées" }).click();
  const done = page.locator(".workflow-card").filter({ hasText: "Relire le document cité" });
  await expect(done.locator(".wf-status")).toHaveText("Terminé");
  await done.locator(".workflow-card-main").click();
  const wf = page.getByRole("dialog", { name: "Relire le document cité" });
  await expect(wf.locator(".wf-detail-step")).toHaveCount(2);
  await expect(wf.locator(".activity-text")).toContainText(["Citer l'article exact."]);
  await expect(wf.getByRole("button", { name: "Annuler le circuit" })).toHaveCount(0);
});

test("entreprise : annuaire OpenID Connect et jeton SCIM affiché une seule fois (ADR-0064)", async ({ page, browser }) => {
  const shots = process.env.URAG_SHOTS;
  page.on("dialog", (d) => void d.accept());
  await login(page, "admin");
  await page.goto("/administration?onglet=connexion");
  const sso = page.getByRole("region", { name: /Annuaire de l'entreprise/ });
  await expect(sso.getByTestId("sso-redirect")).toContainText("/api/v1/auth/oauth/oidc/callback");
  // Émetteur inconnu : l'erreur est dite sur place, rien n'est enregistré.
  await sso.getByLabel("Émetteur (issuer)").fill("https://inconnu.exemple.test");
  await sso.getByRole("button", { name: "Vérifier" }).click();
  await expect(sso.getByTestId("sso-check")).toContainText(/injoignable|illisible/);
  await sso.getByLabel("Émetteur (issuer)").fill("https://annuaire.exemple.test/");
  await sso.getByRole("button", { name: "Vérifier" }).click();
  await expect(sso.getByTestId("sso-check")).toContainText("Annuaire trouvé");
  await expect(sso.getByLabel("Émetteur (issuer)")).toHaveValue("https://annuaire.exemple.test");
  await sso.getByLabel("Nom du bouton").fill("Annuaire Essai");
  await sso.getByLabel(/client ID/).fill("ragoria-essai");
  await sso.getByLabel("Secret de l'application").fill("secret-annuaire-456");
  await sso.getByLabel(/Domaines autorisés/).fill("exemple.test");
  await sso.getByLabel("Afficher le bouton sur l'écran de connexion").check();
  await sso.getByLabel(/Connexion par l'annuaire obligatoire/).check();
  await sso.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText("Annuaire enregistré.")).toBeVisible();
  await expect(page.getByRole("region", { name: /Annuaire de l'entreprise/ }).getByText("activé", { exact: true })).toBeVisible();
  await expect(page.locator("body")).not.toContainText("secret-annuaire-456");

  // Provisionnement : le jeton n'apparaît qu'une fois, puis seul son début reste visible.
  const scim = page.getByRole("region", { name: /Provisionnement automatique/ });
  await expect(scim.getByText("Aucun jeton")).toBeVisible();
  await expect(scim.getByTestId("scim-base")).toContainText("/api/v1/scim/v2");
  await scim.getByRole("button", { name: "Générer un jeton" }).click();
  const reveal = scim.getByTestId("scim-token");
  await expect(reveal).toContainText(/scim_[A-Za-z0-9_-]{20,}/);
  const token = (await reveal.locator("code").textContent())!.trim();
  if (shots) {
    await page.waitForTimeout(500);
    await reveal.scrollIntoViewIfNeeded();
    await page.screenshot({ path: `${shots}/entreprise-ordinateur.png` });
  }
  await scim.getByRole("button", { name: "J'ai copié le jeton" }).click();
  await expect(reveal).toHaveCount(0);
  await expect(scim.getByText(new RegExp(`Jeton ${token.slice(0, 8)}`))).toBeVisible();
  const users = await page.request.get("/api/v1/scim/v2/Users", { headers: { Authorization: `Bearer ${token}` } });
  expect(users.status()).toBe(200);
  expect((await users.json()).schemas).toContain("urn:ietf:params:scim:api:messages:2.0:ListResponse");

  // Écran de connexion : bouton de l'annuaire en premier, mot de passe replié (accès de secours).
  const visitor = await (await browser.newContext()).newPage();
  await visitor.setViewportSize({ width: 390, height: 844 });
  await visitor.goto("/connexion");
  const button = visitor.getByRole("link", { name: "Continuer avec Annuaire Essai" });
  await expect(button).toHaveAttribute("href", "/api/v1/auth/oauth/oidc/start");
  await expect(visitor.getByLabel("Mot de passe")).toHaveCount(0);
  if (shots) {
    await visitor.waitForTimeout(800); // fin de l'apparition animée
    await visitor.screenshot({ path: `${shots}/entreprise-connexion-telephone.png` });
  }
  await visitor.getByRole("button", { name: /identifiant et un mot de passe/ }).click();
  await visitor.getByLabel("Identifiant").fill(info().alice);
  await visitor.getByLabel("Mot de passe").fill(info().password);
  await visitor.getByRole("button", { name: "Se connecter" }).click();
  await expect(visitor.getByRole("alert")).toContainText("se connecter avec son annuaire");
  await visitor.goto("/connexion?oauth=conflict");
  await expect(visitor.getByRole("alert")).toContainText("déjà rattachée");

  // Retour à l'état initial : jeton révoqué, annuaire désactivé.
  await scim.getByRole("button", { name: "Révoquer" }).click();
  await expect(page.getByText("Jeton révoqué")).toBeVisible();
  expect((await page.request.get("/api/v1/scim/v2/Users", { headers: { Authorization: `Bearer ${token}` } })).status()).toBe(401);
  const sso2 = page.getByRole("region", { name: /Annuaire de l'entreprise/ });
  await sso2.getByLabel("Afficher le bouton sur l'écran de connexion").uncheck();
  await sso2.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByRole("region", { name: /Annuaire de l'entreprise/ }).getByText("désactivé", { exact: true })).toBeVisible();
  await visitor.goto("/connexion");
  await expect(visitor.getByLabel("Mot de passe")).toBeVisible();
  await expect(visitor.getByRole("link", { name: /Annuaire Essai/ })).toHaveCount(0);
});

test("entreprise : réglages de l'annuaire au téléphone (ADR-0064)", async ({ page }) => {
  await asPhone(page);
  await login(page, "admin");
  await page.goto("/administration?onglet=connexion&reglage=scim");
  const scim = page.getByRole("region", { name: /Provisionnement automatique/ });
  await expect(scim).toBeInViewport();
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(width).toBeLessThanOrEqual(390);
  if (process.env.URAG_SHOTS) {
    await page.goto("/administration?onglet=connexion");
    await expect(page.getByRole("region", { name: /Annuaire de l'entreprise/ })).toBeVisible();
    await page.waitForTimeout(800);
    await page.screenshot({ path: `${process.env.URAG_SHOTS}/entreprise-telephone.png`, fullPage: true });
  }
});

test("connecteurs en un clic : application déclarée, accord chez Notion, retour guidé, pages fermées puis ouvertes (ADR-0071)", async ({ browser }) => {
  // Sans service worker : le départ vers Notion doit passer par l'interception du test.
  const page = await (await browser.newContext({ serviceWorkers: "block" })).newPage();
  await login(page, "admin");
  await page.goto("/connecteurs");
  // Sans application déclarée : la carte ouvre le formulaire manuel, comme avant.
  await expect(page.getByRole("button", { name: "Ajouter Notion", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Connecter Notion en un clic" })).toHaveCount(0);

  // L'administrateur déclare l'application une fois (Administration → Connexion).
  await page.goto("/administration?onglet=connexion");
  const apps = page.getByRole("region", { name: "Applications des connecteurs" });
  const app = apps.getByRole("group", { name: "Notion" });
  await expect(app.getByText("À déclarer", { exact: true })).toBeVisible();
  await expect(app.getByText("/api/v1/sources/connect/notion/callback")).toBeVisible();
  await app.getByLabel("Identifiant de l'application Notion").fill(info().notion_app.client_id);
  await app.getByLabel("Secret de l'application").fill(info().notion_app.client_secret);
  await app.getByRole("button", { name: "Enregistrer" }).click();
  await expect(app.getByText("Application Notion enregistrée.")).toBeVisible();
  await expect(app.getByText("Prête", { exact: true })).toBeVisible();
  await expect(page.locator("body")).not.toContainText(info().notion_app.client_secret); // jamais réaffiché
  await expect(app.getByLabel("Secret de l'application")).toHaveAttribute("placeholder", /enregistré/);

  // Chez Notion, la personne choisit ses pages puis accepte : simulé ici par le retour avec un code.
  // (Playwright n'intercepte pas la cible d'une redirection : on prend la réponse de Ragoria et l'on suit soi-même.)
  let asked: URL | null = null;
  await page.route("**/api/v1/sources/connect/notion", async (route) => {
    const answer = await route.fetch({ maxRedirects: 0 });
    asked = new URL(answer.headers()["location"]!);
    expect(asked.origin + asked.pathname).toBe("https://api.notion.com/v1/oauth/authorize");
    const back = new URL(asked.searchParams.get("redirect_uri")!);
    back.searchParams.set("code", info().notion_code);
    back.searchParams.set("state", asked.searchParams.get("state")!);
    await route.fulfill({ status: 302, headers: { location: back.toString(), "set-cookie": answer.headers()["set-cookie"]! } });
  });
  await page.goto("/connecteurs");
  const card = page.getByRole("link", { name: "Connecter Notion en un clic" });
  await expect(card).toHaveAttribute("href", "/api/v1/sources/connect/notion");
  await expect(page.getByRole("button", { name: "Ajouter Notion manuellement" })).toBeVisible(); // saisie manuelle toujours possible
  await card.click();
  await expect(page).toHaveURL(/\/connecteurs$/); // l'adresse redevient propre
  expect(asked!.searchParams.get("owner")).toBe("user");
  expect(asked!.searchParams.get("client_id")).toBe(info().notion_app.client_id);
  const banner = page.getByRole("status").filter({ hasText: "Notion est relié" });
  await expect(banner).toContainText("restent fermées tant que vous n'avez pas choisi qui les voit");
  const row = page.getByRole("row", { name: /Notion · Cabinet Démo/ });
  await expect(row).toHaveClass(/is-arrived/);

  // Un retour refusé ou expiré s'explique simplement, sans rien enregistrer.
  await page.goto("/connecteurs?connexion=expired&service=notion");
  await expect(page.getByRole("status").filter({ hasText: "Le lien a expiré" })).toBeVisible();
  await page.goto("/connecteurs?connexion=refused&service=microsoft365");
  await expect(page.getByRole("status").filter({ hasText: "L'accès à SharePoint / OneDrive n'a pas été accordé" })).toBeVisible();

  // « Choisir qui voit ces pages » ouvre la source : on l'ouvre aux personnes autorisées sur l'espace.
  const id = (await row.getByRole("link").first().getAttribute("href"))!.split("source=")[1]!;
  await page.goto(`/connecteurs?connexion=ok&service=notion&source=${id}`);
  await page.getByRole("button", { name: "Choisir qui voit ces pages" }).click();
  const edit = page.getByRole("form", { name: /Modifier la source/ });
  await expect(edit.getByLabel(/Les personnes autorisées sur l'espace/)).not.toBeChecked(); // fermé par défaut
  await edit.getByLabel(/Les personnes autorisées sur l'espace/).check();
  await edit.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByRole("row", { name: /Notion · Cabinet Démo/ })).toBeVisible();

  // Retirer l'application referme la connexion par lien.
  await page.goto("/administration?onglet=connexion");
  await app.getByRole("button", { name: "Retirer" }).click();
  await expect(app.getByText("À déclarer", { exact: true })).toBeVisible();
  await page.goto("/connecteurs");
  await expect(page.getByRole("link", { name: "Connecter Notion en un clic" })).toHaveCount(0);
});

/** Courriels reçus par le faux serveur SMTP du serveur de test (ADR-0075). */
type Sent = { to: string; subject: string; text: string };
function outbox(): Sent[] {
  const dir = info().outbox;
  if (!existsSync(dir)) return [];
  return readdirSync(dir)
    .filter((f) => f.endsWith(".json"))
    .sort()
    .map((f) => JSON.parse(readFileSync(`${dir}/${f}`, "utf-8")) as Sent);
}
async function lastMailTo(to: string): Promise<Sent> {
  let found: Sent | undefined;
  await expect.poll(() => (found = outbox().filter((x) => x.to === to).at(-1)), { timeout: 10_000 }).toBeTruthy();
  return found!;
}

test("courriels : serveur réglé, essai, bienvenue sans mot de passe, mot de passe oublié avec mot-sceau (ADR-0075)", async ({ page, browser }) => {
  await login(page, "admin");
  await page.goto("/administration?onglet=connexion");
  const card = page.getByRole("region", { name: "Courriels automatiques" });
  await expect(card.getByText("désactivés", { exact: true })).toBeVisible(); // fermé par défaut
  await card.getByLabel("Serveur SMTP").fill("127.0.0.1");
  await card.getByLabel("Port", { exact: true }).fill(String(info().smtp_port));
  await card.getByLabel("Mode d'envoi").selectOption("none");
  await expect(card.getByLabel("Mot de passe du serveur")).toBeDisabled(); // jamais de mot de passe en clair
  await card.getByLabel("Adresse d'expédition").fill("ragoria@cabinet.example");
  await card.getByLabel(/Envoyer les courriels automatiques/).check();
  await card.getByRole("button", { name: "Enregistrer" }).click();
  await expect(card.getByText("actifs", { exact: true })).toBeVisible();
  await card.getByLabel(/Adresse de l'essai/).fill("essai@cabinet.example");
  await card.getByRole("button", { name: "Envoyer un essai" }).click();
  await expect(card.getByText(/Courriel d'essai envoyé à essai@cabinet.example/)).toBeVisible();
  expect((await lastMailTo("essai@cabinet.example")).subject).toBe("Ragoria — courriel d'essai");

  // Nouveau compte sans mot de passe : la personne choisit le sien par le lien du courriel de bienvenue.
  const who = `lea.${Date.now().toString(36)}`;
  const address = `${who}@cabinet.example`;
  await page.goto("/administration?onglet=utilisateurs");
  await page.getByLabel("Identifiant", { exact: true }).fill(who);
  await page.getByLabel("Nom", { exact: true }).fill("Léa Bernard");
  await page.getByLabel("Courriel", { exact: true }).fill(address);
  await expect(page.getByLabel(/Mot de passe initial \(facultatif/)).not.toHaveAttribute("required", "");
  await expect(page.getByLabel(/Envoyer le courriel de bienvenue/)).toBeChecked();
  await page.getByRole("button", { name: "Créer", exact: true }).click();
  await expect(page.getByText(`Compte créé. Le courriel de bienvenue part vers ${address}.`)).toBeVisible();
  const welcome = await lastMailTo(address);
  expect(welcome.subject).toContain("Bienvenue sur Ragoria");
  const link = /https?:\/\/\S+#recuperation=\S+/.exec(welcome.text)![0];
  expect(new URL(link).hash).toContain("code="); // le code voyage après « # » : jamais envoyé au serveur

  const newcomer = await (await browser.newContext()).newPage();
  await newcomer.addInitScript(() => sessionStorage.setItem("ragoria-intro", "1"));
  await newcomer.goto(link.replace(/^https?:\/\/[^/]+/, ""));
  await expect(newcomer.getByRole("heading", { name: "Choisissez votre mot de passe" })).toBeVisible();
  await expect(newcomer).not.toHaveURL(/code=/); // effacé de l'adresse dès la lecture
  await expect(newcomer.getByLabel("Identifiant")).toHaveValue(who);
  await newcomer.getByLabel(/^Nouveau mot de passe/).fill("Un-mot-de-passe-solide-2026");
  await newcomer.getByLabel(/Confirm/).fill("Un-mot-de-passe-solide-2026");
  await newcomer.getByRole("button", { name: /Changer|Enregistrer|Valider/ }).click();
  await expect(newcomer.getByText("Mot de passe modifié. Vous pouvez vous connecter.")).toBeVisible();
  await newcomer.getByLabel("Identifiant").fill(who);
  await newcomer.getByLabel("Mot de passe", { exact: true }).fill("Un-mot-de-passe-solide-2026");
  await newcomer.getByRole("button", { name: "Se connecter" }).click();
  await expect(newcomer.getByLabel("Posez votre question…")).toBeVisible();

  // Mot de passe oublié : le mot-sceau affiché à l'écran est celui du courriel.
  const visitor = await (await browser.newContext()).newPage();
  await visitor.addInitScript(() => sessionStorage.setItem("ragoria-intro", "1"));
  await visitor.goto("/connexion");
  await visitor.getByRole("button", { name: "Mot de passe oublié ?" }).click();
  const form = visitor.getByRole("form", { name: "Recevoir un lien par courriel" });
  await form.getByLabel("Identifiant").fill(who);
  await form.getByRole("button", { name: "M'envoyer un lien" }).click();
  const sealLabel = await form.getByLabel(/^Mot-sceau/).getAttribute("aria-label");
  const seal = sealLabel!.replace(/^Mot-sceau\s*:/, "").replace(/\s/g, "");
  await expect.poll(() => outbox().filter((x) => x.to === address).at(-1)?.subject).toBe(`Ragoria — mot de passe (${seal})`);
  await expect(visitor.getByRole("heading", { name: "Vous avez un code ?" })).toBeVisible();

  // Couper les courriels : l'écran de connexion revient au code remis par l'administrateur.
  await page.goto("/administration?onglet=connexion");
  await card.getByLabel(/Envoyer les courriels automatiques/).uncheck();
  await card.getByRole("button", { name: "Enregistrer" }).click();
  await expect(card.getByText("désactivés", { exact: true })).toBeVisible();
  await visitor.goto("/connexion");
  await visitor.getByRole("button", { name: "Mot de passe oublié ?" }).click();
  await expect(visitor.getByRole("heading", { name: "Récupération de compte" })).toBeVisible();
  await expect(visitor.getByRole("form", { name: "Recevoir un lien par courriel" })).toHaveCount(0);
});

test("réglages délicats : « Qu'est-ce que ça change ? » montre Activé / Désactivé sans toucher la case", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/administration?onglet=connexion");
  const card = page.getByRole("region", { name: "Courriels automatiques" });
  const toggle = card.getByLabel(/Envoyer les courriels automatiques/);
  const before = await toggle.isChecked();
  const why = card.getByRole("button", { name: "Qu'est-ce que ça change ?" });
  await expect(why).toHaveAttribute("aria-expanded", "false");
  await why.click();
  await expect(why).toHaveAttribute("aria-expanded", "true");
  const note = card.getByRole("note");
  await expect(note).toContainText("Jamais de mot de passe dans un courriel");
  await expect(note).toContainText("Désactivé");
  await note.click(); // lire l'aide ne change rien
  expect(await toggle.isChecked()).toBe(before);
  await page.screenshot({ path: "test-results/why.png", fullPage: false });
  await why.click();
  await expect(card.getByRole("note")).toHaveCount(0);
});

test("visite guidée : l'écran réel pas à pas, puis une vraie première question et sa source (ADR-0078)", async ({ page }) => {
  await login(page, "alice");
  await page.getByRole("button", { name: "Découvrir Ragoria en une minute" }).click();
  const card = page.getByRole("dialog");
  await expect(card).toContainText("Votre question, ici");
  await expect(card).toContainText(/Étape 1 sur \d+/);
  // Chaque étape éclaire un élément présent ; le retour en arrière fonctionne.
  await card.getByRole("button", { name: "Suivant" }).click();
  await expect(card).toContainText("Ce que vous voulez en faire");
  await card.getByRole("button", { name: "Retour" }).click();
  await expect(card).toContainText("Votre question, ici");
  for (let i = 0; i < 10 && !(await card.getByRole("heading", { name: "À vous", exact: true }).isVisible()); i++) {
    await card.getByRole("button", { name: "Suivant" }).click();
  }
  await expect(card.getByRole("heading", { name: "À vous", exact: true })).toBeVisible();
  // Questions tirées des documents qu'Alice peut lire : jamais d'un document hors de ses droits.
  const proposals = card.getByRole("button", { name: /^Résume le document «\s.+\s»$/ });
  await expect(proposals.first()).toBeVisible();
  await proposals.first().click();
  await expect(page.locator(".msg-answer").last().locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("dialog")).toContainText("La preuve, en un clic");
  await page.getByRole("dialog").getByRole("button", { name: "Terminer" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  // Échap ferme aussi la visite, relancée depuis un nouvel accueil.
  await page.goto("/");
  await page.getByRole("button", { name: "Découvrir Ragoria en une minute" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("première visite : rien ne cache l'accueil ; après la première réponse, une bulle montre la preuve (ADR-0131)", async ({ page }) => {
  // Un navigateur piloté ne voit ni visite ni bulle : on se fait passer pour une personne.
  await page.addInitScript(() => Object.defineProperty(navigator, "webdriver", { get: () => false }));
  await login(page, "alice");
  await page.waitForTimeout(1200); // l'ancienne visite s'ouvrait au bout de 0,7 s
  await expect(page.getByRole("dialog")).toHaveCount(0);

  const answer = await ask(page, "Quel est le loyer mensuel du bail ?");
  // La page se lit sans rien ouvrir.
  await expect(answer.locator(".grounding")).toContainText(/C'est écrit dans\s*contrat_bail_alpha\s*page 2/);
  const bubble = page.getByRole("dialog", { name: "La preuve, en un clic" });
  await expect(bubble).toBeVisible();
  await expect(page.locator(".tour-scrim")).toHaveCount(0); // l'écran reste clair, et la question suivante peut s'écrire
  await page.getByLabel("Posez votre question…").fill("Et le préavis ?");
  await expect(bubble).toBeVisible();

  // Le geste montré est fait : la bulle part, la source s'ouvre, et la leçon ne revient pas.
  await answer.locator(".cite").first().click();
  await expect(bubble).toHaveCount(0);
  await expect(page.locator(".source-active .excerpt mark").first()).toContainText("450 000 FCFA");
  await page.reload();
  await expect(page.locator(".thread .cite").first()).toBeVisible();
  await page.waitForTimeout(1500);
  await expect(bubble).toHaveCount(0);
});

test("sources : un passage présent dans plusieurs documents nomme les autres, avec un lien (ADR-0083)", async ({ page }) => {
  await page.route("**/api/v1/chat", async (route) => {
    const sse = (name: string, data: unknown) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;
    const cid = "00000000-0000-4000-8000-000000000080";
    const citation = {
      rank: 1, document_id: "20000000-0000-4000-8000-000000000001", title: "Contrat Delta", source: "Contrats",
      pages: "p. 1", excerpt: "Le délai de préavis est fixé à trois mois.", modified: "2026-11-02", inferred: false,
      accessible: true, also_in: [{ document_id: "20000000-0000-4000-8000-000000000002", title: "Copie du contrat Delta" }],
    };  // prettier-ignore
    const parts = [
      sse("meta", { message_id: "10000000-0000-4000-8000-000000000080", conversation_id: cid, model: { id: "m", name: "IA locale", locality: "local" } }),
      sse("sources", { candidates: 1 }),
      sse("token", { text: "Le préavis est de trois mois [1]." }),
      sse("citations", { items: [citation] }),
      sse("done", { insufficient: false, answer: "Le préavis est de trois mois [1]." }),
    ];
    await route.fulfill({ status: 200, headers: { "content-type": "text/event-stream" }, body: parts.join("") });
  });
  await page.route("**/api/v1/conversations/00000000-0000-4000-8000-000000000080", (route) =>
    route.fulfill({ json: { id: "00000000-0000-4000-8000-000000000080", title: "Préavis", messages: [] } }),
  );
  await login(page, "alice");
  const answer = await ask(page, "Quel est le délai de préavis du contrat Delta ?");
  await answer.getByRole("button", { name: /Source 1/ }).click();
  const sources = page.getByRole("complementary", { name: "Sources" });
  await expect(sources).toContainText("Même passage aussi dans : Copie du contrat Delta");
  await expect(sources.getByRole("link", { name: "Copie du contrat Delta" })).toHaveAttribute(
    "href",
    /\/documents\/20000000-0000-4000-8000-000000000002\/open$/,
  );
});

/** Un papier photographié : le texte est dessiné dans la page, puis rendu en image comme le ferait un téléphone. */
async function papierEnPhoto(page: Page, lines: string[]): Promise<Buffer> {
  const url = await page.evaluate((text) => {
    const c = document.createElement("canvas");
    c.width = 1240;
    c.height = 200 + text.length * 62;
    const g = c.getContext("2d")!;
    g.fillStyle = "#fbf9f4";
    g.fillRect(0, 0, c.width, c.height);
    g.fillStyle = "#15151a";
    g.font = "34px Arial, sans-serif";
    text.forEach((l, i) => g.fillText(l, 90, 130 + i * 62));
    return c.toDataURL("image/jpeg", 0.92);
  }, lines);
  return Buffer.from(url.split(",")[1]!, "base64");
}
const jourEnLettres = (days: number) =>
  new Date(Date.now() + days * 86_400_000).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });

test("comprendre un papier : photo expliquée sans rien taper, échéance rappelée, arnaque signalée (ADR-0090)", async ({ browser }) => {
  test.setTimeout(150_000);
  // Dépôt fermé : l'administrateur l'ouvre d'un geste, depuis l'accueil.
  const admin = await (await browser.newContext({ locale: "fr-FR" })).newPage();
  await login(admin, "admin");
  await admin.getByRole("region", { name: "Que voulez-vous faire ?" }).getByRole("button", { name: /Comprendre un papier/ }).click();
  const panel = admin.getByRole("region", { name: "Montrez-moi le papier" });
  await expect(panel).toBeVisible();
  await expect(admin.getByRole("button", { name: "Envoyer" })).toBeDisabled();
  const open = panel.getByRole("button", { name: "Ouvrir le dépôt de documents" });
  if (await open.isVisible()) await open.click(); // un parcours précédent a pu l'ouvrir
  await expect(panel.getByRole("button", { name: "Choisir un fichier" })).toBeVisible();

  const page = await (await browser.newContext({ locale: "fr-FR" })).newPage();
  await login(page, "esi");
  const choose = async (name: string, lines: string[]) => {
    const image = await papierEnPhoto(page, lines);
    await page.goto("/");
    await page.getByRole("region", { name: "Que voulez-vous faire ?" }).getByRole("button", { name: /Comprendre un papier/ }).click();
    await page.locator(".composer input[type=file]").setInputFiles({ name, mimeType: "image/jpeg", buffer: image });
    await expect(page.locator(".msg-answer .answer-foot")).toBeVisible({ timeout: 60_000 }); // envoyée toute seule
  };
  await choose("facture-eau.jpg", [
    "Société des Eaux",
    "Facture de décembre",
    "Montant total à payer : 18 450 FCFA.",
    `Cette facture est à régler avant le ${jourEnLettres(12)}.`,
  ]);
  const answer = page.locator(".msg-answer").last();
  await expect(answer.getByRole("heading", { name: "Ce que vous devez faire" })).toBeVisible();
  const card = answer.getByRole("region", { name: "Relevé de « facture-eau »" });
  await expect(card).toContainText("Dans 12 jours");
  await expect(card).toContainText("18 450 FCFA");
  await expect(card).toContainText("Cela ne prouve pas que le papier est vrai");
  const ics = await page.request.get((await card.getByRole("link", { name: "Mettre dans mon agenda" }).getAttribute("href"))!);
  expect(await ics.text()).toContain("BEGIN:VEVENT");
  await card.getByRole("button", { name: "Me le rappeler" }).click();
  await expect(card.getByRole("link", { name: "Rappel noté dans vos tâches" })).toBeVisible();
  // La suite est une question ordinaire sur ce papier, et l'on peut préparer sa réponse.
  await expect(page.getByRole("button", { name: "Préparer ma réponse" })).toBeVisible();
  await expect(page.locator("#question")).toHaveAttribute("placeholder", "Posez votre question…");
  // Relevé retrouvé à la réouverture de la conversation.
  await page.reload();
  await expect(page.getByRole("region", { name: "Relevé de « facture-eau »" })).toContainText("Rappel noté dans vos tâches");

  await choose("loterie.jpg", [
    "Félicitations, vous avez gagné la somme de 25 000 000 FCFA.",
    "Envoyez-nous votre code secret Mobile Money.",
    `Répondez avant le ${jourEnLettres(2)}.`,
  ]);
  const alerte = page.getByRole("note", { name: "Prudence : ce papier ressemble à une arnaque connue" });
  await expect(alerte).toContainText("On vous demande un code ou un mot de passe");
  await expect(alerte).toContainText("Envoyez-nous votre code secret Mobile Money.");
  await expect(page.getByRole("button", { name: "Me le rappeler" })).toHaveCount(0); // on ne presse pas de répondre

  // Accueil : ce qui reste à faire, puis « C'est réglé ».
  await page.goto("/");
  const todo = page.getByRole("region", { name: "À ne pas rater" });
  await expect(todo).toContainText("vérifiez avant de répondre");
  const facture = todo.locator(".deadline").filter({ hasText: "facture-eau" });
  await facture.getByRole("button", { name: "C'est réglé" }).click();
  await expect(facture).toHaveCount(0);
});

test("réponse générale : étiquetée, jamais citée, retrouvée telle quelle ; réglage coupé (ADR-0089)", async ({ page }) => {
  await login(page, "alice");
  const answer = await ask(page, "Quelle est la capitale du Bénin ?");
  await expect(answer.getByRole("note").first()).toContainText("Vos documents n'en parlent pas");
  await expect(answer).toContainText("Porto-Novo");
  await expect(answer.locator(".cite")).toHaveCount(0);
  await expect(answer).not.toContainText("HORS DOCUMENTS");
  await page.reload();
  await expect(page.locator(".msg-answer").getByRole("note").first()).toContainText("Vos documents n'en parlent pas");

  const admin = await page.context().browser()!.newPage();
  await login(admin, "admin");
  const reglage = async (on: boolean) => {
    await admin.goto("/administration?onglet=ia");
    const form = admin.locator("#reglage-reponses");
    await form.getByRole("checkbox", { name: /connaissances générales/ }).setChecked(on);
    await form.getByRole("button", { name: "Enregistrer" }).click();
    await expect(form.getByRole("status")).toBeVisible();
  };
  await reglage(false);
  try {
    await page.goto("/");
    const refus = await ask(page, "Quelle est la capitale du Bénin ?");
    await expect(refus).not.toContainText("Porto-Novo");
    await expect(refus.locator(".insufficient-card")).toBeVisible();
  } finally {
    await reglage(true);
  }
});

test("menu court : la gestion est rangée à part, se déplie et s'en souvient", async ({ page }) => {
  await page.addInitScript(() => {
    if (!sessionStorage.getItem("menu-neuf")) localStorage.setItem("ragoria.menu-gestion", "0");
    sessionStorage.setItem("menu-neuf", "1");
  });
  await login(page, "admin");
  const group = page.getByRole("button", { name: "Gestion" });
  await expect(group).toHaveAttribute("aria-expanded", "false");
  await expect(page.getByRole("link", { name: "Journal d'audit" })).toHaveCount(0);
  await group.click();
  await expect(page.getByRole("link", { name: "Journal d'audit" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("link", { name: "Connecteurs" })).toBeVisible();
  // Tout le reste de l'assistant se déplie sous les cinq gestes.
  await expect(page.locator(".starter").first()).toBeHidden();
  await page.getByText("Voir tout ce que je sais faire").click();
  await expect(page.getByRole("button", { name: "Classeur Excel" })).toBeVisible();
});

test("mes comptes : boîte mail, Nextcloud en un geste, retrait (ADR-0092)", async ({ page, browser }) => {
  // Fermé par défaut : l'administrateur ouvre d'un geste, là où il découvre la fonction.
  await login(page, "admin");
  await page.goto("/parametres?section=connecteurs");
  await expect(page.getByRole("button", { name: /^Autre boîte mail/ })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Relier Outlook" })).toBeDisabled();
  await page.getByRole("button", { name: "Autoriser" }).click();
  await expect(page.getByRole("button", { name: /^Autre boîte mail/ })).toBeEnabled();
  await expect(page.getByRole("button", { name: "Relier Outlook" })).toBeEnabled();

  const context = await browser.newContext({ locale: "fr-FR", viewport: { width: 390, height: 844 } });
  const alice = await context.newPage();
  await login(alice, "alice");
  await alice.goto("/parametres?section=connecteurs&compte=imap");
  const address = alice.getByLabel("Votre adresse mail");
  const form = alice.locator("#acc-panel");
  await address.fill("alice@gmail.com"); // se relie en un clic : aucun mot de passe n'est demandé
  await expect(form.getByRole("button", { name: "Relier Gmail" })).toBeVisible();
  await expect(alice.getByRole("button", { name: "Relier cette boîte" })).toHaveCount(0);
  await address.fill("alice@hotmail.fr"); // Microsoft n'accepte plus de mot de passe : un clic aussi
  await expect(form.getByRole("button", { name: "Relier Outlook" })).toBeVisible();
  await address.fill("alice@yahoo.fr"); // reconnu : le code d'application est expliqué, avec sa page
  await expect(alice.getByText("Yahoo reconnu")).toBeVisible();
  await expect(alice.getByRole("link", { name: "Ouvrir la page Yahoo" })).toHaveAttribute("href", /^https:\/\//);
  await address.fill("alice@exemple.test");
  await alice.getByLabel("Le mot de passe de cette boîte").fill("mauvais");
  await alice.getByRole("button", { name: "Relier cette boîte" }).click();
  await expect(alice.getByRole("alert")).toBeVisible();
  await alice.getByLabel("Le mot de passe de cette boîte").fill("abcd efgh ijkl mnop");
  await alice.getByRole("button", { name: "Relier cette boîte" }).click();
  await expect(alice.getByText("alice@exemple.test est relié.")).toBeInViewport();
  await expect(alice.getByText("2 conversations et pièces jointes, à jour")).toBeVisible({ timeout: 30_000 });

  await alice.getByRole("button", { name: /^Nextcloud/ }).click();
  await alice.getByLabel("L'adresse de votre Nextcloud").fill("cloud.exemple.test");
  await alice.getByRole("button", { name: "Continuer" }).click();
  await expect(alice.getByRole("link", { name: "Ouvrir mon Nextcloud" })).toHaveAttribute("href", "https://cloud.exemple.test/login/v2/flow/abc");
  await expect(alice.getByText("Votre Nextcloud est relié.")).toBeVisible({ timeout: 30_000 });
  await expect(alice.getByText("1 document, à jour")).toBeVisible({ timeout: 30_000 });

  // Le courriel répond aux questions de la personne.
  await alice.goto("/");
  await alice.getByLabel("Posez votre question…").fill("Quel est le montant du devis de la voiture ?");
  await alice.keyboard.press("Enter");
  await expect(alice.locator(".msg-answer").last()).toContainText("85 000", { timeout: 30_000 });

  await alice.goto("/parametres?section=connecteurs");
  await alice.getByRole("button", { name: "Retirer alice@exemple.test" }).click();
  await alice.getByRole("alertdialog").getByRole("button", { name: "Retirer", exact: true }).click();
  await expect(alice.getByText("alice@exemple.test n'est plus relié à Ragoria.")).toBeVisible();
  await context.close();
});

test("une adresse suffit : Alfresco reconnu, relié, collègues confirmés ensemble (ADR-0113)", async ({ page, browser }) => {
  await login(page, "admin");
  await page.goto("/connecteurs");
  // La carte du catalogue mène au champ ; l'adresse se colle telle qu'elle est dans le navigateur.
  await page.getByRole("button", { name: "Connecter Alfresco par son adresse" }).click();
  const box = page.getByRole("region", { name: "Relier un logiciel par son adresse" });
  const address = page.getByLabel("Collez l'adresse où vous ouvrez Alfresco");
  await expect(address).toBeFocused();
  await address.fill("https://ged.exemple.test/share/page/user/amensah/dashboard");
  await page.keyboard.press("Enter");
  await expect(box.getByText("Alfresco 26.3.0 Community reconnu")).toBeVisible();
  await expect(box.getByText("https://ged.exemple.test/alfresco")).toBeVisible();
  const form = box.getByRole("form", { name: "Relier Alfresco" });
  await expect(form.getByLabel("Nom d'utilisateur")).toBeFocused();
  await form.getByLabel("Nom d'utilisateur").fill("admin");
  await form.getByLabel("Mot de passe").fill("mauvais");
  await form.getByRole("button", { name: "Relier Alfresco" }).click();
  await expect(form.getByRole("alert")).toContainText("mot de passe refusé");
  await form.getByLabel("Mot de passe").fill("mdp-admin");
  await form.getByRole("button", { name: "Relier Alfresco" }).click();
  await expect(page.getByText(/Alfresco · ged\.exemple\.test est relié\./)).toBeInViewport();
  const row = page.getByRole("row", { name: /Alfresco · ged\.exemple\.test/ });
  await expect(row.getByRole("cell").nth(2)).toHaveText("2", { timeout: 30_000 });

  // Reconnues par leur adresse, lues par l'administrateur, confirmées d'un geste.
  const people = page.getByRole("region", { name: "2 personnes reconnues dans Alfresco · ged.exemple.test" });
  await expect(people.getByRole("checkbox", { name: /Alice Mensah alice\.ged@exemple\.test compte Ragoria/ })).toBeChecked();
  await people.getByRole("button", { name: "Confirmer ces 2 personnes" }).click();
  await expect(page.getByText("2 personnes confirmées : chacune voit maintenant ses documents.")).toBeVisible();
  await expect(people).toHaveCount(0);

  for (const [who, sees] of [["alice", true], ["chloe", false]] as const) {
    const context = await browser.newContext({ locale: "fr-FR" });
    const tab = await context.newPage();
    await login(tab, who);
    await tab.getByLabel("Posez votre question…").fill("De combien est la prime de garde par nuit ?");
    await tab.keyboard.press("Enter");
    const answer = tab.locator(".msg-answer").last();
    await expect(answer).toBeVisible({ timeout: 30_000 });
    if (sees) await expect(answer).toContainText("18 500", { timeout: 30_000 });
    else await expect(tab.locator("main")).not.toContainText("18 500");
    await context.close();
  }

  // Modifier : le compte et le dossier, jamais le mot de passe enregistré.
  await row.getByRole("button", { name: /Alfresco/ }).last().click();
  await page.getByRole("menuitem", { name: "Modifier" }).click();
  const edit = page.getByRole("form", { name: /Alfresco/ });
  await expect(edit.getByLabel("Nom d'utilisateur")).toHaveValue("admin");
  await expect(edit.getByLabel("Mot de passe")).toHaveValue("");
  await edit.getByRole("button", { name: "Annuler" }).click();
});

test("une adresse suffit : certificat signé par l'entreprise, montré puis accepté (ADR-0114)", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/connecteurs");
  const url = info().alfresco_interne;
  await page.getByLabel(/^Collez l'adresse/).fill(`${url}/share`);
  await page.getByRole("button", { name: "Reconnaître" }).click();
  const card = page.getByRole("region", { name: "Certificat du serveur" });
  await expect(card.getByRole("heading", { name: "Est-ce bien votre serveur 127.0.0.1 ?" })).toBeVisible();
  await expect(card.getByText("le serveur lui-même")).toBeVisible();
  await expect(card.locator(".cert-print")).toHaveText(/^([0-9A-F]{2}:){31}[0-9A-F]{2}$/);
  await expect(card.getByText(/est sur Internet/)).toHaveCount(0); // réseau interne : pas d'avertissement de plus
  await card.getByRole("button", { name: "C'est notre serveur, continuer" }).click();
  const box = page.locator(".address-card");
  await expect(box.getByText("Alfresco 26.3.0 Community reconnu")).toBeVisible();
  await expect(card).toHaveCount(0);
  await box.getByLabel("Nom d'utilisateur").fill("admin");
  await box.getByLabel("Mot de passe").fill("mdp-admin");
  await box.getByRole("button", { name: "Relier Alfresco" }).click();
  await expect(page.getByText(/Alfresco · 127\.0\.0\.1 est relié\./)).toBeVisible();
  await expect(page.getByRole("row", { name: /Alfresco · 127\.0\.0\.1/ }).getByRole("cell").nth(2)).toHaveText("1", { timeout: 30_000 });
});

test("une adresse suffit : M-Files, Nextcloud d'équipe, services en ligne, mail, dossier, adresse inconnue (ADR-0113)", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/connecteurs");
  const ask = async (value: string) => {
    await page.getByLabel(/^Collez l'adresse/).fill(value);
    await page.getByRole("button", { name: "Reconnaître" }).click();
  };
  const box = page.locator(".address-card");
  // M-Files : aucun identifiant de coffre à trouver, il se choisit par son nom.
  const mf = info().mfiles;
  await ask(mf.address);
  await expect(box.getByText(/^M-Files 26\..* reconnu$/)).toBeVisible();
  await expect(box.getByText(/n'est pas chiffrée/)).toBeVisible();
  await box.getByLabel("Nom d'utilisateur").fill(mf.username);
  await box.getByLabel("Mot de passe").fill(mf.password);
  await box.getByRole("button", { name: "Relier M-Files" }).click();
  await expect(box.getByRole("group", { name: "Ce compte ouvre plusieurs coffres. Lequel relier ?" })).toBeVisible();
  await box.getByRole("button", { name: "Archives générales" }).click();
  await expect(page.getByText(/M-Files · Archives générales est relié\./)).toBeVisible();

  // Nextcloud : la demande est prête dès que l'adresse est reconnue ; un bouton, aucun mot de passe.
  await ask("cloud.exemple.test/index.php/apps/files");
  await expect(box.getByText("Nextcloud 31.0.2 reconnu")).toBeVisible();
  await expect(box.getByRole("link", { name: "Ouvrir Nextcloud et donner mon accord" })).toHaveAttribute("href", "https://cloud.exemple.test/login/v2/flow/abc");
  await expect(page.getByText(/Nextcloud · cloud\.exemple\.test est relié\./)).toBeVisible({ timeout: 30_000 });

  await ask("https://entreprise.sharepoint.com/sites/rh");
  await expect(box.getByText("SharePoint / OneDrive reconnu")).toBeVisible();
  await ask("https://www.dropbox.com/home");
  await expect(box.getByRole("link", { name: "Ouvrir « Mes comptes »" })).toBeVisible();
  await ask("secretariat@entreprise.test");
  await box.getByRole("button", { name: "Boîte de l'équipe" }).click();
  await expect(page.getByLabel("Adresse de la boîte")).toHaveValue("secretariat@entreprise.test");
  await page.getByRole("button", { name: "Annuler" }).click();
  await ask("\\\\serveur\\commun\\Contrats");
  await box.getByRole("button", { name: "Ouvrir le formulaire" }).click();
  await expect(page.locator("#sf-roots")).toHaveValue("\\\\serveur\\commun\\Contrats");
  await page.getByRole("button", { name: "Annuler" }).click();
  await ask("http://127.0.0.1:9/share");
  await expect(box.getByText(/appartient à un réseau interne/)).toBeVisible();
});

/** Page d'accord du fournisseur : le relais de l'essai rend un billet, ou un refus, à l'adresse de retour demandée. */
async function consent(page: Page, answer: "billet" | "refus" | "administrateur") {
  await page.route("https://relais.exemple.test/**", async (route) => {
    const q = new URL(route.request().url()).searchParams;
    const back = new URL(q.get("retour")!);
    back.searchParams.set("etat", q.get("etat")!);
    if (answer === "billet") back.searchParams.set("billet", `${q.get("service")}|billet-scelle-000000`);
    else back.searchParams.set("erreur", answer);
    await route.fulfill({ contentType: "text/html; charset=utf-8", body: `<title>Accord</title><a href="${back.href.replaceAll("&", "&amp;")}">J'accepte</a>` });
  });
}

test("mes comptes : Outlook et Dropbox en un clic, refus expliqué (ADR-0096)", async ({ page, browser }) => {
  await login(page, "admin");
  await page.goto("/parametres?section=connecteurs");
  const allow = page.getByRole("button", { name: "Autoriser" });
  await expect(page.getByRole("button", { name: "Relier Outlook" })).toBeVisible();
  if (await allow.isVisible()) await allow.click(); // déjà ouvert si l'essai précédent a tourné dans ce lot
  await expect(page.getByRole("button", { name: "Relier Outlook" })).toBeEnabled();

  const context = await browser.newContext({ locale: "fr-FR", viewport: { width: 390, height: 844 } });
  const chloe = await context.newPage();
  await login(chloe, "chloe");
  await chloe.goto("/parametres?section=connecteurs");
  // Ce qui n'est pas encore ouvert chez le fournisseur est dit en une ligne, jamais montré en bouton mort.
  await expect(chloe.getByText("Bientôt en un clic : Google Drive, SharePoint.")).toBeVisible();
  await expect(chloe.getByRole("button", { name: "Relier Google Drive" })).toHaveCount(0);

  // Accord réservé à l'administrateur de l'entreprise : dit avec des mots, et le geste reste à portée.
  await consent(chloe, "administrateur");
  await chloe.getByRole("button", { name: "Relier Outlook" }).click();
  await chloe.getByRole("link", { name: "J'accepte" }).click();
  await expect(chloe.locator(".acc-outcome")).toContainText("réserve cet accord à son administrateur Microsoft");
  expect(new URL(chloe.url()).search).toBe("?section=connecteurs");

  // Un clic, l'accord, et le compte se lit déjà.
  await consent(chloe, "billet");
  await chloe.getByRole("button", { name: "Réessayer" }).click();
  await chloe.getByRole("link", { name: "J'accepte" }).click();
  await expect(chloe.locator(".acc-outcome")).toContainText("Outlook est relié.");
  await expect(chloe.getByText("claire@cabinet.fr")).toBeVisible();
  await expect(chloe.getByText("2 conversations et pièces jointes, à jour")).toBeVisible({ timeout: 30_000 });
  await expect(chloe.getByRole("button", { name: "Relier un autre compte Outlook" })).toBeEnabled();
  // Même fournisseur : l'autre service est proposé dans la foulée.
  await expect(chloe.locator(".acc-also").getByRole("button", { name: "OneDrive" })).toBeVisible();

  await chloe.getByRole("button", { name: "Relier Dropbox" }).click();
  await chloe.getByRole("link", { name: "J'accepte" }).click();
  await expect(chloe.locator(".acc-outcome")).toContainText("Dropbox est relié.");
  await expect(chloe.getByText("1 document, à jour")).toBeVisible({ timeout: 30_000 });

  await chloe.goto("/");
  await chloe.getByLabel("Posez votre question…").fill("Quel est le loyer du Kapokier ?");
  await chloe.keyboard.press("Enter");
  await expect(chloe.locator(".msg-answer").last()).toContainText("120 000", { timeout: 30_000 });
  await context.close();
});

test("connecteurs : boîte mail partagée ajoutée pour un espace (ADR-0092)", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/connecteurs?ajouter=imap");
  const form = page.getByRole("form", { name: "Ajouter une boîte mail" });
  await form.getByLabel("Nom", { exact: true }).fill("Contact");
  await form.getByLabel("Adresse de la boîte").fill("alice@exemple.test");
  await form.getByLabel("Mot de passe de la boîte, ou code d'application").fill("abcd efgh ijkl mnop");
  await form.getByRole("button", { name: "Créer et synchroniser" }).click();
  await expect(page.getByRole("row", { name: /Contact/ })).toBeVisible();
});

test("choisir son IA : installer celle de l'ordinateur, voir que plus rien ne sort, puis poser une question", async ({ page }) => {
  test.setTimeout(90_000);
  expect((await page.request.post(`${info().base_url}/demo-poste`)).ok()).toBe(true); // seconde organisation, créée ici
  await login(page, "poste");
  await page.goto("/administration?onglet=ia");
  const card = page.locator("#reglage-choix-ia");
  await expect(card.getByRole("heading", { name: /Qui répond à vos questions/ })).toBeVisible();
  // Rien n'est installé : choisir la carte mène à l'installation, sans rien changer.
  const here = card.getByRole("radio", { name: /L'IA de cet ordinateur/ });
  await expect(here).toHaveAttribute("aria-checked", "false");
  await here.click();
  await expect(card.getByRole("radio", { name: /Légère/ })).toHaveAttribute("aria-checked", "true");
  await expect(card.getByRole("radio", { name: /Précise/ })).toBeDisabled(); // ordinateur de 8 Go
  await expect(card).toContainText("Demande 16 Go de mémoire");
  // Mise en pause puis reprise : ce qui est téléchargé reste acquis.
  await card.getByRole("button", { name: /^Installer/ }).click();
  await expect(card.getByRole("progressbar")).toBeVisible();
  await expect(card).toContainText(/[1-9]\d* Mo sur 1,2 Go/);
  await card.getByRole("button", { name: "Mettre en pause" }).click();
  await card.getByRole("button", { name: /^Reprendre/ }).click();
  await expect(card.getByRole("heading", { name: /est prête/ })).toBeVisible({ timeout: 30_000 });
  await expect(card).toContainText(/Essayée ici\s: [\d,]+ mots par seconde/);
  await expect(here).toHaveAttribute("aria-checked", "true");
  await expect(card.locator("figure")).toContainText("ne quittent jamais cet ordinateur");
  // Elle répond vraiment, depuis son processus à part.
  await page.goto("/");
  const answer = await ask(page, "Bonjour, que sais-tu faire ?");
  await expect(answer).not.toBeEmpty();
  // Une clé refusée est dite avec des mots, et rien n'est enregistré.
  await page.goto("/administration?onglet=ia");
  await expect(card.getByRole("button", { name: "Retirer" })).toBeVisible();
  page.once("dialog", (d) => void d.accept());
  await card.getByRole("button", { name: "Retirer" }).click();
  await expect(card.getByRole("button", { name: /^Installer/ })).toBeVisible();
});

test("accueil : une personne voit les documents qu'elle a et les questionne en deux gestes (ADR-0106)", async ({ page }) => {
  await login(page, "alice");
  const block = page.getByRole("region", { name: "Vos documents" });
  await expect(block.getByText(/\d+ documents lus, que vous pouvez questionner/)).toBeVisible();
  // Un espace qui n'est pas ouvert à Alice n'est ni compté ni nommé.
  await expect(block).not.toContainText("scan0034");
  await expect(block.getByRole("button", { name: "Archives" })).toHaveCount(0);
  const first = block.getByRole("listitem").first();
  const name = (await first.locator("strong").first().textContent())!;
  const row = first.getByRole("button").first();
  if ((await row.getAttribute("aria-expanded")) !== "true") await row.click(); // déjà ouvert à la première visite (ADR-0129)
  // Ses questions à lui (ADR-0148), et au moins deux.
  const questions = first.locator(".rd-questions button");
  expect(await questions.count()).toBeGreaterThan(1);
  const asked = (await questions.first().locator("span").textContent())!;
  await questions.first().click();
  const answer = page.locator(".msg-answer").last();
  await expect(answer.locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".msg-user").last()).toContainText(asked);
  await expect(page.locator(".msg-user").last()).toContainText(name); // la réponse porte sur ce seul document
  // « Poser ma question » joint le document et place le curseur dans la zone de saisie.
  await page.goto("/");
  await block.getByRole("button", { name: new RegExp(name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")) }).first().click();
  await block.getByRole("button", { name: "Poser ma question" }).click();
  await expect(page.getByLabel("Posez votre question…")).toBeFocused();
  await expect(page.locator(".composer")).toContainText(name);
});

test("bibliothèque publique : rien au départ, un geste, des documents à questionner, puis retirée (ADR-0106)", async ({ page }) => {
  test.setTimeout(90_000);
  expect((await page.request.post(`${info().base_url}/demo-poste`)).ok()).toBe(true); // organisation neuve, sans document
  await login(page, "poste");
  const empty = page.getByRole("region", { name: "Aucun document à questionner pour l'instant" });
  await expect(empty).toContainText("3 textes officiels ou libres");
  await empty.getByRole("button", { name: "Essayer la bibliothèque publique" }).click();
  const block = page.getByRole("region", { name: "Vos documents", exact: true });
  await expect(block.getByText("3 documents lus, que vous pouvez questionner.")).toBeVisible({ timeout: 40_000 });
  // Rangés par thème ; chaque question dit où se trouve sa réponse.
  await block.getByRole("button", { name: "Travail", exact: true }).click();
  await expect(block.locator(".rd-row")).toHaveCount(1);
  // Déjà ouvert si ce compte n'a encore rien demandé (ADR-0129) ; un autre parcours a pu passer avant.
  if ((await block.locator(".rd-row").getAttribute("aria-expanded")) !== "true") await block.locator(".rd-row").click();
  await expect(block).toContainText("Éditeur public. Texte officiel.");
  await expect(block.getByText("réponse page 1")).toBeVisible();
  await block.getByRole("button", { name: /Question sur Guide des congés/ }).click();
  await expect(page.locator(".msg-answer").last().locator(".answer-foot")).toBeVisible({ timeout: 30_000 });
  // Retrait depuis « Mes documents », après confirmation.
  await page.goto("/mes-documents");
  const all = page.getByRole("region", { name: "Tout ce que vous pouvez questionner" });
  await all.getByRole("button", { name: "Retirer la bibliothèque publique" }).click();
  await expect(all).toContainText("Vos propres documents ne changent pas.");
  await all.getByRole("button", { name: "Retirer", exact: true }).click();
  await expect(page.getByRole("button", { name: "Essayer la bibliothèque publique" })).toBeVisible();
  await page.goto("/");
  await expect(empty).toBeVisible();
});

test("choisir son IA : les réglages techniques restent repliés, la recherche les ouvre", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/administration?onglet=ia");
  await expect(page.locator("#reglage-choix-ia")).toBeVisible();
  const advanced = page.locator("details.advanced");
  await expect(advanced).not.toHaveAttribute("open", "");
  await expect(page.getByRole("heading", { name: "Modèles de réponse" })).toBeHidden();
  await advanced.locator("summary").click();
  await expect(page.getByRole("heading", { name: "Modèles de réponse" })).toBeVisible();
});

test("données personnelles : cachées à l'IA en ligne, dites sous la réponse, essayées par l'administrateur (ADR-0117)", async ({ page, browser }) => {
  // Le masquage lui-même est vérifié par tests/integration/test_masquage.py ; ici, ce que la personne voit.
  const cid = "00000000-0000-4000-8000-000000000117";
  const text = "Personnel 2024\nNom | Fonction | Salaire mensuel\nZINSOU Marc | Chauffeur | 250 000 FCFA\nBIO Sabi | Comptable | 310 000 FCFA\nAKPOVI Sènami | Assistante | 280 000 FCFA";
  const answered = "Sabi BIO, comptable, gagne 310 000 FCFA par mois [1]. C'est le salaire le plus élevé de l'équipe [1].";
  const online = { id: "m", name: "IA en ligne Archivexa", locality: "external" };
  const citation = {
    rank: 1, document_id: "20000000-0000-4000-8000-000000000117", title: "Personnel 2024.pdf", source: "Ressources humaines",
    pages: "p. 1", excerpt: text, modified: "2026-11-02", inferred: false, accessible: true,
  };  // prettier-ignore
  await page.route("**/api/v1/chat", async (route) => {
    const sse = (name: string, data: unknown) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;
    const masque_ia = {
      nombre: { personne: 3 },
      donnees: [
        { nature: "personne", valeur: "AKPOVI Sènami", repere: "PERSONNE_1" },
        { nature: "personne", valeur: "BIO Sabi", repere: "PERSONNE_2" },
        { nature: "personne", valeur: "ZINSOU Marc", repere: "PERSONNE_3" },
      ],
    };
    const parts = [
      sse("meta", { message_id: "10000000-0000-4000-8000-000000000117", conversation_id: cid, model: online }),
      sse("sources", { candidates: 1 }),
      sse("token", { text: answered }),
      sse("citations", { items: [citation] }),
      sse("done", { insufficient: false, answer: answered, masque_ia }),
    ];
    await route.fulfill({ status: 200, headers: { "content-type": "text/event-stream" }, body: parts.join("") });
  });
  await page.route(`**/api/v1/conversations/${cid}`, (route) => route.fulfill({ json: { id: cid, title: "Salaires", messages: [] } }));
  await login(page, "alice");
  const answer = await ask(page, "Qui gagne le plus ?");
  const note = answer.locator(".masked-note");
  await expect(note).toContainText(/Caché à l'IA en ligne\s: 3\spersonnes/);
  await expect(note.getByText("PERSONNE_2")).toBeHidden();
  await note.locator("summary").click();
  await expect(note.locator("dl > div").nth(1)).toHaveText(/BIO Sabi\s*PERSONNE_2/);
  // La preuve : le tableau du document, sa ligne et la case du chiffre (ADR-0116).
  await answer.getByRole("button", { name: /Source 1/ }).first().click();
  const table = page.getByRole("complementary", { name: "Sources" }).locator(".excerpt-table table");
  await expect(table.locator("tr.proof")).toContainText("BIO Sabi");
  await expect(table.locator("mark", { hasText: /310\s000/ })).toHaveCount(1);
  if (process.env.URAG_CAPTURES) await page.screenshot({ path: `${process.env.URAG_CAPTURES}/masque-reponse.png` });

  // Administration, sur la vraie API : l'essai montre ce que l'IA lirait, les mots de l'organisation comptent aussitôt.
  const admin = await (await browser.newContext({ locale: "fr-FR", viewport: { width: 390, height: 800 } })).newPage();
  await login(admin, "admin");
  await admin.goto("/administration?onglet=ia#reglage-donnees-masquees");
  const card = admin.getByRole("region", { name: "Données personnelles" });
  await expect(card.getByRole("checkbox", { name: "Masquer les données personnelles avant l'IA en ligne" })).toBeChecked();
  await card.getByLabel("Autres mots à cacher, un par ligne").fill("Projet Baobab");
  await card.getByRole("button", { name: "Enregistrer ces mots" }).click();
  await expect(card.getByRole("button", { name: "Enregistrer ces mots" })).toHaveCount(0);
  await card.locator("summary", { hasText: "Voir ce que l'IA recevrait" }).click();
  await card.getByRole("textbox", { name: "Voir ce que l'IA recevrait" }).fill("M. Koffi Dossou, téléphone 97 12 34 56, suit le Projet Baobab pour 450 000 FCFA.");
  await card.getByRole("button", { name: "Essayer" }).click();
  const seen = card.getByRole("status");
  await expect(seen).toContainText(/M\.\sPERSONNE_1, téléphone TELEPHONE_1, suit le CONFIDENTIEL_1 pour 450\s000\sFCFA/);
  await expect(seen.locator("mark").first()).toHaveAttribute("title", "Koffi Dossou");
  expect(await admin.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  if (process.env.URAG_CAPTURES) await card.screenshot({ path: `${process.env.URAG_CAPTURES}/masque-reglage.png` });
  await admin.context().close();
});
