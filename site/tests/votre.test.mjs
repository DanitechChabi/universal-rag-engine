// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// « Et avec un document à vous ? » (ADR-0132) : le document est lu dans le navigateur, rien ne part, et la page retrouve le passage.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath, pathToFileURL } from "node:url";
import vm from "node:vm";
import { deflateRawSync } from "node:zlib";

const SITE = join(dirname(fileURLToPath(import.meta.url)), "..");
const lire = (f) => readFileSync(join(SITE, f), "utf8");
const PDF = "lib/pdfjs-6.5.438.min.js", OUVRIER = "lib/pdfjs-6.5.438-ouvrier.min.js", IMAGES = "lib/pdfjs-6.5.438/";

const contexte = vm.createContext({ TextDecoder, TextEncoder, Response, Blob, DecompressionStream, Uint8Array, DataView });
for (const f of ["essai.js", "votre.js"]) vm.runInContext(lire(f), contexte, { importModuleDynamically: vm.constants.USE_MAIN_CONTEXT_DEFAULT_LOADER });
const V = contexte.RagoriaVotre;
const document = (pages, numeros = true) => ({ nom: "essai", pages, numeros, total: pages.length, vides: 0 });
const fichier = (nom, octets) => ({ name: nom, size: octets.length, type: "", arrayBuffer: async () => octets.buffer.slice(octets.byteOffset, octets.byteOffset + octets.length) });
const ouvrir = (nom, octets, dire) => V.lire(fichier(nom, octets), dire, { pdf: pathToFileURL(join(SITE, PDF)).href, ouvrier: pathToFileURL(join(SITE, OUVRIER)).href });

test("rien ne part : le lecteur n'écrit à aucune adresse, et ne charge que les fichiers du site", () => {
  const code = lire("votre.js").replace(/^\s*(?:\/\/|\/?\*).*$/gm, "");
  assert.doesNotMatch(code, /\bfetch\b|XMLHttpRequest|sendBeacon|WebSocket|EventSource|\.submit\(|new Image|localStorage|sessionStorage|indexedDB|document\.cookie|https?:/);
  assert.deepEqual([...code.matchAll(/import\(([^)]*)\)/g)].map((m) => m[1]), ["adresses.pdf"]);
  for (const page of ["index.html", "en/index.html", "notaires-avocats/index.html", "en/archivistes/index.html"]) {
    const bloc = lire(page).match(/<div class="wrap votre"[^>]*>/)?.[0];
    assert.ok(bloc, page);
    for (const [, adresse] of bloc.matchAll(/data-(?:script|pdf|ouvrier)="([^"]+)"/g)) assert.ok(/^\/[\w./-]+\?v=[0-9a-f]{8}$/.test(adresse) && existsSync(join(SITE, adresse.split("?")[0])), `${page} : ${adresse}`);
    assert.equal(bloc.match(/data-images="([^"]+)"/)?.[1], `/${IMAGES}`, page);
  }
});

test("lecteur de PDF : les fichiers de Mozilla, sans retouche, avec leur licence", () => {
  const empreinte = (f) => createHash("sha256").update(readFileSync(join(SITE, f))).digest("hex");
  assert.equal(empreinte(PDF), "522ad2c83bc8a0010e7f0cc60d0892b77c8d2bf2c9702dc12288311d94270f42");
  assert.equal(empreinte(OUVRIER), "b4c8353ded0d88d2e2009574a29eb4e0c3ff7e942ecdf51ef5f71566a9667f31");
  // Les images des pages scannées (JBIG2, fax, JPEG 2000) : demandés par pdf.js, et seulement pour un document qui en contient.
  assert.equal(empreinte(`${IMAGES}jbig2_nowasm_fallback.js`), "70150223396487e1ccfef7eac61fc780074ad7fcc9e843b702a8a3bc23107494");
  assert.equal(empreinte(`${IMAGES}openjpeg_nowasm_fallback.js`), "2855f1590e7fd7abbbf204cd13a5c09d30c92fe2c9313fb72b64aa763fe8b4f3");
  assert.match(lire("lib/LICENSE-pdfjs.txt"), /Apache License/);
  assert.match(lire(`${IMAGES}LICENSES.txt`), /The PDFium Authors[\s\S]*openjpeg/i);
});

