// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Page « Acheter » (ADR-0079) : formulaire, reçu daté avant paiement, retour de SasPay, licence.
(() => {
  const racine = document.getElementById("achat");
  if (!racine) return;
  const $ = (s) => racine.querySelector(s);
  const form = $(".buy-form");
  const erreur = $(".buy-err");
  const etat = (e) => (racine.dataset.etat = e);
  const fcfa = (n) => `${new Intl.NumberFormat("fr-FR").format(n)} FCFA`;
  const jour = (iso) =>
    new Date(`${iso}T00:00:00Z`).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
  const aujourdhui = () => new Date().toISOString().slice(0, 10);
  // Même calcul que la boutique (api/_boutique.js, finPeriode).
  function fin(debut, mois) {
    const d = new Date(`${debut}T00:00:00Z`);
    const c = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + mois, 1));
    const dernier = new Date(Date.UTC(c.getUTCFullYear(), c.getUTCMonth() + 1, 0)).getUTCDate();
    c.setUTCDate(Math.min(d.getUTCDate(), dernier));
    c.setUTCDate(c.getUTCDate() - 1);
    return c.toISOString().slice(0, 10);
  }
  const memoire = {
    lire: (id) => { try { return localStorage.getItem(`ragoria.achat.${id}`); } catch { return null; } },
    ecrire: (id, j) => { try { localStorage.setItem(`ragoria.achat.${id}`, j); } catch { /* navigation privée */ } },
  };

  let tarif = null;
  let mois = 12;

  function recu() {
    const u = Math.max(1, Math.floor(Number(form.utilisateurs.value) || 1));
    const d = aujourdhui();
    $("[data-periode]").textContent = `Couvert du ${jour(d)} au ${jour(fin(d, mois))} inclus, à partir du paiement`;
    $("[data-calcul]").textContent = `${u} utilisateur${u > 1 ? "s" : ""} × ${mois} mois × ${fcfa(tarif.prix_utilisateur_mois)}`;
    const total = tarif.prix_utilisateur_mois * u * mois;
    $("[data-total]").textContent = fcfa(total);
    $(".buy-pay").textContent = `Payer ${fcfa(total)}`;
  }

  function formulaire() {
    const seg = $("[data-durees]");
    mois = tarif.durees.includes(12) ? 12 : tarif.durees[tarif.durees.length - 1];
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
    recu();
    etat("formulaire");
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    erreur.hidden = true;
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
    etat("payee");
  }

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
