// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { labelTables } from "./tableLabels";

describe("labelTables", () => {
  it("donne à chaque cellule le nom de sa colonne, en tenant compte des fusions", () => {
    document.body.innerHTML = `<table class="table"><thead><tr><th>Nom</th><th>Statut</th><th>Taille</th></tr></thead>
      <tbody><tr><td>a.pdf</td><td>Indexé</td><td>2</td></tr><tr><td colspan="3">Aucun document</td></tr>
      <tr><td colspan="2">b</td><td>3</td></tr></tbody></table>`;
    labelTables(document);
    const cells = [...document.querySelectorAll("td")].map((c) => c.getAttribute("data-label"));
    expect(cells).toEqual(["Nom", "Statut", "Taille", null, null, "Taille"]);
  });
});
