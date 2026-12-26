// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
const INKED_AT_MOST = 1500; // ms ; le nom est encré en 1 s, au-delà quelque chose bloque : on ouvre
const LIFT = 240; // ms, durée du fondu (.ouverture.fin)

/** Lève l'ouverture écrite dans index.html (ADR-0112) : l'écran est prêt, on attend seulement que le nom soit encré. */
export async function closeOpening(): Promise<void> {
  const screen = document.getElementById("ouverture");
  const state = document.documentElement.dataset.ouverture;
  if (!screen || state === "reprise") return; // « reprise » : le style a été refusé, la page va se recharger
  try {
    sessionStorage.setItem("ragoria-intro", "1");
    if (state !== "panne") sessionStorage.removeItem("ragoria-essais");
  } catch {
    /* stockage indisponible : l'ouverture rejouera, sans conséquence */
  }
  if (state === "vue") {
    screen.remove();
    return;
  }
  const ink = screen.querySelector(".encre")?.getAnimations?.() ?? [];
  await Promise.race([
    Promise.allSettled(ink.map((a) => a.finished)),
    new Promise((resolve) => window.setTimeout(resolve, INKED_AT_MOST)),
  ]);
  screen.classList.add("fin");
  window.setTimeout(() => screen.remove(), LIFT);
}