test("un vrai PDF se lit page par page, paragraphes compris", async () => {
  const suivi = [], d = await ouvrir("fiche.pdf", readFileSync(join(SITE, "media/fiches/ragoria-archivistes-fr.pdf")), (i, n) => suivi.push(`${i}/${n}`));
  assert.deepEqual(suivi, ["1/1"]);
  assert.equal(d.total, 1);
  assert.ok(d.pages[0].some((t) => t.length > 60 && !/\s{2}|\n/.test(t)), "aucun paragraphe rassemblé");
  assert.ok(V.chercher(d, "Qui décide de l’élimination ?", "fr").length);
});

const nu = (t) => t.toLowerCase().normalize("NFKD").replace(/[^\p{L}\p{N}]+/gu, "");
/** Ce que le surligneur couvre : les mots dont le milieu est sous un trait. */
const sous = (mots, traits) => nu(mots.filter((m) => traits.some((t) => (m[1] + m[3]) / 2 >= t[0] && (m[1] + m[3]) / 2 <= t[2] && (m[2] + m[4]) / 2 >= t[1] && (m[2] + m[4]) / 2 <= t[3])).map((m) => m[0]).join(""));

test("la vraie page : chaque phrase du document est surlignée là où elle est écrite", async () => {
  const d = await ouvrir("fiche.pdf", readFileSync(join(SITE, "media/fiches/ragoria-archivistes-fr.pdf")));
  const page = await d.pdf.getPage(1), mots = V.motsDePage((await page.getTextContent()).items, page.getViewport({ scale: 1 }));
  assert.ok(mots.length > 100 && mots.every((m) => m[1] >= 0 && m[2] >= 0 && m[3] <= 100.5 && m[4] <= 100.5 && m[1] < m[3] && m[2] < m[4]), "un mot hors de la page");
  const l = V.phrases(d);
  for (const x of l) {
    const traits = V.surligner(mots, d.pages[x.p], x);
    assert.ok(traits.length && sous(mots, traits).includes(nu(x.t)), x.t);
  }
  assert.ok(l.length > 15);
  V.fermerPdf(d);
  assert.equal(d.pdf, null, "la mémoire du document n'est pas rendue");
});

test("la vraie page : la bonne des deux sommes identiques, la phrase coupée par une note, et rien pour une phrase absente", () => {
  const vue = { transform: [1, 0, 0, -1, 0, 800], width: 600, height: 800, scale: 1 };
  const lignes = ["Caution : 50 000 francs CFA", "Loyer mensuel : 50 000 francs CFA, payable le premier jour", "1 Note de bas de page du bailleur", "de chaque mois au domicile du bailleur, contre reçu."];
  const items = lignes.map((str, i) => ({ str, transform: [12, 0, 0, 12, 60, 700 - i * 20], width: str.length * 6, height: 12 }));
  const mots = V.motsDePage(items, vue), blocs = [lignes[0], `${lignes[1]} ${lignes[3]}`];
  const d = blocs[1].indexOf("50 000"), somme = V.surligner(mots, blocs, { b: 1, d, f: d + "50 000 francs CFA".length });
  assert.equal(somme.length, 1);
  assert.ok(somme[0][1] > 12.5 && somme[0][3] < 15.5, `la caution a été surlignée à la place du loyer : ${somme[0]}`);
  const coupee = V.surligner(mots, blocs, { b: 1, d: 0, f: blocs[1].length });
  assert.equal(coupee.length, 2, "la note ne fait pas partie de la phrase");
  for (const absente of ["Le présent contrat est conclu pour une durée de trois ans renouvelable.", "Une avance de 50 000 francs CFA sera versée par virement à la signature, puis chaque trimestre."])
    assert.equal(V.surligner(mots, [absente], { b: 0, d: 0, f: absente.length }).length, 0, absente);
  // Une page tournée d'un quart de tour : les mots sont debout sur la feuille, couchés une fois affichés.
  const debout = V.motsDePage([{ str: "Procès-verbal de remise", transform: [0, 12, -12, 0, 100, 50], width: 140, height: 12 }], { transform: [0, 1, 1, 0, 0, 0], width: 800, height: 600, scale: 1 });
  assert.ok(debout[0][1] < debout[1][1] && debout[0][4] - debout[0][2] < 3, "page tournée mal lue");
});

