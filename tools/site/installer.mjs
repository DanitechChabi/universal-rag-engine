// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La page « Installer » (ADR-0130) : chaque écran rencontré pendant l'installation est dessiné, avec le bouton à toucher.
// Les mots des boutons sont ceux que la personne lit chez elle : Windows et Android dans la langue de la page,
// l'installateur (NSIS) et Ragoria en français dans les deux langues, puisqu'ils n'existent qu'en français.
import { ico } from "./gabarit.mjs";
import { appel } from "./metiers.mjs";

/* ---- De quoi dessiner une fenêtre ---- */
const croix = '<svg class="ec-x" viewBox="0 0 54 12"><path d="M2 6h8M23 2h8v8h-8zM44 2l8 8M52 2l-8 8"/></svg>';
const souris = '<svg class="ec-souris" viewBox="0 0 20 24"><path d="M3 2l13.500 12.500-6.200.5 3.700 7.100-2.900 1.400-3.500-7.200L3 20.500z"/></svg>';
const logo = '<span class="ec-r"><img src="/logo-encre.svg" alt="" width="18" height="18"></span>';
const lignes = (...l) => `<span class="ec-l">${l.map((w) => `<i style="width:${w}%"></i>`).join("")}</span>`;
const fenetre = (titre, corps, classe = "") => `<div class="ec${classe ? ` ${classe}` : ""}"><div class="ec-t"><span>${titre}</span>${croix}</div>${corps}</div>`;
const btn = (texte, ici = false) => `<span class="ec-btn${ici ? " ec-ici" : ""}">${texte}</span>`;
const tel = (corps, classe = "") => `<div class="ec-tel${classe ? ` ${classe}` : ""}"><div class="ec-ecran">${corps}</div></div>`;
/** Le bandeau de l'installateur : l'encre, et la page avec sa phrase surlignée (apps/desktop/src-tauri/icons/installateur.bmp). */
const cote = (corps) => `<div class="ec-inst"><i class="ec-cote"><u></u><u></u><u class="dit"></u><u></u></i><div class="ec-corps">${corps}</div></div>`;
const coche = (nom, detail, oui) => `<li class="${oui ? "oui" : ""}"><i>${oui ? ico("i-check") : ""}</i><span><b>${nom}</b><small>${detail}</small></span></li>`;

