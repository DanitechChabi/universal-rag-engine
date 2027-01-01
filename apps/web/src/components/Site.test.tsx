// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Créer un site (ADR-0111) : formulaire, message relu, retouches sur l'aperçu, contrôle avant ouverture.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { plainSpaces } from "../typography";
import { ProductionPreview, type Preview } from "./ProductionPreview";
import { SiteForm } from "./SiteForm";
import { SiteNote } from "./SiteNote";
import { SiteReview, type SiteCheck } from "./SiteStudio";

const options = {
  styles: [
    { id: "chaleureux", nom: "Chaleureux", description: "Artisanat", fond: "rgb(255, 253, 248)", voile: "rgb(250, 240, 226)", texte: "rgb(40, 30, 20)", accent: "rgb(160, 60, 30)" },
    { id: "elegant", nom: "Élégant", description: "Beauté", fond: "rgb(255, 255, 255)", voile: "rgb(240, 238, 235)", texte: "rgb(30, 30, 30)", accent: "rgb(80, 70, 50)" },
  ],
  couleurs: [{ nom: "Bordeaux", rgb: "rgb(120, 30, 50)" }],
  photos: 135,
  images_max: 40,
};
const library = [{ id: "petits-pains", alt: "Petits pains", largeur: 1440, hauteur: 960, teinte: "rgb(1, 1, 1)", auteur: "A. Bah", page: "https://exemple.org" }];
const page = `<!doctype html><title>Les Épis</title><main><img data-photo="cafe" src="images/cafe.webp" alt="Café"><h1>Le pain du matin</h1></main>`;
const preview: Preview = {
  vue: "page", titre: "Les Épis", sources: [], tracabilite: [], codee: true,
  fichiers: [{ nom: "index.html", langage: "html", texte: page }],
  photos: [{ id: "cafe", alt: "Café", a_vous: false }],
  controle: { points: [], bons: 20, a_voir: 0, a_faire: 0 },
  site: { style: "chaleureux", couleur: "", description: { name: "Les Épis", activity: "Boulangerie", phone: "01" }, textes: ["Le pain du matin"] },
} as unknown as Preview;

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
beforeEach(() => {
  sessionStorage.clear();
  HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) { this.open = true; };
  HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) { this.open = false; };
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input instanceof Request ? input.url : input);
    if (url.includes("/sites/options")) return json(options);
    if (url.includes("/sites/photos?")) return json({ photos: library, total: 135 });
    if (url.includes("/sites/photos/")) return Object.assign(new Response("x"), { blob: async () => new Blob(["x"], { type: "image/webp" }) });
    if (url.includes("/sites/images")) return json({ images: [] });
    return json(preview);
  }));
});
const shown = (ui: ReactNode) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);
const asked = (fn: ReturnType<typeof vi.fn>) => plainSpaces(String(fn.mock.lastCall?.[0] ?? ""));

