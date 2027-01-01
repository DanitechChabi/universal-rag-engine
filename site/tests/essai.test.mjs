// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Essai sans inscription (ADR-0123) : chaque question posée avec les mots d'un visiteur trouve la bonne page, et une
// question sans réponse dans les documents n'en reçoit jamais une.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import vm from "node:vm";

const SITE = join(dirname(fileURLToPath(import.meta.url)), "..");
const lire = (f) => readFileSync(join(SITE, f), "utf8");
export function charger(langue) {
  const window = {};
  const contexte = vm.createContext({ window });
  vm.runInContext(lire(`essai-${langue}.js`), contexte);
  vm.runInContext(lire("essai.js"), contexte);
  return { E: window.RAGORIA_ESSAI, moteur: window.RagoriaEssai };
}

// Pour chaque métier : [question d'un visiteur, début de la question type attendue] ; null = absente des documents.
const FR = {
  archives: [
    ["qui a eu le marché du dispensaire", "Qui a obtenu"], ["quelle entreprise a construit le dispensaire ?", "Qui a obtenu"],
    ["combien a couté le dispensaire", "Qui a obtenu"], ["dispensaire", "Qui a obtenu"], ["prix du marché en 1998", "Qui a obtenu"],
    ["Qui a obtenu le marché du dispensaire vers 1998", "Qui a obtenu"], ["montant du marche du dispansaire", "Qui a obtenu"],
    ["où se trouve le dossier du dispensaire", "Où est rangé"], ["quelle est la cote du dossier du dispensaire", "Où est rangé"],
    ["dans quel magasin est le dossier du dispensaire", "Où est rangé"],
    ["durée de conservation des marchés publics", "Combien de temps garder"], ["combien d'années garder les marchés publics ?", "Combien de temps garder"],
    ["DUA des marchés publics", "Combien de temps garder"], ["peut-on détruire un dossier de marché public ?", "Combien de temps garder"],
    ["fais la chronologie du dossier", "Retrace"], ["quelles sont les étapes du marché du dispensaire", "Retrace"],
    ["combien d'offres ont été reçues ?", "Combien d’entreprises"], ["combien de temps ont duré les travaux", "Combien de temps ont duré"],
    ["quand le marché a été attribué", "À quelle date"], ["qui a versé les boîtes ?", "Quel service"], ["combien de boîtes", "Combien de boîtes"],
    ["dossier des écoles", "Où est le dossier des écoles"], ["gare routière", "Où est le dossier de la gare"],
    ["on peut jeter les bons de commande ?", "Peut-on éliminer"], ["courrier", "Que faire du courrier"], ["résume ces documents", "Résume"],
    ["Qui était maire en 1998 ?", null], ["quel temps fait-il à Cotonou ?", null], ["quel est le salaire du directeur", null], ["qui est le président de la république", null],
    ["Quel est le nom de l'entreprise qui a gagné le marché ?", "Qui a obtenu"], ["Combien a-t-on payé pour construire le dispensaire ?", "Qui a obtenu"], ["qui est l'attributaire", "Qui a obtenu"],
    ["le dossier du dispensaire est rangé où ?", "Où est rangé"], ["je cherche le dossier du dispensaire de 1998", "Où est rangé"], ["emplacement du dossier dispensaire", "Où est rangé"],
    ["après combien d'années peut-on éliminer un marché public ?", "Combien de temps garder"], ["sort final des marchés publics", "Combien de temps garder"], ["que dit le tableau de gestion", "Que prévoit"],
    ["pourquoi une offre n'a pas été ouverte", "Combien d’entreprises"], ["c'était quoi comme bâtiment ?", "Que devait-on"], ["quand le dossier est arrivé aux archives", "Quel service"],
  ],
  mairie: [
    ["quels papiers pour un acte de naissance", "Quelles pièces"], ["comment obtenir un extrait de naissance ?", "Quelles pièces"],
    ["combien paye une vendeuse au marché", "Combien paie"], ["prix d'un étal", "Combien paie"], ["redevance", "Combien paie"],
    ["budget des écoles", "Quelle somme"], ["étal inoccupé", "Que devient"], ["un étal abandonné devient quoi", "Que devient"],
    ["à quelle heure ferme le marché", "À quelle heure"], ["horaires du marché", "À quelle heure"], ["budget total de la commune", "Quel est le budget"],
    ["pistes rurales", "Combien pour les pistes"], ["combien de voix contre", "Comment le conseil"], ["prix d'une copie d'acte de naissance", "Combien coûte"],
    ["mon frère peut-il retirer mon acte de naissance", "Un proche"], ["date d'entrée en vigueur de l'arrêté", "Depuis quand"], ["resume", "Résume"],
    ["Combien d’habitants compte la commune ?", null], ["comment se marier ?", null], ["numéro de téléphone de la mairie", null],
    ["que faut-il pour avoir une copie de l'acte de naissance ?", "Quelles pièces"], ["je veux un acte de naissance", "Quelles pièces"], ["acte de naissance", "Quelles pièces"], ["c'est combien par jour pour vendre au marché ?", "Combien paie"],
    ["le marché est ouvert le dimanche ?", "À quelle heure"], ["combien d'argent pour réparer les écoles ?", "Quelle somme"], ["quel est le montant du budget 2026", "Quel est le budget"], ["délai pour avoir la copie", "Combien coûte"],
    ["une commerçante absente un mois perd-elle sa place ?", "Que devient"], ["qui a voté contre le budget", "Comment le conseil"],
  ],
  notaire: [
    ["loyer", "Quel est le loyer"], ["combien paie le locataire", "Quel est le loyer"], ["loyer actuel", "Quel est le loyer"],
    ["comment résilier le bail", "Quel préavis"], ["préavis ?", "Quel préavis"], ["pourquoi la vente est bloquée", "Qu’est-ce qui bloque"],
    ["condition suspensive", "Qu’est-ce qui bloque"], ["qu'est-ce qui a changé entre le bail et l'avenant", "Compare"], ["différences bail avenant", "Compare"],
    ["durée du bail", "Combien de temps dure"], ["caution", "Quel est le dépôt"], ["quand payer le loyer", "Quel jour"],
    ["sous-location autorisée ?", "Le locataire peut-il"], ["prix du terrain", "Quel est le prix de la parcelle"], ["acompte", "Quel est l’acompte"],
    ["superficie de la parcelle 214", "Quelle est la surface"], ["date limite titre foncier", "Quelle est la date limite"],
    ["Qui est le voisin de la parcelle 214 ?", null], ["adresse de l'huissier", null], ["régime matrimonial des époux", null],
    ["combien coûte le loyer par mois ?", "Quel est le loyer"], ["le loyer a-t-il augmenté ?", "Quel est le loyer"], ["loyer mensuel", "Quel est le loyer"], ["comment mettre fin au bail ?", "Quel préavis"], ["est-ce que la vente est faite ?", "Qu’est-ce qui bloque"],
    ["quand se termine le bail", "Combien de temps dure"], ["le terrain mesure combien", "Quelle est la surface"], ["que devient l'acompte si le titre n'arrive pas ?", "Quel est l’acompte"], ["quelles sont les clauses modifiées", "Compare"],
  ],
  banque: [
    ["garantie du prêt 2041", "Quelle garantie"], ["chronologie du dossier 2041", "Retrace"], ["faut-il un visa pour ce prêt ?", "Le prêt 2041"],
    ["penalités de retard", "Que se passe-t-il"], ["client en retard", "Que se passe-t-il"], ["montant du prêt", "Quel est le montant"],
    ["combien a emprunté Koffi", "Quel est le montant"], ["taux d'intérêt", "Quel est le taux"], ["durée de remboursement", "Sur quelle durée"],
    ["maximum sans garantie", "Quel est le plafond"], ["délai d'instruction d'un dossier", "En combien de temps"], ["dossier 2044", "Pourquoi le dossier 2044"],
    ["quand les fonds ont été débloqués", "Quand les fonds"], ["avis du comité", "Qu’a décidé"],
    ["Quel est le chiffre d’affaires de Koffi & Fils ?", null], ["combien d'employés a la caisse", null], ["qui est le directeur", null],
    ["combien Koffi a-t-il emprunté ?", "Quel est le montant"], ["qui a signé l'accord ?", null], ["pourquoi le crédit a été accepté", "Qu’a décidé"], ["quelle est la pénalité si le client paie en retard ?", "Que se passe-t-il"],
    ["quel est le taux du crédit 2041", "Quel est le taux"], ["en combien de mois rembourser", "Sur quelle durée"], ["le prêt est-il garanti ?", "Quelle garantie"], ["conformité", "Le prêt 2041"],
  ],
  rh: [
    ["combien de jours de congés j'ai droit", "Combien de jours"], ["nombre de jours de vacances par an", "Combien de jours"], ["congés", "Combien de jours"],
    ["quand poser ses congés", "Quand déposer"], ["combien de temps à l'avance demander un congé", "Quand déposer"], ["télétravail", "Qui a droit"],
    ["travailler à la maison", "Qui a droit"], ["je suis malade", "Que faire"], ["certificat médical", "Que faire"], ["que se passe-t-il après trois retards", "Que risque"],
    ["l'entreprise paie internet ?", "Qui paie"], ["reliquat de congé 2026", "Jusqu’à quand"], ["combien d'absents en août", "Combien de personnes"], ["jour de présence obligatoire", "Quel jour"],
    ["Quel est le salaire du directeur ?", null], ["quel est le montant de la prime de fin d'année", null], ["où est la cantine", null],
    ["j'ai deux ans d'ancienneté, combien de congés ?", "Combien de jours"], ["puis-je travailler depuis chez moi", "Qui a droit"], ["je suis en retard au travail", "Que risque"], ["quel délai pour envoyer le certificat médical", "Que faire"],
    ["on peut partir à trois en août ?", "Combien de personnes"], ["l'ordinateur est-il fourni ?", "Qui paie"], ["combien de jours de télétravail par semaine", "Qui a droit"],
  ],
  ong: [
    ["combien de forages sont faits", "Combien de forages"], ["forages restants", "Combien de forages"], ["budget formation restant", "Combien reste-t-il pour la formation"],
    ["date du prochain rapport", "Quand faut-il"], ["faut-il des devis pour un achat", "À partir de quel"], ["part de la fondation", "Quelle part"],
    ["combien donne le bailleur", "Quelle part"], ["budget total du projet", "Quel est le budget"], ["fin du projet", "Quand se termine"],
    ["nombre de personnes formées", "Combien de personnes"], ["transport", "Combien reste-t-il pour le transport"], ["pourquoi les forages sont en retard", "Pourquoi certains"],
    ["Qui préside la Fondation Rivages ?", null], ["quel est le nom du village", null], ["salaire du chef de projet", null],
    ["où en sont les forages ?", "Combien de forages"], ["combien d'argent reste-t-il pour former les villageois", "Combien reste-t-il pour la formation"], ["quand envoyer le rapport au bailleur", "Quand faut-il"], ["qui finance le projet ?", "Quelle part"],
    ["jusqu'à quand dure le projet", "Quand se termine"], ["combien de villageois formés", "Combien de personnes"], ["règle pour les achats", "À partir de quel"],
  ],
  ecole: [
    ["combien pour la 4ème", "Combien coûte une année en 4e"], ["frais de la classe de 3e", "Combien coûte une année en 4e"], ["prix d'une année en sixième", "Combien coûte une année en 6e"], ["terminale c'est combien", "Combien coûte une année en terminale"],
    ["quels sont vos tarifs", "Quels sont les frais"], ["scolarité", "Quels sont les frais"], ["on peut payer en plusieurs fois ?", "En combien de fois"], ["payer par tranches", "En combien de fois"],
    ["mon fils a été absent trois fois, que risque-t-il", "Que se passe-t-il"], ["convocation des parents pour absence", "Que se passe-t-il"], ["comment justifier l'absence de ma fille", "Comment justifier"], ["mot d'excuse pour une absence", "Comment justifier"],
    ["téléphone confisqué", "Un élève peut-il"], ["portable en classe", "Un élève peut-il"], ["date de remise des bulletins", "Quand les bulletins"], ["bulletin", "Quand les bulletins"],
    ["à quelle heure ferme-t-on le portail", "À quelle heure"], ["mon enfant arrive en retard", "À quelle heure"], ["cours de maths", "Y a-t-il"], ["y a-t-il école le samedi", "Y a-t-il"],
    ["moyenne pour passer en classe supérieure", "Quelle moyenne"], ["faut-il redoubler", "Quelle moyenne"], ["résumé", "Résume"],
    ["Qui est le proviseur ?", null], ["y a-t-il une cantine", null], ["date des vacances de Pâques", null], ["quelle note a eue Fatou", null], ["nom du professeur de physique", null],
  ],
  sante: [
    ["coupure d'électricité", "Que faire si le courant"], ["délestage", "Que faire si le courant"], ["que fait-on quand il n'y a plus de courant", "Que faire si le courant"], ["le groupe ne démarre pas", "Que faire si le courant"],
    ["qui prévenir si ça dure", "Qui appeler"], ["le technicien vient en combien de temps", "Qui appeler"], ["délai d'intervention du prestataire", "Qui appeler"],
    ["température du frigo", "À quelle température"], ["à combien de degrés garder les vaccins", "À quelle température"], ["chaîne du froid", "À quelle température"],
    ["date du prochain entretien", "Quand le groupe"], ["révision du groupe électrogène", "Quand le groupe"], ["le frigo est trop chaud", "Que faire si le réfrigérateur"], ["faut-il jeter les flacons", "Que faire si le réfrigérateur"],
    ["autonomie du groupe", "Combien de temps"], ["réservoir plein", "Combien de temps"], ["prix du contrat", "Combien coûte"], ["forfait annuel", "Combien coûte"],
    ["combien de fois par jour noter la température", "Combien de fois"], ["le bloc opératoire est-il prioritaire ?", "Quels services"], ["salle d'accouchement", "Quels services"], ["résumer", "Résume"],
    ["quel traitement contre le paludisme", null], ["combien de lits avez-vous", null], ["nom du directeur de la clinique", null], ["prix d'une consultation", null],
  ],
};