/** Les dessins. `v` : nom et poids des fichiers en ligne (relus sur la page d'accueil, puis rafraîchis par installer.js). */
const dessins = (T, v) => ({
  w1: `<div class="ec"><div class="ec-adr"><span>ragoria.vercel.app</span><b>${ico("i-down")}</b></div><div class="ec-tele"><b>${T.telechargements}</b><div class="ec-fic">${logo}<span><b data-fichier>${v.fichier}</b><i class="ec-jauge"><i></i></i><small data-poids>${v.poids}</small></span></div></div></div>`,
  w2: fenetre(T.telechargements, `<ul class="ec-dossier"><li>${ico("i-file")}${lignes(46)}</li><li class="vu">${logo}<b data-fichier>${v.fichier}</b>${souris}</li><li>${ico("i-file")}${lignes(62)}</li></ul>`),
  w3: `<div class="ec-duo"><div class="ec ec-bleu"><b>${T.protege}</b>${lignes(96, 88, 40)}<span class="ec-lien ec-ici">${T.infos}</span><div class="ec-bas">${btn(T.nePas)}</div></div>
      <div class="ec ec-bleu"><b>${T.protege}</b><p>${T.application}<br><span data-fichier>${v.fichier}</span></p><div class="ec-bas">${btn(T.quandMeme, true)}${btn(T.nePas)}</div></div></div>`,
  w4: `<div class="ec-duo">${fenetre("Installation de Ragoria", `${cote(`<b>Installer Ragoria</b>${lignes(94, 78, 60)}`)}<div class="ec-bas">${btn("Suivant &gt;", true)}${btn("Annuler")}</div>`)}
      ${fenetre("Installation de Ragoria", `${cote(`<b>Ragoria est prêt</b>${lignes(70)}<p class="ec-case"><i>${ico("i-check")}</i>Ouvrir Ragoria</p>`)}<div class="ec-bas">${btn("Fermer", true)}</div>`)}</div>`,
  w5: fenetre("Ragoria", `<div class="ec-demarre"><span class="ec-mot"><img src="/wordmark-encre.svg" alt="" width="200" height="59" loading="lazy"><img class="encre" src="/wordmark-encre.svg" alt="" width="200" height="59" loading="lazy"></span><p>Téléchargement de ce qui sert à lire vos documents</p><small>Une seule fois</small></div>`),
  w6: fenetre("Ragoria", `<div class="ec-corps"><b class="ec-h">Où sont vos papiers ?</b><ul class="ec-cases">${coche("Documents", "214 papiers, surtout des PDF", true)}${coche("Bureau", "37 papiers, un peu de tout", true)}${coche("Téléchargements", "Plus de 400 papiers", false)}</ul></div><div class="ec-bas ec-g">${btn("Lire ces 2 dossiers", true)}</div>`),
  w7: fenetre("Ragoria", `<div class="ec-corps ec-rep"><p class="mp-q">Quel est le loyer en 2027 ?</p><div class="mp-card"><p><b>495 000 FCFA par mois</b><span class="cite static">1</span></p></div><div class="ec-page"><small>Avenant n° 1, page 1</small><p>À compter du 1er janvier 2027, <mark>le loyer mensuel est porté à 495 000 FCFA</mark>.</p></div></div>`),
  a1: tel(`<div class="ec-haut">ragoria.vercel.app</div><div class="ec-vide">${lignes(70, 92, 56)}</div><div class="ec-avis"><span>${logo}<span><b>ragoria-android.apk</b><small>${v.poidsAndroid}</small></span></span>${btn(T.ouvrir, true)}</div>`),
  a2: `<div class="ec-tels">${tel(`<div class="ec-vide">${lignes(80, 60)}</div><div class="ec-boite"><p>${T.inconnues}</p><div>${btn(T.annuler)}${btn(T.parametres, true)}</div></div>`, "ec-voile")}
      ${tel(`<div class="ec-haut">${T.installerInconnues}</div><div class="ec-vide">${lignes(44)}</div><p class="ec-regle ec-ici"><span>${T.autoriser}</span><i></i></p>`)}</div>`,
  a3: tel(`<div class="ec-vide">${lignes(64, 84)}</div><div class="ec-boite">${logo}<b>Ragoria</b><p>${T.voulezVous}</p><div>${btn(T.annuler)}${btn(T.installer, true)}</div></div>`, "ec-voile"),
  a4: tel(`<div class="ec-sombre"><img src="/wordmark.svg" alt="" width="92" height="27" loading="lazy"><b>Vos documents répondent.</b><span class="ec-champ">ragoria.votre-organisation.com</span>${btn("Continuer")}<small>ou</small>${btn("Essayer la démonstration", true)}</div>`),
});

// Exécuté avant le premier affichage : la carte de l'appareil est tout de suite à sa place, rien ne bouge sous les yeux.
const APPAREIL = `(function(u,c){c.add(/android/i.test(u)?"sur-android":/windows nt/i.test(u)?"sur-windows":/iphone|ipad|ipod|mac os x/i.test(u)?"sur-navigateur":"sur-autre");if(/android|iphone|ipad|ipod/i.test(u))c.add("au-telephone")})(navigator.userAgent,document.documentElement.classList);`;

