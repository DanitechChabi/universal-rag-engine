// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Page de lecture dans un vrai navigateur : lien valide, cadre fermé, liens de la page, et chaque refus expliqué.
import assert from "node:assert/strict";
import { webcrypto as crypto } from "node:crypto";
import { createRequire } from "node:module";
import { after, before, test } from "node:test";
import { demarrer } from "./serveur.mjs";

const require = createRequire(new URL("../../../apps/web/package.json", import.meta.url));
let chromium;
try {
  ({ chromium } = process.env.CI ? require("@playwright/test") : createRequire("/")("playwright"));
} catch {
  ({ chromium } = require("@playwright/test"));
}
const B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
const PAGE = `<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Interne</title>
<style>body{font:18px sans-serif;margin:0}h1{color:rgb(138, 98, 12);padding:40px}.long{height:2000px}</style></head>
<body><h1>Nos formations</h1><nav><a id="a1" href="#tarifs">Tarifs</a> <a id="a2" href="/contact.html">Contact</a>
<a id="a3" href="https://exemple.org/dehors">Dehors</a> <a id="a4" href="mailto:x@exemple.org">Écrire</a></nav>
<button id="b">Ouvrir</button><p id="etat">fermé</p><div class="long"></div><h2 id="tarifs">Tarifs : 45 000 FCFA</h2>
<script>
document.getElementById("b").onclick=()=>{document.getElementById("etat").textContent="ouvert"};
let vu="";
try{vu+=parent.location.href}catch(e){vu+="lien caché;"}
try{localStorage.setItem("a","b");vu+="stockage"}catch(e){vu+="stockage fermé;"}
fetch("https://espion.exemple/vol").then(()=>{document.body.dataset.reseau="ouvert"},()=>{document.body.dataset.reseau="fermé"});
document.body.dataset.vu=vu;
</script></body></html>`;

let service, navigateur;
before(async () => {
  service = await demarrer();
  navigateur = await chromium.launch();
});
after(async () => {
  await navigateur?.close();
  service?.fermer();
});

function base58(octets) {
  let n = BigInt(`0x${Buffer.from(octets).toString("hex")}`), out = "";
  for (; n; n /= 58n) out = B58[Number(n % 58n)] + out;
  return out || "1";
}

async function partager(html = PAGE, titre = "Nos formations", brute = crypto.getRandomValues(new Uint8Array(16))) {
  const cle = await crypto.subtle.importKey("raw", brute, "AES-GCM", false, ["encrypt"]);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const clair = new TextEncoder().encode(JSON.stringify({ v: 1, titre, html }));
  const contenu = Buffer.concat([iv, Buffer.from(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, cle, clair))]).toString("base64url");
  const r = await fetch(`${service.adresse}/v1/partages`, { method: "POST", body: JSON.stringify({ contenu, jours: 7 }) });
  assert.equal(r.status, 201);
  const { id, gestion } = await r.json();
  return { id, gestion, url: `${service.adresse}/${id}#${base58(brute)}` };
}

/** Une visite ; la passerelle publique est remplacée par le même code, sur cet ordinateur. */
async function visiter(url, { locale = "fr-FR", panne = false, ...options } = {}) {
  const contexte = await navigateur.newContext({ locale, ...options });
  const page = await contexte.newPage();
  const demandes = [], erreurs = [];
  page.on("request", (r) => demandes.push(r.url()));
  page.on("pageerror", (e) => erreurs.push(String(e)));
  const etat = { panne };
  await contexte.route("https://ragoria-ia.vercel.app/**", async (route) => {
    if (etat.panne === "stockage") {
      const corps = { error: { message: "", type: "ragoria_passerelle", code: "indisponible" } };
      return route.fulfill({ status: 503, headers: { "access-control-allow-origin": "*" }, contentType: "application/json", body: JSON.stringify(corps) });
    }
    if (etat.panne === true || (etat.panne > 0 && etat.panne--)) return route.abort();
    const r = await fetch(route.request().url().replace("https://ragoria-ia.vercel.app", service.adresse));
    return route.fulfill({ status: r.status, headers: Object.fromEntries(r.headers), body: await r.text() });
  });
  await contexte.route(/exemple\.(org|com)|espion/, (route) => route.fulfill({ contentType: "text/html", body: "dehors" }));
  await page.goto(url);
  return { page, contexte, demandes, erreurs, etat };
}
const dit = (page, texte) => page.getByRole("heading", { name: texte }).waitFor({ timeout: 5000 });

