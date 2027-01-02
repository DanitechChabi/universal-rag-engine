// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La page « Assistance » (ADR-0135) : poser sa question, réparer soi-même, écrire à une personne, suivre sa demande.
// Chaque panne vient de docs/GUIDE-DEPANNAGE.md ; les boutons cités existent dans l'application (apps/web/src/i18n.ts).
import { PRENOM, ico } from "./gabarit.mjs";

const SCENES = [
  '<svg class="scene scene-g" viewBox="0 0 150 104" aria-hidden="true" focusable="false"><path class="s plein" pathLength="1" d="M22 22h106v18a11 11 0 0 0 0 22v20H22V62a11 11 0 0 0 0-22z"/><path class="s dash" pathLength="1" d="M96 26v52"/><path class="s or" pathLength="1" d="M38 44h42"/><path class="s" pathLength="1" d="M38 58h28"/><path class="s or" pathLength="1" d="M100 53l5 5 8-11"/></svg>',
  '<svg class="scene scene-g" viewBox="0 0 150 104" aria-hidden="true" focusable="false"><path class="s plein" pathLength="1" d="M34 62a15 15 0 1 1 22 0c11 3 17 11 18 24H16c1-13 7-21 18-24z"/><path class="s plein" pathLength="1" d="M82 16c13-4 36-4 48 1 6 5 6 26 0 31-8 4-20 4-28 4l-13 11 2-12c-12-2-15-28-9-35z"/><path class="s or" pathLength="1" d="M95 28h24"/><path class="s" pathLength="1" d="M95 39h15"/></svg>',
  '<svg class="scene scene-g" viewBox="0 0 150 104" aria-hidden="true" focusable="false"><path class="s plein" pathLength="1" d="M38 52a37 37 0 1 0 74 0a37 37 0 1 0-74 0"/><path class="s or" pathLength="1" d="M58 53l12 13 23-27"/><path class="s" pathLength="1" d="M122 16l6-8M130 26l10-3M22 82l-9 5"/></svg>',
];