const C = {
  fr: {
    titre: "Installer Ragoria sur Windows ou Android, étape par étape",
    description: "Chaque écran de l’installation est dessiné, avec le bouton à toucher : ordinateur Windows, téléphone Android, iPhone et Mac, serveur d’équipe.",
    pour: "Installation", h1: "Installer Ragoria, étape par étape",
    lead: "Choisissez votre appareil. Chaque écran que vous allez rencontrer est dessiné, avec le bouton à toucher.",
    ici: "Votre appareil", telecharger: "Télécharger",
    choix: {
      windows: ["Un ordinateur Windows", "Ragoria s’installe dessus, et vos documents y restent.", "Voir les 7 étapes"],
      android: ["Un téléphone Android", "Pour poser vos questions et photographier vos papiers.", "Voir les 4 étapes"],
      navigateur: ["Un iPhone, un Mac, une tablette", "Rien à installer : la démo s’ouvre dans le navigateur.", "Essayer la démo"],
    },
    windows: "Sur un ordinateur Windows", avant: "Avant de commencer",
    besoins: [
      ["i-windows", "Windows 10 ou 11", ""],
      ["i-layers", "16 Go de mémoire", "De préférence. C’est écrit dans Paramètres, Système, Informations système."],
      ["i-box", "20 Go libres", "sur le disque de l’ordinateur."],
      ["i-down", "1,6 Go à télécharger", "en deux fois, le premier jour seulement.", 1613],
    ],
    surTelephone: "Vous lisez cette page sur un téléphone ? Ouvrez-la sur l’ordinateur où vous voulez installer Ragoria.", envoyer: "M’envoyer la page", copie: "Lien copié",
    etapesW: [
      ["Téléchargez Ragoria", (v) => `Remplissez un court formulaire, puis le fichier arrive. Il pèse <span data-poids>${v.poids}</span>.`, "telecharger",
        ["Le navigateur dit que ce fichier est rarement téléchargé ?", "Edge se méfie des logiciels récents. Ouvrez la liste des téléchargements, cliquez sur les trois points à côté du fichier, puis sur <b>Conserver</b>, <b>Afficher plus</b> et <b>Conserver quand même</b>."]],
      ["Ouvrez le fichier", () => "Il se trouve dans votre dossier Téléchargements. Double-cliquez dessus."],
      ["Windows demande si vous êtes sûr", () => "Ragoria n’est pas encore signé auprès de Microsoft, alors Windows prévient. Cliquez sur <b>Informations complémentaires</b>, puis sur <b>Exécuter quand même</b>. Faites-le seulement pour un fichier pris sur ce site.", "",
        ["Windows parle du « contrôle intelligent des applications » ?", "Certains ordinateurs sous Windows 11 bloquent toute application sans signature, et Windows ne prévoit pas d’exception. Laissez cette protection active. En attendant notre version signée, <a class=\"link\" href=\"/#essayer\" data-demo>la démo en ligne</a> s’ouvre dans votre navigateur."],
        ["Pour votre informaticien : vérifier le fichier", "L’empreinte SHA-256 du fichier doit être <code data-sha></code>. La commande <code>Get-FileHash</code> de PowerShell l’affiche.", "sha"]],
      ["Cliquez sur Suivant jusqu’au bout", () => "Aucun mot de passe d’administrateur n’est demandé. À la fin, laissez la case <b>Ouvrir Ragoria</b> cochée, puis cliquez sur <b>Fermer</b>."],
      ["Laissez-le se préparer", () => "La première fois, Ragoria télécharge 1,3 Go : c’est ce qui lui sert à lire vos documents. Comptez une vingtaine de minutes avec une connexion de 10 mégabits par seconde. Si elle coupe, il reprendra où il en était."],
      ["Montrez-lui vos dossiers", () => "Ragoria a repéré les dossiers où vous rangez vos papiers. Gardez cochés ceux qu’il peut lire, puis cliquez sur <b>Lire ces dossiers</b>. Vos fichiers restent à leur place."],
      ["Posez votre première question", () => "Écrivez comme à un collègue, même si la lecture n’est pas finie. Ragoria répond et montre la page où c’est écrit."],
    ],
    fictif: "Les dossiers et les documents dessinés sont fictifs.",
    apres: "Une fois installé",
    astuces: [
      ["i-file", "Un clic droit suffit", "Sur un document, choisissez « Demander à Ragoria » : il arrive déjà joint à votre question. Sous Windows 11, passez par « Afficher plus d’options »."],
      ["i-folder", "Les nouveaux papiers se lisent seuls", "Rangez un document dans un dossier choisi : il est lu en quelques minutes, sans rien faire de plus."],
      ["i-clock", "Il vous rappelle les échéances", "Une notification par jour au plus, le matin : trois jours avant, la veille et le jour même."],
      ["i-up", "Il vous prévient d’une nouvelle version", "Un mot en haut de l’écran dit ce qu’elle apporte. Elle s’installe par-dessus : vos conversations et vos réglages restent en place."],
    ],
    souci: "Quelque chose bloque ?",
    soucis: [
      ["Le premier lancement n’avance plus", "Vérifiez votre connexion, puis rouvrez Ragoria. Le téléchargement reprend où il s’était arrêté."],
      ["Il manque de la place sur le disque", "Ragoria a besoin d’environ 1,3 Go pour se préparer. Faites de la place, puis cliquez sur <b>Réessayer</b>."],
      ["« Ragoria n’a pas pu démarrer »", "Cliquez sur <b>Réessayer</b>. Si le message revient, <b>Ouvrir le journal</b> montre des fichiers à nous envoyer. Ils ne contiennent ni vos documents, ni vos questions."],
      ["Combien de temps prend la lecture", "Un document tapé répond en quelques secondes. Une page scannée en demande environ six. Mesuré sous Windows : 10 pages par minute sur un ordinateur à quatre cœurs, donc 1 h 40 pour mille pages. Vous pouvez travailler et poser vos questions pendant ce temps : Ragoria ne prend alors que la moitié de l’ordinateur. Si le courant coupe, il reprend à la page où il en était."],
      ["Mettre à jour un Ragoria plus ancien", "Téléchargez Ragoria sur cette page et ouvrez le fichier : il remplace l’ancien sur place. Ne désinstallez rien avant. Tout ce que Ragoria avait lu reste là."],
      ["Comment le désinstaller", "Dans Paramètres, Applications, Applications installées, cherchez Ragoria puis <b>Désinstaller</b>. Vos documents ne bougent pas. Une case permet d’effacer aussi ce que Ragoria en avait retenu."],
      ["Un autre message s’affiche", "Prenez l’écran en photo et envoyez-la à <a class=\"link\" href=\"mailto:read.archicorp@gmail.com?subject=Installation%20de%20Ragoria\">read.archicorp@gmail.com</a>."],
    ],
    android: "Sur un téléphone Android",
    androidSous: "L’application se relie au serveur de votre organisation ou à la démo. Le téléphone affiche les réponses et ne garde aucune copie de vos documents.",
    etapesA: [
      ["Téléchargez l’application", (v) => `Remplissez un court formulaire, puis le fichier arrive. Il pèse ${v.poidsAndroid} et demande Android 8 ou plus. Touchez <b>Ouvrir</b> quand il est là.`, "android"],
      ["Donnez votre accord", () => "Ragoria n’est pas encore sur le Play Store, alors Android vous demande confirmation. Touchez <b>Paramètres</b>, puis activez <b>Autoriser depuis cette source</b>. Vous pourrez retirer cette autorisation ensuite."],
      ["Touchez Installer", () => "Revenez en arrière d’un geste, puis touchez <b>Installer</b>. À la fin, touchez <b>Ouvrir</b>."],
      ["Choisissez où vous connecter", () => "Si votre organisation a son serveur, tapez l’adresse donnée par votre administrateur. Pour découvrir, touchez <b>Essayer la démonstration</b>."],
    ],
    autres: "Sur un iPhone, un Mac ou une tablette",
    autresTexte: "Ragoria s’ouvre dans votre navigateur. La démo est gratuite pendant 7 jours : elle contient une vingtaine de documents publics, avec de la place pour deux des vôtres.",
    demo: "Essayer la démo en ligne", altTel: "Ragoria ouvert dans le navigateur d’un téléphone : la réponse, puis la phrase surlignée dans le document.",
    equipe: "Pour toute une équipe",
    equipeTexte: "Ragoria s’installe une seule fois, sur un serveur Linux de votre organisation. Chacun s’y connecte avec son compte, depuis son navigateur ou l’application Android.",
    equipeLien: "Nous parler de votre équipe", equipeDoc: "Documentation pour votre informaticien",
    T: {
      telechargements: "Téléchargements", protege: "Windows a protégé votre ordinateur", infos: "Informations complémentaires", nePas: "Ne pas exécuter", quandMeme: "Exécuter quand même", application: "Application :",
      ouvrir: "Ouvrir", annuler: "Annuler", parametres: "Paramètres", installer: "Installer", inconnues: "L’installation d’applis inconnues n’est pas autorisée", installerInconnues: "Installer applis inconnues", autoriser: "Autoriser depuis cette source", voulezVous: "Voulez-vous installer cette appli ?",
    },
  },
  en: {
    titre: "Install Ragoria on Windows or Android, step by step",
    description: "Every screen of the installation is drawn, with the button to press: Windows computer, Android phone, iPhone and Mac, team server.",
    pour: "Installation", h1: "Install Ragoria, step by step",
    lead: "Choose your device. Every screen you will meet is drawn, with the button to press. The installer and the app are in French, so their buttons are shown in French.",
    ici: "Your device", telecharger: "Download",
    choix: {
      windows: ["A Windows computer", "Ragoria is installed on it, and your documents stay there.", "See the 7 steps"],
      android: ["An Android phone", "To ask your questions and photograph your papers.", "See the 4 steps"],
      navigateur: ["An iPhone, a Mac, a tablet", "Nothing to install: the demo opens in the browser.", "Try the demo"],
    },
    windows: "On a Windows computer", avant: "Before you start",
    besoins: [
      ["i-windows", "Windows 10 or 11", ""],
      ["i-layers", "16 GB of memory", "Preferably. It is shown in Settings, System, About."],
      ["i-box", "20 GB free", "on the computer’s disk."],
      ["i-down", "1.6 GB to download", "in two parts, on the first day only.", 1613],
    ],
    surTelephone: "Are you reading this page on a phone? Open it on the computer where you want to install Ragoria.", envoyer: "Send myself this page", copie: "Link copied",
    etapesW: [
      ["Download Ragoria", (v) => `Fill in a short form, then the file arrives. It is <span data-poids>${v.poids}</span>.`, "telecharger",
        ["The browser says this file isn’t commonly downloaded?", "Edge is wary of recent software. Open the list of downloads, click the three dots next to the file, then <b>Keep</b>, <b>Show more</b> and <b>Keep anyway</b>."]],
      ["Open the file", () => "It is in your Downloads folder. Double-click it."],
      ["Windows asks if you are sure", () => "Ragoria is not signed with Microsoft yet, so Windows warns you. Click <b>More info</b>, then <b>Run anyway</b>. Do this only for a file taken from this site.", "",
        ["Windows mentions “Smart App Control”?", "Some Windows 11 computers block every app that has no signature, and Windows allows no exception. Leave that protection on. Until our signed version is ready, <a class=\"link\" href=\"/en/#essayer\" data-demo>the online demo</a> opens in your browser."],
        ["For your IT person: check the file", "The file’s SHA-256 fingerprint must be <code data-sha></code>. The PowerShell command <code>Get-FileHash</code> displays it.", "sha"]],
      ["Click Suivant (Next) to the end", () => "No administrator password is needed. On the last screen, leave <b>Ouvrir Ragoria</b> (Open Ragoria) ticked, then click <b>Fermer</b> (Close)."],
      ["Let it get ready", () => "The first time, Ragoria downloads 1.3 GB: this is what it uses to read your documents. Allow about twenty minutes on a 10 megabit connection. If the connection drops, it will pick up where it left off."],
      ["Show it your folders", () => "Ragoria has found the folders where you keep your papers. Leave ticked the ones it may read, then click <b>Lire ces dossiers</b> (Read these folders). Your files stay where they are."],
      ["Ask your first question", () => "Write as you would to a colleague, even if the reading is not finished. Ragoria answers and shows the page where it is written."],
    ],
    fictif: "The folders and documents in the drawings are fictional.",
    apres: "Once it is installed",
    astuces: [
      ["i-file", "A right-click is enough", "On a document, choose “Demander à Ragoria” (Ask Ragoria): it arrives already attached to your question. On Windows 11, go through “Show more options”."],
      ["i-folder", "New papers are read on their own", "Put a document in a folder you chose: it is read within a few minutes, with nothing more to do."],
      ["i-clock", "It reminds you of deadlines", "One notification a day at most, in the morning: three days before, the day before and on the day."],
      ["i-up", "It tells you about a new version", "A note at the top of the screen says what it brings. It is installed over the old one: your conversations and settings stay in place."],
    ],
    souci: "Something is stuck?",
    soucis: [
      ["The first launch has stopped moving", "Check your connection, then open Ragoria again. The download picks up where it stopped."],
      ["The disk is running out of space", "Ragoria needs about 1.3 GB to get ready. Free some space, then click <b>Réessayer</b> (Try again)."],
      ["“Ragoria n’a pas pu démarrer” (could not start)", "Click <b>Réessayer</b> (Try again). If the message comes back, <b>Ouvrir le journal</b> (Open the log) shows files to send us. They contain neither your documents nor your questions."],
      ["How long the reading takes", "A typed document answers within a few seconds. A scanned page takes about six. Measured on Windows: 10 pages a minute on a four-core computer, so 1 h 40 for a thousand pages. You can work and ask your questions in the meantime: Ragoria then takes only half of the computer. If the power goes out, it picks up at the page it had reached."],
      ["Updating an older Ragoria", "Download Ragoria from this page and open the file: it replaces the old one in place. Do not uninstall anything first. Everything Ragoria had read stays there."],
      ["How to uninstall it", "In Settings, Apps, Installed apps, find Ragoria and click <b>Uninstall</b>. Your documents stay where they are. A tick box also erases what Ragoria had kept from them."],
      ["Another message appears", "Take a photo of the screen and send it to <a class=\"link\" href=\"mailto:read.archicorp@gmail.com?subject=Installing%20Ragoria\">read.archicorp@gmail.com</a>."],
    ],
    android: "On an Android phone",
    androidSous: "The app connects to your organisation’s server or to the demo. The phone displays the answers and keeps no copy of your documents.",
    etapesA: [
      ["Download the app", (v) => `Fill in a short form, then the file arrives. It is ${v.poidsAndroid} and needs Android 8 or later. Tap <b>Open</b> when it is there.`, "android"],
      ["Give your consent", () => "Ragoria is not on the Play Store yet, so Android asks you to confirm. Tap <b>Settings</b>, then turn on <b>Allow from this source</b>. You can remove this permission afterwards."],
      ["Tap Install", () => "Go back one screen, then tap <b>Install</b>. When it is done, tap <b>Open</b>."],
      ["Choose where to connect", () => "If your organisation has its own server, type the address your administrator gave you. To look around, tap <b>Essayer la démonstration</b> (Try the demo)."],
    ],
    autres: "On an iPhone, a Mac or a tablet",
    autresTexte: "Ragoria opens in your browser. The demo is free for 7 days: it holds about twenty public documents, with room for two of yours.",
    demo: "Try the online demo", altTel: "Ragoria open in a phone’s browser: the answer, then the highlighted sentence in the document.",
    equipe: "For a whole team",
    equipeTexte: "Ragoria is installed once, on a Linux server in your organisation. Everyone connects with their own account, from their browser or the Android app.",
    equipeLien: "Tell us about your team", equipeDoc: "Documentation for your IT person",
    T: {
      telechargements: "Downloads", protege: "Windows protected your PC", infos: "More info", nePas: "Don’t run", quandMeme: "Run anyway", application: "App:",
      ouvrir: "Open", annuler: "Cancel", parametres: "Settings", installer: "Install", inconnues: "Your phone isn’t allowed to install unknown apps", installerInconnues: "Install unknown apps", autoriser: "Allow from this source", voulezVous: "Do you want to install this app?",
    },
  },
};

