// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Écran de démarrage : suit les événements du lanceur (ADR-0033). Aucune donnée n'y transite.
(function () {
  "use strict";
  const tauri = window.__TAURI__;
  const $ = (id) => document.getElementById(id);
  const STEPS = {
    profile: "Ouverture de vos réglages",
    database: "Ouverture de vos documents",
    backup: "Sauvegarde avant la mise à jour",
    restore: "Remise en place de votre sauvegarde",
    migrate: "Mise à jour de Ragoria",
    bootstrap: "Création de votre espace",
    vectors: "Démarrage de la recherche",
    models: "Téléchargement de ce qui sert à lire vos documents",
    api: "Derniers préparatifs",
  };

  // Une phrase d'aide seulement quand l'attente sort de l'ordinaire.
  const FIRST = "Première ouverture : Ragoria s'installe. Comptez quelques minutes, une seule fois.";
  const HINTS = {
    bootstrap: FIRST,
    models: FIRST,
    backup: "Ragoria met vos données à l'abri avant de se mettre à jour.",
    restore: "Vos fichiers ne sont pas touchés. Quelques minutes au plus.",
  };

  // Où en est l'encre à la fin de chaque étape (%). Dans une étape, elle avance de plus en plus lentement vers ce repère
  // sans l'atteindre trop tôt ; elle ne recule jamais.
  const REACH = { profile: 10, database: 32, backup: 40, restore: 40, migrate: 46, bootstrap: 52, vectors: 66, models: 84, api: 94 };

  let failure = null;
  let reached = 0;

  function ink(to) {
    reached = Math.max(reached, to);
    $("mot").style.setProperty("--encre", reached * 1.09 + "%");
    $("mot").setAttribute("aria-valuenow", String(Math.round(reached)));
  }

  /** La panne, et le geste qui la règle : remettre la dernière sauvegarde, quand le lanceur en a trouvé une. */
  function showFailure() {
    const restore = failure.action === "restore" && failure.label;
    $("error-title").textContent = "Ragoria n'a pas pu démarrer";
    $("error-text").textContent = failure.message || "Erreur inconnue.";
    $("buttons").hidden = false;
    $("confirm").hidden = true;
    $("restore").hidden = !restore;
    $("restore").textContent = restore || "";
    $("retry").classList.toggle("primary", !restore);
    (restore ? $("restore") : $("retry")).focus();
  }

  function askRestore() {
    $("error-title").textContent = failure.label + " ?";
    $("error-text").textContent =
      "Ragoria reviendra à l'état de ce jour-là. Vos fichiers ne changent pas, et ceux ajoutés depuis seront relus tout seuls. "
      + "Les conversations et les documents déposés dans Ragoria depuis, eux, ne reviendront pas. La base actuelle est mise de côté, rien n'est effacé.";
    $("buttons").hidden = true;
    $("confirm").hidden = false;
    $("confirm-no").focus();
  }

  function render(s) {
    if (!s) return;
    const error = s.state === "error";
    document.body.classList.toggle("panne", error);
    $("starting").hidden = error;
    $("error").hidden = !error;
    if (error) {
      failure = s;
      showFailure();
      return;
    }
    const pct = typeof s.pct === "number" ? Math.min(100, Math.max(0, s.pct)) : null;
    // Le lanceur peut ajouter une seconde ligne : « 540 Mo sur 1,3 Go, encore 12 minutes » (ADR-0131).
    const [line, detail] = (s.message || STEPS[s.step] || "Un instant…").split("\n");
    $("status").textContent = line + (pct === null ? "" : " · " + Math.round(pct) + " %");
    $("hint").textContent = detail || HINTS[s.step] || "";
    if (s.state === "ready") {
      ink(100);
      $("status").textContent = "Ouverture de votre espace…";
    } else if (pct !== null) {
      ink(REACH.vectors + ((REACH.models - REACH.vectors) * pct) / 100);
    } else if (REACH[s.step]) {
      ink(REACH[s.step]);
    }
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
    reached = 0;
    render({ state: "starting", message: "Nouvel essai…" });
    ink(0);
    invoke("restart_backend");
  });
  $("logs").addEventListener("click", () => invoke("open_logs"));
  $("restore").addEventListener("click", askRestore);
  $("confirm-no").addEventListener("click", showFailure);
  $("confirm-yes").addEventListener("click", () => {
    reached = 0;
    render({ state: "starting", step: "restore", message: STEPS.restore + "…" });
    invoke("restore_backup");
  });
})();
