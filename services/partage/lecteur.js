// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Lecture d'une page partagée (ADR-0101). La page est gardée chiffrée ; la clé est la fin du lien, après « # », que
// le navigateur n'envoie à aucun serveur. Elle est déchiffrée ici, puis montrée dans un cadre fermé.
(() => {
  "use strict";
  const HEBERGEMENT = "https://ragoria-ia.vercel.app/v1/partages/";
  const CONTACT = "read.archicorp@gmail.com";
  const B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
  const fr = (navigator.language || "fr").toLowerCase().startsWith("fr");
  const T = fr
    ? {
        ouverture: ["Ouverture de la page", ""],
        incomplet: ["Le lien est incomplet", "Il manque la fin du lien, après le signe #. Copiez-le en entier, ou demandez‑le de nouveau à la personne qui vous l'a envoyé."],
        inconnu: ["Aucune page à cette adresse", "Vérifiez que le lien a été copié en entier, ou demandez‑le de nouveau à la personne qui vous l'a envoyé."],
        fin: ["Ce lien a pris fin", "La page n'est plus partagée. La personne qui vous l'a envoyée peut en créer un nouveau."],
        arrete: ["Cette page n'est plus partagée", "La personne qui vous l'a envoyée a arrêté le partage."],
        retire: ["Cette page a été retirée", "Elle a été signalée, puis retirée par Archivexa."],
        panne: ["La page n'a pas pu s'ouvrir", "Vérifiez votre connexion à Internet, puis réessayez."],
        indisponible: ["Page momentanément indisponible", "Le service de partage ne répond pas. Le lien reste valable : gardez-le et réessayez plus tard."],
        encore: "Réessayer",
        origine: "Page partagée avec Ragoria",
        jusque: (d) => `Ouverte jusqu'au ${d}`,
        court: (d) => `Fin le ${d}`,
        signaler: "Signaler",
        signalement: ["Signalement d'une page partagée", "Bonjour,\n\nJe signale cette page :\n{lien}\n\nCe message contient le lien entier : sans lui, Archivexa ne peut pas lire la page.\n\nCe qui pose problème : "],
      }
    : {
        ouverture: ["Opening the page", ""],
        incomplet: ["This link is incomplete", "The end of the link is missing, after the # sign. Copy all of it, or ask the person who sent it for a new copy."],
        inconnu: ["No page at this address", "Check that the whole link was copied, or ask the person who sent it for a new copy."],
        fin: ["This link has ended", "The page is no longer shared. The person who sent it can create a new link."],
        arrete: ["This page is no longer shared", "The person who sent it stopped sharing it."],
        retire: ["This page has been removed", "It was reported, then removed by Archivexa."],
        panne: ["The page could not be opened", "Check your internet connection, then try again."],
        indisponible: ["Page unavailable for now", "The sharing service is not responding. The link is still valid: keep it and try again later."],
        encore: "Try again",
        origine: "Page shared with Ragoria",
        jusque: (d) => `Open until ${d}`,
        court: (d) => `Until ${d}`,
        signaler: "Report",
        signalement: ["Report of a shared page", "Hello,\n\nI am reporting this page:\n{lien}\n\nThis message contains the whole link: without it, Archivexa cannot read the page.\n\nWhat is wrong: "],
      };
  const $ = (id) => document.getElementById(id);
  document.documentElement.lang = fr ? "fr" : "en";

  function dire(quoi) {
    $("page").hidden = $("pied").hidden = true;
    $("attente").hidden = false;
    $("attente").classList.toggle("is-loading", quoi === "ouverture");
    [$("titre").textContent, $("texte").textContent] = T[quoi];
    $("encore").hidden = quoi !== "panne" && quoi !== "indisponible";
    if (quoi !== "ouverture") document.title = T[quoi][0];
  }

  /** Clé du lien (base 58, sans caractère qu'une messagerie couperait) : 16 octets, ou null. */
  function cle(texte) {
    const propre = texte.replace(/^#/, "").match(/^[1-9A-HJ-NP-Za-km-z]+/);
    if (!propre) return null;
    let n = 0n;
    for (const c of propre[0]) n = n * 58n + BigInt(B58.indexOf(c));
    if (n >> 128n) return null;
    return Uint8Array.from(n.toString(16).padStart(32, "0").match(/../g), (x) => parseInt(x, 16));
  }

  const octets = (texte) => Uint8Array.from(atob(texte.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));

  async function dechiffrer(contenu, brute) {
    const tout = octets(contenu);
    const k = await crypto.subtle.importKey("raw", brute, "AES-GCM", false, ["decrypt"]);
    const clair = await crypto.subtle.decrypt({ name: "AES-GCM", iv: tout.subarray(0, 12) }, k, tout.subarray(12));
    return JSON.parse(new TextDecoder().decode(clair));
  }

  let oublier = () => {}; // attente d'une page précédente, abandonnée quand une autre s'ouvre

  function montrer(page, fin) {
    oublier();
    const titre = String(page.titre || T.origine).slice(0, 200);
    document.title = titre;
    $("origine").textContent = T.origine;
    const jour = (forme) => new Date(fin * 1000).toLocaleDateString(fr ? "fr-FR" : "en-GB", forme);
    $("fin").textContent = T.jusque(jour({ day: "numeric", month: "long", year: "numeric" }));
    $("fin-courte").textContent = T.court(jour({ day: "numeric", month: "short" }));
    $("signaler").textContent = T.signaler;
    $("signaler").href = `mailto:${CONTACT}?subject=${encodeURIComponent(T.signalement[0])}&body=${encodeURIComponent(T.signalement[1].replace("{lien}", location.href))}`;
    const cadre = $("page");
    cadre.title = titre;
    // Le cadre annonce qu'il est prêt. S'il se tait (chargement interrompu), il est rechargé, deux fois au plus.
    let essais = 0;
    const garde = setInterval(() => {
      if (++essais > 2) return oublier(), dire("panne");
      cadre.src = "/cadre.html";
    }, 5000);
    const pret = (e) => {
      if (e.source !== cadre.contentWindow || !e.data || e.data.ragoria !== "cadre") return;
      oublier();
      cadre.contentWindow.postMessage({ page: String(page.html || "") }, "*");
      $("attente").hidden = true;
      cadre.hidden = $("pied").hidden = false;
    };
    oublier = () => {
      clearInterval(garde);
      removeEventListener("message", pret);
    };
    addEventListener("message", pret);
    cadre.src = "/cadre.html";
  }

  /** Réponse de l'hébergement. Une coupure passagère ne se montre pas : deux nouveaux essais, puis on le dit. */
  async function demander(id) {
    for (let essai = 0; ; essai++) {
      let r = null, corps = null;
      try {
        r = await fetch(HEBERGEMENT + id, { credentials: "omit", referrerPolicy: "no-referrer" });
        corps = await r.json();
      } catch {
        /* réseau coupé, ou réponse interrompue */
      }
      if ((corps && r.status < 500) || essai === 2) return { r, corps };
      await new Promise((suite) => setTimeout(suite, 600 * (essai + 1)));
    }
  }

  try {
    sessionStorage.removeItem("essais"); // le lecteur est arrivé : les reprises d'index.html repartent de zéro
  } catch {
    /* stockage interdit par le navigateur */
  }

  async function ouvrir() {
    dire("ouverture");
    const id = (location.pathname.match(/^\/([A-Za-z0-9_-]{22})\/?$/) || [])[1];
    const brute = cle(location.hash);
    if (!id || !brute) return dire("incomplet");
    const { r, corps } = await demander(id);
    if (!r || !r.ok || !corps) {
      const code = corps && corps.error && corps.error.code;
      return dire(["inconnu", "fin", "arrete", "retire", "indisponible"].includes(code) ? code : "panne");
    }
    try {
      montrer(await dechiffrer(corps.contenu, brute), corps.fin);
    } catch {
      dire("incomplet"); // clé tronquée ou modifiée : le contenu ne s'ouvre pas
    }
  }

  $("encore").textContent = T.encore;
  $("encore").addEventListener("click", ouvrir);
  addEventListener("hashchange", ouvrir);
  ouvrir();
})();