test("la vraie page : le texte remplit la fenêtre, sans ses marges ni les taches d'un scan, et ses lettres restent lisibles", () => {
  const ligne = (x, l, y, h = 1.6) => ["mot", x, y, x + l, y + h], page = Array.from({ length: 200 }, (_, i) => ligne(14 + (i % 10) * 7, 6, 5 + Math.floor(i / 10) * 3));
  const tache = [["·", 1, 2, 1.4, 2.5], ["'", 98, 60, 98.5, 61]];
  assert.deepEqual([...V.bords([...page, ...tache])], [...V.bords(page)]);
  assert.ok(Math.abs(V.agrandir(page, 1.414, 560) - 100 / 74) < 0.01);
  const serree = page.map((m) => ["mot", m[1], m[2], m[3], m[2] + 0.5]); // une affiche, un dépliant
  assert.ok(0.5 / 100 * 330 * 1.414 * V.agrandir(serree, 1.414, 330) > 8);
  assert.equal(V.agrandir([], 1.414, 330), 1);
});

test("ce que la page ne sait pas lire est nommé : photo, type inconnu, fichier trop lourd, fichier abîmé", async () => {
  const refus = (nom, octets = Buffer.from("x")) => ouvrir(nom, octets).then(() => "lu", (e) => e.message);
  assert.equal(await refus("recu.jpg"), "photo");
  assert.equal(await refus("budget.xlsx"), "format");
  assert.equal(await refus("ancien.doc"), "format");
  assert.equal(await V.lire({ name: "gros.pdf", size: 26 * 1024 * 1024, type: "" }).then(() => "lu", (e) => e.message), "lourd");
  assert.equal(await refus("vide.txt", Buffer.from("  \n ")), "illisible");
  assert.equal(await refus("casse.docx", Buffer.from("PK\u0003\u0004 rien d'un fichier Word ici, seulement quelques mots")), "illisible");
  assert.notEqual(await refus("faux.pdf", Buffer.from("ceci n'est pas un PDF")), "lu");
});

/** Une archive ZIP d'un seul fichier, comme l'est un .docx. */
function zip(nom, contenu, comprime) {
  const n = Buffer.from(nom), brut = Buffer.from(contenu), corps = comprime ? deflateRawSync(brut) : brut;
  const tete = Buffer.alloc(30), entree = Buffer.alloc(46), fin = Buffer.alloc(22);
  tete.writeUInt32LE(0x04034b50, 0); tete.writeUInt16LE(comprime ? 8 : 0, 8); tete.writeUInt32LE(corps.length, 18); tete.writeUInt32LE(brut.length, 22); tete.writeUInt16LE(n.length, 26);
  entree.writeUInt32LE(0x02014b50, 0); entree.writeUInt16LE(comprime ? 8 : 0, 10); entree.writeUInt32LE(corps.length, 20); entree.writeUInt32LE(brut.length, 24); entree.writeUInt16LE(n.length, 28);
  fin.writeUInt32LE(0x06054b50, 0); fin.writeUInt16LE(1, 8); fin.writeUInt16LE(1, 10); fin.writeUInt32LE(46 + n.length, 12); fin.writeUInt32LE(30 + n.length + corps.length, 16);
  return Buffer.concat([tete, n, corps, entree, n, fin]);
}

test("Word : un petit fichier qui cache un texte énorme n'est pas ouvert", async () => {
  const piege = zip("word/document.xml", "<w:p/>", true);
  piege.writeUInt32LE(2_000_000_000, piege.indexOf(Buffer.from([0x50, 0x4b, 1, 2])) + 24);
  assert.equal(await ouvrir("piege.docx", piege).then(() => "lu", (e) => e.message), "lourd");
});