const C = {
  fr: {
    titre: "Assistance Ragoria : une réponse tout de suite, puis une personne",
    description: "Posez votre question, réparez une panne courante ou écrivez à une personne de l’équipe. Réponse sous 24 heures, avec un lien pour suivre votre demande.",
    pour: "Assistance", h1: "Dites-nous ce qui bloque",
    lead: `${PRENOM}, l’assistante IA, répond tout de suite et montre la page où c’est écrit. Si elle ne suffit pas, une personne de l’équipe vous répond sous 24 heures.`,
    poser: `Demander à ${PRENOM}`, personne: "Écrire à l’équipe",
    suivi: "Votre demande",
    pannes: "Les pannes courantes, et comment les régler", pannesSous: "Ouvrez celle qui ressemble à la vôtre. Les mots en gras sont écrits tels quels dans Ragoria.",
    groupes: [
      ["Ouvrir Ragoria", "i-windows", "installation", [
        ["Windows dit qu’il a protégé l’ordinateur", ["C’est le message habituel pour un logiciel récent. <a class=\"link\" href=\"/installer/#windows-3\">L’étape 3 de l’installation</a> montre les deux boutons à toucher."]],
        ["La fenêtre ne s’ouvre plus", ["Cherchez l’icône de Ragoria en bas à droite de l’écran, près de l’heure, puis touchez <b>Ouvrir</b>.", "Rien ne vient ? Dans le même menu, <b>En cas de souci</b>, puis <b>Redémarrer Ragoria</b>."]],
        ["Ragoria propose de remettre une sauvegarde", ["Acceptez. Une coupure de courant a abîmé sa mémoire : il revient au jour indiqué, puis relit seul les fichiers ajoutés depuis.", "Vos documents, eux, n’ont pas bougé."]],
      ]],
      ["Vos documents", "i-file", "documents", [
        ["Un document n’a pas été lu", ["Dans <b>Documents</b>, gardez seulement ceux en <b>Échec</b>. La raison est écrite à côté du nom.", "Un mot de passe ? Enregistrez une copie sans mot de passe dans le même dossier.", "Un vieux fichier .doc ou .xls ? Enregistrez-le dans le format Word ou Excel d’aujourd’hui.", "Puis touchez <b>Relire</b>, appelé <b>Réindexer</b> dans la version 0.4."]],
        ["Le texte d’un scan manque ou se lit mal", ["Numérisez la page de nouveau, bien droite et bien contrastée, à 300 points par pouce.", "Remplacez le fichier dans son dossier : Ragoria le relit."]],
        ["Un fichier ajouté ou modifié n’apparaît pas", ["Ragoria repasse dans vos dossiers de lui-même. Pour ne pas attendre, ouvrez <b>Connecteurs</b> et touchez <b>Synchroniser</b>."]],
        ["Un dossier est dit « introuvable »", ["Une clé, un disque ou l’ordinateur qui partage ce dossier n’est plus là. Rebranchez-le ou rallumez-le.", "La lecture reprend seule. Aucun document n’a été retiré en attendant."]],
        ["Des fichiers OneDrive ne sont pas lus", ["Ils sont restés en ligne. Faites un clic droit sur leur dossier, puis choisissez <b>Toujours conserver sur cet appareil</b>."]],
      ]],
      ["Les réponses", "i-chat", "reponses", [
        ["Ragoria dit que les documents ne permettent pas de répondre", ["Regardez dans <b>Documents</b> si le bon fichier est bien lu, et si vous avez le droit de l’ouvrir.", "Reposez la question avec un mot du document : un nom, une date, un numéro de dossier."]],
        ["La réponse met longtemps à venir", ["Avec l’IA installée sur l’ordinateur, tout dépend de la mémoire. Fermez les programmes dont vous ne vous servez pas.", "L’IA en ligne répond plus vite : <b>Administration</b>, puis <b>Intelligence artificielle</b>."]],
        ["La limite du jour est atteinte", ["Le compteur de l’IA en ligne repart chaque nuit. La recherche dans vos documents continue de marcher."]],
        ["La réponse ne dit pas la même chose que la page", ["Fiez-vous à la page. Touchez ensuite le pouce vers le bas sous la réponse, pour la signaler."]],
        ["Le micro reste muet", ["Touchez le cadenas à côté de l’adresse, puis autorisez le micro.", "Sous Windows, vérifiez aussi <b>Paramètres</b>, <b>Confidentialité</b>, <b>Microphone</b>."]],
      ]],
      ["Votre compte", "i-key", "connexion", [
        ["Vous avez oublié votre mot de passe", ["Sur l’écran d’entrée, touchez <b>Mot de passe oublié ?</b>", "Ce lien n’y est pas ? Votre administrateur peut créer un code à usage unique. Vous choisissez ensuite vous-même le nouveau mot de passe."]],
        ["Le compte est verrouillé", ["Plusieurs mots de passe faux l’ont fermé pour quelques minutes. Attendez, puis réessayez."]],
        ["Google répond qu’aucun compte n’est associé", ["Votre administrateur doit d’abord créer votre compte avec cette même adresse. Ragoria n’en crée pas tout seul."]],
      ]],
      ["Votre licence", "i-shield", "licence", [
        ["Activer une licence", ["Ouvrez <b>Administration</b>, <b>Licence</b>, puis <b>Activer une licence</b> et choisissez le fichier reçu.", "Refusée ? Le nom de votre organisation dans Ragoria doit être, lettre pour lettre, celui de la licence."]],
        ["Le fichier de licence est perdu", ["Ouvrez le lien gardé après le paiement : il s’y télécharge de nouveau.", "Plus de lien ? Écrivez-nous avec l’adresse électronique utilisée à l’achat."]],
        ["La licence est arrivée à sa fin", ["Ragoria continue de chercher et de répondre avec l’IA de votre ordinateur. Seule l’IA en ligne s’arrête.", "Renouvelez quand vous voulez : les jours déjà payés ne sont pas perdus."]],
      ]],
    ],
    toujours: "Toujours bloqué ?",
    apres: "Ce qui se passe après votre message",
    etapes: [
      ["Vous recevez un numéro", "Il s’affiche aussitôt, avec l’heure limite de notre réponse et un lien pour suivre."],
      ["Une personne lit et répond", "Par courriel ou sur WhatsApp, comme vous préférez, sous 24 heures."],
      ["Vous dites si c’est réglé", "Sinon, vous écrivez à la suite. Rien n’est à redire depuis le début."],
    ],
    vite: "Pour que la réponse vienne vite",
    cartes: [
      ["i-list", "À nous dire", "Ce que vous faisiez, le message exact à l’écran, et depuis quand."],
      ["i-gear", "À vérifier", "La version de Ragoria : <b>Paramètres</b>, <b>Cet ordinateur</b>, <b>Pour le dépannage</b>."],
      ["i-lock", "À garder pour vous", "Votre mot de passe, vos clés et vos documents confidentiels. Nous ne les demandons jamais."],
    ],
    sansScript: "Écrivez-nous à",
  },
  en: {
    titre: "Ragoria support: an answer right away, then a person",
    description: "Ask your question, fix a common problem or write to a person on the team. We reply within 24 hours, with a link to follow your request.",
    pour: "Support", h1: "Tell us what is stopping you",
    lead: `${PRENOM}, the AI assistant, answers right away and shows the page where it is written. If that is not enough, a person on the team replies within 24 hours.`,
    poser: `Ask ${PRENOM}`, personne: "Write to the team",
    suivi: "Your request",
    pannes: "Common problems, and how to fix them", pannesSous: "Open the one that looks like yours. Ragoria’s screens are in French: each button is given as it appears, with its meaning.",
    groupes: [
      ["Opening Ragoria", "i-windows", "installation", [
        ["Windows says it protected the computer", ["This is the usual message for recent software. <a class=\"link\" href=\"/en/installer/#windows-3\">Step 3 of the installation</a> shows the two buttons to click."]],
        ["The window no longer opens", ["Look for the Ragoria icon at the bottom right of the screen, near the clock, then click <b>Ouvrir</b> (Open).", "Nothing happens? In the same menu, choose <b>En cas de souci</b> (If something goes wrong), then <b>Redémarrer Ragoria</b> (Restart)."]],
        ["Ragoria offers to put a backup back", ["Accept. A power cut damaged its memory: it goes back to the day shown, then reads the files added since by itself.", "Your documents have not moved."]],
      ]],
      ["Your documents", "i-file", "documents", [
        ["A document was not read", ["In <b>Documents</b>, keep only those marked <b>Échec</b> (Failed). The reason is written next to the name.", "A password? Save a copy without a password in the same folder.", "An old .doc or .xls file? Save it in today’s Word or Excel format.", "Then click <b>Relire</b> (Read again), called <b>Réindexer</b> in version 0.4."]],
        ["Text from a scan is missing or garbled", ["Scan the page again, straight and with good contrast, at 300 dots per inch.", "Replace the file in its folder: Ragoria reads it again."]],
        ["A file you added or changed does not show up", ["Ragoria goes back through your folders by itself. To avoid waiting, open <b>Connecteurs</b> and click <b>Synchroniser</b> (Sync)."]],
        ["A folder is said to be “introuvable” (not found)", ["A USB key, a disk or the computer that shares this folder is no longer there. Plug it in or switch it on again.", "Reading resumes by itself. No document was removed in the meantime."]],
        ["OneDrive files are not read", ["They stayed online. Right-click their folder, then choose <b>Always keep on this device</b>."]],
      ]],
      ["The answers", "i-chat", "reponses", [
        ["Ragoria says the documents do not allow an answer", ["Check in <b>Documents</b> that the right file has been read, and that you are allowed to open it.", "Ask again with a word from the document: a name, a date, a file number."]],
        ["The answer takes a long time", ["With the AI installed on the computer, everything depends on memory. Close the programs you are not using.", "The online AI is faster: <b>Administration</b>, then <b>Intelligence artificielle</b>."]],
        ["The daily limit has been reached", ["The online AI counter starts again every night. Searching your documents keeps working."]],
        ["The answer does not match the page", ["Trust the page. Then click the thumbs-down under the answer to report it."]],
        ["The microphone stays silent", ["Click the padlock next to the address, then allow the microphone.", "On Windows, also check <b>Settings</b>, <b>Privacy</b>, <b>Microphone</b>."]],
      ]],
      ["Your account", "i-key", "connexion", [
        ["You forgot your password", ["On the sign-in screen, click <b>Mot de passe oublié ?</b> (Forgot password?)", "The link is not there? Your administrator can create a one-time code. You then choose the new password yourself."]],
        ["The account is locked", ["Several wrong passwords closed it for a few minutes. Wait, then try again."]],
        ["Google answers that no account is linked", ["Your administrator must first create your account with that same address. Ragoria never creates one on its own."]],
      ]],
      ["Your licence", "i-shield", "licence", [
        ["Activate a licence", ["Open <b>Administration</b>, <b>Licence</b>, then <b>Activer une licence</b> (Activate) and choose the file you received.", "Refused? The name of your organisation in Ragoria must be, letter for letter, the one on the licence."]],
        ["The licence file is lost", ["Open the link you kept after paying: it can be downloaded there again.", "No link left? Write to us with the email address used for the purchase."]],
        ["The licence has come to its end", ["Ragoria keeps searching and answering with the AI on your computer. Only the online AI stops.", "Renew whenever you like: days already paid for are not lost."]],
      ]],
    ],
    toujours: "Still stuck?",
    apres: "What happens after your message",
    etapes: [
      ["You get a number", "It appears at once, with the time limit for our reply and a link to follow it."],
      ["A person reads and replies", "By email or on WhatsApp, as you prefer, within 24 hours."],
      ["You say whether it is solved", "If not, you write below. Nothing has to be explained again from the start."],
    ],
    vite: "For a quick reply",
    cartes: [
      ["i-list", "Tell us", "What you were doing, the exact message on the screen, and since when."],
      ["i-gear", "Check", "Your Ragoria version: <b>Paramètres</b> (Settings), <b>Cet ordinateur</b> (This computer), <b>Pour le dépannage</b> (For support)."],
      ["i-lock", "Keep to yourself", "Your password, your keys and your confidential documents. We never ask for them."],
    ],
    sansScript: "Write to us at",
  },
};

