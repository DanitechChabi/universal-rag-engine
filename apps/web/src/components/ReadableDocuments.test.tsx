// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// « Vos documents » (ADR-0106) : ce que la personne peut questionner, les questions prêtes, et les écrans sans document.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { plainSpaces } from "../typography";
import { facts, groups, mixed, ReadableDocuments, ready, type Readable, type ReadableDoc, type ReadableSpace } from "./ReadableDocuments";

const who = { roles: ["reader"], demo: false };
vi.mock("../auth", () => ({
  DOC_ADMIN: ["doc_admin", "org_admin"],
  useAuth: () => ({ me: { user_id: "u1", demo: who.demo }, can: (...r: string[]) => r.some((x) => who.roles.includes(x)) }),
}));

const doc = (id: string, more: Partial<ReadableDoc> = {}): ReadableDoc => ({ id, title: `Document ${id}`, extension: "pdf", pages: 3, date: null, questions: [], ...more });
const space = (name: string, documents: ReadableDoc[], more: Partial<ReadableSpace> = {}): ReadableSpace => ({
  id: name, name, kind: "service", library: false, total: documents.length, documents, ...more,
});
const smig = doc("smig", {
  title: "Salaire minimum", theme: "Travail", publisher: "République du Bénin, Journal officiel", year: "2022", licence: "Texte officiel", source: "https://exemple.bj/smig",
  questions: [{ text: "Quel est le montant du SMIG ?", place: "page 1" }],
});
const readable = (more: Partial<Readable>): Readable => ({ total: 0, reading: 0, preparing: null, spaces: [], ...more });