test("Word : paragraphes, tableaux, entités et pages", async () => {
  const p = (t, avant = "") => `<w:p><w:r>${avant}<w:t xml:space="preserve">${t}</w:t></w:r></w:p>`;
  const xml = `<w:document><w:body>${p("Article 1 : Objet")}${p("Le bailleur &amp; le preneur s&#8217;accordent.")}<w:tbl><w:tr><w:tc>${p("Mars")}</w:tc><w:tc>${p("75 000 FCFA")}</w:tc></w:tr></w:tbl>${p("Article 2 : Durée", "<w:lastRenderedPageBreak/>")}${p("Douze mois.")}</w:body></w:document>`;
  for (const comprime of [true, false]) {
    const d = await ouvrir("bail.docx", zip("word/document.xml", xml, comprime));
    assert.deepEqual(JSON.parse(JSON.stringify(d.pages)), [["Article 1 : Objet", "Le bailleur & le preneur s’accordent.", "Mars | 75 000 FCFA"], ["Article 2 : Durée", "Douze mois."]]);
    assert.equal(d.numeros, true);
  }
});

const PHRASES = JSON.parse(readFileSync(join(SITE, "../tests/fixtures/premieres_questions.json"), "utf8"));
/** Les questions d'un document, écrites comme dans l'application. */
const demandes = (nom, pages) => [...V.premieres({ ...document(pages), nom })].map((o) => o.q.replaceAll("’", "'"));

test("le document propose ses questions : celles de l'application, sur les mêmes phrases", () => {
  for (const [nom, phrase, question] of PHRASES.avec) assert.ok(demandes(nom, [[phrase]]).includes(question), `${phrase} → ${demandes(nom, [[phrase]])}`);
  for (const [nom, phrase, question] of PHRASES.pas) assert.ok(!demandes(nom, [[phrase]]).includes(question), `${phrase} → ${question}`);
  for (const phrase of PHRASES.sans) assert.deepEqual(demandes("Papier", [[phrase]]), [], phrase);
  assert.ok(PHRASES.avec.length + PHRASES.pas.length + PHRASES.sans.length > 130);
});

test("chaque question proposée a sa phrase, à sa page ; trois au plus, et de sujets différents", () => {
  const d = { ...document([["Bail commercial", "Entre les soussignés, il est convenu ce qui suit."], ["Article 2 - Loyer", "Le preneur paie d’avance. Le loyer mensuel est fixé à 450 000 FCFA.", "La caution est de 900 000 FCFA."], ["Article 3 - Durée", "Le bail est conclu pour trois ans.", "Il est interdit de sous-louer."]]), nom: "scan_012.pdf" };
  const l = [...V.premieres(d)].map((o) => [o.q, o.x.p + 1, o.x.t]);
  assert.deepEqual(l, [
    ["Quel est le loyer mensuel ?", 2, "Le preneur paie d’avance. Le loyer mensuel est fixé à 450 000 FCFA."],
    ["Quelle est la durée du bail ?", 3, "Le bail est conclu pour trois ans."],
    ["Qu’est-ce qui est interdit ?", 3, "Il est interdit de sous-louer."],
  ]);
  assert.equal(V.premieres(d), V.premieres(d), "cherchées deux fois");
});

test("un long texte : seulement les questions précises, jusqu'à la dernière page", () => {
  const vague = "Le délai est de trente jours. L’amende est de 50 000 FCFA.", article = "Les parties respectent les règles de la présente section, sans exception aucune, et se préviennent par écrit.";
  const pages = Array.from({ length: 120 }, () => Array(8).fill(article));
  assert.deepEqual(demandes("Code", [[vague], ...pages]), []);
  const d = { ...document([[vague], ...pages, ["Le travailleur a droit à deux jours ouvrables de congé par mois de service.", "Fait à Cotonou, le 27 janvier 1998"]]), nom: "Code du travail.pdf" };
  assert.deepEqual([...V.premieres(d)].map((o) => [o.q, o.x.p + 1]), [["À combien de jours de congé a-t-on droit ?", 122], ["De quand date ce document ?", 122]]);
  assert.ok(demandes("Procès-verbal", [["Poste | Prévu | Dépensé", "Forage | 12 000 000 | 9 400 000"]]).includes("Combien a été dépensé ?"));
});

