// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Personnes reconnues par leur adresse (ADR-0113) : rien ne part sans le geste, et seules les cases cochées partent.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { KnownPeople } from "./KnownPeople";

const person = (id: string, name: string, verified = false) => ({
  id, kind: "user", login: id, email: `${id}@exemple.test`, display_name: name, external_id: id, link: { user_id: `u-${id}`, login: `compte.${id}`, verified },
});
let people: unknown[];
let sent: { path: string; body: unknown }[];

beforeEach(() => {
  sent = [];
  people = [person("ama", "Ama Mensah"), person("koffi", "Koffi Dossou"), person("chloe", "Chloé Adjovi", true), { ...person("x", "Inconnue"), link: null }];
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    if (init?.method === "POST") sent.push({ path: String(url), body: JSON.parse(String(init.body)) });
    const body = init?.method === "POST" ? { confirmed: 1 } : { items: people };
    return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const show = (done = vi.fn()) => {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <KnownPeople source={{ id: "s1", name: "Alfresco", kind: "alfresco", to_confirm: 2 }} onDone={done} />
    </QueryClientProvider>,
  );
  return done;
};

it("ne propose que les personnes reconnues et pas encore confirmées", async () => {
  show();
  expect(await screen.findByText("Ama Mensah")).toBeTruthy();
  expect(screen.getByText("Koffi Dossou")).toBeTruthy();
  expect(screen.queryByText("Chloé Adjovi")).toBeNull();
  expect(screen.queryByText("Inconnue")).toBeNull();
  expect(sent).toEqual([]);
});

it("n'envoie que les cases cochées, une seule fois", async () => {
  const done = show();
  await screen.findByText("Koffi Dossou");
  fireEvent.click(screen.getAllByRole("checkbox")[1]);
  fireEvent.click(screen.getByRole("button"));
  await waitFor(() => expect(done).toHaveBeenCalledTimes(1));
  expect(sent).toHaveLength(1);
  expect(sent[0].path).toContain("/sources/s1/principal-links/confirm");
  expect(sent[0].body).toEqual({ identities: ["ama"] });
});

it("aucune case cochée : le bouton ne fait rien", async () => {
  show();
  for (const box of await screen.findAllByRole("checkbox")) fireEvent.click(box);
  expect((screen.getByRole("button") as HTMLButtonElement).disabled).toBe(true);
});
