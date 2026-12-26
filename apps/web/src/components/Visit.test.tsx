// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { act, cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it } from "vitest";
import { ADMIN_TABS } from "../settingsIndex";
import { signalKept } from "../visite";
import { STOPS, stopAt, VisitBar } from "./Visit";

afterEach(cleanup);
const show = (at: string) => render(<MemoryRouter initialEntries={[at]}><VisitBar /></MemoryRouter>);

it("chaque étape mène à un écran qui existe, dans l'ordre", () => {
  const tabs = new Set(ADMIN_TABS.map((x) => x.id));
  STOPS.forEach((s, i) => {
    const [path, search = ""] = s.to.split("?");
    expect(stopAt(path!, search && `?${search}`)).toBe(i);
    if (search) expect(tabs.has(search.replace("onglet=", "") as never), s.to).toBe(true);
  });
  expect(stopAt("/administration", "")).toBe(STOPS.findIndex((s) => s.id === "people")); // onglet ouvert par défaut
  expect(stopAt("/renommage", "")).toBe(-1);
});

it("dit à quoi sert l'écran et mène au suivant", () => {
  show("/connecteurs");
  expect(screen.getByText(/chaque fichier garde ses droits d'origine/)).toBeTruthy();
  expect(screen.getByRole("link", { name: /^Suite\s: Comptes liés$/ }).getAttribute("href")).toBe("/administration?onglet=correspondances");
  expect(screen.getByRole("link", { name: "Quitter" }).getAttribute("href")).toBe("/");
});

it("la dernière étape ferme la visite", () => {
  show("/journal");
  expect(screen.getByRole("link", { name: "Fin de la visite" }).getAttribute("href")).toBe("/");
  expect(screen.queryByRole("link", { name: "Quitter" })).toBeNull();
});

it("un geste retenu est annoncé", () => {
  show("/documents");
  expect(screen.getByRole("status").textContent).toBe("");
  act(() => signalKept());
  expect(screen.getByRole("status").textContent).toContain("ce geste n'a rien changé");
});