describe("formulaire « Créer un site »", () => {
  it("trois étapes, seuls le nom et l'activité sont demandés, puis un message lisible", async () => {
    const onSend = vi.fn();
    shown(<SiteForm onSend={onSend} onClose={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: /Continuer/ }));
    expect(screen.getAllByRole("alert")).toHaveLength(2);
    fireEvent.change(screen.getByLabelText("Nom"), { target: { value: "Les Épis" } });
    fireEvent.change(screen.getByLabelText("Activité"), { target: { value: "Boulangerie" } });
    fireEvent.change(screen.getByLabelText(/^Ce que vous proposez/), { target: { value: "Baguette : 150 FCFA\nCroissant : 400 FCFA" } });
    fireEvent.click(screen.getByRole("button", { name: /Continuer/ }));
    fireEvent.click(screen.getAllByRole("button", { name: /lundi/ })[0]!);
    fireEvent.click(screen.getByRole("button", { name: /Continuer/ }));
    fireEvent.click(await screen.findByRole("radio", { name: /Élégant/ }));
    fireEvent.click(screen.getByRole("radio", { name: "Bordeaux" }));
    fireEvent.click(screen.getByRole("button", { name: "Créer mon site" }));
    const text = asked(onSend);
    expect(text).toContain("- Prestations : Baguette : 150 FCFA ; Croissant : 400 FCFA");
    expect(text).toMatch(/- Horaires : lundi/);
    expect(text).toMatch(/- Fuseau horaire : \w+/); // « Ouvert en ce moment » suit le fuseau de l'appareil
    expect(text).toContain("- Style : Élégant\n- Couleur : Bordeaux");
    expect(sessionStorage.getItem("ragoria.site")).toBeNull();
  });

  it("garde la saisie si la fenêtre est refermée", () => {
    const first = shown(<SiteForm onSend={vi.fn()} onClose={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Nom"), { target: { value: "Atelier Kora" } });
    first.unmount();
    shown(<SiteForm onSend={vi.fn()} onClose={vi.fn()} />);
    expect((screen.getByLabelText("Nom") as HTMLInputElement).value).toBe("Atelier Kora");
  });

  it("à la modification, dit si les textes seront réécrits", () => {
    const onSend = vi.fn();
    shown(<SiteForm initial={{ name: "Les Épis", activity: "Boulangerie", phone: "01", offers: "Pain ; Gâteau" }} onSend={onSend} onClose={vi.fn()} />);
    expect((screen.getByLabelText(/^Ce que vous proposez/) as HTMLTextAreaElement).value).toBe("Pain\nGâteau");
    expect((screen.getByRole("button", { name: "Enregistrer" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("tab", { name: /Vos coordonnées/ }));
    fireEvent.change(screen.getByLabelText(/^Téléphone/), { target: { value: "02" } });
    expect(screen.getByText(/Seules vos coordonnées changent/)).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: /Votre activité/ }));
    fireEvent.change(screen.getByLabelText(/^Présentation/), { target: { value: "Depuis 2014" } });
    expect(screen.getByText(/Les textes seront réécrits/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText(/^Présentation/), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(asked(onSend)).toBe("Complète le site :\n- Téléphone : 02");
  });
});

describe("retouches sur l'aperçu", () => {
  it("un texte et une photo touchés changent aussitôt, puis partent en un message", async () => {
    const onAsk = vi.fn();
    const { container } = shown(<ProductionPreview conversationId="c1" messageId="m1" livrable="site" onClose={vi.fn()} onAsk={onAsk} />);
    fireEvent.click(await screen.findByRole("button", { name: "Retoucher" }));
    const frame = container.querySelector("iframe")!;
    const sent = vi.spyOn(frame.contentWindow!, "postMessage");
    const hear = (data: unknown) => act(() => void window.dispatchEvent(new MessageEvent("message", { data, source: frame.contentWindow })));
    hear({ ragoria: "texte", texte: "Le pain\u00a0du matin" });
    fireEvent.change(screen.getByLabelText("Texte"), { target: { value: "Le pain encore tiède" } });
    fireEvent.click(screen.getByRole("button", { name: "Appliquer" }));
    expect(sent).toHaveBeenLastCalledWith({ ragoria: "essai", photos: {}, textes: [["Le pain du matin", "Le pain encore tiède"]] }, "*");
    hear({ ragoria: "texte", texte: "Ouvert en ce moment" }); // écrit par Ragoria : se change dans la description
    expect(screen.queryByLabelText("Texte")).toBeNull();
    hear({ ragoria: "photo", photo: "cafe" });
    fireEvent.click(await screen.findByRole("button", { name: "Petits pains" }));
    await waitFor(() => expect(sent.mock.lastCall?.[0]).toMatchObject({ ragoria: "essai", photos: { cafe: expect.stringMatching(/^data:/) } }));
    hear({ ragoria: "photo", photo: "../../etc" }); // référence refusée
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(asked(onAsk)).toBe("Règle le site :\n- Photo : cafe > petits-pains\n- Texte : « Le pain du matin » > « Le pain encore tiède »");
  });

  it("sans suite possible, l'aperçu ne propose pas de retoucher", async () => {
    shown(<ProductionPreview conversationId="c1" messageId="m1" livrable="site" onClose={vi.fn()} />);
    await screen.findByRole("tab", { name: /Contrôle/ });
    expect(screen.queryByRole("button", { name: "Retoucher" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Modifier la description" })).toBeNull();
    const links = screen.getAllByRole("link").filter((x) => x.hasAttribute("download")).map((x) => x.textContent?.trim());
    expect(links).toEqual(["Télécharger le site", "Site en un seul fichier"]); // aucune source : pas de version de relecture
  });
});

describe("contrôle avant ouverture", () => {
  const check: SiteCheck = {
    bons: 1, a_voir: 1, a_faire: 1,
    points: [
      { id: "mentions", groupe: "Obligations", titre: "Mentions légales : 1 ligne à remplir", etat: "a_faire", detail: "", action: "completer", elements: ["Forme juridique"], demande: null },
      { id: "telephone", groupe: "Contact", titre: "Aucun numéro à appeler", etat: "a_voir", detail: "", action: "demander", elements: [], demande: "Ajoute mon numéro de téléphone au site : " },
      { id: "langue", groupe: "Accès", titre: "Langue déclarée", etat: "bon", detail: "", action: null, elements: [], demande: null },
    ],
  };
  it("ce qui manque se remplit sur place", () => {
    const onAsk = vi.fn();
    render(<SiteReview check={check} photos={0} onAsk={onAsk} />);
    fireEvent.change(screen.getByLabelText("Forme juridique"), { target: { value: " SARL " } });
    fireEvent.click(screen.getByRole("button", { name: "Compléter le site" }));
    expect(asked(onAsk)).toBe("Complète le site :\n- Forme juridique : SARL");
    fireEvent.change(screen.getByLabelText("Aucun numéro à appeler"), { target: { value: "01 02" } });
    fireEvent.submit(screen.getByLabelText("Aucun numéro à appeler").closest("form")!);
    expect(asked(onAsk)).toBe("Ajoute mon numéro de téléphone au site : 01 02");
  });
});

describe("message relu dans la conversation", () => {
  it("montre des mots et des photos, jamais une référence", () => {
    const { container } = render(<SiteNote text={"Crée un site web sur mesure :\n- Nom : Les Épis\n- Activité : Boulangerie\n- Mes photos : la devanture (image p-0123456789ab)"} />);
    expect(container.textContent).toContain("Les Épis");
    expect(container.textContent).not.toContain("p-0123456789ab");
    expect(container.querySelector("img")?.getAttribute("src")).toContain("/sites/images/p-0123456789ab");
    expect(render(<SiteNote text="Bonjour" />).container.innerHTML).toBe("");
  });
});