export const assistance = (langue) => {
  const c = C[langue];
  const panne = ([q, pas]) => `      <details><summary>${q}</summary>${pas.length > 1 ? `<ol>${pas.map((p) => `<li>${p}</li>`).join("")}</ol>` : `<p>${pas[0]}</p>`}</details>`;
  return {
    titre: c.titre, description: c.description, styles: ["/assistance.css"], scripts: ["/assistance.js"],
    corps: `<section class="pg-hero mt-hero">
  <div class="wrap mt-tete">
    <img class="sv-dossi" src="/dossi.svg" alt="" width="96" height="96" decoding="async">
    <h1>${c.h1}</h1>
    <p class="lead">${c.lead}</p>
    <div class="sv-btns"><a class="btn btn-gold btn-lg" href="mailto:read.archicorp@gmail.com" data-assistant>${c.poser}</a><a class="btn btn-line btn-lg" href="mailto:read.archicorp@gmail.com" data-assistant="personne">${ico("i-people")}${c.personne}</a></div>
    <noscript><p class="sub">${c.sansScript} <a class="link" href="mailto:read.archicorp@gmail.com">read.archicorp@gmail.com</a></p></noscript>
  </div>
</section>

<section class="pg-sec tint sans-savoir" id="suivi" hidden><div class="wrap">
  <h2>${c.suivi}</h2>
  <div id="suivi-vue" aria-live="polite"></div>
</div></section>

<section class="pg-sec" id="pannes"><div class="wrap">
  <h2>${c.pannes}</h2>
  <p class="sub">${c.pannesSous}</p>
  <div class="sv-groupes">
${c.groupes.map(([t, i, sujet, l]) => `    <section class="sv-groupe" id="p-${sujet}"><h3>${ico(i, i === "i-windows" ? "i fill" : "i")}${t}</h3><div class="faq">
${l.map(panne).join("\n")}
    </div><p class="sv-encore">${c.toujours} <a class="link" href="mailto:read.archicorp@gmail.com" data-assistant="personne" data-sujet="${sujet}">${c.personne}</a></p></section>`).join("\n")}
  </div>
</div></section>

<section class="pg-sec tint" id="apres"><div class="wrap">
  <h2>${c.apres}</h2>
  <ol class="sv-etapes">
${c.etapes.map(([t, x], i) => `    <li class="reveal">${SCENES[i]}<h3>${t}</h3><p>${x}</p></li>`).join("\n")}
  </ol>
</div></section>

<section class="pg-sec" id="vite"><div class="wrap">
  <h2>${c.vite}</h2>
  <div class="pg-cards">
${c.cartes.map(([i, t, x]) => `    <article class="pg-card">${ico(i)}<h3>${t}</h3><p>${x}</p></article>`).join("\n")}
  </div>
</div></section>

<!-- avis --><!-- /avis -->`,
  };
};
