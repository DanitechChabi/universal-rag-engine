// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import {
  applyPrepared,
  cleanDraft,
  draftFrom,
  draftOf,
  draftProblems,
  groupAgents,
  listing,
  pickableSpaces,
  provenStarters,
  scopeLabel,
  type Agent,
  type MySpace,
  type PreparedAgent,
} from "./agents";
import { parseSse } from "./chat";

const agent = (over: Partial<Agent> = {}): Agent => ({
  id: "a1",
  name: "Juriste",
  description: "",
  icon: "balance",
  color: "bleu",
  default_task: "question",
  starters: [],
  web: false,
  model_id: null,
  visibility: "private",
  template: null,
  owner: { id: "u1", name: "Awa" },
  mine: true,
  can_edit: true,
  scope: { spaces: [], sources: [] },
  updated_at: "2026-12-10T00:00:00Z",
  ...over,
});
const space = (id: string, kind: MySpace["kind"] = "client", member = true): MySpace => ({
  id,
  name: id,
  kind,
  description: null,
  sources: 1,
  member,
});

describe("agent préparé à partir d'une phrase (ADR-0104)", () => {
  const prepared: PreparedAgent = {
    draft: {
      name: "Conseiller formations",
      description: "Renseigne les clients.",
      icon: "chat",
      color: "turquoise",
      instructions: "- Réponds avec politesse.",
      default_task: "question",
      template: null,
      starters: ["Combien coûte la formation Excel ?", "Quand commence la session ?"],
    },
    proofs: [
      { question: "Combien coûte la formation Excel ?", document_id: "d1", title: "Tarifs" },
      { question: "Quand commence la session ?", document_id: "d2", title: "Calendrier" },
    ],
    missing: ["les conditions d'annulation"],
    by_ai: true,
  };

  it("remplit le brouillon sans toucher au périmètre ni au partage", () => {
    const before = { ...draftFrom(), scope: { space_ids: ["s1"], source_ids: [] }, web: true };
    const after = applyPrepared(before, prepared);
    expect(after).toMatchObject({ name: "Conseiller formations", web: true, scope: { space_ids: ["s1"] }, visibility: "private" });
    expect(draftProblems(after)).toEqual([]);
  });

  it("montre le document des seules questions gardées", () => {
    const draft = applyPrepared(draftFrom(), prepared);
    expect(provenStarters(draft, prepared).map((x) => x.title)).toEqual(["Tarifs", "Calendrier"]);
    expect(provenStarters({ ...draft, starters: draft.starters.slice(1) }, prepared).map((x) => x.title)).toEqual(["Calendrier"]);
  });

  it("énumère les sujets introuvables", () => {
    expect([listing([]), listing(["a"]), listing(["a", "b"]), listing(["a", "b", "c"])]).toEqual(["", "a", "a et b", "a, b et c"]);
  });
});

describe("agents", () => {
  it("sépare mes agents de ceux partagés avec moi", () => {
    const { mine, shared } = groupAgents([agent(), agent({ id: "a2", mine: false, visibility: "organization" })]);
    expect(mine.map((x) => x.id)).toEqual(["a1"]);
    expect(shared.map((x) => x.id)).toEqual(["a2"]);
  });

  it("résume le périmètre", () => {
    expect(scopeLabel({ spaces: [], sources: [] })).toBe("Tous vos documents");
    expect(scopeLabel({ spaces: [{ id: "s", name: "Baux", kind: "client" }], sources: [] })).toBe("Baux");
    expect(
      scopeLabel({
        spaces: [
          { id: "s", name: "Baux", kind: "client" },
          { id: "t", name: "RH", kind: "equipe" },
        ],
        sources: [{ id: "x", name: "GED" }],
      }),
    ).toBe("2 espaces et 1 source");
  });

  it("ne propose dans « Dans : » que les espaces de l'agent, s'il en a", () => {
    const all = [space("Baux"), space("RH", "equipe"), space("Mes", "personnel")];
    expect(pickableSpaces(all, null)).toHaveLength(3);
    const scoped = agent({ scope: { spaces: [{ id: "Baux", name: "Baux", kind: "client" }], sources: [] } }).scope;
    expect(pickableSpaces(all, scoped).map((x) => x.id)).toEqual(["Baux"]);
    // Limité à des sources : tous mes espaces restent proposés, le serveur croise.
    const bySource = { spaces: [{ id: "Baux", name: "Baux", kind: "client" as const }], sources: [{ id: "x", name: "GED" }] };
    expect(pickableSpaces(all, bySource)).toHaveLength(3);
  });

  it("prépare un brouillon depuis un modèle, puis le nettoie", () => {
    const d = draftFrom({
      key: "juriste",
      name: "Juriste",
      icon: "balance",
      color: "bleu",
      description: "Contrats",
      default_task: "question",
      instructions: "Sois précis.",
      starters: ["Quelles échéances ?"],
    });
    expect(d.template).toBe("juriste");
    expect(draftProblems(d)).toEqual([]);
    const clean = cleanDraft({ ...d, name: "  Juriste  ", starters: ["  ", " A ?"], grants: [{ principal_type: "user", principal_id: "u" }] });
    expect(clean.name).toBe("Juriste");
    expect(clean.starters).toEqual(["A ?"]);
    expect(clean.grants).toEqual([]); // personnes seulement pour un agent partagé
  });

  it("signale les problèmes avant l'envoi", () => {
    expect(draftProblems({ ...draftFrom(), name: "J" })).toHaveLength(1);
    expect(draftProblems({ ...draftFrom(), name: "Juriste", visibility: "shared" })).toEqual(["Choisissez au moins une personne ou un groupe."]);
    expect(draftProblems({ ...draftFrom(), name: "Juriste", instructions: "x".repeat(4001) })).toHaveLength(1);
  });

  it("reprend un agent existant pour le modifier", () => {
    const d = draftOf(
      agent({
        instructions: "Consignes",
        scope: { spaces: [{ id: "s1", name: "Baux", kind: "client" }], sources: [{ id: "x", name: "GED" }] },
        grants: [{ principal_type: "group", principal_id: "g1", name: "Juridique" }],
      }),
    );
    expect(d.scope).toEqual({ space_ids: ["s1"], source_ids: ["x"] });
    expect(d.grants).toEqual([{ principal_type: "group", principal_id: "g1" }]);
    expect(d.instructions).toBe("Consignes");
  });

  it("lit l'avis « notice » du flux", () => {
    const { events } = parseSse('event: notice\ndata: {"code":"scope.empty","message":"Rien à chercher"}\n\n');
    expect(events).toEqual([{ name: "notice", data: { code: "scope.empty", message: "Rien à chercher" } }]);
  });
});
