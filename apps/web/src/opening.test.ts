// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { afterEach, describe, expect, it, vi } from "vitest";
import desktop from "../../desktop/ui/index.html?raw";
import siteEn from "../../../site/en/index.html?raw";
import siteFr from "../../../site/index.html?raw";
import web from "../index.html?raw";
import logo from "../public/wordmark-encre.svg?raw";
import { closeOpening } from "./opening";

describe("ouverture (ADR-0112)", () => {
  afterEach(() => {
    document.body.innerHTML = "";
    document.documentElement.removeAttribute("data-ouverture");
    sessionStorage.clear();
    vi.useRealTimers();
  });

  it("dessine partout le même nom que le logo officiel", () => {
    const official = [...logo.matchAll(/ d="([^"]+)"/g)].map((m) => m[1]).join(" ");
    for (const [name, page] of Object.entries({ web, desktop, siteFr, siteEn })) {
      const letters = new DOMParser().parseFromString(page, "text/html").querySelector("#lettres");
      expect(letters?.getAttribute("d"), name).toBe(official);
    }
  });

  it("attend l'encre une seconde et demie au plus, puis se retire", async () => {
    vi.useFakeTimers();
    document.body.innerHTML = '<div id="ouverture"><svg class="encre"></svg></div>';
    const ink = document.querySelector(".encre")! as unknown as { getAnimations: () => object[] };
    ink.getAnimations = () => [{ finished: new Promise(() => {}) }]; // animation bloquée
    void closeOpening();
    await vi.advanceTimersByTimeAsync(1400);
    expect(document.querySelector("#ouverture.fin")).toBeNull();
    await vi.advanceTimersByTimeAsync(400);
    expect(document.getElementById("ouverture")).toBeNull();
    expect(sessionStorage.getItem("ragoria-intro")).toBe("1");
  });

  it("laisse la page se recharger quand le style a été refusé, sans oublier le compte des essais", () => {
    document.documentElement.dataset.ouverture = "reprise";
    sessionStorage.setItem("ragoria-essais", "1");
    document.body.innerHTML = '<div id="ouverture"></div>';
    void closeOpening();
    expect(document.getElementById("ouverture")).not.toBeNull();
    expect(sessionStorage.getItem("ragoria-essais")).toBe("1");
  });

  it("ne retient pas une page rechargée", () => {
    document.documentElement.dataset.ouverture = "vue";
    document.body.innerHTML = '<div id="ouverture"></div>';
    void closeOpening();
    expect(document.getElementById("ouverture")).toBeNull();
  });
});