const EN = {
  archives: [
    ["who got the health centre contract", "Who won"], ["which company built the health centre?", "Who won"], ["how much did the health center cost", "Who won"],
    ["price of the contract in 1998", "Who won"], ["amount of the health cenre contract", "Who won"], ["health centre", "Who won"], ["who is the contractor", "Who won"],
    ["where is the health centre file", "Where is the health"], ["reference code of the health centre file", "Where is the health"], ["i'm looking for the health centre file from 1998", "Where is the health"], ["which box is the health centre contract in", "Where is the health"],
    ["how many years should public contracts be kept", "How long should"], ["retention period for public contracts", "How long should"], ["can we destroy a public contract file?", "How long should"],
    ["give me the timeline of the file", "Retrace"], ["history of the health centre contract", "Retrace"], ["how many bids were received", "How many companies"], ["why was one bid not opened", "How many companies"],
    ["how long did construction take", "How long did"], ["when was the contract awarded", "On what date"], ["who transferred the boxes to the archives", "Which department"], ["how many boxes", "How many boxes"],
    ["schools file", "Where is the schools"], ["bus station", "Where is the bus"], ["can we throw away purchase orders?", "Can purchase"], ["ordinary letters", "What should be done"], ["summarize these documents", "Summarise"], ["what does the schedule say", "What does the retention"],
    ["Who was the mayor in 1998?", null], ["what is the weather in Cotonou?", null], ["what is the director's salary", null], ["who is the president", null],
  ],
  mairie: [
    ["what papers do I need for a birth certificate", "What is needed"], ["how do I get a copy of a birth certificate?", "What is needed"], ["birth certificate", "What is needed"], ["documents required for a birth certificate", "What is needed"],
    ["price of a stall", "How much does a market"], ["how much does a trader pay at the market", "How much does a market"], ["market fee", "How much does a market"], ["budget for schools", "How much is planned"], ["money to repair the schools", "How much is planned"],
    ["empty stall", "What happens"], ["what if my stall is unused for a month", "What happens"], ["what time does the market close", "What time"], ["is the market open on sunday", "What time"], ["market opening hours", "What time"],
    ["total budget of the town", "What is the town"], ["rural roads", "How much for rural"], ["how many votes against", "How did the council"], ["price of a birth certificate copy", "How much does the copy"], ["how long to get the copy", "How much does the copy"],
    ["can my brother collect my birth certificate", "Can a relative"], ["when did the by-law come into force", "Since when"], ["summary", "Summarise"],
    ["How many people live in the town?", null], ["how do I get married?", null], ["phone number of the town hall", null],
  ],
  notaire: [
    ["rent", "What is the rent"], ["how much rent does the tenant pay", "What is the rent"], ["has the rent increased?", "What is the rent"], ["monthly rent", "What is the rent"], ["how to terminate the lease", "How much notice"], ["notice period", "How much notice"],
    ["why is the sale blocked", "What is holding"], ["is the land title issued?", "What is holding"], ["what changed between the lease and the amendment", "Compare"], ["differences between the lease and the amendment", "Compare"],
    ["how long is the lease", "How long does"], ["when does the lease expire", "How long does"], ["tenant deposit", "What is the lease deposit"], ["when is the rent due", "What day"], ["is subletting allowed?", "Can the tenant"],
    ["price of the land", "What is the price"], ["how much does the plot cost", "What is the price"], ["how much does the buyer pay in advance", "How much does the buyer"], ["size of plot 214", "What is the area"], ["deadline for the title", "What is the deadline"], ["summarize", "Summarise"],
    ["Who owns the plot next to number 214?", null], ["address of the bailiff", null], ["are the spouses married under joint property", null],
  ],
  banque: [
    ["collateral for loan 2041", "What collateral"], ["is the loan secured?", "What collateral"], ["timeline of file 2041", "Retrace"], ["is compliance sign-off needed", "Does loan 2041"], ["late payment penalty", "What happens"], ["what if the client pays late", "What happens"],
    ["loan amount", "How much is the loan"], ["how much did Koffi borrow", "How much is the loan"], ["interest rate", "What is the interest"], ["repayment period", "Over what"], ["how many months to repay", "Over what"], ["maximum loan without collateral", "What is the limit"],
    ["how long to process an application", "How long does it"], ["file 2044", "Why is file"], ["when was the money released", "When were"], ["what did the committee say", "What did the committee"], ["was the loan approved by the committee", "What did the committee"],
    ["What is the yearly turnover of Koffi & Fils?", null], ["how many employees work there", null], ["who is the director", null],
  ],
  rh: [
    ["how many days of leave am I entitled to", "How many days"], ["holidays per year", "How many days"], ["annual leave", "How many days"], ["when do I ask for leave", "When should"], ["how far in advance should I request leave", "When should"],
    ["can I work from home", "Who can work"], ["remote work", "Who can work"], ["how many days of remote work per week", "Who can work"], ["I am ill", "What should I do"], ["medical certificate", "What should I do"], ["what happens if I am late three times", "What happens after"],
    ["does the company pay for internet", "Who pays"], ["is a laptop provided?", "Who pays"], ["leftover days from 2026", "Until when"], ["how many people can be away in July", "How many people"], ["which day is attendance mandatory", "Which day"], ["overview", "Summarise"],
    ["What is the director's salary?", null], ["how much is the year-end bonus", null], ["where is the canteen", null],
  ],
  ong: [
    ["how many boreholes are finished", "How many boreholes"], ["boreholes remaining", "How many boreholes"], ["training budget left", "How much is left for training"], ["how much money is left to train villagers", "How much is left for training"],
    ["when do we send the report", "When is the next"], ["report deadline", "When is the next"], ["do we need quotes to buy something", "Above what"], ["purchase rule", "Above what"], ["what does the donor pay", "What share"], ["percentage funded by the foundation", "What share"],
    ["total cost of the project", "What is the project"], ["project end date", "When does the project"], ["how many villagers were trained", "How many people"], ["fuel", "How much is left for transport"], ["why are the boreholes late", "Why are some"], ["summarise", "Summarise"],
    ["Who chairs the Rivages Foundation?", null], ["name of the village", null], ["project manager salary", null],
  ],
  ecole: [
    ["how much is year 10", "How much does Year 9"], ["cost of year 8", "How much does Year 7"], ["price for year 13", "How much does Year 12"], ["tuition", "What are the school fees"], ["registration fee", "What are the school fees"],
    ["can we pay in instalments", "How many instalments"], ["my son was absent three times", "What happens after"], ["do you call the parents after missed days", "What happens after"], ["how to justify an absence", "How do you explain"],
    ["phone confiscated", "Can pupils"], ["are mobiles allowed in class", "Can pupils"], ["date of the school reports", "When are school reports"], ["when do we get the grades", "When are school reports"],
    ["what time do you close the gate", "What time"], ["my daughter is late", "What time"], ["maths lessons", "Is there a support"], ["saturday class", "Is there a support"], ["minimum average to pass", "What mark"], ["overview", "Summarise"],
    ["Who is the head teacher?", null], ["is there a canteen", null], ["when are the Easter holidays", null], ["name of the physics teacher", null],
  ],
  sante: [
    ["power outage", "What do we do"], ["the electricity is out", "What do we do"], ["generator does not start", "What do we do"], ["who should I call at night", "Who do we call"], ["technician phone", "Who do we call"],
    ["fridge temperature", "What temperature"], ["how many degrees for vaccines", "What temperature"], ["cold chain", "What temperature"], ["next maintenance visit", "When is the next"], ["when is the generator serviced", "When is the next"],
    ["the fridge is too hot", "What if the fridge"], ["should we discard the vials", "What if the fridge"], ["fuel tank", "How long does"], ["price of the contract", "How much does maintenance"], ["yearly fee", "How much does maintenance"],
    ["how often do we check the fridge", "How often"], ["is the operating theatre a priority", "Which rooms"], ["delivery room", "Which rooms"], ["summary", "Summarise"],
    ["which treatment for malaria", null], ["how many beds do you have", null], ["name of the director", null],
  ],
};

