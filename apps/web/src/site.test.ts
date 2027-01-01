// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { MAX_MESSAGE, adjustMessage, countEdits, ownPhotos, readSite, siteChange, siteMessage, siteNote, writePhotos, type SiteDraft } from "./site";

const bakery: SiteDraft = {
  name: "Les Épis d'Akpakpa",
  activity: "Boulangerie",
  offers: "Baguette : 150 FCFA\n- Pain complet : 300 FCFA\n\n",
  hours: "lundi à samedi 6h30-20h ; dimanche 7h-13h",
  phone: "+229 01 97 00 00 00",
};

describe("messages d'un site (ADR-0111)", () => {
  it("une information par ligne, que Ragoria relit à l'identique", () => {
    const text = siteMessage(bakery);
    expect(text.split("\n")).toEqual([
      "Crée un site web sur mesure :",
      "- Nom : Les Épis d'Akpakpa",
      "- Activité : Boulangerie",
      "- Prestations : Baguette : 150 FCFA ; Pain complet : 300 FCFA",
      "- Téléphone : +229 01 97 00 00 00",
      "- Horaires : lundi à samedi 6h30-20h ; dimanche 7h-13h",
    ]);
    expect(readSite(text)).toEqual({ ...bakery, offers: "Baguette : 150 FCFA ; Pain complet : 300 FCFA" });
    expect(readSite("Crée le site de notre organisation")).toBeNull();
    expect(MAX_MESSAGE).toBe(4000);
  });

  it("photos de la personne : légende et référence, sans signe qui couperait la liste", () => {
    const photos = [{ id: "p-0123456789ab", caption: "la devanture ; (le soir)" }, { id: "p-ba9876543210", caption: "" }];
    const written = writePhotos(photos);
    expect(written).toBe("la devanture le soir (image p-0123456789ab) ; (image p-ba9876543210)");
    expect(ownPhotos(written)).toEqual([{ id: "p-0123456789ab", caption: "la devanture le soir" }, { id: "p-ba9876543210", caption: "" }]);
    expect(ownPhotos("rien ici")).toEqual([]);
  });

  it("changer ses seules coordonnées ne réécrit pas les textes", () => {
    expect(siteChange(bakery, { ...bakery })).toBeNull();
    // La liste relue sur une ligne ou sur plusieurs est la même.
    expect(siteChange(bakery, { ...bakery, offers: "Baguette : 150 FCFA ; Pain complet : 300 FCFA" })).toBeNull();
    expect(siteChange(bakery, { ...bakery, phone: "+229 01 60 00 00 00", domain: "lesepis.bj" })).toBe(
      "Complète le site :\n- Téléphone : +229 01 60 00 00 00\n- Adresse du site : lesepis.bj",
    );
    expect(siteChange(bakery, { ...bakery, activity: "Boulangerie et salon de thé" })).toMatch(/^Crée un site web sur mesure :/);
    expect(siteChange(bakery, { ...bakery, phone: "" })).toMatch(/^Crée un site web sur mesure :/); // retirer n'est pas compléter
  });

  it("retouches faites sur l'aperçu, puis relues dans la conversation", () => {
    const edits = { photos: { "petits-pains": "p-0123456789ab" }, texts: { "Le pain  du matin": "Le pain encore tiède" }, style: "Élégant", color: "rgb(20, 60, 160)" };
    expect(countEdits(edits)).toBe(4);
    const text = adjustMessage(edits);
    expect(text).toContain("- Photo : petits-pains > p-0123456789ab");
    expect(text).toContain("- Texte : « Le pain du matin » > « Le pain encore tiède »");
    expect(siteNote(text)).toEqual({ kind: "retouches", photos: [["petits-pains", "p-0123456789ab"]], texts: ["Le pain encore tiède"], style: "Élégant", color: "rgb(20, 60, 160)" });
  });

  it("ne transforme que ses propres messages", () => {
    expect(siteNote(siteMessage(bakery))?.kind).toBe("creation");
    expect(siteNote("Complète le site :\n- téléphone : 01 02")).toEqual({ kind: "complement", rows: [["téléphone", "01 02"]] });
    expect(siteNote("Complète le site :\nmets le téléphone")).toBeNull();
    expect(siteNote("Quel est le délai de paiement ?")).toBeNull();
  });
});