test("un lien valide montre la page, son titre et sa date de fin", async () => {
  const { url } = await partager();
  const { page, contexte, demandes, erreurs } = await visiter(url);
  const cadre = page.frameLocator("#page");
  await cadre.getByRole("heading", { name: "Nos formations" }).waitFor();
  assert.equal(await page.title(), "Nos formations");
  assert.match(await page.locator("#fin").textContent(), /^Ouverte jusqu'au \d+ \S+ 20\d\d$/);
  assert.equal(await cadre.locator("h1").evaluate((e) => getComputedStyle(e).color), "rgb(138, 98, 12)");
  await cadre.getByRole("button", { name: "Ouvrir" }).click();
  assert.equal(await cadre.locator("#etat").textContent(), "ouvert"); // ses interactions marchent
  // Le code de la page ne voit ni le lien ni sa clé, n'écrit rien et n'atteint aucun serveur.
  assert.equal(await cadre.locator("body").getAttribute("data-vu"), "lien caché;stockage fermé;");
  assert.equal(await cadre.locator("body").getAttribute("data-reseau"), "fermé");
  assert.equal(demandes.some((u) => u.includes("espion") || u.includes("#")), false, demandes.join("\n"));
  const mail = decodeURIComponent(await page.locator("#signaler").getAttribute("href"));
  assert.ok(mail.includes(url), "le signalement contient le lien entier");
  assert.deepEqual(erreurs, []);
  await contexte.close();
});

test("les liens de la page : ancre suivie, page voisine neutralisée, site extérieur dans un nouvel onglet", async () => {
  const { url } = await partager();
  const { page, contexte } = await visiter(url, { viewport: { width: 390, height: 700 } });
  const cadre = page.frameLocator("#page");
  await cadre.locator("#a1").click();
  await cadre.locator("#tarifs").waitFor();
  assert.ok((await cadre.locator("body").evaluate(() => scrollY)) > 500);
  await cadre.locator("#a2").click();
  assert.equal(await cadre.locator("h1").textContent(), "Nos formations");
  const onglet = contexte.waitForEvent("page");
  await cadre.locator("#a3").click();
  const dehors = await onglet;
  await dehors.waitForLoadState();
  assert.equal(dehors.url(), "https://exemple.org/dehors");
  assert.equal(await dehors.evaluate(() => opener === null && document.referrer === ""), true);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "aucun défilement de côté");
  await contexte.close();
});

test("lien abîmé par une messagerie : fin manquante, clé tronquée, point final collé", async () => {
  const { url } = await partager();
  for (const casse of [url.split("#")[0], url.slice(0, -3), `${service.adresse}/`]) {
    const { page, contexte } = await visiter(casse);
    await dit(page, "Le lien est incomplet");
    assert.equal(await page.locator("#page").isVisible(), false);
    await contexte.close();
  }
  for (const colle of [`${url}.`, `${url})`, `${url}%20`]) {
    const { page, contexte } = await visiter(colle);
    await page.frameLocator("#page").getByRole("heading", { name: "Nos formations" }).waitFor();
    await contexte.close();
  }
  const { page, contexte } = await visiter(`${service.adresse}/${"A".repeat(22)}#5Hue`);
  await dit(page, "Aucune page à cette adresse");
  await contexte.close();
});

test("clé qui commence par des zéros : la page s'ouvre quand même", async () => {
  const { url } = await partager(PAGE, "Zéros", Uint8Array.from([0, 0, 0, ...Array(13).fill(7)]));
  const { page, contexte } = await visiter(url);
  await page.frameLocator("#page").locator("h1").waitFor();
  await contexte.close();
});

