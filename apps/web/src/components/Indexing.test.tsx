// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La lecture, vue de partout (ADR-0145) : on peut demander dès que les mots sont lus, sans attendre la fin.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { type Indexing, IndexingCard, IndexingPill, useIndexing } from "./Indexing";

const quiet: Indexing = { active: false, scanning: false, running: [], running_count: 0, queued: 0, done: 0, failed: 0, refining: 0 };
let now: Indexing;
let client: QueryClient;

function Both() {
  const state = useIndexing(true);
  return (
    <>
      <IndexingCard state={state} to="/documents" />
      <nav><IndexingPill state={state} to="/documents" /></nav>
    </>
  );
}

beforeEach(() => {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  vi.stubGlobal("fetch", async () => new Response(JSON.stringify(now), { status: 200, headers: { "Content-Type": "application/json" } }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const show = () => render(<QueryClientProvider client={client}><MemoryRouter><Both /></MemoryRouter></QueryClientProvider>);
const then = async (next: Partial<Indexing>) => {
  now = { ...quiet, ...next };
  await act(() => client.invalidateQueries({ queryKey: ["indexing"] }));
};
const ring = () => (document.querySelector(".ix-card .ix-ring") as HTMLElement).style.getPropertyValue("--p");

it("montre où en est un long document, page après page", async () => {
  now = { ...quiet, active: true, running: [{ name: "Cadastre.pdf", progress: 0.376 }], running_count: 1, done: 1 };
  show();
  expect(await screen.findByText("38 % · Cadastre.pdf")).toBeTruthy();
  expect(screen.getAllByText("1 sur 2")).toHaveLength(2);
});

it("dit qu'on peut demander dès que les mots sont lus, puis se tait quand tout est étudié", async () => {
  now = { ...quiet, active: true, queued: 3, refining: 2 };
  show();
  expect(await screen.findByText("Lecture en cours")).toBeTruthy(); // ce qui n'est pas lu compte d'abord
  await then({ done: 5, refining: 5 });
  expect(await screen.findByText("Lecture terminée")).toBeTruthy();
  await then({ done: 5, refining: 4 }); // des nouvelles arrivent pendant le bilan : il s'efface quand même
  expect(await screen.findByText("Vous pouvez demander", {}, { timeout: 6000 })).toBeTruthy();
  expect(screen.getByText("Encore 4 documents à étudier")).toBeTruthy();
  expect(screen.queryByText(/ sur /)).toBeNull(); // un compte laisserait croire qu'il faut attendre
  expect(document.querySelector("nav")?.textContent).toBe(""); // rien dans la barre du téléphone
  await then({ done: 5, refining: 1 });
  expect(await screen.findByText("Encore 1 document à étudier")).toBeTruthy();
  expect(Number(ring())).toBeCloseTo(0.8);
  await then({ done: 5 });
  await waitFor(() => expect(document.querySelector(".ix")?.className).toContain("closing"));
}, 15_000);

it("fin d'une lecture : « Vos documents » montre aussitôt le nouveau venu", async () => {
  client.setQueryData(["readable", ""], { total: 1 });
  now = { ...quiet, active: true, queued: 1 };
  show();
  await screen.findByText("Lecture en cours");
  expect(client.getQueryState(["readable", ""])?.isInvalidated).toBe(false);
  await then({ done: 1 });
  await waitFor(() => expect(client.getQueryState(["readable", ""])?.isInvalidated).toBe(true));
});