test("Word : ses titres disent de quoi parle la suite", async () => {
  const p = (t, style) => `<w:p>${style ? `<w:pPr><w:pStyle w:val="${style}"/></w:pPr>` : ""}<w:r><w:t>${t}</w:t></w:r></w:p>`;
  const xml = `<w:document><w:body>${p("Compromis de vente", "Titre")}${p("Prix", "Titre1")}${p("32 000 000 FCFA.")}${p("Visites", "Heading2")}${p("Le vendeur ouvre la maison aux acheteurs le samedi matin.")}</w:body></w:document>`;
  const d = await ouvrir("compromis.docx", zip("word/document.xml", xml, true));
  assert.deepEqual([...V.premieres(d)].map((o) => o.q), ["Quel est le prix ?", "Visites : que dit ce document ?"]);
});

test("lignes d'un PDF : phrase reprise à la ligne, mot coupé, page scannée de travers", () => {
  const mot = (str, x, y, h = 11) => ({ str, width: str.length * 5.5, height: h, transform: [h, 0, 0, h, x, y] });
  const plat = V.paragraphes([mot("Le salaire minimum interprofessionnel garanti est rele-", 60, 700), mot("vé de quarante mille francs à cinquante-deux mille", 60, 686), mot("Article 2", 60, 650), mot("Toute infraction expose à une amende.", 60, 636)]);
  assert.deepEqual([...plat], ["Le salaire minimum interprofessionnel garanti est relevé de quarante mille francs à cinquante-deux mille", "Article 2", "Toute infraction expose à une amende."]);
  const penche = V.paragraphes(["Le", "présent", "décret", "prend", "effet", "le", "premier", "janvier"].map((t, i) => mot(t, 60 + i * 50, 500 + i * 1.3)));
  assert.deepEqual([...penche], ["Le présent décret prend effet le premier janvier"]);
});

const BAIL = document([
  ["CONTRAT DE BAIL", "Entre Monsieur ADJOVI Romain, demeurant à Cotonou, ci-après le bailleur, et Madame HOUNSOU Clarisse, ci-après le preneur.", "Article 1 : Objet", "Le bailleur donne en location un appartement de trois pièces situé au carré 1204, Cadjèhoun, composé d’un salon et de deux chambres.", "Article 2 : Durée", "Le présent bail est consenti pour une durée de douze (12) mois renouvelable, à compter du 1er mars 2026.", "Article 3 : Loyer", "Le loyer mensuel est fixé à soixante-quinze mille (75.000) francs CFA, payable au plus tard le cinq (05) de chaque mois."],
  ["Article 4 : Caution", "À la signature, le preneur verse trois mois de caution et trois mois d’avance, soit quatre cent cinquante mille (450.000) francs CFA.", "Article 5 : Charges", "Les frais d’eau et d’électricité sont à la charge du preneur.", "Article 6 : Résiliation", "Chacune des parties peut mettre fin au présent contrat en respectant un préavis de trois (03) mois adressé par lettre recommandée.", "Fait à Cotonou, le 20 février 2026, en deux exemplaires.", "Le bailleur", "Le preneur", "ADJOVI Romain", "HOUNSOU Clarisse"],
]);

test("un bail : la première réponse est la bonne", () => {
  for (const [q, attendu] of [
    ["Quel est le montant du loyer ?", /75\.000/], ["Combien faut-il payer à la signature ?", /450\.000/], ["Qui paie l'eau ?", /eau et d’électricité/],
    ["Qui est le propriétaire ?", /ADJOVI/], ["Quel est le préavis ?", /trois \(03\) mois/], ["durée du contrat", /douze \(12\) mois/],
    ["A quelle date payer le loyer", /cinq/], ["Qui a signé ?", /Fait à Cotonou.*HOUNSOU Clarisse/], ["prévis pour partir", /trois \(03\) mois/],
  ]) assert.match(V.chercher(BAIL, q, "fr")[0]?.t ?? "", attendu, q);
});