/** `v` : { version, poids, poidsAndroid } lus sur la page d'accueil de la langue (pages.mjs). */
export const installer = (langue, v) => {
  const c = C[langue], b = langue === "en" ? "/en" : "";
  const vu = { ...v, fichier: `Ragoria_${v.version}_x64-setup.exe` }, D = dessins(c.T, vu);
  const bouton = (quoi) => quoi === "android"
    ? `<p class="in-action"><a class="btn btn-gold" href="#android" data-download-android>${c.telecharger}${ico("i-down")}</a><small data-duree="android" data-mo="${parseInt(v.poidsAndroid, 10)}" hidden></small></p>`
    : quoi === "telecharger" ? `<p class="in-action"><a class="btn btn-gold" href="#windows" data-download>${c.telecharger}${ico("i-down")}</a></p>` : "";
  const aide = ([q, r, genre]) => `<details class="in-aide"${genre ? ` data-${genre} hidden` : ""}><summary>${q}</summary><p>${r}</p></details>`;
  const etapes = (liste, lettre, ancre) => `<ol class="in-etapes">
${liste.map(([t, texte, action, ...aides], i) => `    <li class="in-etape reveal" id="${ancre}-${i + 1}"><span class="in-n" aria-hidden="true">${i + 1}</span>
      <div class="in-dire"><h3>${t}</h3><p>${texte(vu)}</p>${bouton(action)}${aides.map(aide).join("")}</div>
      <div class="in-vue" aria-hidden="true">${D[`${lettre}${i + 1}`]}</div></li>`).join("\n")}
  </ol>`;
  const carte = (id, picto, plein, actions) => `    <li data-appareil="${id}"><span class="tag tag-gold in-ici">${c.ici}</span><span class="in-ico">${ico(picto, plein ? "i fill" : "i")}</span><h2>${c.choix[id][0]}</h2><p>${c.choix[id][1]}</p><div class="in-btns">${actions}</div></li>`;
  return {
    titre: c.titre, description: c.description,
    styles: ["/installer.css"], scripts: ["/download.js", "/installer.js"], formulaire: true, avantTout: APPAREIL,
    corps: `<section class="pg-hero mt-hero in-hero">
  <div class="wrap mt-tete">
    <p class="kicker">${c.pour}</p>
    <h1>${c.h1}</h1>
    <p class="lead">${c.lead}</p>
  </div>
  <ul class="wrap in-choix">
${carte("windows", "i-windows", true, `<a class="btn btn-ink" href="#windows" data-download>${c.telecharger}</a><a class="in-voir" href="#windows">${c.choix.windows[2]}</a>`)}
${carte("android", "i-phone", true, `<a class="btn btn-ink" href="#android" data-download-android>${c.telecharger}</a><a class="in-voir" href="#android">${c.choix.android[2]}</a>`)}
${carte("navigateur", "i-compass", false, `<a class="btn btn-ink" href="${b}/#essayer" data-demo>${c.choix.navigateur[2]}</a>`)}
  </ul>
</section>

<section class="pg-sec tint" id="windows"><div class="wrap">
  <h2>${c.windows}</h2>
  <p class="in-tel"><span>${c.surTelephone}</span><button type="button" class="btn btn-line btn-sm" data-copie="${c.copie}">${c.envoyer}</button></p>
  <h3 class="in-h3">${c.avant}</h3>
  <ul class="in-besoins">
${c.besoins.map(([i, t, x, mo]) => `    <li>${ico(i, i === "i-windows" ? "i fill" : "i")}<span><b>${t}</b>${x ? `<small>${x}</small>` : ""}${mo ? `<small data-duree="windows" data-mo="${mo}" hidden></small>` : ""}</span></li>`).join("\n")}
  </ul>
  ${etapes(c.etapesW, "w", "windows")}
  <p class="sc-fictif">${c.fictif}</p>
</div></section>

<section class="pg-sec" id="apres"><div class="wrap">
  <h2>${c.apres}</h2>
  <div class="pg-cards in-astuces">
${c.astuces.map(([i, t, x]) => `    <article class="pg-card">${ico(i)}<h3>${t}</h3><p>${x}</p></article>`).join("\n")}
  </div>
  <div class="in-soucis" id="souci"><h2>${c.souci}</h2>
    <div class="faq">
${c.soucis.map(([q, r]) => `      <details><summary>${q}</summary><p>${r}</p></details>`).join("\n")}
    </div>
  </div>
</div></section>

<section class="pg-sec tint" id="android"><div class="wrap">
  <h2>${c.android}</h2>
  <p class="sub">${c.androidSous}</p>
  ${etapes(c.etapesA, "a", "android")}
</div></section>

<section class="pg-sec" id="navigateur"><div class="wrap in-autres">
  <div>
    <h2>${c.autres}</h2>
    <p class="sub">${c.autresTexte}</p>
    <a class="btn btn-ink" href="${b}/#essayer" data-demo>${c.demo}${ico("i-arrow")}</a>
  </div>
  <figure class="ecran-tel"><picture><source type="image/webp" srcset="/media/app-telephone.webp"><img src="/media/app-telephone.jpg" alt="${c.altTel}" width="640" height="1247" loading="lazy" decoding="async"></picture></figure>
</div></section>

<section class="pg-sec tint" id="equipe"><div class="wrap">
  <h2>${c.equipe}</h2>
  <p class="sub">${c.equipeTexte}</p>
  <div class="in-btns"><a class="btn btn-ink" href="${b}/#contact">${c.equipeLien}</a><a class="in-voir" href="${b}/developpeurs/documentation/">${c.equipeDoc}</a></div>
</div></section>

<!-- avis --><!-- /avis -->

${appel(langue)}`,
  };
};
