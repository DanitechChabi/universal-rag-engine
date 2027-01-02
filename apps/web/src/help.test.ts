// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { helpFor, isAboutRagoria } from "./help";

describe("aide Ragoria", () => {
  it("reconnaît une question sur Ragoria, pas une question sur les documents", () => {
    expect(isAboutRagoria("Comment utiliser ragoria")).toBe(true);
    expect(isAboutRagoria("Comment ajouter un utilisateur ?")).toBe(true);
    expect(isAboutRagoria("Quel est le loyer mensuel du bail ?")).toBe(false);
    expect(isAboutRagoria("Comment est calculée la pénalité de retard ?")).toBe(false);
  });
  it("donne les premiers pas pour une question générale", () => {
    expect(helpFor("Comment utiliser Ragoria", ["user"]).map((e) => e.id)).toContain("premiers-pas");
  });
  it("ne montre les fiches d'administration qu'aux administrateurs", () => {
    expect(helpFor("Comment ajouter un utilisateur ?", ["user"]).map((e) => e.id)).not.toContain("utilisateur");
    expect(helpFor("Comment ajouter un utilisateur ?", ["org_admin"])[0]!.id).toBe("utilisateur");
  });
  it("trouve le mot de passe et le micro", () => {
    expect(helpFor("j'ai oublié mon mot de passe ragoria", ["user"])[0]!.id).toBe("mot-de-passe");
    expect(helpFor("Comment utiliser le micro ?", ["user"])[0]!.id).toBe("voix");
  });
});

describe("aide Ragoria : pas de bruit", () => {
  it("ajouter un utilisateur ne propose pas l'ajout de documents", () => {
    expect(helpFor("Comment ajouter un utilisateur dans Ragoria ?", ["org_admin"]).map((e) => e.id)).toEqual(["utilisateur"]);
  });
});

describe("aide : recherche web (ADR-0056)", () => {
  it("une question sur la recherche internet montre la fiche dédiée", () => {
    expect(helpFor("Comment chercher sur internet avec Ragoria ?", ["user"]).map((h) => h.id)).toContain("recherche-web");
    expect(helpFor("Comment créer un agent dans Ragoria ?", ["user"]).map((h) => h.id)).toContain("agents");
    expect(helpFor("Comment limiter ma question à un espace dans Ragoria ?", ["user"]).map((h) => h.id)).toContain("espaces");
    expect(helpFor("Comment voir ce qui a changé entre deux versions dans Ragoria ?", ["user"]).map((h) => h.id)).toContain("analyses-avancees");
    expect(helpFor("Comment faire une recherche approfondie avec Ragoria ?", ["user"]).map((h) => h.id)).toContain("analyses-avancees");
  });
});

describe("aide : mises à jour (ADR-0141)", () => {
  it("sur l'ordinateur, la fiche dit de ne rien désinstaller", () => {
    const [fiche] = helpFor("Comment mettre à jour Ragoria ?", ["org_admin"], true);
    expect(fiche!.id).toBe("mise-a-jour");
    expect(fiche!.steps.join(" ")).toContain("Ne désinstallez rien");
  });
});

describe("aide : assistance (ADR-0136)", () => {
  it("joindre l'équipe mène à l'onglet Assistance, pour l'administrateur", () => {
    expect(helpFor("Comment contacter l'assistance ?", ["org_admin"]).map((e) => e.id)).toEqual(["equipe"]);
    expect(helpFor("Ragoria est en panne, qui contacter ?", ["org_admin"]).map((e) => e.id)).toEqual(["equipe"]);
    expect(helpFor("Comment contacter l'assistance ?", ["user"]).map((e) => e.id)).not.toContain("equipe");
  });
  it("un contrat d'assistance reste une question sur les documents", () => {
    expect(isAboutRagoria("Comment résilier le contrat d'assistance technique ?")).toBe(false);
    expect(isAboutRagoria("Comment est composée l'équipe du projet ?")).toBe(false);
  });
});

describe("aide : à propos", () => {
  it("« ragoria a été créé par qui ? » montre la fiche « Qui fait Ragoria ? » seule", () => {
    expect(helpFor("ragoria a ete crée par qui ?", ["user"]).map((h) => h.id)).toEqual(["a-propos"]);
  });
});

describe("aide : tâches et circuits (ADR-0062)", () => {
  it("trouve la fiche des tâches", () => {
    expect(helpFor("Comment confier une tâche à un collègue dans Ragoria ?", ["user"])[0]!.id).toBe("taches");
    expect(helpFor("Comment lancer un circuit de validation ?", ["user"]).map((e) => e.id)).toContain("taches");
    expect(helpFor("Comment est calculée la pénalité de retard ?", ["user"])).toEqual([]);
  });
});

describe("aide : annuaire d'entreprise (ADR-0064)", () => {
  it("SSO et SCIM mènent à la fiche, pour les administrateurs seulement", () => {
    expect(helpFor("Comment brancher Ragoria sur notre annuaire Entra ID ?", ["org_admin"])[0]!.id).toBe("annuaire");
    expect(helpFor("Comment activer le SCIM dans Ragoria ?", ["org_admin"]).map((h) => h.id)).toContain("annuaire");
    expect(helpFor("Comment activer le SSO dans Ragoria ?", ["user"]).map((h) => h.id)).not.toContain("annuaire");
  });

  it("l'aide sur l'application Windows n'apparaît que dans l'application Windows (ADR-0095)", () => {
    const q = "Comment réparer Ragoria sur mon ordinateur ?";
    expect(helpFor(q, ["org_admin"], true)[0]!.id).toBe("ordinateur");
    expect(helpFor(q, ["org_admin"]).map((e) => e.id)).not.toContain("ordinateur");
    expect(helpFor("Comment utiliser Ragoria sans internet ?", ["org_admin"], true).map((e) => e.id)).toContain("ia");
  });
});