for (const [langue, cas] of [["fr", FR], ["en", EN]]) {
  if (!existsSync(join(SITE, `essai-${langue}.js`))) continue;
  const { E, moteur } = charger(langue);
  // Le moteur tourne dans un autre contexte : une copie rend ses objets comparables.
  const chercher = (m, q) => JSON.parse(JSON.stringify(moteur.chercher(m, q, langue)));
  const trouve = (id, q) => chercher(E.metiers.find((m) => m.id === id), q);

  test(`essai (${langue}) : chaque question proposée trouve sa propre réponse, la dernière n'en a pas`, () => {
    for (const m of E.metiers) {
      for (const f of m.faits) assert.equal(trouve(m.id, f.q).fait?.q, f.q, `${m.id} : ${f.q}`);
      assert.deepEqual(trouve(m.id, m.hors), { hors: true }, `${m.id} : ${m.hors}`);
      assert.deepEqual(Array.from(m.faits).filter((f) => f.s).map((f) => f.s).sort(), [1, 2, 3, 4], m.id);
    }
  });

  test(`essai (${langue}) : les mots d'un visiteur, fautes de frappe comprises`, () => {
    const fautes = [];
    for (const [id, l] of Object.entries(cas)) for (const [q, attendu] of l) {
      const r = trouve(id, q).fait?.q ?? null;
      if (attendu === null ? r !== null : !r?.startsWith(attendu)) fautes.push(`${id} · « ${q} » → ${r ?? "rien"} (attendu : ${attendu ?? "rien"})`);
    }
    assert.deepEqual(fautes, []);
  });

  test(`essai (${langue}) : une question d'un autre métier ne reçoit pas de réponse au hasard`, () => {
    // Une réponse prise ailleurs serait fausse : on accepte peu de rencontres, et on les connaît.
    let total = 0; const rencontres = [];
    for (const [id, l] of Object.entries(cas)) for (const autre of E.metiers) if (autre.id !== id) for (const [q, attendu] of l) {
      if (!attendu || q.split(" ").length < 4) continue;
      total++;
      const r = chercher(autre, q).fait;
      if (r) rencontres.push(`${id} → ${autre.id} · « ${q} » → ${r.q}`);
    }
    assert.ok(rencontres.length / total < 0.08, `${rencontres.length} sur ${total}\n${rencontres.join("\n")}`);
  });

  test(`essai (${langue}) : passages cités, chiffres et renvois existent dans les documents`, () => {
    const milliers = langue === "en" ? /(\d),(?=\d{3})/g : /(\d)[ \u00a0](?=\d{3})/g;
    const chiffres = (s) => s.replace(/\[\d\]/g, "").replace(milliers, "$1").match(/\d+(?:[.,]\d+)?/g) ?? [];
    for (const m of E.metiers) for (const f of m.faits) {
      const tout = [f.r, ...(f.l ?? []).flat(), ...(f.m ?? []).flat()].join(" ");
      const renvois = new Set([...tout.matchAll(/\[(\d)\]/g)].map((x) => +x[1]));
      assert.deepEqual([...renvois].sort(), Array.from(f.src, (_, i) => i + 1), `${m.id} · ${f.q} : renvois`);
      let source = "";
      const titres = (doc, page) => m.docs[doc].p[page].filter((b) => b[0] === "h").map((b) => b[1]).join(" ");
      for (const [doc, page, ids] of f.src) {
        const blocs = m.docs[doc]?.p[page];
        assert.ok(blocs, `${m.id} · ${f.q} : page ${page} de ${doc}`);
        source += ` ${titres(doc, page)}`;
        for (const id of ids) {
          const p = blocs.find((b) => b[0] === "p" && b[1] === id)?.[2] ?? blocs.filter((b) => b[0] === "t").flatMap((b) => b[2]).find((l) => l[0] === id)?.slice(1).join(" | "); // deux nombres voisins ne se lisent pas comme un seul
          assert.ok(p, `${m.id} · ${f.q} : passage ${id}`);
          source += ` ${p}`;
        }
      }
      // Tout nombre d'une réponse vient du passage surligné, sauf un calcul annoncé (« 9 000 000 prévus, 6 500 000 déjà dépensés »).
      const connus = new Set(chiffres(source));
      const calcules = chiffres(f.r).filter((n) => !connus.has(n) && !f.q.includes(n));
      assert.ok(calcules.length <= (f.calc ? 1 : 0), `${m.id} · ${f.q} : ${calcules} absent du passage cité`);
    }
  });

  test(`essai (${langue}) : bonjour, question vide, question sur Ragoria, texte hostile`, () => {
    const m = E.metiers[0];
    assert.deepEqual(chercher(m, langue === "en" ? "Hello" : "Bonjour"), { bonjour: true });
    assert.deepEqual(chercher(m, "  ? "), { hors: true });
    assert.deepEqual(chercher(m, "ragoria"), { maison: true });
    assert.deepEqual(chercher(m, "<img src=x onerror=alert(1)>".repeat(5)), { hors: true });
    assert.doesNotMatch(moteur.vueCarte({ ...m, lieu: "<b onclick=x>\"" }, langue), /<b onclick/);
  });
}
