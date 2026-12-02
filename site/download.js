/* Ragoria — formulaire de téléchargement : trois étapes, enregistrement privé, puis installateur. */
(function () {
  "use strict";
  var modal = document.getElementById("dl-modal");
  if (!modal) return;
  var form = document.getElementById("dlm-form");
  var panels = [].slice.call(modal.querySelectorAll(".dlm-panel"));
  var dots = [].slice.call(modal.querySelectorAll(".dlm-steps li"));
  var back = modal.querySelector(".dlm-back"), next = modal.querySelector(".dlm-next");
  var errorBox = modal.querySelector(".dlm-error"), done = modal.querySelector(".dlm-done");
  var step = 0, openedAt = 0, lastFocus = null, busy = false;
  var KEY = "ragoria.prospect";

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
    next.querySelector("span").textContent = i === panels.length - 1 ? "Télécharger" : "Continuer";
    errorBox.textContent = "";
    var first = panels[i].querySelector("input:not([type=radio]):not([type=checkbox]), textarea, select, input");
    if (first) setTimeout(function () { first.focus({ preventScroll: true }); }, 260);
  }

  function open(e) {
    if (e) e.preventDefault();
    lastFocus = document.activeElement;
    var known = store(true);
    modal.hidden = false;
    document.body.classList.add("dlm-lock");
    requestAnimationFrame(function () { modal.classList.add("open"); });
    openedAt = Date.now();
    if (known && known.id) { quick(known); return; }
    form.hidden = false; done.hidden = true;
    show(0);
  }

  function close() {
    modal.classList.remove("open");
    document.body.classList.remove("dlm-lock");
    setTimeout(function () { modal.hidden = true; }, 320);
    if (lastFocus) lastFocus.focus({ preventScroll: true });
  }

  function fail(message, champ) {
    errorBox.textContent = message;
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
          profil: "Choisissez votre profil.", pays: "Choisissez votre pays.", consentement: "Cochez votre accord pour télécharger." };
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

  function send(payload) {
    busy = true; next.classList.add("loading"); next.disabled = true;
    return fetch("/api/telechargement", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(payload) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .finally(function () { busy = false; next.classList.remove("loading"); next.disabled = false; });
  }

  function quick(known) {
    form.hidden = true; done.hidden = true;
    send({ retour_id: known.id }).then(function (res) {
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
      site: data.get("site") || "", ouvert_depuis_ms: Date.now() - openedAt,
    };
    send(payload).then(function (res) {
      if (!res.ok) { fail(res.j.message || "Envoi impossible.", res.j.champ); return; }
      store(false, { id: res.j.id, nom: payload.nom });
      finish(res.j.url, payload.nom);
    }).catch(function () { fail("Connexion impossible. Réessayez dans un instant."); });
  });
  back.addEventListener("click", function () { if (step > 0) show(step - 1); });
  [].slice.call(document.querySelectorAll("[data-download]")).forEach(function (a) { a.addEventListener("click", open); });
  [].slice.call(modal.querySelectorAll("[data-close]")).forEach(function (b) { b.addEventListener("click", close); });
  modal.addEventListener("keydown", function (e) {
    if (e.key === "Escape") close();
    if (e.key !== "Tab") return;
    var f = [].slice.call(modal.querySelectorAll("button, input, select, textarea, a[href]")).filter(function (x) { return !x.disabled && x.offsetParent !== null && x.tabIndex >= 0; });
    if (!f.length) return;
    if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
    else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
  });
  if (location.hash === "#telecharger-maintenant") open();
})();
