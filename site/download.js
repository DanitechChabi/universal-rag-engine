/* Ragoria — formulaire en trois étapes, enregistrement privé, puis selon le bouton :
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
  var doneDemo = modal.querySelector(".dlm-done-demo");
  var progress = modal.querySelector(".dlm-progress");
  var runs = progress ? [].slice.call(progress.querySelectorAll(".dlm-run li")) : [];
  var lastAccess = null, lastEmail = "", timers = [];
  var step = 0, openedAt = 0, lastFocus = null, busy = false, mode = "telechargement";
  var KEY = "ragoria.prospect";
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var MODES = {
    telechargement: {
      eyebrow: "Ragoria pour Windows", title: "Avant de télécharger", last: "Télécharger", endpoint: "/api/telechargement",
      accord: "J'accepte qu'Archivexa, éditeur de Ragoria, conserve ces informations pour suivre les téléchargements de Ragoria et me recontacter au sujet de mon essai.",
      manque: "Cochez votre accord pour télécharger.",
    },
    android: {
      eyebrow: "Ragoria pour Android", title: "Avant de télécharger", last: "Télécharger", endpoint: "/api/telechargement", plateforme: "android",
      accord: "J'accepte qu'Archivexa, éditeur de Ragoria, conserve ces informations pour suivre les téléchargements de Ragoria et me recontacter au sujet de mon essai.",
      manque: "Cochez votre accord pour télécharger.",
    },
    demo: {
      eyebrow: "Démonstration en ligne", title: "Essayer Ragoria", last: "Créer mon accès", endpoint: "/api/demande-demo",
      accord: "J'accepte qu'Archivexa, éditeur de Ragoria, conserve ces informations pour ouvrir mon compte de démonstration et me recontacter au sujet de mon essai.",
      manque: "Cochez votre accord pour ouvrir un compte de démonstration.",
    },
  };

  if (window.RAGORIA_CONTACT) modal.querySelector(".dlm-contact").textContent = " en écrivant à " + window.RAGORIA_CONTACT;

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
    next.querySelector("span").textContent = i === panels.length - 1 ? MODES[mode].last : "Continuer";
    errorBox.textContent = "";
    var first = panels[i].querySelector("input:not([type=radio]):not([type=checkbox]), textarea, select, input");
    if (first) setTimeout(function () { first.focus({ preventScroll: true }); }, 260);
  }

  function open(e, m) {
    if (e) e.preventDefault();
    mode = m || "telechargement";
    var cfg = MODES[mode];
    modal.querySelector(".dlm-eyebrow").textContent = cfg.eyebrow;
    modal.querySelector("#dlm-title").textContent = cfg.title;
    modal.querySelector(".dlm-accord").textContent = cfg.accord;
    lastFocus = document.activeElement;
    var known = store(true);
    modal.hidden = false;
    document.body.classList.add("dlm-lock");
    requestAnimationFrame(function () { modal.classList.add("open"); });
    openedAt = Date.now();
    done.hidden = true; doneDemo.hidden = true; if (progress) progress.hidden = true;
    if ((mode === "telechargement" || mode === "android") && known && known.id) { quick(known); return; }
    form.hidden = false;
    show(0);
  }

  function close() {
    modal.classList.remove("open");
    document.body.classList.remove("dlm-lock");
    setTimeout(function () { modal.hidden = true; }, 320);
    if (lastFocus) lastFocus.focus({ preventScroll: true });
  }

  function fail(message, champ, action) {
    errorBox.textContent = message;
    if (action) {
      var btn = document.createElement("button");
      btn.type = "button"; btn.className = "dlm-error-action"; btn.textContent = action.label;
      btn.addEventListener("click", function () { action.run(btn); });
      errorBox.appendChild(document.createTextNode(" ")); errorBox.appendChild(btn);
    }
    errorBox.classList.remove("shake"); void errorBox.offsetWidth; errorBox.classList.add("shake");
    if (champ) {
      var el = form.elements[champ];
      var at = panels.findIndex(function (p) { return p.contains(el && el.length && !el.tagName ? el[0] : el); });
      if (at >= 0 && at !== step) show(at);
      var target = el && el.length && !el.tagName ? el[0] : el;
      if (target) target.focus({ preventScroll: true });
    }
  }

  function check(i) {
    var p = panels[i];
    var fields = [].slice.call(p.querySelectorAll("input, select, textarea"));
    for (var k = 0; k < fields.length; k++) {
      var f = fields[k];
      if (!f.checkValidity()) {
        var labels = { nom: "Indiquez votre nom.", email: "Indiquez une adresse e-mail valide.", organisation: "Indiquez votre organisation.",
          profil: "Choisissez votre profil.", pays: "Choisissez votre pays.", consentement: MODES[mode].manque };
        fail(labels[f.name] || "Vérifiez ce champ.", f.name);
        return false;
      }
    }
    return true;
  }

  function finish(url, name) {
    form.hidden = true;
    done.hidden = false;
    modal.querySelector(".dlm-name").textContent = name ? ", " + name.split(" ")[0] : "";
    modal.querySelector(".dlm-link").href = url;
    dots.forEach(function (d) { d.classList.add("on"); });
    setTimeout(function () { window.location.href = url; }, 900);
  }

  function fmtDate(iso) {
    try { return new Date(iso + "T12:00:00Z").toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" }); }
    catch (e) { return iso; }
  }

  // Étapes affichées pendant la création : les deux premières avancent seules, la dernière attend la réponse.
  function startRun() {
    if (!progress) return;
    form.hidden = true; progress.hidden = false;
    progress.querySelector(".dlm-run-last").textContent = "Envoi de vos accès par mail";
    progress.classList.remove("sent");
    runs.forEach(function (li) { li.className = ""; });
    runs[0].className = "now";
    timers = [setTimeout(function () { runs[0].className = "ok"; runs[1].className = "now"; }, 900)];
  }
  function endRun(ok, mailed) {
    timers.forEach(clearTimeout); timers = [];
    if (!progress) return Promise.resolve();
    if (!ok) { progress.hidden = true; form.hidden = false; return Promise.resolve(); }
    runs[0].className = "ok"; runs[1].className = "ok";
    if (!mailed) progress.querySelector(".dlm-run-last").textContent = "Préparation de vos accès";
    runs[2].className = "ok";
    progress.classList.add("sent");
    return new Promise(function (res) { setTimeout(res, reduce ? 0 : 1100); });
  }

  function showAccess(j, name) {
    lastAccess = j;
    form.hidden = true; if (progress) progress.hidden = true;
    doneDemo.hidden = false;
    doneDemo.classList.toggle("mailed", !!j.envoye);
    doneDemo.querySelector(".dlm-demo-title").textContent = j.envoye ? (j.renvoi ? "Nouveaux accès envoyés" : "Vos accès sont partis") : "Vos accès";
    doneDemo.querySelector(".dlm-name").textContent = name && !j.renvoi ? ", " + name.split(" ")[0] : "";
    doneDemo.querySelector(".dlm-to").textContent = j.a || "";
    doneDemo.querySelector(".dlm-demo-lead").hidden = !j.envoye;
    doneDemo.querySelector(".dlm-creds").hidden = !j.login && !j.password;
    doneDemo.querySelector(".dlm-login").textContent = j.login || "";
    doneDemo.querySelector(".dlm-creds div:first-child").hidden = !j.login;
    doneDemo.querySelector(".dlm-pass-row").hidden = !!j.envoye;
    doneDemo.querySelector(".dlm-password").textContent = j.password || "";
    doneDemo.querySelector(".dlm-until").textContent = j.fin ? fmtDate(j.fin) : (j.jours || 7) + " jours";
    doneDemo.querySelector(".dlm-until").parentNode.hidden = !j.fin && !!j.renvoi;
    var tipMail = doneDemo.querySelector(".dlm-tip-mail");
    if (tipMail.classList.contains("warn")) {
      tipMail.classList.remove("warn");
      tipMail.innerHTML = 'Rien reçu après deux minutes ? Regardez dans les courriers indésirables, ou <button class="dlm-resend" type="button">renvoyez vos accès</button>.';
    }
    tipMail.hidden = !j.envoye;
    doneDemo.querySelector(".dlm-open").href = j.url || "/demo";
    var resend = doneDemo.querySelector(".dlm-resend");
    resend.disabled = false; resend.textContent = "renvoyez vos accès";
    resend.onclick = function () { resendAccess(lastEmail, resend); };
    [].slice.call(doneDemo.querySelectorAll(".dlm-copy")).forEach(function (b) {
      b.textContent = "Copier"; b.classList.remove("done");
      b.onclick = function () {
        var text = j[b.getAttribute("data-copy")];
        var ok = function () { b.textContent = "Copié"; b.classList.add("done"); };
        if (navigator.clipboard) navigator.clipboard.writeText(text).then(ok, function () {});
      };
    });
    dots.forEach(function (d) { d.classList.add("on"); });
    doneDemo.querySelector(".dlm-open").focus({ preventScroll: true });
  }

  // Nouveau mot de passe envoyé à la même adresse (compte déjà ouvert, ou mail non reçu).
  function resendAccess(email, button) {
    if (!email || busy) return;
    if (button) { button.disabled = true; button.textContent = "envoi en cours…"; }
    busy = true;
    fetch("/api/demande-demo", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ renvoyer: true, email: email }) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (res) {
        busy = false;
        if (res.ok) {
          var j = { envoye: true, renvoi: true, a: res.j.a, url: "/demo", login: lastAccess && lastAccess.login, fin: lastAccess && lastAccess.fin };
          showAccess(j, "");
          return;
        }
        if (!doneDemo.hidden) { var tip = doneDemo.querySelector(".dlm-tip-mail"); tip.textContent = res.j.message || "Renvoi impossible."; tip.classList.add("warn"); }
        else fail(res.j.message || "Renvoi impossible.", res.j.champ);
      })
      .catch(function () { busy = false; if (button) { button.disabled = false; button.textContent = "renvoyez vos accès"; } fail("Connexion impossible. Réessayez dans un instant."); });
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
      else { store(false, null); form.hidden = false; show(0); }
    }).catch(function () { form.hidden = false; show(0); fail("Connexion impossible. Réessayez dans un instant."); });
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
    if (mode === "demo") {
      lastEmail = payload.email;
      startRun();
      send(payload).then(function (res) {
        return endRun(res.ok, res.ok && res.j.envoye).then(function () {
          if (res.ok) { showAccess(res.j, payload.nom); return; }
          if (res.j.existe) {
            fail(res.j.message, null, { label: "Renvoyer mes accès par mail", run: function (b) { resendAccess(payload.email, b); } });
            return;
          }
          fail(res.j.message || "Envoi impossible.", res.j.champ);
        });
      }).catch(function () { endRun(false); fail("Connexion impossible. Réessayez dans un instant."); });
      return;
    }
    send(payload).then(function (res) {
      if (!res.ok) { fail(res.j.message || "Envoi impossible.", res.j.champ); return; }
      store(false, { id: res.j.id, nom: payload.nom });
      finish(res.j.url, payload.nom);
    }).catch(function () { fail("Connexion impossible. Réessayez dans un instant."); });
  });
  back.addEventListener("click", function () { if (step > 0) show(step - 1); });
  [].slice.call(document.querySelectorAll("[data-download]")).forEach(function (a) { a.addEventListener("click", function (e) { open(e, "telechargement"); }); });
  [].slice.call(document.querySelectorAll("[data-download-android]")).forEach(function (a) { a.addEventListener("click", function (e) { open(e, "android"); }); });
  // Sur un téléphone Android, l'application Android passe devant l'installateur Windows.
  if (/android/i.test(navigator.userAgent)) {
    var win = document.querySelector(".hero-ctas [data-download]"), and = document.querySelector(".hero-ctas [data-download-android]");
    if (win && and) { and.lastChild.textContent = "Télécharger pour Android"; win.parentNode.insertBefore(and, win); win.hidden = true; }
    var cards = document.querySelector(".dl-cards"), card = document.querySelector(".dl-cards [data-download-android]");
    if (cards && card) cards.insertBefore(card.closest(".dl-card"), cards.firstElementChild);
  }
  [].slice.call(document.querySelectorAll("[data-demo]")).forEach(function (a) { a.addEventListener("click", function (e) { open(e, "demo"); }); });
  [].slice.call(modal.querySelectorAll("[data-close]")).forEach(function (b) { b.addEventListener("click", close); });
  modal.addEventListener("keydown", function (e) {
    if (e.key === "Escape") close();
    if (e.key !== "Tab") return;
    var f = [].slice.call(modal.querySelectorAll("button, input, select, textarea, a[href]")).filter(function (x) { return !x.disabled && x.offsetParent !== null && x.tabIndex >= 0; });
    if (!f.length) return;
    if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
    else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
  });
  if (location.hash === "#telecharger-maintenant") open(null, "telechargement");
  if (location.hash === "#essayer") open(null, "demo");
})();
