// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* Ragoria : formulaire en deux étapes, enregistrement privé, puis selon le bouton :
   téléchargement de l'installateur, ou compte de démonstration en ligne (ADR-0037). */
(function () {
  "use strict";
  var modal = document.getElementById("dl-modal");
  if (!modal) return;
  var form = document.getElementById("dlm-form");
  var panels = [].slice.call(modal.querySelectorAll(".dlm-panel"));
  var dots = [].slice.call(modal.querySelectorAll(".dlm-steps li"));
  var back = modal.querySelector(".dlm-back"), next = modal.querySelector(".dlm-next");
  var errorBox = modal.querySelector(".dlm-error"), done = modal.querySelector(".dlm-done:not(.dlm-done-demo)");
  var doneDemo = modal.querySelector(".dlm-done-demo"), pending = modal.querySelector(".dlm-done-pending"), pc = modal.querySelector(".dlm-done-pc");
  var entete = modal.querySelector(".dlm-steps"), sous = modal.querySelector(".dlm-sous"), suite = modal.querySelector(".dlm-suite");
  // Un installateur Windows ne sert à rien sur un téléphone : on propose d'envoyer le lien vers l'ordinateur.
  var ANDROID = /android/i.test(navigator.userAgent);
  var IOS = /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  var step = 0, openedAt = 0, lastFocus = null, busy = false, mode = "telechargement";
  var KEY = "ragoria.prospect";
  var ferme = false; // installateur Windows momentanément hors ligne : dit avant de remplir le formulaire
  var EN = document.documentElement.lang === "en";
  var L = function (fr, en) { return EN ? en : fr; };
  var MODES = {
    telechargement: {
      eyebrow: "Ragoria pour Windows", title: "Avant de télécharger", last: "Télécharger", endpoint: "/api/telechargement",
      sous: "Le téléchargement démarre à la fin de ces deux étapes.",
      accord: "J’accepte qu’Archivexa, éditeur de Ragoria, garde ces informations trois ans, pour suivre les téléchargements de Ragoria et me recontacter au sujet de mon essai.",
      manque: "Cochez votre accord pour télécharger.",
    },
    android: {
      eyebrow: "Ragoria pour Android", title: "Avant de télécharger", last: "Télécharger", endpoint: "/api/telechargement", plateforme: "android",
      sous: "Le téléchargement démarre à la fin de ces deux étapes.",
      accord: "J’accepte qu’Archivexa, éditeur de Ragoria, garde ces informations trois ans, pour suivre les téléchargements de Ragoria et me recontacter au sujet de mon essai.",
      manque: "Cochez votre accord pour télécharger.",
    },
    demo: {
      eyebrow: "Démonstration en ligne", title: "Essayer Ragoria", last: "Créer mon accès", endpoint: "/api/demande-demo",
      sous: "Gratuit pendant 7 jours. Vos accès s’affichent à la fin de ces deux étapes.",
      accord: "J’accepte qu’Archivexa, éditeur de Ragoria, garde ces informations trois ans, pour ouvrir mon compte de démonstration et me recontacter au sujet de mon essai.",
      manque: "Cochez votre accord pour ouvrir un compte de démonstration.",
    },
  };

  if (EN) {
    var accordDl = "I agree that Archivexa, the publisher of Ragoria, may keep this information for three years, to track Ragoria downloads and contact me about my trial.";
    MODES.telechargement.eyebrow = "Ragoria for Windows"; MODES.android.eyebrow = "Ragoria for Android";
    MODES.telechargement.title = MODES.android.title = "Before you download";
    MODES.telechargement.last = MODES.android.last = "Download";
    MODES.telechargement.accord = MODES.android.accord = accordDl;
    MODES.telechargement.manque = MODES.android.manque = "Tick the box to agree before downloading.";
    MODES.demo.eyebrow = "Online demo"; MODES.demo.title = "Try Ragoria"; MODES.demo.last = "Create my access";
    MODES.demo.accord = "I agree that Archivexa, the publisher of Ragoria, may keep this information for three years, to open my demo account and contact me about my trial.";
    MODES.demo.manque = "Tick the box to agree before opening a demo account.";
    MODES.telechargement.sous = MODES.android.sous = "The download starts after these two steps.";
    MODES.demo.sous = "Free for 7 days. Your login details appear after these two steps.";
  }

  if (window.RAGORIA_CONTACT) modal.querySelector(".dlm-contact").textContent = L(" en écrivant à ", " by writing to ") + window.RAGORIA_CONTACT;

  function store(get, value) {
    try { if (get) return JSON.parse(localStorage.getItem(KEY) || "null"); localStorage.setItem(KEY, JSON.stringify(value)); }
    catch (e) { return null; }
  }

  function show(i) {
    step = i;
    panels.forEach(function (p, j) {
      p.classList.toggle("on", j === i);
      p.classList.toggle("before", j < i);
      p.inert = j !== i; // masquée mais toujours envoyée (un fieldset « disabled » serait exclu)
    });
    dots.forEach(function (d, j) { d.classList.toggle("on", j <= i); d.classList.toggle("now", j === i); });
    back.hidden = i === 0;
    next.querySelector("span").textContent = i === panels.length - 1 ? MODES[mode].last : L("Continuer", "Continue");
    errorBox.textContent = "";
    var first = panels[i].querySelector("input:not([type=radio]):not([type=checkbox]), textarea, select, input");
    if (first) setTimeout(function () { first.focus({ preventScroll: true }); }, 260);
  }

  // Ce que le navigateur sait déjà : le métier choisi dans l'essai (essai.js) et le pays du fuseau horaire. Rien n'est
  // envoyé à ce moment ; la personne voit les deux réponses et peut les changer.
  function proposer() {
    var metier = form.elements.profil, pays = form.elements.pays, fuseau = "";
    if (metier && !metier.value && window.RAGORIA_PROFIL) metier.value = window.RAGORIA_PROFIL;
    try { fuseau = Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (err) { /* navigateur ancien */ }
    if (pays && !pays.value && fuseau) [].slice.call(pays.options).forEach(function (o) {
      if ((o.getAttribute("data-fuseau") || "").split(" ").indexOf(fuseau) >= 0) pays.value = o.value;
    });
  }

  function open(e, m) {
    if (e) e.preventDefault();
    mode = m || "telechargement";
    var cfg = MODES[mode];
    modal.querySelector(".dlm-eyebrow").textContent = cfg.eyebrow;
    modal.querySelector("#dlm-title").textContent = cfg.title;
    modal.querySelector(".dlm-accord").textContent = cfg.accord;
    if (sous) sous.textContent = cfg.sous;
    lastFocus = document.activeElement;
    var known = store(true);
    modal.hidden = false;
    document.body.classList.add("dlm-lock");
    requestAnimationFrame(function () { modal.classList.add("open"); });
    openedAt = Date.now();
    done.hidden = true; doneDemo.hidden = true; pending.hidden = true;
    entete.hidden = false; if (sous) sous.hidden = false;
    if (pc) pc.hidden = true;
    proposer();
    if (pc && mode === "telechargement" && (ANDROID || IOS)) { versOrdinateur(); return; }
    var clos = ferme && mode === "telechargement";
    next.disabled = clos;
    if (clos) {
      form.hidden = false;
      show(0);
      fail(L("Le téléchargement pour Windows est fermé pour le moment. Réessayez plus tard ou écrivez-nous.", "The Windows download is closed for now. Try again later or write to us."));
      return;
    }
    if ((mode === "telechargement" || mode === "android") && known && known.id) { quick(known); return; }
    form.hidden = false;
    show(0);
  }

  function versOrdinateur() {
    form.hidden = true; pc.hidden = false; entete.hidden = true;
    if (sous) sous.hidden = true;
    modal.querySelector("#dlm-title").textContent = L("À ouvrir sur un ordinateur", "To open on a computer");
    envoyer.focus({ preventScroll: true });
  }
  if (pc) {
    var ADRESSE = "https://ragoria.vercel.app/" + (EN ? "en/" : "") + "installer/#telecharger-maintenant";
    var envoyer = pc.querySelector(".dlm-envoyer"), libelleEnvoi = envoyer.textContent;
    envoyer.addEventListener("click", function () {
      function copie() { copier(ADRESSE).then(function (ok) { envoyer.textContent = ok ? L("Lien copié", "Link copied") : ADRESSE; setTimeout(function () { envoyer.textContent = libelleEnvoi; }, 2600); }); }
      if (navigator.share) navigator.share({ title: L("Ragoria pour Windows", "Ragoria for Windows"), text: L("À ouvrir sur mon ordinateur :", "To open on my computer:"), url: ADRESSE }).catch(function (err) { if (err && err.name !== "AbortError") copie(); });
      else copie();
    });
    pc.querySelector(".dlm-vers-demo").addEventListener("click", function (e) { pc.hidden = true; var avant = lastFocus; open(e, "demo"); lastFocus = avant; });
  }

  function close() {
    modal.classList.remove("open");
    document.body.classList.remove("dlm-lock");
    setTimeout(function () { modal.hidden = true; }, 320);
    if (lastFocus) lastFocus.focus({ preventScroll: true });
  }

  function fail(message, champ) {
    var target = null;
    if (champ) {
      var el = form.elements[champ];
      target = el && el.length && !el.tagName ? el[0] : el;
      var at = target ? panels.findIndex(function (p) { return p.contains(target); }) : -1;
      // show() efface la zone d'erreur : on change d'étape d'abord, puis on écrit le message.
      if (at >= 0 && at !== step) show(at);
    }
    errorBox.textContent = message;
    errorBox.classList.remove("shake"); void errorBox.offsetWidth; errorBox.classList.add("shake");
    if (target) setTimeout(function () { target.focus({ preventScroll: true }); }, 280);
  }

  function check(i) {
    var p = panels[i];
    var fields = [].slice.call(p.querySelectorAll("input, select, textarea"));
    for (var k = 0; k < fields.length; k++) {
      var f = fields[k];
      if (!f.checkValidity()) {
        var labels = EN ? { nom: "Enter your name.", email: "Enter a valid email address.", organisation: "Enter your organisation.",
          profil: "Choose your profession.", pays: "Choose your country.", consentement: MODES[mode].manque } :
          { nom: "Indiquez votre nom.", email: "Indiquez une adresse e-mail valide.", organisation: "Indiquez votre organisation.",
          profil: "Choisissez votre métier.", pays: "Choisissez votre pays.", consentement: MODES[mode].manque };
        fail(labels[f.name] || L("Vérifiez ce champ.", "Check this field."), f.name);
        return false;
      }
    }
    return true;
  }

  function finish(url, name) {
    form.hidden = true;
    done.hidden = false;
    fini(L("C’est parti", "Here it comes"));
    modal.querySelector(".dlm-name").textContent = name ? ", " + name.split(" ")[0] : "";
    modal.querySelector(".dlm-link").href = url;
    if (suite) suite.href = (EN ? "/en" : "") + "/installer/#" + (mode === "android" ? "android" : "windows") + "-2";
    setTimeout(function () { window.location.href = url; }, 900);
  }

  // Le formulaire est rempli : ses deux étapes et sa consigne n'ont plus rien à dire.
  function fini(titre) {
    entete.hidden = true;
    if (sous) sous.hidden = true;
    if (titre) modal.querySelector("#dlm-title").textContent = titre;
  }

  // Copie avec repli : sur Android (navigateur intégré, page sans permission), l'API du presse-papiers
  // manque ou refuse ; on passe alors par une zone de texte sélectionnée.
  function copier(texte) {
    function repli() {
      try {
        var zone = document.createElement("textarea");
        zone.value = texte; zone.setAttribute("readonly", ""); zone.style.position = "fixed"; zone.style.opacity = "0";
        document.body.appendChild(zone); zone.select(); zone.setSelectionRange(0, texte.length);
        var ok = document.execCommand("copy"); zone.remove(); return ok;
      } catch (e) { return false; }
    }
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(texte).then(function () { return true; }, function () { return repli(); });
    }
    return Promise.resolve(repli());
  }

  function showAccess(j, name) {
    form.hidden = true;
    doneDemo.hidden = false;
    fini();
    doneDemo.querySelector(".dlm-name").textContent = name ? ", " + name.split(" ")[0] : "";
    doneDemo.querySelector(".dlm-login").textContent = j.login;
    doneDemo.querySelector(".dlm-password").textContent = j.password;
    doneDemo.querySelector(".dlm-days").textContent = String(j.jours || 7);
    doneDemo.querySelector(".dlm-mailed").hidden = !j.courriel; // copie par courriel (ADR-0075)
    // Lien d'accès à usage unique (ADR-0082) : le visiteur entre directement ; l'identifiant suit pour
    // préremplir la connexion si le lien a déjà servi. Sans lien (ancien serveur) : les identifiants.
    var open = doneDemo.querySelector(".dlm-open");
    var direct = typeof j.entree === "string" && j.entree;
    open.href = (j.url || "/demo") + (direct ? "#entree=" + encodeURIComponent(j.entree) + "&identifiant=" + encodeURIComponent(j.login) : "");
    doneDemo.querySelector(".dlm-direct").hidden = !direct;
    doneDemo.querySelector(".dlm-keep").textContent = direct
      ? L("Pour vos prochaines visites, gardez vos accès (touchez une ligne pour la copier) :", "For your next visits, keep your login details (tap a line to copy it):")
      : L("Vos accès, à saisir dans la démonstration (touchez une ligne pour la copier) :", "Your login details, to enter in the demo (tap a line to copy it):");
    function marquer(el, ok, libelle) {
      var pill = el.querySelector(".dlm-copy") || el;
      pill.textContent = ok ? L("Copié", "Copied") : L("Sélectionnez", "Select it");
      el.classList.toggle("done", ok);
      if (!ok) {
        // Copie refusée : le texte est sélectionné pour un appui long « Copier ».
        var code = el.querySelector("code");
        if (code && window.getSelection) { var r = document.createRange(); r.selectNodeContents(code); var sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(r); }
      }
      setTimeout(function () { pill.textContent = libelle; el.classList.remove("done"); }, 2200);
    }
    [].slice.call(doneDemo.querySelectorAll(".dlm-cred")).forEach(function (b) {
      var libelle = L("Copier", "Copy");
      b.querySelector(".dlm-copy").textContent = libelle; b.classList.remove("done");
      b.onclick = function () { copier(j[b.getAttribute("data-copy")]).then(function (ok) { marquer(b, ok, libelle); }); };
    });
    var all = doneDemo.querySelector(".dlm-copy-all");
    var libelleTout = L("Copier l’identifiant et le mot de passe", "Copy username and password");
    all.textContent = libelleTout; all.classList.remove("done");
    all.onclick = function () {
      var texte = L("Identifiant : ", "Username: ") + j.login + "\n" + L("Mot de passe : ", "Password: ") + j.password;
      copier(texte).then(function (ok) { marquer(all, ok, libelleTout); });
    };
    open.focus({ preventScroll: true });
  }

  // Démonstration momentanément indisponible : la demande est gardée, le visiteur sait ce qui suit.
  function showPending(j, name) {
    form.hidden = true;
    pending.hidden = false;
    fini();
    pending.querySelector(".dlm-name").textContent = name ? ", " + name.split(" ")[0] : "";
    pending.querySelector(".dlm-email").textContent = j.email || "";
    pending.querySelector("h3").focus({ preventScroll: true });
  }

  function send(payload) {
    busy = true; next.classList.add("loading"); next.disabled = true;
    return fetch(MODES[mode].endpoint, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(payload) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .finally(function () { busy = false; next.classList.remove("loading"); next.disabled = false; });
  }

  function quick(known) {
    form.hidden = true; done.hidden = true;
    send({ retour_id: known.id, plateforme: MODES[mode].plateforme || "windows" }).then(function (res) {
      if (res.ok) finish(res.j.url, known.nom);
      else { store(false, null); form.hidden = false; show(0); if (!res.j.formulaire && res.j.message) fail(res.j.message); }
    }).catch(function () { form.hidden = false; show(0); fail(L("Connexion impossible. Réessayez dans un instant.", "Can’t connect. Try again in a moment.")); });
  }

  // Sur la page « Installer », la suite est juste derrière le formulaire : il se referme dessus (ADR-0130). Ailleurs, elle
  // s'ouvre à côté, pour ne pas interrompre le téléchargement qui commence.
  if (suite && /\/installer\/$/.test(location.pathname)) {
    suite.removeAttribute("target");
    suite.addEventListener("click", function () { lastFocus = null; close(); });
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    if (busy || !check(step)) return;
    if (step < panels.length - 1) { show(step + 1); return; }
    var data = new FormData(form);
    var payload = {
      nom: data.get("nom"), email: data.get("email"), organisation: data.get("organisation"),
      profil: data.get("profil"), pays: data.get("pays"), usage: data.get("usage") || "",
      consentement: data.get("consentement") === "on", nouvelles: data.get("nouvelles") === "on",
      site: data.get("site") || "", ouvert_depuis_ms: Date.now() - openedAt, plateforme: MODES[mode].plateforme || "windows",
    };
    send(payload).then(function (res) {
      if (!res.ok) { fail(res.j.message || L("Envoi impossible.", "Couldn’t send."), res.j.champ); return; }
      if (mode === "demo" && res.j.en_attente) { showPending(res.j, payload.nom); return; }
      if (mode === "demo") { showAccess(res.j, payload.nom); return; }
      store(false, { id: res.j.id, nom: payload.nom });
      finish(res.j.url, payload.nom);
    }).catch(function () { fail(L("Connexion impossible. Réessayez dans un instant.", "Can’t connect. Try again in a moment.")); });
  });
  back.addEventListener("click", function () { if (step > 0) show(step - 1); });
  [].slice.call(document.querySelectorAll("[data-download]")).forEach(function (a) { a.addEventListener("click", function (e) { open(e, "telechargement"); }); });
  [].slice.call(document.querySelectorAll("[data-download-android]")).forEach(function (a) { a.addEventListener("click", function (e) { open(e, "android"); }); });
  // Version et taille de l'installateur : celles de la dernière version publiée, sans retoucher la page.
  var meta = document.getElementById("dl-meta");
  if (meta && window.fetch) {
    fetch("/api/telechargement").then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      var w = j && j.windows;
      if (j && j.ferme) { ferme = true; meta.textContent = L("Téléchargement fermé pour le moment", "Download closed for now"); }
      if (w && w.version && w.taille) meta.textContent = L("Préversion ", "Preview ") + w.version + " · " + Math.round(w.taille / 1e6) + L(" Mo", " MB");
    }).catch(function () { /* le texte de la page suffit */ });
  }
  // Sur un téléphone Android, l'application Android passe devant l'installateur Windows. Sur un iPhone, seule la démo
  // en ligne s'ouvre : les deux téléchargements laissent la place.
  var win = document.querySelector(".hero-ctas [data-download]"), and = document.querySelector(".hero-ctas [data-download-android]");
  if (IOS && win && and) win.hidden = and.hidden = true;
  if (ANDROID) {
    if (win && and) { and.lastChild.textContent = L("Télécharger pour Android", "Download for Android"); win.parentNode.insertBefore(and, win); win.hidden = true; }
    var cards = document.querySelector(".dl-cards"), card = document.querySelector(".dl-cards [data-download-android]");
    if (cards && card) cards.insertBefore(card.closest(".dl-card"), cards.firstElementChild);
  }
  document.addEventListener("click", function (e) { if (e.target.closest && e.target.closest("[data-demo]")) open(e, "demo"); }); // y compris les liens posés par votre.js
  [].slice.call(modal.querySelectorAll("[data-close]")).forEach(function (b) { b.addEventListener("click", close); });
  modal.addEventListener("keydown", function (e) {
    if (e.key === "Escape") close();
    if (e.key !== "Tab") return;
    var f = [].slice.call(modal.querySelectorAll("button, input, select, textarea, a[href]")).filter(function (x) { return !x.disabled && x.offsetParent !== null && x.tabIndex >= 0 && !x.closest("[inert]"); });
    if (!f.length) return;
    if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
    else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
  });
  function selonAdresse() {
    if (location.hash === "#telecharger-maintenant") open(null, "telechargement");
    if (location.hash === "#essayer") open(null, "demo");
  }
  selonAdresse();
  window.addEventListener("hashchange", selonAdresse);
})();