test("dates, montants et délais : tous, avec leur page, et rien d'autre", () => {
  const valeurs = (d, g) => V.relever(d, g).map((x) => `${x.v} p.${x.p + 1}`);
  assert.deepEqual([...valeurs(BAIL, "dates")], ["1er mars 2026 p.1", "20 février 2026 p.2"]);
  assert.deepEqual([...valeurs(BAIL, "montants")], ["75.000 francs CFA p.1", "450.000 francs CFA p.2"]);
  assert.deepEqual([...valeurs(BAIL, "delais")], ["douze (12) mois p.1", "trois mois p.2", "trois (03) mois p.2"]);
  // La place donnée est exacte : c'est elle qu'on surligne.
  for (const g of ["dates", "montants", "delais"]) for (const x of V.relever(BAIL, g)) assert.equal(BAIL.pages[x.p][x.b].slice(x.d, x.f), x.t[1]);
  const lettre = document([["Votre bail se termine le 31/08/2026. Le loyer passera à 1 250,50 € puis à $940 par mois.", "Le guichet ouvre de 8 heures à 12 heures 30. Réponse sous 48 heures.", "Your tenancy ends on 31 August 2026, or August 31, 2026."]]);
  assert.deepEqual([...valeurs(lettre, "dates")], ["31/08/2026 p.1", "31 August 2026 p.1", "August 31, 2026 p.1"]);
  assert.deepEqual([...valeurs(lettre, "montants")], ["1 250,50 € p.1", "$940 p.1"]);
  assert.deepEqual([...valeurs(lettre, "delais")], ["48 heures p.1"]);
});

test("un sigle se retrouve par ses initiales ; un mot absent est nommé", () => {
  const decret = document([["Article premier", "Le salaire minimum interprofessionnel garanti est relevé à cinquante-deux mille (52 000) francs CFA.", "Article 2", "Toute infraction expose l’employeur à une amende."]]);
  assert.match(V.chercher(decret, "Quel est le SMIG ?", "fr")[0].t, /52 000/);
  assert.equal(V.chercher(decret, "dinosaure", "fr").length, 0);
  assert.deepEqual([...V.absents(decret, "Où sont les dinosaures ?", "fr")], ["dinosaures"]);
  assert.ok(V.rediger("Résume ce document") && V.rediger("Can you summarise this?") && !V.rediger("Quel est le résultat ?"));
});

test("les titres du document deviennent des sujets à toucher, sans signataires ni lignes abîmées", () => {
  assert.deepEqual([...V.sujets(BAIL)].map((x) => x.nom), ["Objet", "Durée", "Loyer", "Caution", "Charges", "Résiliation"]);
  assert.equal(V.sujets(document([["Un seul paragraphe sans aucun titre, assez long pour être lu comme une phrase."]])).length, 0);
});

test("sur les documents de l'essai, trois passages suffisent presque toujours à trouver la réponse", () => {
  for (const langue of ["fr", "en"]) {
    const c = vm.createContext({ window: {} });
    vm.runInContext(lire(`essai-${langue}.js`), c);
    let trouves = 0, total = 0;
    for (const m of c.window.RAGORIA_ESSAI.metiers) {
      const pages = [], places = [];
      for (const [cle, d] of Object.entries(m.docs)) for (const [p, blocs] of Object.entries(d.p)) {
        const t = [], ids = [];
        for (const b of blocs) {
          if (b[0] === "h") { t.push(b[1]); ids.push(""); }
          else if (b[0] === "p") { t.push(b[2]); ids.push(`${cle}:${p}#${b[1]}`); }
          else for (const l of [["", ...b[1]], ...b[2]]) { t.push(l.slice(1).join(" | ")); ids.push(l[0] && `${cle}:${p}#${l[0]}`); }
        }
        pages.push(t); places.push(ids);
      }
      const d = document(pages);
      for (const f of m.faits.filter((x) => !V.rediger(x.q))) {
        const bons = new Set(f.src.flatMap((s) => s[2].map((id) => `${s[0]}:${s[1]}#${id}`)));
        total++;
        if (V.chercher(d, f.q, langue).some((r) => places[r.p].slice(r.b, r.z + 1).some((id) => bons.has(id)))) trouves++;
      }
    }
    assert.ok(trouves / total >= 0.86, `${langue} : ${trouves} sur ${total}`);
  }
});
