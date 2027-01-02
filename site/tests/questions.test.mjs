// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// « Posez votre question sur Ragoria » (ADR-0128) : chaque réponse s'appuie sur une phrase du site, et le site dit quand il ne sait pas.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { BANQUE } from "./banque-questions.mjs";

const SITE = join(dirname(fileURLToPath(import.meta.url)), "..");
const lire = (f) => readFileSync(join(SITE, f), "utf8");
function charger(langue) {
  const window = {};
  const c = vm.createContext({ window });
  for (const f of [`essai-${langue}.js`, "essai.js", `questions-${langue}.js`, "questions.js"]) vm.runInContext(lire(f), c);
  const Q = window.RAGORIA_QUESTIONS, R = window.RagoriaQuestions;
  return { Q, R, reponse: (q) => { const l = R.chercher(Q, q); return R.sure(l) ? l[0].f.q : null; } };
}
const ENTITES = { "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&nbsp;": " ", "&#39;": "'" };
const net = (s) => s.replace(/[\u00a0\u202f]/g, " ").replace(/\s+/g, " ").trim();
/** Les blocs de texte d'une page, balises de mise en forme retirées : une phrase coupée par <b> reste entière. */
function blocs(chemin) {
  const h = lire(`${chemin.slice(1)}index.html`), corps = h.slice(h.indexOf("<main"), h.indexOf("</main>"));
  return corps.replace(/<(svg|script|style)[\s\S]*?<\/\1>/g, "").replace(/<\/?(?:b|strong|em|i|a|span|mark|wbr)\b[^>]*>/g, "").split(/<[^>]+>/).map((t) => net(t.replace(/&\w+;|&#39;/g, (e) => ENTITES[e] ?? e))).filter(Boolean);
}

for (const langue of ["fr", "en"]) {
  const { Q, R, reponse } = charger(langue);

  test(`${langue} : chaque réponse cite une phrase qui est vraiment sur le site`, () => {
    for (const f of Q.fiches) {
      const [chemin, nom, phrase, ancre] = f.s;
      assert.ok(chemin.endsWith("/") && existsSync(join(SITE, chemin.slice(1), "index.html")), `${f.q} : ${chemin}`);
      assert.ok(blocs(chemin).some((b) => b.includes(net(phrase))), `${f.q} : « ${phrase} » n’est pas sur ${chemin}`);
      if (ancre) assert.ok(lire(`${chemin.slice(1)}index.html`).includes(`id="${ancre}"`), `${f.q} : #${ancre}`);
      assert.ok(nom && f.r.length < 260, `${f.q} : réponse trop longue (${f.r.length})`);
    }
  });

  test(`${langue} : chaque question proposée trouve sa réponse`, () => {
    for (const f of Q.fiches) assert.equal(reponse(f.q), f.q);
    const idees = lire(langue === "en" ? "en/index.html" : "index.html").match(/<p class="fq-idees">([\s\S]*?)<\/p>/)[1];
    assert.equal([...idees.matchAll(/data-q="([^"]+)">/g)].map(([, q]) => assert.equal(reponse(q), q)).length, 3);
  });

  test(`${langue} : l’adresse ouvre la phrase`, () => {
    const f = Q.fiches.find((x) => x.s[0].includes("securite"));
    const u = new URL(R.adresse(f.s, true), "https://ragoria.vercel.app");
    assert.ok(u.hash.startsWith("#:~:text=") && !u.hash.slice(9).includes("-"), u.hash);
    assert.equal(decodeURIComponent(u.hash.slice(9)), f.s[2]);
    assert.ok(!R.adresse(f.s, false).includes(":~:"));
  });
}

test("des questions comme on les tape", () => {
  const { reponse } = charger("fr"), attendu = [
    ["C'est combien ?", "Combien ça coûte ?"], ["ça coute cher ?", "Est-ce cher ?"], ["c’est trop cher pour nous", "Est-ce cher ?"], ["tu es un robot ?", "Êtes-vous une vraie personne ?"], ["je dois convaincre mon directeur", "Comment en parler à ma direction ?"], ["pourquoi vous choisir", "Pourquoi choisir Ragoria ?"], ["qu’est ce que je gagne", "Combien de temps peut-on gagner ?"], ["prix", "Combien ça coûte ?"],
    ["je peux payer avec MTN momo ?", "Comment payer ?"], ["comment ca marche", "Ragoria, c’est quoi ?"], ["mes fichiers sont ils en sécurité", "Mes documents sortent-ils de chez moi ?"],
    ["mon patron peut il voir mes documents", "Un collègue peut-il voir mes documents ?"], ["ça marche sur un macbook", "Ça marche sur Mac ?"], ["sur iphone ?", "Y a-t-il une application pour iPhone ?"],
    ["windows bloque l'installation", "Windows dit qu’il a protégé mon ordinateur, que faire ?"], ["les vieux registres manuscrits", "Et si mes documents sont en papier ?"], ["est ce que l'ia invente", "Invente-t-il des réponses ?"],
    ["difference avec chatgtp", "Quelle différence avec ChatGPT ?"], ["on utilise m files", "Est-ce compatible avec M-Files ?"], ["je suis avocat", "Est-ce utile à un notaire ou un avocat ?"],
    ["je travaille dans une mairie", "Est-ce utile à une mairie ou une administration ?"], ["numero whatsapp", "Comment vous contacter ?"], ["vous etes ou", "Qui a créé Ragoria ?"],
    ["combien de documents maximum", "Quelles sont les limites du forfait gratuit ?"], ["il faut combien de Go", "Quel ordinateur faut-il ?"], ["ma connexion est lente", "Ça marche sans Internet ?"],
    ["est ce que l ia peut inventer", "Invente-t-il des réponses ?"], ["comment on l'utilise", "Est-ce difficile à utiliser ?"], ["je ne suis pas informaticien", "Est-ce difficile à utiliser ?"],
    ["mes documents sont dans des cartons", "Et si mes documents sont en papier ?"], ["est-ce que vous vendez mes données", "Que faites-vous de mes données personnelles ?"], ["quelle taille fait l'application", "Comment installer Ragoria ?"],
    ["tarif étudiant", "Combien ça coûte ?"], ["hôpital", "Est-ce utile à une clinique ou un centre de santé ?"], ["je dirige une école", "Est-ce utile à une école ou une université ?"], ["reconnaissance vocale", "Ça marche sur téléphone ?"], ["je veux parler à quelqu'un", "Comment vous contacter ?"],
    ["je peux essayer avec mon propre document ?", "Puis-je essayer avec un document à moi ?"], ["tester avec mes fichiers à moi", "Puis-je essayer avec un document à moi ?"],
    ["on est 12 dans le bureau", "Peut-on l’installer pour toute une équipe ?"], ["combien de temps ca prend pour installer", "Comment installer Ragoria ?"],
    ["comment le désinstaller", "Comment désinstaller Ragoria ?"], ["le controle intelligent des apps bloque ragoria", "Le contrôle intelligent des applications bloque Ragoria, que faire ?"], ["supprimer mes informations", "Comment supprimer mes informations ?"],
  ];
  for (const [q, r] of attendu) assert.equal(reponse(q), r, q);
  const en = charger("en").reponse;
  for (const [q, r] of [["how much", "How much does it cost?"], ["is my data safe", "Do my documents leave my premises?"], ["does it work with m-files", "Is it compatible with M-Files?"], ["excel files", "Which files can it read?"], ["who are you", "Who made Ragoria?"], ["what is it", "What is Ragoria?"], ["is it in english", "Which languages does it speak?"]]) assert.equal(en(q), r, q);
});

test("argent, licence et aide : les questions qu’on pose après l’achat", () => {
  const fr = charger("fr").reponse, en = charger("en").reponse;
  for (const [q, a] of [["annuler mon abonnement", "La licence se renouvelle-t-elle toute seule ?"], ["est-ce que je peux arrêter", "La licence se renouvelle-t-elle toute seule ?"], ["remboursement", "Puis-je être remboursé ?"], ["je veux être remboursée", "Puis-je être remboursé ?"],
    ["ma licence expire bientot", "Que se passe-t-il quand la licence expire ?"], ["j’ai besoin d’aide", "Comment obtenir de l’aide ?"], ["vous faites des factures ?", "Peut-on avoir un devis ou une facture ?"], ["il me faut un devis", "Peut-on avoir un devis ou une facture ?"]]) assert.equal(fr(q), a, q);
  for (const [q, a] of [["refund", "Can I get a refund?"], ["cancel my subscription", "Does the licence renew by itself?"], ["I need help", "How do I get help?"], ["can I have an invoice", "Can I get a quote or an invoice?"]]) assert.equal(en(q), a, q);
});

test("quand le site n’en parle pas, il ne répond pas à côté", () => {
  const { reponse } = charger("fr"), en = charger("en").reponse;
  for (const q of ["Quel temps fait-il à Cotonou ?", "Qui est le président du Bénin ?", "recette de la sauce gombo", "peut il traduire en fon", "ça existe depuis quand", "???", ""]) assert.equal(reponse(q), null, q);
  for (const q of ["weather in paris", "who is the president", "???"]) assert.equal(en(q), null, q);
});

test("la banque des vraies questions : chacune trouve la réponse attendue, le conseil, l’équipe ou l’IA", () => {
  const A = lire("assistant.js"), conseil = {};
  conseil.window = conseil;
  vm.runInNewContext(lire("conseil.js"), conseil);
  const ecarts = [];
  for (const l of ["fr", "en"]) {
    const { reponse } = charger(l), motifs = ["PERSONNE", "ACHAT", "POLI"].map((n) => A.match(new RegExp(`var ${n} = [\\s\\S]*?;\\n`))[0]).join("");
    const { PERSONNE, ACHAT, POLI } = vm.runInNewContext(`(function () { var EN = ${l === "en"}; ${motifs} return { PERSONNE, ACHAT, POLI }; })()`);
    for (const [attendu, questions] of Object.entries(BANQUE[l])) for (const q of questions) {
      const r = PERSONNE.test(q) || ACHAT.test(q) ? "equipe" : conseil.RagoriaConseil.comprendre(q) ? "conseil" : reponse(q.replace(POLI, "") || q) ?? "ia";
      if (r !== attendu) ecarts.push(`${l} : « ${q} » → ${r}, attendu ${attendu}`);
    }
  }
  assert.deepEqual(ecarts, []);
});
