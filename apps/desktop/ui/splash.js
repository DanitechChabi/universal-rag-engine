// Écran de démarrage : suit les événements du lanceur (ADR-0033). Aucune donnée n'y transite.
(function () {
  "use strict";
  const tauri = window.__TAURI__;
  const $ = (id) => document.getElementById(id);
  const STEPS = {
    profile: "Ouverture du profil local",
    database: "Démarrage de la base de données",
    backup: "Sauvegarde avant mise à jour",
    migrate: "Mise à jour de la base",
    bootstrap: "Création de votre espace",
    vectors: "Démarrage de l'index",
    models: "Téléchargement des modèles d'analyse",
    api: "Chargement des modèles",
  };

  function render(s) {
    if (!s) return;
    const error = s.state === "error";
    $("starting").hidden = error;
    $("error").hidden = !error;
    if (error) {
      $("error-text").textContent = s.message || "Erreur inconnue.";
      $("retry").focus();
      return;
    }
    $("status").textContent = s.message || STEPS[s.step] || "Démarrage des services…";
    const fill = $("fill");
    if (typeof s.pct === "number") {
      fill.classList.add("determinate");
      fill.style.width = Math.max(2, Math.min(100, s.pct)) + "%";
      $("fill").parentElement.setAttribute("aria-valuenow", String(Math.round(s.pct)));
    } else {
      fill.classList.remove("determinate");
      fill.style.width = "";
    }
    if (s.state === "ready") $("status").textContent = "Ouverture de votre espace…";
  }

  if (!tauri) {
    render({ state: "starting", message: "Aperçu hors de l'application." });
    return;
  }
  const invoke = tauri.core.invoke;
  tauri.event.listen("backend", (e) => render(e.payload));
  invoke("backend_status").then(render);
  invoke("app_info").then((i) => { $("version").textContent = "Version " + i.version; });
  $("retry").addEventListener("click", () => {
    render({ state: "starting", message: "Nouvel essai…" });
    invoke("restart_backend");
  });
  $("logs").addEventListener("click", () => invoke("open_logs"));
})();