let answers: Record<string, unknown>;
let sent: string[];
beforeEach(() => {
  who.roles = ["reader"];
  who.demo = false;
  sent = [];
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    const path = `${init?.method && init.method !== "GET" ? `${init.method} ` : ""}${String(url).replace("/api/v1", "")}`;
    sent.push(path);
    const body = answers[path];
    return new Response(body === undefined ? "null" : JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
  });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const shown = () => plainSpaces(document.body.textContent ?? "");
function open(place: "accueil" | "mes-documents" = "accueil") {
  const onAsk = vi.fn();
  const onJoin = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <ReadableDocuments place={place} onAsk={onAsk} onJoin={onJoin} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { onAsk, onJoin };
}

describe("rangement", () => {
  it("une bibliothèque seule se range par thème, plusieurs espaces par espace", () => {
    const library = space("Bibliothèque", [smig, doc("a", { theme: "Entreprise" }), doc("b", { theme: "Travail" })], { library: true });
    expect(groups([library]).map((g) => [g.name, g.documents.length])).toEqual([["Travail", 2], ["Entreprise", 1]]);
    expect(groups([space("Mes documents", [doc("x")]), library]).map((g) => g.name)).toEqual(["Mes documents", "Bibliothèque"]);
  });

  it("sans choix, un document de chaque groupe à tour de rôle", () => {
    const all = [{ documents: [doc("a1"), doc("a2"), doc("a3")] }, { documents: [doc("b1")] }];
    expect(mixed(all, 3).map((d) => d.id)).toEqual(["a1", "b1", "a2"]);
    expect(mixed([], 6)).toEqual([]);
  });

  it("au moins deux questions : les siennes d'abord, puis celles qui valent pour tout document (ADR-0148)", () => {
    const rent = { text: "Quel est le loyer mensuel ?", place: "page 2" };
    const term = { text: "Quelle est la durée du bail ?", place: "page 3" };
    expect(ready([rent, term])).toEqual([rent, term]);
    const any = ["De quoi parle ce document ?", "Quelles dates et quels délais faut-il retenir ?"];
    expect(ready([rent]).map((q) => plainSpaces(q.text))).toEqual([rent.text, any[0]]);
    expect(ready([]).map((q) => plainSpaces(q.text))).toEqual(any);
  });

  it("dit l'essentiel sous le titre, sans rien inventer de ce qui manque", () => {
    expect(facts(smig)).toBe("3 pages · République du Bénin · 2022");
    expect(plainSpaces(facts(doc("x", { pages: 1, date: "2026-12-01T09:00:00Z" })))).toBe("1 page · du 1er décembre 2026");
    expect(facts(doc("x", { pages: null }))).toBe("");
  });
});

describe("Vos documents", () => {
  it("un document s'ouvre sur ses questions, avec la page de la réponse ; la question part sur ce seul document", async () => {
    answers = { "/me/readable": readable({ total: 1, spaces: [space("Bibliothèque", [smig], { library: true })] }) };
    const { onAsk, onJoin } = open();
    fireEvent.click(await screen.findByRole("button", { name: /Salaire minimum/ }));
    expect(shown()).toContain("réponse page 1");
    fireEvent.click(screen.getByRole("button", { name: /montant du SMIG/ }));
    expect(onAsk).toHaveBeenCalledWith("Quel est le montant du SMIG ?", { id: "smig", name: "Salaire minimum" });
    expect(shown()).toContain("République du Bénin, Journal officiel. Texte officiel.");
    fireEvent.click(screen.getByRole("button", { name: "Poser ma question" }));
    expect(onJoin).toHaveBeenCalledWith({ id: "smig", name: "Salaire minimum" });
    fireEvent.click(screen.getByRole("button", { name: "Résumer" }));
    expect(onAsk).toHaveBeenLastCalledWith("Résume ce document.", { id: "smig", name: "Salaire minimum" }, "synthese");
    expect(screen.getByRole("link", { name: /publication d.origine/ }).getAttribute("href")).toBe("https://exemple.bj/smig");
  });

  it("première visite : le premier document qui a ses questions est déjà ouvert, et se referme d'un geste (ADR-0129)", async () => {
    answers = {
      "/me/readable": readable({ total: 2, spaces: [space("Mes documents", [doc("note")]), space("Bibliothèque", [smig], { library: true })] }),
      "/conversations": { items: [] },
    };
    const { onAsk } = open();
    fireEvent.click(await screen.findByRole("button", { name: /montant du SMIG/ }));
    expect(onAsk).toHaveBeenCalledWith("Quel est le montant du SMIG ?", { id: "smig", name: "Salaire minimum" });
    expect(shown()).toContain("Touchez une question pour voir la réponse et sa page.");
    fireEvent.click(screen.getByRole("button", { name: /Salaire minimum/ }));
    expect(screen.queryByRole("button", { name: /montant du SMIG/ })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Document note/ }));
    expect(screen.getByRole("button", { name: /De quoi parle ce document/ })).toBeTruthy();
  });

  it("la personne a déjà posé une question, ou regarde « Mes documents » : la liste reste fermée", async () => {
    answers = { "/me/readable": readable({ total: 1, spaces: [space("Bibliothèque", [smig], { library: true })] }), "/conversations": { items: [{ id: "c1" }] } };
    open();
    await screen.findByRole("button", { name: /Salaire minimum/ });
    await waitFor(() => expect(sent).toContain("/conversations"));
    expect(screen.queryByRole("button", { name: /montant du SMIG/ })).toBeNull();
    cleanup();
    sent = [];
    answers = { ...answers, "/conversations": { items: [] } };
    open("mes-documents");
    await screen.findByRole("button", { name: /Salaire minimum/ });
    expect(screen.queryByRole("button", { name: /montant du SMIG/ })).toBeNull();
    expect(sent).not.toContain("/conversations");
  });

  it("six documents d'abord, tous sur demande, puis la recherche d'un titre", async () => {
    const many = Array.from({ length: 12 }, (_, i) => doc(String(i)));
    answers = {
      "/me/readable": readable({ total: 12, spaces: [space("Contrats", many)] }),
      "/me/readable?q=zz": readable({ total: 12 }),
    };
    open();
    const more = await screen.findByRole("button", { name: /Voir les 12 documents/ });
    expect(screen.getAllByRole("button", { name: /Document/ })).toHaveLength(6);
    expect(screen.queryByRole("searchbox")).toBeNull();
    fireEvent.click(more);
    expect(screen.getAllByRole("button", { name: /Document/ })).toHaveLength(12);
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "zz" } });
    await waitFor(() => expect(shown()).toContain("Aucun titre ne contient « zz »"));
  });

  it("rien à lire : la personne sait quoi faire ; la bibliothèque n'est proposée qu'à qui peut l'installer", async () => {
    answers = { "/me/readable": readable({}), "/library": { available: true, documents: 21, size_bytes: 39_856_124, state: "absente", ready: 0 } };
    open();
    await waitFor(() => expect(shown()).toContain("demandez à votre administrateur"));
    expect(screen.queryByRole("button", { name: /bibliothèque publique/ })).toBeNull();
    expect(sent).not.toContain("/library");
    cleanup();
    who.roles = ["org_admin"];
    open();
    fireEvent.click(await screen.findByRole("button", { name: /Essayer la bibliothèque publique/ }));
    expect(shown()).toContain("21 textes officiels ou libres");
    expect(shown()).toContain("40 Mo");
    await waitFor(() => expect(sent).toContain("POST /library"));
  });

  it("bibliothèque en préparation : avancement annoncé, hors connexion compris", async () => {
    answers = { "/me/readable": readable({ preparing: { state: "telechargement", ready: 0, documents: 21 } }) };
    open();
    await waitFor(() => expect(shown()).toContain("La bibliothèque se prépare : 0 document sur 21"));
    expect(screen.getByRole("progressbar").getAttribute("aria-valuemax")).toBe("21");
    cleanup();
    answers = { "/me/readable": readable({ preparing: { state: "reseau", ready: 4, documents: 21 } }) };
    open();
    await waitFor(() => expect(shown()).toContain("Il reprendra seul. 4 documents sur 21 sont prêts."));
  });

  it("retirer la bibliothèque demande une confirmation", async () => {
    who.roles = ["org_admin"];
    answers = {
      "/me/readable": readable({ total: 1, spaces: [space("Bibliothèque", [smig], { library: true })] }),
      "/library": { available: true, documents: 21, size_bytes: 1, state: "prete", ready: 21 },
    };
    open("mes-documents");
    fireEvent.click(await screen.findByRole("button", { name: "Retirer la bibliothèque publique" }));
    expect(sent).not.toContain("DELETE /library");
    expect(shown()).toContain("Vos propres documents ne changent pas.");
    fireEvent.click(screen.getByRole("button", { name: "Retirer" }));
    await waitFor(() => expect(sent).toContain("DELETE /library"));
  });
});