test("lien arrêté, retiré après signalement, ou fini : chaque cas est dit simplement", async () => {
  const a = await partager(), b = await partager(), c = await partager();
  await fetch(`${service.adresse}/v1/partages/${a.id}`, { method: "DELETE", headers: { "x-ragoria-gestion": a.gestion } });
  assert.equal((await fetch(`${service.adresse}/essai/retirer`, { method: "POST", body: b.url })).status, 204);
  service.pages.set(`partages/${c.id}`, { contenu: "x", fin: 1 });
  for (const [p, titre] of [[a, "Cette page n'est plus partagée"], [b, "Cette page a été retirée"], [c, "Ce lien a pris fin"]]) {
    const { page, contexte } = await visiter(p.url);
    await dit(page, titre);
    assert.equal(await page.getByRole("button").count(), 0);
    await contexte.close();
  }
  const { page, contexte } = await visiter(a.url, { locale: "en-GB" });
  await dit(page, "This page is no longer shared");
  assert.equal(await page.evaluate(() => document.documentElement.lang), "en");
  await contexte.close();
});

test("stockage suspendu : le destinataire apprend que son lien reste valable, puis l'ouvre", async () => {
  const { url } = await partager();
  const { page, contexte, etat } = await visiter(url, { panne: "stockage" });
  await dit(page, "Page momentanément indisponible");
  await page.getByText("Le lien reste valable").waitFor();
  etat.panne = false;
  await page.getByRole("button", { name: "Réessayer" }).click();
  await page.frameLocator("#page").getByRole("heading", { name: "Nos formations" }).waitFor();
  await contexte.close();
});

test("sans réseau : « Réessayer » ouvre la page dès que la connexion revient", async () => {
  const { url } = await partager();
  const { page, contexte, etat } = await visiter(url, { panne: true });
  await dit(page, "La page n'a pas pu s'ouvrir");
  etat.panne = false;
  await page.getByRole("button", { name: "Réessayer" }).click();
  await page.frameLocator("#page").getByRole("heading", { name: "Nos formations" }).waitFor();
  await contexte.close();
});

test("coupure passagère : la page s'ouvre seule, sans rien demander", async () => {
  const { url } = await partager();
  const { page, contexte, demandes } = await visiter(url, { panne: 1 });
  await page.frameLocator("#page").getByRole("heading", { name: "Nos formations" }).waitFor({ timeout: 6000 });
  assert.equal(demandes.filter((x) => x.includes("/v1/partages/")).length, 2);
  await contexte.close();
});

test("cadre interrompu pendant son chargement : il est rechargé", async () => {
  const { url } = await partager();
  const { page, contexte } = await visiter("about:blank");
  let coupures = 1;
  await contexte.route("**/cadre.html", (route) => (coupures-- > 0 ? route.abort() : route.continue()));
  await page.goto(url);
  await page.frameLocator("#page").getByRole("heading", { name: "Nos formations" }).waitFor({ timeout: 9000 });
  await contexte.close();
});

test("lecteur refusé par l'hébergeur : la page se recharge seule et s'ouvre", async () => {
  const { url } = await partager();
  const { page, contexte, erreurs } = await visiter("about:blank");
  let refus = 1;
  await contexte.route("**/lecteur.js", (route) => (refus-- > 0 ? route.fulfill({ status: 403, body: "" }) : route.continue()));
  await page.goto(url);
  await page.frameLocator("#page").getByRole("heading", { name: "Nos formations" }).waitFor({ timeout: 9000 });
  assert.deepEqual(erreurs, []);
  await contexte.close();
});

test("lecteur toujours refusé : la page le dit, puis s'ouvre avec « Réessayer »", async () => {
  const { url } = await partager();
  const { page, contexte } = await visiter("about:blank");
  let refuse = true, demandes = 0;
  await contexte.route("**/lecteur.js", (route) => (demandes++, refuse ? route.fulfill({ status: 403, body: "" }) : route.continue()));
  await page.goto(url);
  await dit(page, "La page n'a pas pu s'ouvrir");
  assert.equal(demandes, 3); // jamais de rechargement sans fin
  refuse = false;
  await page.getByRole("button", { name: "Réessayer" }).click();
  await page.frameLocator("#page").getByRole("heading", { name: "Nos formations" }).waitFor({ timeout: 9000 });
  await contexte.close();
});
