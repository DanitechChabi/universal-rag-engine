// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Page « Acheter » (ADR-0079, 0137) : formulaire, accord aux conditions, retour de SasPay, licence, reçu, rappel, lien perdu.
(() => {
  const racine = document.getElementById("achat");
  if (!racine) return;
  const $ = (s) => racine.querySelector(s);
  const form = $(".buy-form");
  const erreur = $(".buy-err");
  const etat = (e) => (racine.dataset.etat = e);
  const fcfa = (n) => `${new Intl.NumberFormat("fr-FR").format(n)} FCFA`;
  const jour = (iso) =>
    new Date(`${iso}T00:00:00Z`).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).replace(/^1 /, "1er ");
  const aujourdhui = () => new Date(Date.now() + 3600e3).toISOString().slice(0, 10); // le jour du Bénin, comme la boutique
  // Même calcul que la boutique (api/_boutique.js, finPeriode).
  function fin(debut, mois) {
    const d = new Date(`${debut}T00:00:00Z`);
    const c = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + mois, 1));
    const dernier = new Date(Date.UTC(c.getUTCFullYear(), c.getUTCMonth() + 1, 0)).getUTCDate();
    c.setUTCDate(Math.min(d.getUTCDate(), dernier));
    c.setUTCDate(c.getUTCDate() - 1);
    return c.toISOString().slice(0, 10);
  }
  const plus = (iso, n) => { const d = new Date(`${iso}T00:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
  // Même calcul que la boutique (finRetractation) : quinze jours, du lundi au vendredi.
  function limite(j) {
    let d = j;
    for (let n = 0; n < 15;) { d = plus(d, 1); if (![0, 6].includes(new Date(`${d}T00:00:00Z`).getUTCDay())) n += 1; }
    return d;
  }
  const txt = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const choix = (nom) => form.querySelector(`[name="${nom}"]:checked`)?.value ?? null;
  const memoire = {
    lire: (id) => { try { return localStorage.getItem(`ragoria.achat.${id}`); } catch { return null; } },
    ecrire: (id, j) => { try { localStorage.setItem(`ragoria.achat.${id}`, j); } catch { /* navigation privée */ } },
  };

  let tarif = null;
  let mois = 12;

  function recu() {
    const u = Math.max(1, Math.floor(Number(form.utilisateurs.value) || 1));
    const perso = choix("acheteur") === "consommateur", jusque = limite(aujourdhui());
    $("[data-depart]").hidden = !perso;
    $("[data-limite]").textContent = jour(jusque);
    $("[data-apres]").textContent = jour(plus(jusque, 1));
    const d = perso && choix("depart") === "apres_delai" ? plus(jusque, 1) : aujourdhui();
    $("[data-periode]").textContent = `Couvert du ${jour(d)} au ${jour(fin(d, mois))} inclus${d === aujourdhui() ? ", à partir du paiement" : ""}`;
    $("[data-calcul]").textContent = `${u} utilisateur${u > 1 ? "s" : ""} × ${mois} mois × ${fcfa(tarif.prix_utilisateur_mois)}`;
    const total = tarif.prix_utilisateur_mois * u * mois;
    $("[data-total]").textContent = fcfa(total);
    $(".buy-pay").textContent = `Payer ${fcfa(total)}`;
  }

  function formulaire() {
    const seg = $("[data-durees]");
    // Ce qui a été choisi sur la page « Tarifs » : /acheter/?utilisateurs=4&mois=6
    const choisi = new URLSearchParams(location.search), u = Math.floor(Number(choisi.get("utilisateurs"))), m0 = Number(choisi.get("mois"));
    if (u >= 1 && u <= tarif.max_utilisateurs) form.utilisateurs.value = u;
    mois = tarif.durees.includes(m0) ? m0 : tarif.durees.includes(12) ? 12 : tarif.durees[tarif.durees.length - 1];
    seg.innerHTML = "";
    for (const m of tarif.durees) {
      const l = document.createElement("label");
      l.innerHTML = `<input type="radio" name="mois" value="${m}"><span>${m} mois</span>`;
      const i = l.querySelector("input");
      i.checked = m === mois;
      i.addEventListener("change", () => { mois = m; recu(); });
      seg.append(l);
    }
    $(".buy-sandbox").hidden = !tarif.bac_a_sable;
    form.utilisateurs.addEventListener("input", recu);
    form.querySelectorAll('[name="acheteur"], [name="depart"]').forEach((i) => i.addEventListener("change", recu));
    recu();
    etat("formulaire");
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    erreur.hidden = true;
    // Dans l'ordre du formulaire : la première chose à compléter, et le curseur dessus.
    const manque = form.organisation.value.trim().length < 2 ? ["organisation", "Écrivez le nom de votre organisation, comme dans Ragoria."]
      : form.nom.value.trim().length < 2 ? ["nom", "Écrivez votre nom."]
      : !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(form.email.value.trim()) ? ["email", "Vérifiez votre adresse e-mail : la licence y est envoyée."]
      : !(form.utilisateurs.value >= 1) ? ["utilisateurs", "Indiquez combien de personnes utiliseront Ragoria."]
      : !choix("acheteur") ? ["acheteur", "Dites si vous achetez pour une organisation ou pour vous."]
      : choix("acheteur") === "consommateur" && !choix("depart") ? ["depart", "Choisissez quand votre licence commence."]
      : !form.conditions.checked ? ["conditions", "Acceptez les conditions de vente pour continuer."] : null;
    if (manque) {
      erreur.textContent = manque[1]; erreur.hidden = false;
      form.querySelector(`[name="${manque[0]}"]`).focus();
      return;
    }
    const bouton = $(".buy-pay");
    bouton.disabled = true;
    bouton.textContent = "Ouverture de la page de paiement…";
    try {
      const r = await fetch("/api/achat", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          organisation: form.organisation.value,
          nom: form.nom.value,
          email: form.email.value,
          utilisateurs: Number(form.utilisateurs.value),
          mois,
          origine: "site",
          acheteur: choix("acheteur"),
          depart: choix("acheteur") === "consommateur" ? choix("depart") : "tout_de_suite",
          conditions: form.conditions.checked,
        }),
      });
      const j = await r.json().catch(() => ({}));
      if (r.status !== 201) throw new Error([j.erreur, ...Object.values(j.champs || {})].filter(Boolean).join(" ") || "Échec de la commande.");
      memoire.ecrire(j.commande, j.jeton);
      location.assign(j.checkout_url);
    } catch (err) {
      erreur.textContent = err.message;
      erreur.hidden = false;
      bouton.disabled = false;
      recu();
    }
  });

  async function suivre(id, jeton, essais = 0) {
    etat("attente");
    let v;
    try {
      const r = await fetch("/api/commande", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ commande: id, jeton }) });
      v = await r.json();
      if (!r.ok) throw new Error(v.erreur || "Commande introuvable.");
    } catch (err) {
      $("[data-attente-texte]").textContent = err.message;
      return;
    }
    if (v.statut === "payee" && v.licence) return termine(v, jeton);
    if (v.statut === "expiree" || v.statut === "annulee") {
      $("[data-echec-titre]").textContent = v.statut === "expiree" ? "La page de paiement a expiré" : "Paiement annulé";
      return etat("echec");
    }
    const reprendre = $("[data-reprendre]");
    if (v.checkout_url) { reprendre.href = v.checkout_url; reprendre.hidden = false; }
    if (essais < 30) {
      setTimeout(() => suivre(id, jeton, essais + 1), 4000);
    } else {
      $("[data-attente-texte]").textContent =
        "Aucun paiement confirmé pour l’instant. Si vous avez payé, la confirmation de l’opérateur peut prendre quelques minutes : revenez sur cette page.";
    }
  }

  function termine(v, jeton) {
    $("[data-resume]").textContent =
      `Licence de « ${v.organisation} » pour ${v.utilisateurs} utilisateur${v.utilisateurs > 1 ? "s" : ""}, du ${jour(v.debut)} au ${jour(v.fin)} inclus. Montant payé : ${fcfa(v.montant)}.`;
    $("[data-telecharger]").onclick = () => {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([JSON.stringify(v.licence, null, 2)], { type: "application/json" }));
      a.download = `licence-ragoria-${v.commande}.json`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    };
    const lien = `${location.origin}/acheter/?commande=${v.commande}#jeton=${encodeURIComponent(jeton)}`;
    const a = $("[data-lien]");
    a.href = lien;
    a.textContent = lien;
    if (v.recu) piece(v);
    $("[data-imprimer-recu]").hidden = !v.recu;
    $("[data-imprimer-recu]").onclick = () => window.print();
    $("[data-rappel]").onclick = () => rappel(v, lien);
    etat("payee");
  }

  /** Le reçu : ce que demandent la loi 2007-21 et l'Acte uniforme OHADA, lisible à l'écran et à l'impression. */
  function piece(v) {
    const r = v.recu, e = r.vendeur, heure = new Date(r.paye).toLocaleString("fr-FR", { dateStyle: "long", timeStyle: "short", timeZone: "Africa/Porto-Novo" }).replace(/^1 /, "1er ").replace(/(\d\d):(\d\d)$/, (_, h, m) => `${Number(h)} h ${m}`);
    const ligne = (t, x) => (x ? `<div><dt>${t}</dt><dd>${txt(x)}</dd></div>` : "");
    $("[data-piece]").innerHTML = `<img src="/wordmark-encre.svg" alt="Ragoria" width="108" height="32"><h3>Reçu de paiement</h3><p class="buy-piece-n">Commande ${txt(v.commande)}, payée le ${heure}</p>
      <div class="buy-piece-2"><dl>${ligne("Vendeur", `${e.nom}, entreprise individuelle`)}${ligne("Exploitant", e.exploitant)}${ligne("RCCM", e.rccm)}${ligne("IFU", e.ifu)}${ligne("Adresse", e.adresse)}${ligne("Téléphone", e.telephone)}${ligne("Courriel", e.courriel)}</dl>
      <dl>${ligne("Client", v.organisation)}${ligne("Nom", r.nom)}${ligne("Courriel", r.email)}${ligne("Référence du paiement", r.reference)}</dl></div>
      <table><thead><tr><th scope="col">Produit</th><th scope="col">Calcul</th><th scope="col">Montant</th></tr></thead><tbody><tr><td>Licence Ragoria du ${jour(v.debut)} au ${jour(v.fin)} inclus</td><td>${v.utilisateurs} utilisateur${v.utilisateurs > 1 ? "s" : ""} × ${v.mois} mois × ${fcfa(r.prix)}</td><td>${fcfa(v.montant)}</td></tr></tbody><tfoot><tr><th scope="row" colspan="2">Total payé, TVA non facturée</th><td>${fcfa(v.montant)}</td></tr></tfoot></table>
      <p>Conditions de vente acceptées : version du ${r.conditions ? jour(r.conditions) : "jour de l’achat"}.${r.renoncer_avant ? ` Vous pouvez renoncer à cet achat jusqu’au ${jour(r.renoncer_avant)}.` : ""}</p>`;
  }

  /** Un rendez-vous dans l'agenda de l'acheteur, sept jours avant la fin : rien n'est programmé chez nous. */
  function rappel(v, lien) {
    const j = (iso) => iso.replaceAll("-", ""), avant = plus(v.fin, -7);
    const texte = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Archivexa//Ragoria//FR", "BEGIN:VEVENT", `UID:${v.commande}@ragoria.vercel.app`, `DTSTAMP:${new Date().toISOString().replace(/[-:]|\.\d+/g, "")}`, `DTSTART;VALUE=DATE:${j(avant)}`, `DTEND;VALUE=DATE:${j(plus(avant, 1))}`, `SUMMARY:Licence Ragoria : fin le ${jour(v.fin)}`, `DESCRIPTION:Renouveler : ${location.origin}/acheter/`, `URL:${location.origin}/acheter/?commande=${v.commande}`, "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Licence Ragoria", "TRIGGER:PT9H", "END:VALARM", "END:VEVENT", "END:VCALENDAR", ""].join("\r\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([texte], { type: "text/calendar" }));
    a.download = `fin-de-licence-ragoria-${v.fin}.ics`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  const perdu = document.querySelector("#retrouver form");
  perdu.addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = perdu.querySelector(".buy-err"), b = perdu.querySelector("button");
    err.hidden = true; b.disabled = true;
    try {
      const r = await fetch("/api/commande", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ commande: perdu.commande.value, email: perdu.email.value }) });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.erreur || "Le service ne répond pas. Réessayez dans un instant.");
      memoire.ecrire(j.commande, j.jeton);
      location.assign(`/acheter/?commande=${j.commande}#jeton=${encodeURIComponent(j.jeton)}`);
      if (location.search.includes(j.commande)) location.reload();
    } catch (x) { err.textContent = x.message; err.hidden = false; b.disabled = false; }
  });

  $("[data-verifier]").addEventListener("click", () => {
    const id = new URLSearchParams(location.search).get("commande");
    const j = id && (memoire.lire(id) || new URLSearchParams(location.hash.slice(1)).get("jeton"));
    if (j) suivre(id, j, 30);
  });

  (async () => {
    const id = new URLSearchParams(location.search).get("commande");
    if (id) {
      const jeton = new URLSearchParams(location.hash.slice(1)).get("jeton") || memoire.lire(id);
      if (jeton) {
        memoire.ecrire(id, jeton);
        return suivre(id, jeton);
      }
    }
    try {
      tarif = await (await fetch("/api/boutique")).json();
    } catch {
      tarif = null;
    }
    if (!tarif?.ouvert || !tarif.prix_utilisateur_mois) return etat("ferme");
    formulaire();
  })();
})();
